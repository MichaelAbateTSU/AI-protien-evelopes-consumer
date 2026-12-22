import logging
from datetime import UTC, date, datetime, timedelta

import stripe
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import (
    Order,
    OrderItem,
    Product,
    ProductBatch,
    ScheduledMessage,
    StripeEvent,
    Subscription,
    now,
)
from ..security import new_token
from . import retention
from .catalog import documentation_gaps

log = logging.getLogger(__name__)
INTERVALS = (30, 45, 60)
PAID_STATUSES = ("paid", "needs_attention", "shipped", "refunded")
UNSENT_STATUSES = ("paid", "needs_attention")


class CommerceError(ValueError):
    pass


class StripeGateway:
    """The only code that talks to Stripe, so tests can substitute it."""

    def __init__(self, settings: Settings):
        if not settings.stripe_secret_key:
            raise CommerceError("Checkout is not available yet")
        base = {"api": settings.stripe_api_base} if settings.stripe_api_base else None
        self.settings = settings
        self.client = stripe.StripeClient(
            settings.stripe_secret_key, base_addresses=base, max_network_retries=2
        )

    def create_checkout(self, order: Order) -> tuple[str, str]:
        recurring = (
            {"recurring": {"interval": "day", "interval_count": order.interval_days}}
            if order.interval_days
            else {}
        )
        web = self.settings.web_base_url
        params = {
            "mode": "subscription" if order.interval_days else "payment",
            "line_items": [
                {
                    "quantity": item.quantity,
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": item.unit_cents,
                        "product_data": {"name": item.product.name},
                        **recurring,
                    },
                }
                for item in order.items
            ],
            "shipping_address_collection": {"allowed_countries": ["US"]},
            "client_reference_id": order.id,
            "metadata": {"order_id": order.id},
            "success_url": f"{web}/order-complete",
            "cancel_url": f"{web}/results",
        }
        session = self.client.v1.checkout.sessions.create(
            params=params, options={"idempotency_key": f"checkout-{order.id}"}
        )
        return session.id, session.url

    def _period_end(self, subscription) -> int:
        data = subscription.to_dict()
        if data.get("status") == "trialing" and data.get("trial_end"):
            return data["trial_end"]
        ends = [i.get("current_period_end") for i in data["items"]["data"]]
        return max(end for end in [*ends, data.get("current_period_end")] if end)

    def cancel(self, subscription_id: str) -> None:
        self.client.v1.subscriptions.update(subscription_id, params={"cancel_at_period_end": True})

    def skip(self, subscription_id: str, interval_days: int) -> int:
        """Moves the next charge back one interval without charging or prorating."""
        current = self.client.v1.subscriptions.retrieve(subscription_id)
        next_charge = self._period_end(current) + interval_days * 86_400
        self.client.v1.subscriptions.update(
            subscription_id, params={"trial_end": next_charge, "proration_behavior": "none"}
        )
        return next_charge

    def change(
        self, subscription_id: str, lines: list[tuple[Product, int]], interval_days: int
    ) -> None:
        """Replaces contents and frequency from the next scheduled charge onwards."""
        current = self.client.v1.subscriptions.retrieve(subscription_id)
        items = [{"id": i["id"], "deleted": True} for i in current.to_dict()["items"]["data"]]
        for product, quantity in lines:
            try:
                self.client.v1.products.create(params={"id": product.id, "name": product.name})
            except stripe.InvalidRequestError as error:
                if error.code != "resource_already_exists":
                    raise
            items.append(
                {
                    "quantity": quantity,
                    "price_data": {
                        "currency": "usd",
                        "product": product.id,
                        "unit_amount": product.price_cents,
                        "recurring": {"interval": "day", "interval_count": interval_days},
                    },
                }
            )
        # Changing the interval would otherwise bill immediately.
        self.client.v1.subscriptions.update(
            subscription_id,
            params={
                "items": items,
                "trial_end": self._period_end(current),
                "proration_behavior": "none",
            },
        )


def sellable_stock(db: Session, product_id: str) -> int:
    return (
        db.scalar(
            select(func.sum(ProductBatch.quantity_available)).where(
                ProductBatch.product_id == product_id,
                ProductBatch.status == "released",
                ProductBatch.expires_on > date.today(),
            )
        )
        or 0
    )


def sellable(db: Session, settings: Settings, product: Product | None, quantity: int = 1) -> bool:
    return bool(
        product
        and product.seller_type == "first_party"
        and product.available
        and (settings.demo_catalog_allowed or not product.is_demo)
        and not product.requires_medical_guidance
        and not documentation_gaps(product, settings)
        and sellable_stock(db, product.id) >= quantity
    )


def checked_lines(
    db: Session, settings: Settings, quantities: dict[str, int]
) -> list[tuple[Product, int]]:
    lines = []
    for product_id, quantity in quantities.items():
        product = db.get(Product, product_id)
        if not sellable(db, settings, product, quantity):
            raise CommerceError("One of these products is not available to order")
        lines.append((product, quantity))
    return lines


