import json
import logging
from datetime import date

import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..models import (
    AdverseEvent,
    AffiliateClick,
    Assessment,
    ConsentRecord,
    Feedback,
    FunnelEvent,
    Ingredient,
    Order,
    OrderItem,
    Preference,
    Product,
    ProductBatch,
    Recommendation,
    ScheduledMessage,
    Subscriber,
    Subscription,
    User,
    now,
)
from ..schemas import (
    AssessmentCreated,
    AssessmentIn,
    CheckoutIn,
    EmailIn,
    EventIn,
    FeedbackIn,
    ItemOut,
    ReactionIn,
    RecommendationOut,
    SubscriptionChangeIn,
    TokenIn,
)
from ..security import (
    current_user,
    hash_token,
    load_assessment,
    new_token,
    optional_user,
    rate_limit,
)
from ..services import commerce, engine, privacy, retention
from ..services.recommender import recommend
from ..taxonomy import ALGORITHM_VERSION, POLICY_VERSION, IngredientGroup

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")
limited = [Depends(rate_limit)]


def get_gateway(settings: Settings = Depends(get_settings)) -> commerce.StripeGateway:
    try:
        return commerce.StripeGateway(settings)
    except commerce.CommerceError as error:
        raise HTTPException(503, str(error)) from error


def owned_assessment(
    assessment_id: str,
    x_assessment_token: str | None = Header(None),
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_user),
) -> Assessment:
    return load_assessment(db, assessment_id, x_assessment_token, user)


def present(db: Session, settings: Settings, r: Recommendation) -> RecommendationOut:
    return RecommendationOut(
        id=r.id,
        assessment_id=r.assessment_id,
        created_at=r.created_at.isoformat(),
        algorithm_version=r.algorithm_version,
        explanation=r.explanation,
        explanation_mode=r.explanation_mode,
        total_cents=r.total_cents,
        budget_cents=r.assessment.preferences.budget_cents,
        excluded_counts=r.excluded_counts,
        items=[
            ItemOut(
                product_id=i.product_id,
                name=i.product.name,
                brand=i.product.brand,
                category=i.product.category,
                texture=i.product.texture,
                price_cents=i.price_cents,
                score=i.score,
                score_breakdown=i.score_breakdown,
                reasons=i.reasons,
                evidence_level=i.product.evidence_level,
                ingredients=[link.ingredient.inci_name for link in i.product.ingredients],
                protein_encapsulated=i.product.encapsulation == "protein",
                is_demo=i.product.is_demo,
                seller_type=i.product.seller_type,
                purchasable=(
                    bool(settings.stripe_secret_key) and commerce.sellable(db, settings, i.product)
                    if i.product.seller_type == "first_party"
                    else i.product.available and bool(i.product.affiliate_url)
                ),
                source_url=i.product.source_url,
            )
            for i in r.items
        ],
    )


@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ok"}


