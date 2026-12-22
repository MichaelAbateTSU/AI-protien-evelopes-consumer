import io
import itertools
import random
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings
from app.models import Claim, Product, now
from app.services import engine, explanations, llm, marketing, research
from app.services.catalog import CatalogError, documentation_gaps, import_products
from app.services.economics import UnitEconomics, calculate
from app.services.recommender import to_candidate
from app.taxonomy import is_protein_shell

PROFILE = engine.Profile(
    skin_feel="oily",
    preferred_texture="lightweight",
    budget_cents=5000,
    maximum_products=3,
    fragrance_free=False,
    routine_time="both",
    primary_goal="less_greasy",
    shave_frequency="weekly",
)


def item(sku, category="moisturizer", price=2000, **changes):
    base = engine.Candidate(
        id=sku,
        sku=sku,
        category=category,
        texture="lightweight",
        price_cents=price,
        fragrance_free=True,
        skin_feels=frozenset({"oily"}),
        goals=frozenset({"less_greasy"}),
        routine_times=frozenset({"morning", "evening"}),
        ingredients=frozenset({"water"}),
        ingredient_groups=frozenset(),
        evidence_level="ingredient",
        available=True,
        documented=True,
        requires_medical_guidance=False,
    )
    return replace(base, **changes)


@pytest.mark.parametrize(
    ("profile", "product", "reason"),
    [
        ({}, {"available": False}, "unavailable"),
        ({}, {"documented": False}, "incomplete_documentation"),
        ({}, {"requires_medical_guidance": True}, "requires_professional_guidance"),
        ({}, {"price_cents": 5001}, "over_budget"),
        ({"fragrance_free": True}, {"fragrance_free": False}, "contains_fragrance"),
        (
            {"fragrance_free": True},
            {"ingredient_groups": frozenset({"essential_oil"})},
            "contains_fragrance",
        ),
        ({"excluded_ingredients": frozenset({"water"})}, {}, "excluded_ingredient"),
        (
            {"excluded_groups": frozenset({"silk"})},
            {"ingredient_groups": frozenset({"silk"})},
            "excluded_ingredient",
        ),
        ({"owned_categories": frozenset({"moisturizer"})}, {}, "already_owned"),
        ({"shave_frequency": "never"}, {"category": "shave"}, "not_needed"),
    ],
)
def test_mandatory_filters(profile, product, reason):
    selection = engine.select(replace(PROFILE, **profile), [replace(item("a"), **product)])
    assert selection.picks == ()
    assert selection.excluded == {reason: 1}


def test_price_equal_to_budget_is_allowed():
    assert engine.select(PROFILE, [item("a", price=5000)]).total_cents == 5000


def test_selection_matches_brute_force():
    rng = random.Random(1)
    for _ in range(60):
        items = [
            item(
                f"{category}-{n}",
                category,
                rng.randrange(300, 4000, 100),
                evidence_level=rng.choice(list(engine.EVIDENCE_SCORES)),
                texture=rng.choice(list(engine.TEXTURE_ORDER)),
            )
            for category in ("cleanser", "moisturizer", "serum", "shave")
            for n in range(4)
        ]
        profile = replace(PROFILE, maximum_products=rng.randint(1, 3))

        def value(picks, profile=profile):
            return sum(
                engine.category_weight(profile, p.category) * engine.score(profile, p).score
                - engine.STEP_COST
                for p in picks
            )

        best = max(
            value(combo)
            for size in range(1, profile.maximum_products + 1)
            for combo in itertools.combinations(items, size)
            if len({p.category for p in combo}) == size
            and sum(p.price_cents for p in combo) <= profile.budget_cents
        )
        chosen = [p.candidate for p in engine.select(profile, items).picks]
        assert value(chosen) == pytest.approx(best)


def test_selection_does_not_depend_on_catalog_order():
    items = [item(s) for s in "abc"]
    assert engine.select(PROFILE, items) == engine.select(PROFILE, items[::-1])


