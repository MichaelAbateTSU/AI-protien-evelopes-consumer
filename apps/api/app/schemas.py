from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from .services.catalog import https_url
from .services.marketing import FORMATS
from .taxonomy import (
    AgeRange,
    Category,
    EvidenceLevel,
    FeedbackReason,
    Frustration,
    Goal,
    IngredientGroup,
    RoutineTime,
    ShaveFrequency,
    SkinFeel,
    TexturePreference,
)

Referral = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
HttpsUrl = Annotated[str, AfterValidator(https_url), Field(max_length=2000)]
Identifier = Annotated[str, StringConstraints(max_length=64)]
Cents = Annotated[int, Field(ge=0, le=100_000_000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AssessmentIn(Input):
    age_range: AgeRange
    skin_feel: SkinFeel
    preferred_texture: TexturePreference
    budget: int = Field(ge=5, le=500, description="US dollars for the whole routine")
    maximum_products: int = Field(ge=1, le=3)
    fragrance_free: bool
    routine_time: RoutineTime
    primary_goal: Goal
    shave_frequency: ShaveFrequency
    frustration: Frustration = Frustration.none
    owned_categories: list[Category] = Field(default=[], max_length=4)
    excluded_ingredients: list[Identifier] = Field(default=[], max_length=50)
    excluded_groups: list[IngredientGroup] = Field(default=[], max_length=12)
    is_adult: Literal[True]
    service_consent: Literal[True]
    referral_code: Referral | None = None


class ItemOut(BaseModel):
    product_id: str
    name: str
    brand: str
    category: str
    texture: str
    price_cents: int
    score: float
    score_breakdown: dict[str, float]
    reasons: list[str]
    evidence_level: str
    ingredients: list[str]
    protein_encapsulated: bool
    is_demo: bool
    seller_type: str
    purchasable: bool
    source_url: str | None


class RecommendationOut(BaseModel):
    id: str
    assessment_id: str
    created_at: str
    algorithm_version: str
    explanation: str
    explanation_mode: str
    total_cents: int
    budget_cents: int
    excluded_counts: dict[str, int]
    items: list[ItemOut]


class AssessmentCreated(BaseModel):
    access_token: str
    recommendation: RecommendationOut


class EventIn(Input):
    session_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]
    name: Literal["landing_viewed", "assessment_started", "assessment_completed"]
    referral_code: Referral | None = None
    duration_seconds: int | None = Field(None, ge=0, le=86_400)


class FeedbackIn(Input):
    rating: int = Field(ge=1, le=5)
    product_id: Identifier | None = None
    reason: FeedbackReason | None = None


class ReactionIn(Input):
    description: LongText
    contact_email: EmailStr | None = None
    serious: bool = False
    product_id: Identifier | None = None
    batch_code: Annotated[str, StringConstraints(max_length=64)] | None = None
    assessment_id: Identifier | None = None


class EmailIn(Input):
    email: EmailStr
    marketing_consent: Literal[True]


class TokenIn(Input):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]


class LineIn(Input):
    product_id: Identifier
    quantity: int = Field(1, ge=1, le=10)


class CheckoutIn(Input):
    items: list[LineIn] = Field(min_length=1, max_length=10)
    interval_days: Literal[30, 45, 60] | None = None
    marketing_consent: bool = False
    assessment_id: Identifier | None = None

    @model_validator(mode="after")
    def unique_products(self):
        if len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("Each product may appear once")
        return self


class SubscriptionChangeIn(TokenIn):
    items: list[LineIn] = Field(min_length=1, max_length=10)
    interval_days: Literal[30, 45, 60]

    @model_validator(mode="after")
    def unique_products(self):
        if len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("Each product may appear once")
        return self


# Administration


class ReviewIn(Input):
    reviewer: ShortText
    note: Annotated[str, StringConstraints(max_length=2000)] | None = None


class ClaimIn(Input):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]
    product_id: Identifier | None = None
    evidence_ids: list[Identifier] = Field(default=[], max_length=50)


class ClaimReviewIn(ReviewIn):
    decision: Literal["approved", "rejected"]
    evidence_ids: list[Identifier] | None = Field(None, max_length=50)


class ClaimOut(Output):
    id: str
    text: str
    product_id: str | None
    status: str
    review_note: str | None
    reviewed_by: str | None
    evidence_ids: list[str] = []
    issues: list[dict[str, str]] = []


class ResearchIn(Input):
    technology: ShortText
    query: ShortText
    limit: int = Field(10, ge=1, le=50)