def create_order(
    db: Session,
    settings: Settings,
    gateway: StripeGateway,
    quantities: dict[str, int],
    *,
    interval_days: int | None,
    marketing_consent: bool,
    assessment_id: str | None,
    user_id: str | None,
    referral_code: str | None,
) -> str:
    lines = checked_lines(db, settings, quantities)
    order = Order(
        assessment_id=assessment_id,
        user_id=user_id,
        referral_code=referral_code,
        interval_days=interval_days,
        marketing_consent=marketing_consent,
        subtotal_cents=sum(p.price_cents * q for p, q in lines),
        items=[OrderItem(product=p, quantity=q, unit_cents=p.price_cents) for p, q in lines],
    )
    db.add(order)
    db.commit()
    try:
        order.stripe_session_id, url = gateway.create_checkout(order)
    except stripe.StripeError as error:
        order.status = "failed"
        db.commit()
        log.error("Stripe checkout failed: %s", type(error).__name__)
        raise CommerceError("Payment provider is unavailable. Please try again.") from error
    db.commit()
    return url


def allocate_batches(db: Session, order: Order) -> bool:
    """Assigns stock earliest-expiry-first so every unit sold is traceable to a batch."""
    complete = True
    for item in [i for i in order.items if i.batch_id is None]:
        batches = db.scalars(
            select(ProductBatch)
            .where(
                ProductBatch.product_id == item.product_id,
                ProductBatch.status == "released",
                ProductBatch.expires_on > date.today(),
                ProductBatch.quantity_available > 0,
            )
            .order_by(ProductBatch.expires_on, ProductBatch.id)
            .with_for_update()
        ).all()
        remaining = item.quantity
        current = item
        for batch in batches:
            if not remaining:
                break
            taken = min(remaining, batch.quantity_available)
            batch.quantity_available -= taken
            remaining -= taken
            current.batch_id, current.quantity = batch.id, taken
            if remaining:
                current = OrderItem(
                    product_id=item.product_id, quantity=remaining, unit_cents=item.unit_cents
                )
                order.items.append(current)
        complete = complete and not remaining
    return complete


def release_stock(db: Session, order: Order, batch_id: str | None = None) -> None:
    """Returns undispatched units to their batches. Clearing the link makes this run once."""
    for item in order.items:
        if item.batch_id is None or batch_id not in (None, item.batch_id):
            continue
        batch = db.get(ProductBatch, item.batch_id, with_for_update=True)
        batch.quantity_available += item.quantity
        item.batch_id = None


def withdraw_batch(db: Session, batch: ProductBatch) -> None:
    """Takes a recalled batch out of every order that has not been sent yet."""
    containing = select(OrderItem.order_id).where(OrderItem.batch_id == batch.id)
    waiting = db.scalars(
        select(Order)
        .where(Order.id.in_(containing), Order.status.in_(UNSENT_STATUSES))
        .with_for_update()
    ).all()
    for order in waiting:
        release_stock(db, order, batch.id)
        order.status = "needs_attention"


def ready_to_ship(db: Session, order: Order) -> bool:
    """Swaps stock that has expired or been withdrawn since payment, then fills any gaps."""
    for batch_id in {item.batch_id for item in order.items if item.batch_id}:
        batch = db.get(ProductBatch, batch_id)
        if batch.status != "released" or batch.expires_on <= date.today():
            release_stock(db, order, batch_id)
    db.flush()
    return allocate_batches(db, order)


def record_refund(db: Session, order: Order) -> None:
    if order.status in UNSENT_STATUSES:
        release_stock(db, order)
    order.status = "refunded"
    retention.cancel_messages(db, ScheduledMessage.order_id == order.id)


def _settle(db: Session, order: Order, *, amount_matches: bool) -> None:
    order.paid_at = now()
    stocked = allocate_batches(db, order)
    order.status = "paid" if stocked and amount_matches else "needs_attention"
    retention.schedule_order_journey(db, order)
    if order.marketing_consent and order.email:
        retention.subscribe(db, order.email, "checkout", order.assessment_id)


def _address(session: dict) -> dict | None:
    shipping = (session.get("collected_information") or {}).get("shipping_details") or session.get(
        "shipping_details"
    )
    if not shipping:
        return None
    return {"name": shipping.get("name"), **(shipping.get("address") or {})}


def _checkout_completed(db: Session, session: dict) -> None:
    order = db.scalar(
        select(Order).where(Order.id == session.get("client_reference_id")).with_for_update()
    )
    if order is None or order.paid_at or session.get("payment_status") != "paid":
        return
    if order.stripe_session_id and order.stripe_session_id != session["id"]:
        return
    email = (session.get("customer_details") or {}).get("email")
    order.email = email.strip().lower() if email else None
    order.shipping_address = _address(session)
    order.stripe_payment_intent = session.get("payment_intent")
    if session.get("subscription"):
        subscription = Subscription(
            user_id=order.user_id,
            email=order.email,
            manage_token=new_token(),
            stripe_subscription_id=session["subscription"],
            interval_days=order.interval_days,
            items=[
                {"product_id": i.product_id, "quantity": i.quantity, "unit_cents": i.unit_cents}
                for i in order.items
            ],
        )
        db.add(subscription)
        db.flush()
        order.subscription_id = subscription.id
        if order.email:
            retention.queue(
                db,
                order.email,
                "subscription_started",
                order_id=order.id,
                subscription_id=subscription.id,
                context={"token": subscription.manage_token},
            )
    _settle(db, order, amount_matches=session.get("amount_subtotal") == order.subtotal_cents)


