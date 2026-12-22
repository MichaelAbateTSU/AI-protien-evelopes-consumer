"""Sends scheduled email and enforces data retention.

Run continuously with `python -m app.worker`, or once with `python -m app.worker --once`.
"""

import logging
import smtplib
import ssl
import sys
import time
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import session_factory
from .models import ScheduledMessage, Subscriber, now
from .services.privacy import purge_expired
from .services.retention import render

log = logging.getLogger(__name__)
BATCH = 50
MAX_ATTEMPTS = 3
POLL_SECONDS = 30


def deliver(settings: Settings, to: str, subject: str, body: str, unsubscribe: str | None) -> None:
    if not settings.smtp_host:
        # Development only: links are needed to exercise confirmation flows.
        print(f"\n--- email to {to}: {subject}\n{body}\n---", flush=True)
        return
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.email_from, to, subject
    if unsubscribe:
        message["List-Unsubscribe"] = f"<{settings.web_base_url}/email/unsubscribe#{unsubscribe}>"
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def claim_next(db: Session) -> ScheduledMessage | None:
    message = db.scalar(
        select(ScheduledMessage)
        .where(ScheduledMessage.status == "scheduled", ScheduledMessage.send_at <= now())
        .order_by(ScheduledMessage.send_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if message:
        message.status = "sending"
        message.attempts += 1
    db.commit()
    return message


def send_due(db: Session, settings: Settings, send=deliver) -> int:
    """Claims one message at a time, so a crash can lose that one but never repeat any."""
    if settings.environment == "production" and not settings.smtp_host:
        log.error("SMTP_HOST is not set; scheduled email is waiting")
        return 0
    sent = 0
    for _ in range(BATCH):
        message = claim_next(db)
        if message is None:
            break
        unsubscribe = None
        if message.marketing:
            subscriber = db.scalar(select(Subscriber).where(Subscriber.email == message.email))
            if not subscriber or not subscriber.confirmed_at or subscriber.unsubscribed_at:
                message.status = "cancelled"
                db.commit()
                continue
            unsubscribe = subscriber.token
        try:
            subject, body = render(message, settings, unsubscribe)
            send(settings, message.email, subject, body, unsubscribe)
        except (OSError, smtplib.SMTPException) as error:
            message.last_error = type(error).__name__
            retry = message.attempts < MAX_ATTEMPTS
            message.status = "scheduled" if retry else "failed"
            message.send_at = now() + timedelta(minutes=10 * message.attempts)
            log.warning("Email %s failed: %s", message.id, message.last_error)
        else:
            message.status, message.sent_at = "sent", now()
            sent += 1
        db.commit()
    return sent


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    once = "--once" in sys.argv
    last_purge = 0.0
    while True:
        try:
            with session_factory()() as db:
                sent = send_due(db, settings)
                if once or time.monotonic() - last_purge > 86_400:
                    purged = purge_expired(db, settings.anonymous_retention_days)
                    db.commit()
                    last_purge = time.monotonic()
                    log.info("Removed %s expired assessments", purged)
            if sent:
                log.info("Sent %s messages", sent)
        except Exception:
            if once:
                raise
            log.exception("Worker pass failed; retrying")
        if once:
            return
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