def test_commission_does_not_reach_the_engine(db, settings):
    product = db.scalar(select(Product).where(Product.commission_percent.is_not(None)))
    before = to_candidate(product, settings, {})
    product.commission_percent = 99
    assert to_candidate(product, settings, {}) == before


def test_stale_documentation_removes_a_product(db, settings):
    product = db.scalar(select(Product))
    assert documentation_gaps(product, settings) == []
    product.verified_at = now() - timedelta(days=settings.product_verification_max_age_days + 1)
    assert documentation_gaps(product, settings) == ["verification is out of date"]


HEADER = (
    "sku,name,brand,category,texture,price,fragrance_free,skin_feels,goals,routine_times,"
    "ingredients,evidence_level,seller_type,affiliate_url,commission_percent,source_url,"
    "verified_on,available,requires_medical_guidance,encapsulation,shell_material\n"
)


def row(**changes):
    values = {
        "sku": "REAL-1", "name": "Real Gel", "brand": "Brand", "category": "moisturizer",
        "texture": "lightweight", "price": "19.99", "fragrance_free": "true",
        "skin_feels": "oily", "goals": "less_greasy", "routine_times": "morning",
        "ingredients": "Aqua|vitamin b3", "evidence_level": "supplier",
        "seller_type": "affiliate", "affiliate_url": "https://shop.test/a",
        "commission_percent": "5", "source_url": "https://shop.test/doc",
        "verified_on": "2026-01-01", "available": "true", "requires_medical_guidance": "false",
        "encapsulation": "none", "shell_material": "",
    }  # fmt: skip
    return ",".join({**values, **changes}.values()) + "\n"


def test_catalog_import_resolves_aliases_and_updates_in_place(db):
    for price in ("19.99", "21.50"):
        import_products(db, io.StringIO(HEADER + row(price=price)))
    product = db.scalars(select(Product).where(Product.sku == "REAL-1")).one()
    assert product.price_cents == 2150
    assert [i.ingredient.slug for i in product.ingredients] == ["water", "niacinamide"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"ingredients": "Aqua|Mystery"}, "unknown ingredients: Mystery"),
        ({"ingredients": "Aqua|Parfum"}, "contains a fragrance ingredient"),
        ({"affiliate_url": "javascript:alert(1)"}, "https"),
        ({"price": "nan"}, "line 2"),
        ({"price": "inf"}, "line 2"),
        ({"verified_on": "2999-01-01"}, "future"),
        ({"encapsulation": "protein", "shell_material": "agar"}, "protein shell_material"),
        ({"sku": "DEMO-001"}, "other (demo/real) type"),
    ],
)
def test_catalog_import_rejects_bad_rows(db, changes, message):
    with pytest.raises(CatalogError, match=".*") as error:
        import_products(db, io.StringIO(HEADER + row(**changes)))
    assert message in str(error.value)


@pytest.mark.parametrize(
    ("material", "expected"),
    [
        ("silk fibroin", True),
        ("pea protein", True),
        ("agar", False),
        ("lecithin liposome", False),
        ("gelatin/alginate", False),
        (None, False),
    ],
)
def test_protein_envelope_definition(material, expected):
    assert is_protein_shell(material) is expected


FACTS = {
    "goal": "a simple routine",
    "preferred_texture": "lightweight",
    "fragrance_free_requested": False,
    "budget": "$50",
    "routine_total": "$22",
    "product_count": 1,
    "products": [
        {
            "name": "Plain Gel",
            "category": "moisturizer",
            "texture": "lightweight",
            "price": "$22",
            "fragrance_free": False,
            "approved_claims": [],
        }
    ],
}


def ai_settings():
    return Settings(
        llm_api_key="k", llm_model="m", llm_input_usd_per_million=1, llm_output_usd_per_million=2
    )


