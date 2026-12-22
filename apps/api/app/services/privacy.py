from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from ..models import (
    Assessment,
    ConsentRecord,
    Order,
    Recommendation,
    ScheduledMessage,
    Subscriber,
    Subscription,
    User,
    now,
)

ACTIVE_SUBSCRIPTIONS = ("active", "past_due", "unpaid", "canceling")


class DeletionBlocked(ValueError):
    pass


def export_assessment(assessment: Assessment) -> dict:
    p = assessment.preferences
    skipped = {"id", "assessment_id"}
    return {
        "id": assessment.id,
        "created_at": assessment.created_at.isoformat(),
        "referral_code": assessment.referral_code,
        "answers": {
            c.name: getattr(p, c.name) for c in p.__table__.columns if c.name not in skipped
        },
        "recommendations": [export_recommendation(r) for r in assessment.recommendations],
    }


def export_recommendation(r: Recommendation) -> dict:
    return {
        "id": r.id,
        "created_at": r.created_at.isoformat(),
        "algorithm_version": r.algorithm_version,
        "explanation": r.explanation,
        "total_cents": r.total_cents,
        "products": [
            {"name": i.product.name, "price_cents": i.price_cents, "reasons": i.reasons}
            for i in r.items
        ],
    }


def export_user(db: Session, user: User) -> dict:
    assessments = db.scalars(select(Assessment).where(Assessment.user_id == user.id))
    orders = db.scalars(select(Order).where(Order.user_id == user.id))
    return {
        "email": user.email,
        "created_at": user.created_at.isoformat(),
        "assessments": [export_assessment(a) for a in assessments],
        "orders": [
            {
                "id": o.id,
                "status": o.status,
                "created_at": o.created_at.isoformat(),
                "subtotal_cents": o.subtotal_cents,
                "refunded_cents": o.refunded_cents,
                "shipping_address": o.shipping_address,
                "items": [{"name": i.product.name, "quantity": i.quantity} for i in o.items],
            }
            for o in orders
        ],
    }


def delete_assessment(db: Session, assessment: Assessment) -> None:
    """Preferences, recommendations, feedback, consent and queued messages cascade.

    Orders and safety reports are legal records: they stay, without the assessment link.
    """
    db.delete(assessment)


def delete_user(db: Session, user: User) -> None:
    active = db.scalar(
        select(Subscription.id).where(
            Subscription.user_id == user.id, Subscription.status.in_(ACTIVE_SUBSCRIPTIONS)
        )
    )
    if active:
        raise DeletionBlocked("Cancel your recurring delivery and let it end before deleting")
    unshipped = db.scalar(
        select(Order.id).where(
            Order.user_id == user.id, Order.status.in_(("paid", "needs_attention"))
        )
    )
    if unshipped:
        raise DeletionBlocked("You have an order in progress. Try again after it ships")
    orders = select(Order.id).where(Order.user_id == user.id)
    subscriptions = select(Subscription.id).where(Subscription.user_id == user.id)
    assessments = select(Assessment.id).where(Assessment.user_id == user.id)
    # Only the sign-in address is verified. Addresses typed at checkout or for reminders may be
    # someone else's, so for those remove just the rows this user's own requests created.
    others = select(Order.email).where(
        Order.email.is_not(None), Order.user_id.is_distinct_from(user.id)
    )
    checkout_emails = select(Order.email).where(
        Order.user_id == user.id, Order.email.is_not(None), Order.email.not_in(others)
    )
    created_here = db.scalars(
        select(Subscriber.email).where(
            Subscriber.assessment_id.in_(assessments)
            | (Subscriber.email.in_(checkout_emails) & (Subscriber.source == "checkout"))
        )
    ).all()
    emails = [*created_here, *([user.email.lower()] if user.email else [])]
    db.execute(
        delete(ScheduledMessage).where(
            ScheduledMessage.order_id.in_(orders)
            | ScheduledMessage.subscription_id.in_(subscriptions)
            | ScheduledMessage.assessment_id.in_(assessments)
            | (
                ScheduledMessage.email.in_(emails)
                & (ScheduledMessage.template == "confirm_subscription")
            )
        )
    )
    db.execute(delete(Subscriber).where(Subscriber.email.in_(emails)))
    db.execute(
        delete(ConsentRecord).where(
            ConsentRecord.email.in_(emails) | ConsentRecord.assessment_id.in_(assessments)
        )
    )
    db.execute(
        update(Order)
        .where(Order.user_id == user.id)
        .values(email=None, shipping_address=None, user_id=None)
    )
    db.execute(
        update(Subscription).where(Subscription.user_id == user.id).values(email=None, user_id=None)
    )
    db.delete(user)


def purge_expired(db: Session, retention_days: int) -> int:
    """Removes anonymous assessments past the retention period."""
    cutoff = now() - timedelta(days=retention_days)
    result = db.execute(
        delete(Assessment).where(Assessment.user_id.is_(None), Assessment.created_at < cutoff)
    )
    db.execute(
        delete(Subscriber).where(
            Subscriber.created_at < now() - timedelta(days=30),
            Subscriber.confirmed_at.is_(None),
        )
    )
    db.execute(
        delete(ScheduledMessage).where(
            ScheduledMessage.created_at < cutoff,
            or_(ScheduledMessage.status == "sent", ScheduledMessage.status == "cancelled"),
        )
    )
    return result.rowcount
