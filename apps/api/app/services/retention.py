from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import ConsentRecord, Order, ScheduledMessage, Subscriber, now
from ..security import new_token
from ..taxonomy import POLICY_VERSION

# (day, template, requires marketing consent)
ORDER_JOURNEY = [
    (0, "purchase_confirmation", False),
    (3, "product_instructions", False),
    (7, "experience_check", False),
    (14, "satisfaction_survey", True),
    (30, "routine_review", True),
    (45, "replenishment_reminder", True),
    (60, "product_adjustment", True),
]
ROUTINE_JOURNEY = [(14, "satisfaction_survey", True), (30, "routine_review", True)]

SAFETY = (
    "If a product irritates your skin, stop using it. Report it at {web}/report-reaction and a "
    "person will read it. For severe or worsening symptoms, contact a medical professional."
)
TEMPLATES: dict[str, tuple[str, str]] = {
    "confirm_subscription": (
        "Confirm your email",
        "Please confirm you want to hear from us: {web}/email/confirm#{token}\n\n"
        "If you did not ask for this, ignore this message and we will not add you to our list.",
    ),
    "purchase_confirmation": (
        "Your order is confirmed",
        "Thank you. Order {order} is confirmed. We will email you when it ships.",
    ),
    "order_shipped": (
        "Your order has shipped",
        "Order {order} is on its way. Tracking: {tracking}",
    ),
    "product_instructions": (
        "Getting started with your order",
        "Follow the directions on each label and introduce one new product at a time.\n\n" + SAFETY,
    ),
    "experience_check": (
        "How is your order going?",
        "If something is not right with order {order}, reply to this email.\n\n" + SAFETY,
    ),
    "satisfaction_survey": (
        "Is your routine working for you?",
        "Rate your routine from the browser you used to create it: {web}/results\n\n" + SAFETY,
    ),
    "routine_review": (
        "Has anything changed?",
        "If your preferences or budget have changed, retake the assessment: {web}/assessment",
    ),
    "replenishment_reminder": (
        "Running low?",
        "Order again only if you need it: {web}/assessment",
    ),
    "product_adjustment": (
        "Want to adjust your routine?",
        "You can change your preferences at any time: {web}/assessment",
    ),
    "subscription_started": (
        "Manage your recurring delivery",
        "Skip, change or cancel at any time: {web}/subscription#{token}",
    ),
    "renewal_reminder": (
        "Your next delivery is coming up",
        "Your recurring delivery renews soon. Skip, change or cancel: {web}/subscription#{token}",
    ),
}


def render(
    message: ScheduledMessage, settings: Settings, unsubscribe: str | None
) -> tuple[str, str]:
    subject, body = TEMPLATES[message.template]
    context = {"web": settings.web_base_url, "order": "", "token": "", "tracking": ""}
    text = body.format(**{**context, **message.context})
    if unsubscribe:
        text += f"\n\nUnsubscribe: {settings.web_base_url}/email/unsubscribe#{unsubscribe}"
    if settings.business_postal_address:
        text += f"\n\n{settings.business_postal_address}"
    return subject, text


def queue(
    db: Session,
    email: str,
    template: str,
    *,
    send_at: datetime | None = None,
    marketing: bool = False,
    **fields,
) -> None:
    db.add(
        ScheduledMessage(
            email=email, template=template, marketing=marketing, send_at=send_at or now(), **fields
        )
    )


def order_context(order: Order) -> dict:
    return {"order": order.id[:8].upper()}


def schedule_order_journey(db: Session, order: Order) -> None:
    if not order.email:
        return
    for day, template, marketing in ORDER_JOURNEY:
        if marketing and not order.marketing_consent:
            continue
        queue(
            db,
            order.email,
            template,
            marketing=marketing,
            order_id=order.id,
            send_at=now() + timedelta(days=day),
            context=order_context(order),
        )


def subscribe(db: Session, email: str, source: str, assessment_id: str | None = None) -> None:
    """Double opt-in. Callers respond identically whether or not the address is known."""
    email = email.strip().lower()
    subscriber = db.scalar(select(Subscriber).where(Subscriber.email == email))
    if subscriber is None:
        # The link records whose request created the row; later requests must not take it over.
        subscriber = Subscriber(
            email=email, source=source, token=new_token(), assessment_id=assessment_id
        )
        db.add(subscriber)
    db.add(
        ConsentRecord(
            email=email,
            assessment_id=assessment_id,
            purpose="marketing_email",
            granted=True,
            policy_version=POLICY_VERSION,
        )
    )
    if subscriber.confirmed_at and not subscriber.unsubscribed_at:
        return
    recent = db.scalar(
        select(ScheduledMessage.id).where(
            ScheduledMessage.email == email,
            ScheduledMessage.template == "confirm_subscription",
            ScheduledMessage.created_at > now() - timedelta(hours=1),
        )
    )
    if not recent:
        queue(db, email, "confirm_subscription", context={"token": subscriber.token})


def schedule_routine_journey(db: Session, email: str, assessment_id: str) -> None:
    email = email.strip().lower()
    cancel_messages(
        db, ScheduledMessage.assessment_id == assessment_id, ScheduledMessage.email != email
    )
    already = db.scalar(
        select(ScheduledMessage.id).where(
            ScheduledMessage.assessment_id == assessment_id,
            ScheduledMessage.status == "scheduled",
        )
    )
    if already:
        return
    for day, template, marketing in ROUTINE_JOURNEY:
        queue(
            db,
            email,
            template,
            marketing=marketing,
            assessment_id=assessment_id,
            send_at=now() + timedelta(days=day),
        )


def cancel_messages(db: Session, *conditions) -> None:
    db.execute(
        update(ScheduledMessage)
        .where(ScheduledMessage.status == "scheduled", *conditions)
        .values(status="cancelled")
    )


def add_business_days(start: date, days: int) -> date:
    """Skips weekends only. Ignoring holidays makes the internal deadline earlier, never later."""
    current = start
    while days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            days -= 1
    return current
