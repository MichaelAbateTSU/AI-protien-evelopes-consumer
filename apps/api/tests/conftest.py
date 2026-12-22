import os

os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:"),
    ADMIN_API_KEY="test-operator-key",
    SUPABASE_JWT_SECRET="test-jwt-secret-that-is-long-enough-for-hs256",
    SUPABASE_URL="",
    STRIPE_SECRET_KEY="sk_test_unused",
    STRIPE_WEBHOOK_SECRET="whsec_test",
    LLM_API_KEY="",
    SMTP_HOST="",
    RATE_LIMIT_PER_MINUTE="1000",
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.db import Base, get_engine, session_factory
from app.main import app
from app.models import Product
from app.routers.public import get_gateway
from app.security import limiter
from app.seed import seed

ANSWERS = {
    "age_range": "18-24",
    "skin_feel": "oily",
    "preferred_texture": "lightweight",
    "budget": 50,
    "maximum_products": 3,
    "fragrance_free": True,
    "routine_time": "both",
    "primary_goal": "less_greasy",
    "shave_frequency": "weekly",
    "is_adult": True,
    "service_consent": True,
}


class FakeGateway:
    def __init__(self):
        self.calls = []

    def create_checkout(self, order):
        self.calls.append(("checkout", order.id))
        return f"cs_{order.id}", "https://checkout.stripe.test/session"

    def cancel(self, subscription_id):
        self.calls.append(("cancel", subscription_id))

    def skip(self, subscription_id, interval_days):
        self.calls.append(("skip", subscription_id, interval_days))
        return 1_800_000_000

    def change(self, subscription_id, lines, interval_days):
        self.calls.append(("change", subscription_id, interval_days))


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def db(settings):
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    with session_factory()() as session:
        seed(session, settings)
        yield session


@pytest.fixture
def gateway():
    return FakeGateway()


@pytest.fixture
def client(db, gateway):
    app.dependency_overrides[get_gateway] = lambda: gateway
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def admin(client):
    with TestClient(app, headers={"X-Admin-Key": "test-operator-key"}) as test_client:
        yield test_client


@pytest.fixture
def first_party(db):
    return db.scalars(
        select(Product).where(Product.seller_type == "first_party").order_by(Product.sku)
    ).all()


@pytest.fixture
def assess(client):
    def run(**changes):
        response = client.post("/api/v1/assessments", json={**ANSWERS, **changes})
        assert response.status_code == 201, response.text
        body = response.json()
        return body["recommendation"], {"X-Assessment-Token": body["access_token"]}

    return run
