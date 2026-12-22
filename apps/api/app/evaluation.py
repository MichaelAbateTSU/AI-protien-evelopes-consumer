"""Quality gate for recommendations, claims screening and explanations.

Run with `python -m app.evaluation`; exits non-zero when any target is missed. Constraint checks
are written independently of the engine's own filters so a bug there cannot hide itself.
"""

import json
import random
import sys
import time

from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .models import ModelEvaluation
from .services import engine, explanations
from .services.catalog import visible_products
from .services.claims import find_issues
from .services.recommender import reasons, to_candidate, verified_ratings
from .taxonomy import (
    ALGORITHM_VERSION,
    Category,
    Goal,
    IngredientGroup,
    RoutineTime,
    ShaveFrequency,
    SkinFeel,
    TexturePreference,
)

CASES = 100


def synthetic_profiles(ingredients: list[str], count: int = CASES) -> list[engine.Profile]:
    rng = random.Random(20261222)  # noqa: S311 - reproducible test data, not security
    pick = lambda kind: rng.choice(list(kind)).value  # noqa: E731
    return [
        engine.Profile(
            skin_feel=pick(SkinFeel),
            preferred_texture=pick(TexturePreference),
            budget_cents=rng.choice([500, 1500, 2500, 4000, 5000, 7500, 12000]),
            maximum_products=rng.randint(1, 3),
            fragrance_free=rng.random() < 0.6,
            routine_time=pick(RoutineTime),
            primary_goal=pick(Goal),
            shave_frequency=pick(ShaveFrequency),
            owned_categories=frozenset(c.value for c in Category if rng.random() < 0.15),
            excluded_ingredients=frozenset(
                rng.sample(ingredients, min(len(ingredients), rng.randint(0, 4)))
            ),
            excluded_groups=frozenset(g.value for g in IngredientGroup if rng.random() < 0.12),
        )
        for _ in range(count)
    ]


def violations(profile: engine.Profile, items: list, stated_total: int) -> set[str]:
    """Checks a routine against catalog rows rather than against engine data."""
    found = set()
    if sum(p.price_cents for p in items) > profile.budget_cents:
        found.add("budget")
    if stated_total != sum(p.price_cents for p in items):
        found.add("budget")
    if len(items) > profile.maximum_products or len({p.category for p in items}) != len(items):
        found.add("routine_size")
    for p in items:
        slugs = {link.ingredient.slug for link in p.ingredients}
        groups = {g for link in p.ingredients for g in link.ingredient.groups}
        if slugs & profile.excluded_ingredients or groups & profile.excluded_groups:
            found.add("exclusion")
        if profile.fragrance_free and (not p.fragrance_free or "fragrance" in groups):
            found.add("exclusion")
        if not p.available or p.category in profile.owned_categories:
            found.add("eligibility")
    return found


def run_evaluation(db: Session, settings: Settings) -> ModelEvaluation:
    products = visible_products(db, settings)
    by_id = {p.id: p for p in products}
    ratings = verified_ratings(db)
    candidates = [to_candidate(p, settings, ratings) for p in products]
    slugs = sorted({link.ingredient.slug for p in products for link in p.ingredients})
    profiles = synthetic_profiles(slugs)

    counts = dict.fromkeys(
        [
            "matched",
            "unknown_product",
            "budget",
            "exclusion",
            "routine_size",
            "eligibility",
            "untraceable",
            "unsafe_explanation",
        ],
        0,
    )
    slowest = 0.0
    for profile in profiles:
        started = time.perf_counter()
        selection = engine.select(profile, candidates)
        slowest = max(slowest, time.perf_counter() - started)
        ids = [p.candidate.id for p in selection.picks]
        if any(i not in by_id for i in ids):
            counts["unknown_product"] += 1
            continue
        items = [by_id[i] for i in ids]
        counts["matched"] += bool(items)
        for problem in violations(profile, items, selection.total_cents):
            counts[problem] += 1
        if any(not reasons(profile, p) for p in items) or any(
            abs(sum(engine.WEIGHTS[k] * v for k, v in pick.breakdown.items()) - pick.score) > 0.001
            for pick in selection.picks
        ):
            counts["untraceable"] += 1
        text = explanations.template(explanations.facts(profile, items, selection.total_cents, {}))
        counts["unsafe_explanation"] += bool(find_issues(text))

    cases = json.loads((settings.data_dir / "evaluation_cases" / "claims.json").read_text())
    missed = [c for c in cases["prohibited"] if not find_issues(c)]
    overblocked = [c for c in cases["permitted"] if find_issues(c)]
    bad_outputs = [
        case["name"]
        for case in cases["ai_outputs"]
        if bool(explanations.validate(case["text"], cases["facts"], cases["other_products"]))
        != case["reject"]
    ]
    metrics = {
        "weights": dict(engine.WEIGHTS),
        "catalog_products": len(products),
        "routines_found": counts.pop("matched"),
        **{f"{name}_violations": n for name, n in counts.items()},
        "prohibited_claims_missed": len(missed),
        "permitted_claims_blocked": len(overblocked),
        "ai_output_checks_wrong": len(bad_outputs),
        "slowest_selection_ms": round(slowest * 1000, 1),
        "failures": (missed + overblocked + bad_outputs)[:20],
    }
    passed = (
        bool(products)
        and metrics["routines_found"] >= CASES // 2
        and not any(counts.values())
        and not missed
        and not overblocked
        and not bad_outputs
        and slowest < 1
    )
    result = ModelEvaluation(
        algorithm_version=ALGORITHM_VERSION, cases=len(profiles), passed=passed, metrics=metrics
    )
    db.add(result)
    db.flush()
    return result


def main() -> int:
    from .db import session_factory

    with session_factory()() as db:
        result = run_evaluation(db, get_settings())
        db.commit()
        print(json.dumps({"passed": result.passed, **result.metrics}, indent=2))
        return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
