"""Deterministic product selection.

Pure functions only. Commission and margin are deliberately absent from Candidate, so they
cannot influence a recommendation.
"""

from collections import Counter
from dataclasses import dataclass, field
from itertools import product as cartesian

WEIGHTS = {
    "preference": 0.30,
    "budget": 0.20,
    "evidence": 0.20,
    "texture": 0.15,
    "simplicity": 0.10,
    "satisfaction": 0.05,
}
EVIDENCE_SCORES = {"finished_product": 1.0, "ingredient": 0.7, "supplier": 0.4, "none": 0.0}
TEXTURE_ORDER = {"lightweight": 0, "medium": 1, "rich": 2}
# A product must add more value than this to justify another step in the routine.
STEP_COST = 0.25
SATISFACTION_PRIOR_MEAN = 0.5
SATISFACTION_PRIOR_COUNT = 10


@dataclass(frozen=True)
class Profile:
    skin_feel: str
    preferred_texture: str
    budget_cents: int
    maximum_products: int
    fragrance_free: bool
    routine_time: str
    primary_goal: str
    shave_frequency: str
    owned_categories: frozenset[str] = frozenset()
    excluded_ingredients: frozenset[str] = frozenset()
    excluded_groups: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Candidate:
    id: str
    sku: str
    category: str
    texture: str
    price_cents: int
    fragrance_free: bool
    skin_feels: frozenset[str]
    goals: frozenset[str]
    routine_times: frozenset[str]
    ingredients: frozenset[str]
    ingredient_groups: frozenset[str]
    evidence_level: str
    available: bool
    documented: bool
    requires_medical_guidance: bool
    rating_sum: float = 0.0
    rating_count: int = 0


@dataclass(frozen=True)
class Pick:
    candidate: Candidate
    score: float
    breakdown: dict[str, float]


@dataclass(frozen=True)
class Selection:
    picks: tuple[Pick, ...]
    total_cents: int
    excluded: dict[str, int] = field(default_factory=dict)


def exclusion_reason(profile: Profile, item: Candidate) -> str | None:
    if not item.available:
        return "unavailable"
    if not item.documented:
        return "incomplete_documentation"
    if item.requires_medical_guidance:
        return "requires_professional_guidance"
    if item.category in profile.owned_categories:
        return "already_owned"
    if item.category == "shave" and profile.shave_frequency == "never":
        return "not_needed"
    if item.price_cents > profile.budget_cents:
        return "over_budget"
    if profile.fragrance_free and (
        not item.fragrance_free or item.ingredient_groups & {"fragrance", "essential_oil"}
    ):
        return "contains_fragrance"
    if (
        item.ingredients & profile.excluded_ingredients
        or item.ingredient_groups & profile.excluded_groups
    ):
        return "excluded_ingredient"
    return None


def score(profile: Profile, item: Candidate) -> Pick:
    goal_match = profile.primary_goal == "simple_routine" or profile.primary_goal in item.goals
    skin_match = profile.skin_feel == "unsure" or profile.skin_feel in item.skin_feels
    if profile.preferred_texture == "no_preference":
        texture = 1.0
    else:
        distance = abs(TEXTURE_ORDER[item.texture] - TEXTURE_ORDER[profile.preferred_texture])
        texture = 1 - distance / 2
    wanted_times = (
        {"morning", "evening"} if profile.routine_time == "both" else {profile.routine_time}
    )
    satisfaction = (SATISFACTION_PRIOR_MEAN * SATISFACTION_PRIOR_COUNT + item.rating_sum) / (
        SATISFACTION_PRIOR_COUNT + item.rating_count
    )
    breakdown = {
        "preference": 0.6 * goal_match + 0.4 * skin_match,
        "budget": 1 - item.price_cents / profile.budget_cents,
        "evidence": EVIDENCE_SCORES[item.evidence_level],
        "texture": texture,
        "simplicity": len(wanted_times & item.routine_times) / len(wanted_times),
        "satisfaction": satisfaction,
    }
    total = sum(WEIGHTS[name] * value for name, value in breakdown.items())
    return Pick(item, round(total, 4), {k: round(v, 4) for k, v in breakdown.items()})


def category_weight(profile: Profile, category: str) -> float:
    if category == "moisturizer":
        return 1.0
    if category == "cleanser":
        return 0.9
    if category == "shave":
        return 1.1 if profile.primary_goal == "shave_comfort" else 0.7
    return 0.9 if profile.primary_goal == "even_look" else 0.45


def _undominated(picks: list[Pick]) -> list[Pick]:
    """Drop products that are neither cheaper nor better than another in the category.

    The optimum never needs them, so the exhaustive search below stays exact and small.
    """
    kept: list[Pick] = []
    for pick in sorted(picks, key=lambda p: (p.candidate.price_cents, -p.score, p.candidate.sku)):
        if not kept or pick.score > kept[-1].score:
            kept.append(pick)
    return kept


def select(profile: Profile, candidates: list[Candidate]) -> Selection:
    excluded: Counter[str] = Counter()
    by_category: dict[str, list[Pick]] = {}
    for item in candidates:
        if reason := exclusion_reason(profile, item):
            excluded[reason] += 1
        else:
            by_category.setdefault(item.category, []).append(score(profile, item))

    options = []
    for category, picks in sorted(by_category.items()):
        weight = category_weight(profile, category)
        useful = [p for p in _undominated(picks) if weight * p.score > STEP_COST]
        options.append([(None, 0.0)] + [(p, weight * p.score - STEP_COST) for p in useful])

    best: tuple = ()
    best_key = (0.0, 0, ())
    for combination in cartesian(*options):
        picks = tuple(p for p, _ in combination if p)
        total = sum(p.candidate.price_cents for p in picks)
        if len(picks) > profile.maximum_products or total > profile.budget_cents:
            continue
        value = round(sum(v for _, v in combination), 6)
        key = (-value, total, tuple(p.candidate.sku for p in picks))
        if picks and key < best_key:
            best, best_key = picks, key

    order = {"cleanser": 0, "shave": 1, "serum": 2, "moisturizer": 3}
    ordered = tuple(sorted(best, key=lambda p: order[p.candidate.category]))
    return Selection(ordered, sum(p.candidate.price_cents for p in ordered), dict(excluded))
