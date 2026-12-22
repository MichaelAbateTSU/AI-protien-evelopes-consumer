import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from functools import lru_cache

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import get_db
from .models import Assessment, User


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@lru_cache
def _jwks(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{url.rstrip('/')}/auth/v1/.well-known/jwks.json", timeout=5)


def _decode(token: str, settings: Settings) -> dict:
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
    try:
        if settings.supabase_jwt_secret:
            key, algorithms = settings.supabase_jwt_secret, ["HS256"]
        elif settings.supabase_url:
            key = _jwks(settings.supabase_url).get_signing_key_from_jwt(token).key
            algorithms = ["ES256", "RS256"]
        else:
            raise HTTPException(503, "Accounts are not configured")
        return jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "sub", "aud"]},
        )
    except jwt.PyJWTError as error:
        raise HTTPException(401, "Invalid or expired session") from error


def _bearer(authorization: str | None) -> str | None:
    scheme, _, token = (authorization or "").partition(" ")
    return token if scheme.lower() == "bearer" and token else None


def optional_user(
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    token = _bearer(authorization)
    if not token:
        return None
    claims = _decode(token, settings)
    query = select(User).where(User.auth_subject == claims["sub"])
    user = db.scalar(query)
    if user is None:
        user = User(auth_subject=claims["sub"], email=claims.get("email") or "")
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.scalar(query)
    return user


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Sign in required")
    return user


def require_admin(
    x_admin_key: str | None = Header(None),
    authorization: str | None = Header(None),
    settings: Settings = Depends(get_settings),
) -> str:
    """Accepts the operator key, or a Supabase user whose app_metadata.role is admin.

    app_metadata is only writable with the Supabase service role, unlike user_metadata or email.
    """
    if x_admin_key and settings.admin_api_key:
        if hmac.compare_digest(x_admin_key.encode(), settings.admin_api_key.encode()):
            return "operator-key"
    elif token := _bearer(authorization):
        claims = _decode(token, settings)
        if (claims.get("app_metadata") or {}).get("role") == "admin":
            return claims.get("email") or claims["sub"]
    raise HTTPException(401, "Administrator access required")


def load_assessment(
    db: Session, assessment_id: str, token: str | None, user: User | None = None
) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment:
        if token and hmac.compare_digest(hash_token(token), assessment.access_token_hash):
            return assessment
        if user and assessment.user_id == user.id:
            return assessment
    # Same response for missing and forbidden so IDs cannot be probed.
    raise HTTPException(404, "Assessment not found")


class RateLimiter:
    """Per-process sliding window. Use an edge limiter as well when running several instances."""

    def __init__(self):
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self):
        self._hits.clear()

    def allow(self, key: str, limit: int, window: float = 60) -> bool:
        current = time.monotonic()
        with self._lock:
            if len(self._hits) > 50_000:
                stale = [k for k, h in self._hits.items() if not h or h[-1] < current - window]
                for k in stale:
                    del self._hits[k]
            hits = self._hits[key]
            while hits and hits[0] <= current - window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(current)
            return True


limiter = RateLimiter()


def client_ip(request: Request, settings: Settings) -> str:
    hops = settings.trusted_proxy_hops
    if hops > 0:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",")]
        if len(chain) >= hops and chain[-hops]:
            return chain[-hops]
    return request.client.host if request.client else "unknown"


def rate_limit(request: Request, settings: Settings = Depends(get_settings)) -> None:
    section = request.url.path.split("/")[3:4]
    key = f"{client_ip(request, settings)}:{section}"
    if not limiter.allow(key, settings.rate_limit_per_minute):
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