class EvidenceIn(Input):
    technology: ShortText
    source_type: Literal["pubmed", "supplier", "regulatory", "safety_assessment", "other"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    url: HttpsUrl
    publisher: ShortText | None = None
    published: Annotated[str, StringConstraints(max_length=40)] | None = None
    abstract: LongText | None = None


class EvidenceReviewIn(ReviewIn):
    decision: Literal["accepted", "rejected"]
    evidence_level: EvidenceLevel
    stance: Literal["supports", "contradicts", "mixed", "unknown"]


class EvidenceOut(Output):
    id: str
    technology: str
    source_type: str
    title: str
    publisher: str | None
    url: str
    published: str | None
    abstract: str | None
    ai_summary: str | None
    evidence_level: str
    stance: str
    status: str
    reviewed_by: str | None


class ReactionReviewIn(Input):
    reviewer: ShortText
    status: Literal["in_review", "reported_to_fda", "closed"]
    resolution: LongText | None = None

    @model_validator(mode="after")
    def closing_needs_resolution(self):
        if self.status != "in_review" and not self.resolution:
            raise ValueError("Record the outcome before closing a safety report")
        return self


class ReactionOut(Output):
    id: str
    description: str
    contact_email: str | None
    reported_serious: bool
    status: str
    review_due: date
    product_id: str | None
    batch_id: str | None
    reviewer: str | None
    resolution: str | None


class SupplierChecklist(Input):
    ingredient_transparency: bool = False
    stability_documentation: bool = False
    microbiological_testing: bool = False
    safety_substantiation: bool = False
    batch_traceability: bool = False
    recall_procedure: bool = False
    liability_insurance: bool = False
    facility_registration: bool = False
    formula_ownership_agreed: bool = False
    sample_evaluated: bool = False
    cosmetic_availability: bool = False
    shell_is_protein: bool = False
    finished_product_data: bool = False


class SupplierIn(Input):
    name: ShortText
    website: HttpsUrl | None = None
    status: Literal["contacted", "in_discussion", "sampling", "shortlisted", "rejected", "active"]
    minimum_order_units: int | None = Field(None, ge=0, le=10_000_000)
    unit_cost_cents: Cents | None = None
    lead_time_days: int | None = Field(None, ge=0, le=2000)
    checklist: SupplierChecklist = SupplierChecklist()
    notes: Annotated[str, StringConstraints(max_length=4000)] | None = None


class SupplierOut(Output):
    id: str
    name: str
    website: str | None
    status: str
    minimum_order_units: int | None
    unit_cost_cents: int | None
    lead_time_days: int | None
    checklist: dict[str, bool]
    notes: str | None
    missing_documents: list[str] = []


class BatchIn(Input):
    product_id: Identifier
    supplier_id: Identifier
    batch_code: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]
    manufactured_on: date
    expires_on: date
    quantity: int = Field(ge=1, le=1_000_000)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.expires_on <= self.manufactured_on:
            raise ValueError("Expiry must be after manufacture")
        return self


class BatchStatusIn(Input):
    status: Literal["quarantined", "released", "recalled"]


class CampaignIn(Input):
    name: ShortText
    channel: Literal["organic", "barbershop", "creator", "search", "social_ads", "email"]
    referral_code: Referral
    budget_cents: Cents = 0
    sponsored: bool = False


class SpendIn(Input):
    spend_cents: Cents


class DraftIn(Input):
    format: Literal[FORMATS]
    topic: ShortText
    sponsored: bool = False


class DraftReviewIn(ReviewIn):
    decision: Literal["approved", "rejected"]
    content: Annotated[str, StringConstraints(max_length=6000)] | None = None


class DraftOut(Output):
    id: str
    format: str
    topic: str
    content: str
    generated_by: str
    issues: list[dict[str, str]]
    status: str
    reviewed_by: str | None


class ConversionIn(Input):
    network_reference: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    click_id: Identifier
    sale_cents: Cents
    commission_cents: Cents
    status: Literal["pending", "approved", "reversed"]


class OrderUpdateIn(Input):
    status: Literal["paid", "shipped", "refunded", "needs_attention"] | None = None
    tracking_code: Annotated[str, StringConstraints(max_length=120)] | None = None
    refund_reason: (
        Literal["reaction", "wrong_texture", "not_as_expected", "damaged", "late", "price", "other"]
        | None
    ) = None
    refunded_cents: Cents | None = None


class ProductUpdateIn(Input):
    available: bool | None = None
    price_cents: int | None = Field(None, gt=0, le=1_000_000)
    verified_today: bool = False