@pytest.mark.parametrize(
    ("reply", "mode"),
    [
        ('{"explanation": "This routine costs $22, inside your $50 budget."}', "ai"),
        ('{"explanation": "This routine treats eczema and costs $22."}', "fallback"),
        ('{"explanation": "This $22 routine is listed as fragrance-free."}', "fallback"),
        ('{"explanation": "This $22 routine is listed as fragrance free."}', "fallback"),
        ('{"explanation": 7}', "fallback"),
        ("not json", "fallback"),
    ],
)
def test_ai_explanation_is_used_only_when_it_matches_the_facts(monkeypatch, reply, mode):
    def respond(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": reply}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(respond))
    original = llm.complete_json
    monkeypatch.setattr(
        llm, "complete_json", lambda *a, **k: original(*a, **{**k, "client": client})
    )
    text, actual, cost = explanations.explain(ai_settings(), FACTS, [], use_ai=True)
    assert actual == mode
    if mode == "fallback":
        assert text == explanations.template(FACTS)
    else:
        assert cost == pytest.approx(0.0012)


def test_economics_reproduces_the_plan():
    result = calculate(UnitEconomics())
    assert result["payment_processing_cents"] == 201
    assert result["contribution_before_acquisition_cents"] == 2549
    assert result["first_order_contribution_cents"] == 749
    assert result["monthly_contribution_cents"] == 182_900
    assert calculate(UnitEconomics(price_cents=2000))["break_even_orders"] is None


PUBMED = """<?xml version="1.0"?>
<!DOCTYPE PubmedArticleSet PUBLIC "-//NLM//DTD PubMedArticle, 1st January 2025//EN" "https://dtd.nlm.nih.gov/ncbi/pubmed/out/pubmed_250101.dtd">
<PubmedArticleSet>
<PubmedArticle><MedlineCitation><PMID>1</PMID><Article><Journal><JournalIssue><PubDate>
<Year>2020</Year><Month>May</Month></PubDate></JournalIssue><Title>Test Journal</Title></Journal>
<ArticleTitle>A <i>silk</i> study</ArticleTitle><Abstract><AbstractText>One.</AbstractText>
<AbstractText>Two.</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle>
<PubmedArticle><MedlineCitation><PMID>2</PMID><Article><ArticleTitle>Withdrawn</ArticleTitle>
<PublicationTypeList><PublicationType>Retracted Publication</PublicationType>
</PublicationTypeList></Article></MedlineCitation></PubmedArticle>
</PubmedArticleSet>"""


def test_pubmed_results_are_stored_unreviewed_without_retractions(db, settings, monkeypatch):
    def respond(request):
        if "esearch" in request.url.path:
            return httpx.Response(200, json={"esearchresult": {"idlist": ["1", "2"]}})
        return httpx.Response(200, text=PUBMED)

    client = httpx.Client(transport=httpx.MockTransport(respond))
    original = research.search_pubmed
    monkeypatch.setattr(research, "search_pubmed", lambda s, q, n: original(s, q, n, client))
    added = research.collect(db, settings, "silk", "silk microcapsule", 5)
    assert [(s.title, s.status, s.abstract, s.published) for s in added] == [
        ("A silk study", "pending", "One. Two.", "2020 May")
    ]
    assert research.collect(db, settings, "silk", "silk microcapsule", 5) == []
    assert all(c.status == "pending" for c in db.scalars(select(Claim)))


def test_unreachable_pubmed_is_reported(settings):
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    with pytest.raises(research.ResearchUnavailable):
        research.search_pubmed(settings, "silk", 5, client)


def test_built_in_marketing_copy_passes_its_own_screen():
    for text in marketing.TEMPLATES.values():
        assert marketing.screen(text + marketing.AFFILIATE_NOTE + marketing.SPONSOR_NOTE, []) == []


def test_approved_claims_are_exempt_from_the_benefit_screen():
    text = "Leaves skin feeling softer."
    assert marketing.screen(text, [])
    assert marketing.screen(text, ["Leaves skin feeling softer"]) == []


def test_production_refuses_unsafe_configuration():
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(environment="production", database_url="sqlite:///x.db", admin_api_key="short")