def _invoice_subscription(db: Session, invoice: dict) -> Subscription | None:
    details = (invoice.get("parent") or {}).get("subscription_details") or {}
    reference = details.get("subscription") or invoice.get("subscription")
    if not reference:
        return None
    return db.scalar(select(Subscription).where(Subscription.stripe_subscription_id == reference))


def items_at(subscription: Subscription, timestamp: int | None) -> list[dict]:
    """Contents when an invoice was drafted; Stripe charges it about an hour later."""
    for entry in subscription.item_history or []:
        if timestamp and timestamp < entry["until"]:
            return entry["items"]
    return subscription.items


def _invoice_paid(db: Session, invoice: dict) -> None:
    if invoice.get("billing_reason") != "subscription_cycle" or not invoice.get("amount_paid"):
        return
    subscription = _invoice_subscription(db, invoice)
    if subscription is None:
        # Raising makes Stripe retry, covering events that arrive before checkout completes.
        raise CommerceError("Unknown subscription")
    if db.scalar(select(Order.id).where(Order.stripe_invoice_id == invoice["id"])):
        return
    first = db.scalar(
        select(Order)
        .where(Order.subscription_id == subscription.id)
        .order_by(Order.created_at)
        .limit(1)
    )
    lines = items_at(subscription, invoice.get("created"))
    expected = sum(line["unit_cents"] * line["quantity"] for line in lines)
    charged = invoice.get("subtotal", invoice["amount_paid"])
    order = Order(
        email=subscription.email,
        user_id=subscription.user_id,
        subscription_id=subscription.id,
        stripe_invoice_id=invoice["id"],
        subtotal_cents=charged,
        marketing_consent=False,
        shipping_address=first.shipping_address if first else None,
        items=[OrderItem(**line) for line in lines],
    )
    db.add(order)
    db.flush()
    _settle(db, order, amount_matches=charged == expected)


def _invoice_upcoming(db: Session, invoice: dict) -> None:
    subscription = _invoice_subscription(db, invoice)
    if subscription and subscription.email:
        recent = db.scalar(
            select(ScheduledMessage.id).where(
                ScheduledMessage.subscription_id == subscription.id,
                ScheduledMessage.template == "renewal_reminder",
                ScheduledMessage.created_at > now() - timedelta(days=10),
            )
        )
        if not recent:
            retention.queue(
                db,
                subscription.email,
                "renewal_reminder",
                subscription_id=subscription.id,
                context={"token": subscription.manage_token},
            )


def _subscription_changed(db: Session, data: dict) -> None:
    status = data["status"]
    # Stripe leaves cancel_at_period_end set after the subscription has ended.
    if status != "canceled" and data.get("cancel_at_period_end"):
        status = "canceling"
    elif status == "trialing":
        status = "active"
    db.execute(
        update(Subscription)
        .where(
            Subscription.stripe_subscription_id == data["id"],
            # Events can arrive late, and an ended subscription never restarts.
            Subscription.status != "canceled",
        )
        .values(status=status)
    )


def _refunded(db: Session, charge: dict) -> None:
    intent = charge.get("payment_intent")
    order = intent and db.scalar(
        select(Order).where(Order.stripe_payment_intent == intent).with_for_update()
    )
    if not order:
        # Subscription charges carry no order reference; record those in the admin.
        log.warning("Refund received without a matching order")
        return
    order.refunded_cents = charge["amount_refunded"]
    if charge["refunded"]:
        record_refund(db, order)


def _checkout_expired(db: Session, session: dict) -> None:
    db.execute(
        update(Order)
        .where(Order.id == session.get("client_reference_id"), Order.status == "pending")
        .values(status="abandoned")
    )


HANDLERS = {
    "checkout.session.completed": _checkout_completed,
    "checkout.session.async_payment_succeeded": _checkout_completed,
    "checkout.session.async_payment_failed": _checkout_expired,
    "checkout.session.expired": _checkout_expired,
    "invoice.paid": _invoice_paid,
    "invoice.upcoming": _invoice_upcoming,
    "customer.subscription.updated": _subscription_changed,
    "customer.subscription.deleted": _subscription_changed,
    "charge.refunded": _refunded,
}


def handle_event(db: Session, event: dict) -> None:
    """Runs each Stripe event once; the marker and its effects commit together."""
    handler = HANDLERS.get(event["type"])
    if handler is None:
        return
    db.add(StripeEvent(id=event["id"]))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return
    handler(db, event["data"]["object"])
    db.commit()


def next_charge_date(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).date().isoformat()
