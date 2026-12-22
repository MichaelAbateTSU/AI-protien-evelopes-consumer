import hashlib
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import (
    Assessment,
    Claim,
    Feedback,
    Preference,
    Product,
    Recommendation,
    RecommendationItem,
)
from ..taxonomy import ALGORITHM_VERSION
from . import engine, explanations
from .catalog import documentation_gaps, visible_products


def to_profile(p: Preference) -> engine.Profile:
    return engine.Profile(
        skin_feel=p.skin_feel,
        preferred_texture=p.preferred_texture,
        budget_cents=p.budget_cents,
        maximum_products=p.maximum_products,
        fragrance_free=p.fragrance_free,
        routine_time=p.routine_time,
        primary_goal=p.primary_goal,
        shave_frequency=p.shave_frequency,
        owned_categories=frozenset(p.owned_categories),
        excluded_ingredients=frozenset(p.excluded_ingredients),
        excluded_groups=frozenset(p.excluded_groups),
    )


def to_candidate(product: Product, settings: Settings, ratings: dict) -> engine.Candidate:
    rating_sum, rating_count = ratings.get(product.id, (0.0, 0))
    ingredients = [link.ingredient for link in product.ingredients]
    return engine.Candidate(
        id=product.id,
        sku=product.sku,
        category=product.category,
        texture=product.texture,
        price_cents=product.price_cents,
        fragrance_free=product.fragrance_free,
        skin_feels=frozenset(product.skin_feels),
        goals=frozenset(product.goals),
        routine_times=frozenset(product.routine_times),
        ingredients=frozenset(i.slug for i in ingredients),
        ingredient_groups=frozenset(g for i in ingredients for g in i.groups),
        evidence_level=product.evidence_level,
        available=product.available,
        documented=not documentation_gaps(product, settings),
        requires_medical_guidance=product.requires_medical_guidance,
        rating_sum=rating_sum,
        rating_count=rating_count,
    )


def verified_ratings(db: Session) -> dict[str, tuple[float, int]]:
    rows = db.execute(
        select(Feedback.product_id, func.sum(Feedback.rating), func.count())
        .where(Feedback.verified_purchase.is_(True), Feedback.product_id.is_not(None))
        .group_by(Feedback.product_id)
    )
    # Ratings run 1-5; the engine wants 0-1.
    return {pid: (float(total - count) / 4, count) for pid, total, count in rows}


def approved_claims(db: Session, product_ids: list[str]) -> dict[str, list[str]]:
    claims: dict[str, list[str]] = {}
    for claim in db.scalars(
        select(Claim).where(Claim.status == "approved", Claim.product_id.in_(product_ids))
    ):
        claims.setdefault(claim.product_id, []).append(claim.text)
    return claims


def reasons(profile: engine.Profile, product: Product) -> list[str]:
    found = []
    if profile.preferred_texture == product.texture:
        found.append(f"Listed as {product.texture}, the texture you prefer")
    if profile.fragrance_free:
        found.append("Listed as fragrance-free")
    if profile.primary_goal in product.goals:
        goal = explanations.GOAL_TEXT[profile.primary_goal]
        found.append(f"Positioned by the seller for {goal}")
    if profile.skin_feel in product.skin_feels:
        found.append(f"Positioned for skin that feels {profile.skin_feel}")
    if profile.excluded_ingredients or profile.excluded_groups:
        found.append("Does not list any ingredient you asked to avoid")
    price = explanations.money(product.price_cents)
    found.append(f"{price} of your {explanations.money(profile.budget_cents)} budget")
    return found


def experiment_arm(settings: Settings, assessment_id: str) -> str:
    if not settings.llm_enabled:
        return "none"
    bucket = int(hashlib.sha256(assessment_id.encode()).hexdigest(), 16) % 100
    return "ai" if bucket < settings.llm_experiment_percent else "template"


def recommend(db: Session, settings: Settings, assessment: Assessment) -> Recommendation:
    started = time.perf_counter()
    profile = to_profile(assessment.preferences)
    products = visible_products(db, settings)
    ratings = verified_ratings(db)
    selection = engine.select(profile, [to_candidate(p, settings, ratings) for p in products])

    by_id = {p.id: p for p in products}
    chosen = [by_id[pick.candidate.id] for pick in selection.picks]
    chosen_ids = [p.id for p in chosen]
    data = explanations.facts(
        profile, chosen, selection.total_cents, approved_claims(db, chosen_ids)
    )
    others = [p for p in products if p.id not in chosen_ids]
    arm = experiment_arm(settings, assessment.id)
    # Release the connection before a potentially slow network call.
    db.commit()
    text, mode, cost = explanations.explain(
        settings,
        data,
        [p.name for p in others] + sorted({p.brand for p in others} - {p.brand for p in chosen}),
        use_ai=arm == "ai",
    )
    recommendation = Recommendation(
        assessment_id=assessment.id,
        algorithm_version=ALGORITHM_VERSION,
        total_cents=selection.total_cents,
        explanation=text,
        explanation_mode=mode,
        experiment_arm=arm,
        excluded_counts=selection.excluded,
        ai_cost_usd=cost,
        latency_ms=round((time.perf_counter() - started) * 1000),
        items=[
            RecommendationItem(
                product_id=pick.candidate.id,
                position=position,
                price_cents=pick.candidate.price_cents,
                score=pick.score,
                score_breakdown=pick.breakdown,
                reasons=reasons(profile, by_id[pick.candidate.id]),
            )
            for position, pick in enumerate(selection.picks)
        ],
    )
    db.add(recommendation)
    db.commit()
    return recommendation