@router.get("/options", tags=["assessment"])
def options(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    ingredients = db.scalars(select(Ingredient).order_by(Ingredient.inci_name))
    return {
        "ingredients": [
            {"slug": i.slug, "name": i.inci_name, "aliases": i.aliases} for i in ingredients
        ],
        "ingredient_groups": [g.value for g in IngredientGroup],
        "algorithm_version": ALGORITHM_VERSION,
        "ranking_weights": engine.WEIGHTS,
        "demo_catalog": settings.demo_catalog_allowed,
        "checkout_enabled": bool(settings.stripe_secret_key),
    }


@router.post("/assessments", status_code=201, dependencies=limited, tags=["assessment"])
def create_assessment(
    body: AssessmentIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User | None = Depends(optional_user),
) -> AssessmentCreated:
    requested = set(body.excluded_ingredients)
    known = set(db.scalars(select(Ingredient.slug).where(Ingredient.slug.in_(requested))))
    if requested - known:
        # Ignoring an exclusion we do not recognise could recommend something unsafe.
        raise HTTPException(422, "We do not recognise one of the ingredients to avoid")
    token = new_token()
    answers = body.model_dump(exclude={"budget", "is_adult", "service_consent", "referral_code"})
    assessment = Assessment(
        user_id=user.id if user else None,
        access_token_hash=hash_token(token),
        referral_code=body.referral_code,
        preferences=Preference(budget_cents=body.budget * 100, **answers),
    )
    db.add(assessment)
    db.flush()
    db.add(
        ConsentRecord(
            assessment_id=assessment.id,
            purpose="service",
            granted=True,
            policy_version=POLICY_VERSION,
        )
    )
    recommendation = recommend(db, settings, assessment)
    return AssessmentCreated(
        access_token=token, recommendation=present(db, settings, recommendation)
    )


@router.get("/assessments/{assessment_id}", tags=["assessment"])
def get_assessment(
    assessment: Assessment = Depends(owned_assessment),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[RecommendationOut]:
    return [present(db, settings, r) for r in assessment.recommendations]


@router.get("/assessments/{assessment_id}/export", tags=["privacy"])
def export_assessment(assessment: Assessment = Depends(owned_assessment)):
    return privacy.export_assessment(assessment)


@router.delete("/assessments/{assessment_id}", status_code=204, tags=["privacy"])
def delete_assessment(
    assessment: Assessment = Depends(owned_assessment), db: Session = Depends(get_db)
):
    privacy.delete_assessment(db, assessment)
    db.commit()


@router.post("/assessments/{assessment_id}/claim", status_code=204, tags=["account"])
def claim_assessment(
    assessment_id: str,
    x_assessment_token: str = Header(),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    assessment = load_assessment(db, assessment_id, x_assessment_token)
    if assessment.user_id not in (None, user.id):
        raise HTTPException(409, "This routine is already saved to another account")
    assessment.user_id = user.id
    db.commit()


@router.post(
    "/assessments/{assessment_id}/reminders",
    status_code=202,
    dependencies=limited,
    tags=["email"],
)
def request_reminders(
    body: EmailIn,
    assessment: Assessment = Depends(owned_assessment),
    db: Session = Depends(get_db),
):
    retention.subscribe(db, body.email, "results", assessment.id)
    retention.schedule_routine_journey(db, body.email, assessment.id)
    db.commit()
    return {"message": "Check your inbox to confirm."}


@router.post(
    "/assessments/{assessment_id}/feedback",
    status_code=204,
    dependencies=limited,
    tags=["assessment"],
)
def leave_feedback(
    body: FeedbackIn,
    assessment: Assessment = Depends(owned_assessment),
    db: Session = Depends(get_db),
):
    if not assessment.recommendations:
        raise HTTPException(409, "There is no routine to rate yet")
    recommendation = assessment.recommendations[0]
    if body.product_id and body.product_id not in {i.product_id for i in recommendation.items}:
        raise HTTPException(422, "That product is not in this routine")
    feedback = db.scalar(
        select(Feedback).where(
            Feedback.recommendation_id == recommendation.id,
            Feedback.product_id == body.product_id
            if body.product_id
            else Feedback.product_id.is_(None),
        )
    ) or Feedback(recommendation_id=recommendation.id, product_id=body.product_id)
    feedback.rating, feedback.reason = body.rating, body.reason
    feedback.verified_purchase = bool(
        body.product_id
        and db.scalar(
            select(OrderItem.id)
            .join(Order)
            .where(
                Order.assessment_id == assessment.id,
                Order.status.in_(commerce.PAID_STATUSES),
                OrderItem.product_id == body.product_id,
            )
            .limit(1)
        )
    )
    db.add(feedback)
    db.commit()


@router.post("/reactions", status_code=202, dependencies=limited, tags=["safety"])
def report_reaction(
    body: ReactionIn,
    x_assessment_token: str | None = Header(None),
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_user),
):
    """Always reaches a person. No automated diagnosis or advice beyond fixed safety wording."""
    assessment_id = None
    if body.assessment_id:
        assessment_id = load_assessment(db, body.assessment_id, x_assessment_token, user).id
    product_id = body.product_id if body.product_id and db.get(Product, body.product_id) else None
    batch = None
    if body.batch_code:
        query = select(ProductBatch).where(ProductBatch.batch_code == body.batch_code)
        if product_id:
            query = query.where(ProductBatch.product_id == product_id)
        # Codes repeat across products, so an ambiguous match is left for the reviewer.
        matches = db.scalars(query.limit(2)).all()
        batch = matches[0] if len(matches) == 1 else None
    description = body.description
    if body.batch_code and batch is None:
        description += f"\n\n[Batch code as entered: {body.batch_code}]"
    db.add(
        AdverseEvent(
            product_id=product_id or (batch.product_id if batch else None),
            assessment_id=assessment_id,
            batch_id=batch.id if batch else None,
            description=description,
            contact_email=body.contact_email,
            reported_serious=body.serious,
            review_due=retention.add_business_days(date.today(), 15),
        )
    )
    if assessment_id:
        order_ids = select(Order.id).where(Order.assessment_id == assessment_id)
        retention.cancel_messages(
            db,
            ScheduledMessage.marketing.is_(True),
            ScheduledMessage.assessment_id.is_not_distinct_from(assessment_id)
            | ScheduledMessage.order_id.in_(order_ids),
        )
    db.commit()
    log.warning("Safety report received (serious=%s)", body.serious)
    return {
        "message": "Thank you. A person will review your report. Stop using the product. If your "
        "symptoms are severe or getting worse, contact a medical professional or call 911."
    }


@router.post("/events", status_code=204, dependencies=limited, tags=["analytics"])
def record_event(body: EventIn, db: Session = Depends(get_db)):
    db.add(FunnelEvent(**body.model_dump()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


@router.get("/out/{product_id}", dependencies=limited, tags=["commerce"])
def affiliate_redirect(
    product_id: str,
    r: str | None = Query(None, max_length=36),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    product = db.get(Product, product_id)
    if (
        not product
        or not product.affiliate_url
        or not product.available
        or (product.is_demo and not settings.demo_catalog_allowed)
    ):
        raise HTTPException(404, "This product is not available")
    recommendation = db.get(Recommendation, r) if r else None
    click = AffiliateClick(
        product_id=product.id,
        recommendation_id=recommendation.id if recommendation else None,
        referral_code=recommendation.assessment.referral_code if recommendation else None,
    )
    db.add(click)
    db.commit()
    url = product.affiliate_url.replace("{click_id}", click.id)
    return RedirectResponse(
        url,
        status_code=302,
        headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
    )


# Email


@router.post("/waitlist", status_code=202, dependencies=limited, tags=["email"])
def join_waitlist(body: EmailIn, db: Session = Depends(get_db)):
    retention.subscribe(db, body.email, "waitlist")
    db.commit()
    return {"message": "Check your inbox to confirm."}


def _subscriber(db: Session, token: str) -> Subscriber:
    subscriber = db.scalar(select(Subscriber).where(Subscriber.token == token))
    if subscriber is None:
        raise HTTPException(404, "This link is not valid")
    return subscriber


@router.post("/email/confirm", status_code=204, dependencies=limited, tags=["email"])
def confirm_email(body: TokenIn, db: Session = Depends(get_db)):
    subscriber = _subscriber(db, body.token)
    subscriber.confirmed_at, subscriber.unsubscribed_at = now(), None
    db.commit()


@router.post("/email/unsubscribe", status_code=204, tags=["email"])
def unsubscribe(body: TokenIn, db: Session = Depends(get_db)):
    subscriber = _subscriber(db, body.token)
    subscriber.unsubscribed_at = now()
    db.add(
        ConsentRecord(
            email=subscriber.email,
            purpose="marketing_email",
            granted=False,
            policy_version=POLICY_VERSION,
        )
    )
    retention.cancel_messages(
        db, ScheduledMessage.email == subscriber.email, ScheduledMessage.marketing.is_(True)
    )
    db.commit()


# Commerce


@router.get("/shop", tags=["commerce"])
def shop(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if not settings.stripe_secret_key:
        return []
    products = db.scalars(select(Product).where(Product.seller_type == "first_party"))
    return [
        {"product_id": p.id, "name": p.name, "price_cents": p.price_cents, "is_demo": p.is_demo}
        for p in products
        if commerce.sellable(db, settings, p)
    ]


@router.post("/checkout", dependencies=limited, tags=["commerce"])
def checkout(
    body: CheckoutIn,
    x_assessment_token: str | None = Header(None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User | None = Depends(optional_user),
    gateway: commerce.StripeGateway = Depends(get_gateway),
):
    assessment = None
    if body.assessment_id:
        assessment = load_assessment(db, body.assessment_id, x_assessment_token, user)
    try:
        url = commerce.create_order(
            db,
            settings,
            gateway,
            {i.product_id: i.quantity for i in body.items},
            interval_days=body.interval_days,
            marketing_consent=body.marketing_consent,
            assessment_id=assessment.id if assessment else None,
            user_id=user.id if user else None,
            referral_code=assessment.referral_code if assessment else None,
        )
    except commerce.CommerceError as error:
        raise HTTPException(409, str(error)) from error
    return {"url": url}


@router.post("/webhooks/stripe", status_code=204, tags=["commerce"])
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
):
    if not settings.stripe_webhook_secret:
        raise HTTPException(503, "Webhooks are not configured")
    payload = await request.body()
    try:
        stripe.WebhookSignature.verify_header(
            payload.decode(), stripe_signature, settings.stripe_webhook_secret, 300
        )
        event = json.loads(payload)
    except (ValueError, stripe.SignatureVerificationError) as error:
        raise HTTPException(400, "Invalid webhook") from error
    try:
        await run_in_threadpool(commerce.handle_event, db, event)
    except commerce.CommerceError as error:
        raise HTTPException(409, str(error)) from error


def _subscription(db: Session, token: str) -> Subscription:
    subscription = db.scalar(select(Subscription).where(Subscription.manage_token == token))
    if subscription is None:
        raise HTTPException(404, "This link is not valid")
    return subscription


def _active(subscription: Subscription) -> Subscription:
    if subscription.status != "active":
        raise HTTPException(409, "This delivery is not active")
    return subscription


@router.post("/subscription", dependencies=limited, tags=["commerce"])
def view_subscription(body: TokenIn, db: Session = Depends(get_db)):
    subscription = _subscription(db, body.token)
    return {
        "status": subscription.status,
        "interval_days": subscription.interval_days,
        "items": [
            {**line, "name": db.get(Product, line["product_id"]).name}
            for line in subscription.items
        ],
    }


@router.post("/subscription/cancel", status_code=204, tags=["commerce"])
def cancel_subscription(
    body: TokenIn,
    db: Session = Depends(get_db),
    gateway: commerce.StripeGateway = Depends(get_gateway),
):
    subscription = _subscription(db, body.token)
    if subscription.status in ("canceled", "canceling"):
        return
    _stripe(gateway.cancel, subscription.stripe_subscription_id)
    subscription.status = "canceling"
    db.commit()


@router.post("/subscription/skip", dependencies=limited, tags=["commerce"])
def skip_delivery(
    body: TokenIn,
    db: Session = Depends(get_db),
    gateway: commerce.StripeGateway = Depends(get_gateway),
):
    subscription = _active(_subscription(db, body.token))
    timestamp = _stripe(
        gateway.skip, subscription.stripe_subscription_id, subscription.interval_days
    )
    return {"next_charge": commerce.next_charge_date(timestamp)}


@router.post("/subscription/change", status_code=204, dependencies=limited, tags=["commerce"])
def change_subscription(
    body: SubscriptionChangeIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    gateway: commerce.StripeGateway = Depends(get_gateway),
):
    subscription = _active(_subscription(db, body.token))
    try:
        lines = commerce.checked_lines(db, settings, {i.product_id: i.quantity for i in body.items})
    except commerce.CommerceError as error:
        raise HTTPException(409, str(error)) from error
    _stripe(gateway.change, subscription.stripe_subscription_id, lines, body.interval_days)
    subscription.item_history = [
        *subscription.item_history[-9:],
        {"until": int(now().timestamp()), "items": subscription.items},
    ]
    subscription.items = [
        {"product_id": p.id, "quantity": q, "unit_cents": p.price_cents} for p, q in lines
    ]
    subscription.interval_days = body.interval_days
    db.commit()


def _stripe(call, *args):
    try:
        return call(*args)
    except stripe.StripeError as error:
        log.error("Stripe subscription call failed: %s", type(error).__name__)
        raise HTTPException(502, "The payment provider is unavailable. Try again.") from error


# Account


@router.get("/me", tags=["account"])
def my_account(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    assessments = db.scalars(
        select(Assessment)
        .where(Assessment.user_id == user.id)
        .order_by(Assessment.created_at.desc())
    )
    return {
        "email": user.email,
        "routines": [present(db, settings, r) for a in assessments for r in a.recommendations[:1]],
    }


@router.get("/me/export", tags=["privacy"])
def export_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return privacy.export_user(db, user)


@router.delete("/me", status_code=204, tags=["privacy"])
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        privacy.delete_user(db, user)
    except privacy.DeletionBlocked as error:
        raise HTTPException(409, str(error)) from error
    db.commit()
    return Response(status_code=204)
