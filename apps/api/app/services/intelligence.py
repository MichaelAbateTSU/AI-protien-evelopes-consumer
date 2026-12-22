"""Aggregate reporting. Small groups are suppressed so nobody's answers can be singled out."""

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import (
    AffiliateClick,
    AffiliateConversion,
    Assessment,
    Campaign,
    Feedback,
    FunnelEvent,
    Order,
    Preference,
    Recommendation,
    now,
)
from .catalog import documentation_gaps, visible_products
from .commerce import PAID_STATUSES

MINIMUM_GROUP = 5
PRICE_BANDS = [(0, 1500, "under $15"), (1500, 2500, "$15-$25"), (2500, 10**9, "$25 or more")]


def suppress(counts: dict) -> dict:
    return {k: n for k, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n >= MINIMUM_GROUP}


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _count(db: Session, model, *conditions) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def funnel(db: Session, since: datetime) -> dict:
    events = dict(
        db.execute(
            select(FunnelEvent.name, func.count())
            .where(FunnelEvent.created_at >= since)
            .group_by(FunnelEvent.name)
        ).all()
    )
    started = events.get("assessment_started", 0)
    durations = sorted(
        db.scalars(
            select(FunnelEvent.duration_seconds).where(
                FunnelEvent.name == "assessment_completed",
                FunnelEvent.created_at >= since,
                FunnelEvent.duration_seconds.is_not(None),
            )
        )
    )
    return {
        "landing_views": events.get("landing_viewed", 0),
        "assessments_started": started,
        "assessments_completed": _count(db, Assessment, Assessment.created_at >= since),
        "completion_rate": _ratio(events.get("assessment_completed", 0), started),
        "median_seconds": durations[len(durations) // 2] if durations else None,
        "affiliate_clicks": _count(db, AffiliateClick, AffiliateClick.created_at >= since),
        "affiliate_sales": _count(
            db,
            AffiliateConversion,
            AffiliateConversion.created_at >= since,
            AffiliateConversion.status == "approved",
        ),
        "orders_paid": _count(
            db, Order, Order.created_at >= since, Order.status.in_(PAID_STATUSES)
        ),
        "orders_abandoned": _count(
            db, Order, Order.created_at >= since, Order.status == "abandoned"
        ),
    }


def opportunities(db: Session, settings: Settings) -> list[dict]:
    """Demand for texture and price-per-step versus documented supply in the catalog."""
    demand: Counter = Counter()
    for p in db.scalars(select(Preference)):
        per_step = p.budget_cents / p.maximum_products
        band = next(label for low, high, label in PRICE_BANDS if low <= per_step < high)
        demand[(p.preferred_texture, band, p.fragrance_free)] += 1
    products = [
        p
        for p in visible_products(db, settings)
        if p.available and p.category == "moisturizer" and not documentation_gaps(p, settings)
    ]
    report = []
    for (texture, band, fragrance_free), people in suppress(demand).items():
        ceiling = next(high for _, high, label in PRICE_BANDS if label == band)
        supply = sum(
            texture in (p.texture, "no_preference")
            and p.price_cents < ceiling
            and (p.fragrance_free or not fragrance_free)
            for p in products
        )
        report.append(
            {
                "category": "moisturizer",
                "texture": texture,
                "price_per_step": band,
                "fragrance_free": fragrance_free,
                "people": people,
                "matching_products": supply,
                "people_per_product": round(people / max(supply, 1), 1),
            }
        )
    return sorted(report, key=lambda r: -r["people_per_product"])


def customer_insights(db: Session, settings: Settings) -> dict:
    preferences = list(db.scalars(select(Preference)))
    excluded: Counter = Counter()
    unmet: Counter = Counter()
    for p in preferences:
        excluded.update([*p.excluded_ingredients, *p.excluded_groups])
    recommendations = db.execute(
        select(Recommendation.total_cents, Recommendation.excluded_counts)
    ).all()
    for total, counts in recommendations:
        if total == 0:
            unmet.update(counts.keys())
    arms = {}
    for arm, count, average in db.execute(
        select(Recommendation.experiment_arm, func.count(), func.avg(Feedback.rating))
        .join(Feedback, Feedback.recommendation_id == Recommendation.id)
        .group_by(Recommendation.experiment_arm)
    ):
        if count >= MINIMUM_GROUP:
            arms[arm] = {"ratings": count, "average": round(float(average), 2)}
    return {
        "assessments": len(preferences),
        "minimum_group_size": MINIMUM_GROUP,
        "goals": suppress(Counter(p.primary_goal for p in preferences)),
        "textures": suppress(Counter(p.preferred_texture for p in preferences)),
        "frustrations": suppress(Counter(p.frustration for p in preferences)),
        "avoided_ingredients": suppress(excluded),
        "blocking_filters_when_no_match": suppress(unmet),
        "no_match_rate": _ratio(sum(t == 0 for t, _ in recommendations), len(recommendations)),
        "feedback_reasons": suppress(Counter(r for r in db.scalars(select(Feedback.reason)) if r)),
        "refund_reasons": suppress(
            Counter(r for r in db.scalars(select(Order.refund_reason)) if r)
        ),
        "explanation_experiment": arms,
        "opportunities": opportunities(db, settings),
    }


def repeat_purchases(db: Session) -> dict:
    """Share of customers who bought again within 90 days, among those with 90 days of history."""
    history: dict[str, list[datetime]] = {}
    for email, paid_at in db.execute(
        select(Order.email, Order.paid_at)
        .where(Order.paid_at.is_not(None), Order.email.is_not(None))
        .order_by(Order.paid_at)
    ):
        history.setdefault(email, []).append(paid_at)
    window = timedelta(days=90)
    mature = [dates for dates in history.values() if dates[0] <= now() - window]
    repeated = sum(len(d) > 1 and d[1] - d[0] <= window for d in mature)
    return {
        "customers": len(history),
        "repeat_customers": sum(len(d) > 1 for d in history.values()),
        "customers_with_90_days": len(mature),
        "repeat_rate_90_day": _ratio(repeated, len(mature)),
    }


def campaigns(db: Session) -> list[dict]:
    report = []
    for c in db.scalars(select(Campaign).order_by(Campaign.created_at.desc())):
        code = c.referral_code
        orders = _count(db, Order, Order.referral_code == code, Order.status.in_(PAID_STATUSES))
        sales = _count(
            db,
            AffiliateConversion,
            AffiliateConversion.status == "approved",
            AffiliateConversion.click_id.in_(
                select(AffiliateClick.id).where(AffiliateClick.referral_code == code)
            ),
        )
        purchases = orders + sales
        report.append(
            {
                "id": c.id,
                "name": c.name,
                "channel": c.channel,
                "referral_code": code,
                "budget_cents": c.budget_cents,
                "spend_cents": c.spend_cents,
                "assessments": _count(db, Assessment, Assessment.referral_code == code),
                "clicks": _count(db, AffiliateClick, AffiliateClick.referral_code == code),
                "purchases": purchases,
                "cost_per_purchase_cents": (
                    round(c.spend_cents / purchases) if purchases else None
                ),
            }
        )
    return report


def decision_gates(db: Session) -> list[dict]:
    """The plan's stop-or-pivot rules, evaluated once there is enough data to mean something."""
    data = funnel(db, now() - timedelta(days=90))
    repeat = repeat_purchases(db)
    completed = data["assessments_completed"]
    purchases = data["orders_paid"] + data["affiliate_sales"]
    spend = db.scalar(select(func.sum(Campaign.spend_cents))) or 0
    acquired = sum(c["purchases"] for c in campaigns(db))

    def gate(name, sample, minimum, value, target, ok, action):
        if sample < minimum:
            status = "not_enough_data"
        else:
            status = "on_track" if ok else "act"
        return {
            "name": name,
            "status": status,
            "sample": sample,
            "minimum_sample": minimum,
            "value": value,
            "target": target,
            "action": action,
        }

    conversion = _ratio(purchases, completed)
    cost = round(spend / acquired) if acquired else None
    rate = repeat["repeat_rate_90_day"]
    return [
        gate(
            "Assessments lead to purchases",
            completed,
            100,
            conversion,
            0.03,
            (conversion or 0) >= 0.03,
            "Reevaluate product selection and pricing",
        ),
        gate(
            "Acquisition cost below contribution (cents)",
            acquired,
            20,
            cost,
            1800,
            cost is not None and cost <= 1800,
            "Stop scaling paid advertising",
        ),
        gate(
            "Customers reorder within 90 days",
            repeat["customers_with_90_days"],
            25,
            rate,
            0.25,
            (rate or 0) >= 0.25,
            "Investigate product satisfaction",
        ),
        gate(
            "First 100 purchases",
            purchases,
            1,
            purchases,
            100,
            purchases >= 100,
            "Do not order inventory yet",
        ),
    ]
