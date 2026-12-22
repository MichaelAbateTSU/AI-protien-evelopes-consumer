import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid.uuid4())


class UTCDateTime(TypeDecorator):
    """SQLite drops timezone information; normalise so comparisons stay aware."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


def pk():
    return mapped_column(String(36), primary_key=True, default=new_id)


def fk(target: str, *, ondelete: str = "CASCADE", nullable: bool = False):
    return mapped_column(
        String(36), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True
    )


def created():
    return mapped_column(UTCDateTime, default=now, index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk()
    auth_subject: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    created_at: Mapped[datetime] = created()


class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[str] = pk()
    user_id: Mapped[str | None] = fk("users.id", ondelete="CASCADE", nullable=True)
    access_token_hash: Mapped[str] = mapped_column(String(64))
    referral_code: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = created()

    preferences: Mapped["Preference"] = relationship(
        back_populates="assessment", cascade="all, delete-orphan", passive_deletes=True
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        back_populates="assessment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Recommendation.created_at.desc()",
    )


class Preference(Base):
    __tablename__ = "preferences"
    id: Mapped[str] = pk()
    assessment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assessments.id", ondelete="CASCADE"), unique=True
    )
    age_range: Mapped[str] = mapped_column(String(16))
    skin_feel: Mapped[str] = mapped_column(String(16))
    preferred_texture: Mapped[str] = mapped_column(String(16))
    budget_cents: Mapped[int] = mapped_column(Integer)
    maximum_products: Mapped[int] = mapped_column(Integer)
    fragrance_free: Mapped[bool] = mapped_column(Boolean)
    routine_time: Mapped[str] = mapped_column(String(16))
    primary_goal: Mapped[str] = mapped_column(String(32))
    shave_frequency: Mapped[str] = mapped_column(String(16))
    frustration: Mapped[str] = mapped_column(String(32))
    owned_categories: Mapped[list] = mapped_column(JSON, default=list)
    excluded_ingredients: Mapped[list] = mapped_column(JSON, default=list)
    excluded_groups: Mapped[list] = mapped_column(JSON, default=list)
    assessment: Mapped[Assessment] = relationship(back_populates="preferences")


class Ingredient(Base):
    __tablename__ = "ingredients"
    id: Mapped[str] = pk()
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    inci_name: Mapped[str] = mapped_column(String(200), unique=True)
    groups: Mapped[list] = mapped_column(JSON, default=list)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_cents > 0", name="ck_product_price"),
        CheckConstraint("seller_type in ('affiliate','first_party')", name="ck_product_seller"),
    )
    id: Mapped[str] = pk()
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    brand: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32), index=True)
    texture: Mapped[str] = mapped_column(String(16))
    price_cents: Mapped[int] = mapped_column(Integer)
    fragrance_free: Mapped[bool] = mapped_column(Boolean)
    skin_feels: Mapped[list] = mapped_column(JSON, default=list)
    goals: Mapped[list] = mapped_column(JSON, default=list)
    routine_times: Mapped[list] = mapped_column(JSON, default=list)
    evidence_level: Mapped[str] = mapped_column(String(32), default="none")
    seller_type: Mapped[str] = mapped_column(String(16), default="affiliate")
    affiliate_url: Mapped[str | None] = mapped_column(Text)
    # Commercial field. The recommendation engine never receives it.
    commission_percent: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    source_url: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    requires_medical_guidance: Mapped[bool] = mapped_column(Boolean, default=False)
    encapsulation: Mapped[str] = mapped_column(String(16), default="none")
    shell_material: Mapped[str | None] = mapped_column(String(120))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()

    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="ProductIngredient.position"
    )


class ProductIngredient(Base):
    __tablename__ = "product_ingredients"
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    ingredient_id: Mapped[str] = mapped_column(
        ForeignKey("ingredients.id", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer)
    ingredient: Mapped[Ingredient] = relationship(lazy="joined")


class EvidenceSource(Base):
    __tablename__ = "evidence_sources"
    id: Mapped[str] = pk()
    technology: Mapped[str] = mapped_column(String(120), index=True)
    source_type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text, unique=True)
    published: Mapped[str | None] = mapped_column(String(40))
    abstract: Mapped[str | None] = mapped_column(Text)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    evidence_level: Mapped[str] = mapped_column(String(32), default="unassessed")
    stance: Mapped[str] = mapped_column(String(16), default="unknown")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = created()


class Claim(Base):
    __tablename__ = "approved_claims"
    id: Mapped[str] = pk()
    text: Mapped[str] = mapped_column(Text)
    product_id: Mapped[str | None] = fk("products.id", nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = created()
    evidence: Mapped[list[EvidenceSource]] = relationship(secondary="claim_evidence")


class ClaimEvidence(Base):
    __tablename__ = "claim_evidence"
    claim_id: Mapped[str] = mapped_column(
        ForeignKey("approved_claims.id", ondelete="CASCADE"), primary_key=True
    )
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_sources.id", ondelete="RESTRICT"), primary_key=True
    )


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[str] = pk()
    assessment_id: Mapped[str] = fk("assessments.id")
    algorithm_version: Mapped[str] = mapped_column(String(32), index=True)
    total_cents: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str] = mapped_column(Text)
    explanation_mode: Mapped[str] = mapped_column(String(16))
    experiment_arm: Mapped[str] = mapped_column(String(16))
    excluded_counts: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_cost_usd: Mapped[float] = mapped_column(Numeric(10, 6, asdecimal=False), default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = created()
    assessment: Mapped[Assessment] = relationship(back_populates="recommendations")
    items: Mapped[list["RecommendationItem"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="RecommendationItem.position"
    )


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    __table_args__ = (UniqueConstraint("recommendation_id", "product_id"),)
    id: Mapped[str] = pk()
    recommendation_id: Mapped[str] = fk("recommendations.id")
    product_id: Mapped[str] = fk("products.id", ondelete="RESTRICT")
    position: Mapped[int] = mapped_column(Integer)
    price_cents: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Numeric(6, 4, asdecimal=False))
    score_breakdown: Mapped[dict] = mapped_column(JSON)
    reasons: Mapped[list] = mapped_column(JSON)
    product: Mapped[Product] = relationship()


class AffiliateClick(Base):
    __tablename__ = "affiliate_clicks"
    id: Mapped[str] = pk()
    product_id: Mapped[str] = fk("products.id")
    recommendation_id: Mapped[str | None] = fk(
        "recommendations.id", ondelete="SET NULL", nullable=True
    )
    referral_code: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = created()


class AffiliateConversion(Base):
    __tablename__ = "affiliate_conversions"
    id: Mapped[str] = pk()
    network_reference: Mapped[str] = mapped_column(String(120), unique=True)
    click_id: Mapped[str] = fk("affiliate_clicks.id")
    sale_cents: Mapped[int] = mapped_column(Integer)
    commission_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = created()


class FunnelEvent(Base):
    __tablename__ = "funnel_events"
    __table_args__ = (UniqueConstraint("session_id", "name"),)
    id: Mapped[str] = pk()
    session_id: Mapped[str] = mapped_column(String(36))
    name: Mapped[str] = mapped_column(String(40), index=True)
    referral_code: Mapped[str | None] = mapped_column(String(64), index=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created()


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[str] = pk()
    recommendation_id: Mapped[str] = fk("recommendations.id")
    product_id: Mapped[str | None] = fk("products.id", nullable=True)
    rating: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(40))
    verified_purchase: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()


class AdverseEvent(Base):
    __tablename__ = "adverse_events"
    id: Mapped[str] = pk()
    product_id: Mapped[str | None] = fk("products.id", ondelete="SET NULL", nullable=True)
    assessment_id: Mapped[str | None] = fk("assessments.id", ondelete="SET NULL", nullable=True)
    batch_id: Mapped[str | None] = fk("product_batches.id", ondelete="SET NULL", nullable=True)
    description: Mapped[str] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(String(320))
    reported_serious: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    review_due: Mapped[date] = mapped_column(Date)
    reviewer: Mapped[str | None] = mapped_column(String(120))
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    id: Mapped[str] = pk()
    assessment_id: Mapped[str | None] = fk("assessments.id", nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    purpose: Mapped[str] = mapped_column(String(32))
    granted: Mapped[bool] = mapped_column(Boolean)
    policy_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = created()


class Subscriber(Base):
    __tablename__ = "subscribers"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    assessment_id: Mapped[str | None] = fk("assessments.id", ondelete="SET NULL", nullable=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(32))
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = created()


class ScheduledMessage(Base):
    __tablename__ = "scheduled_messages"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(320), index=True)
    order_id: Mapped[str | None] = fk("orders.id", nullable=True)
    assessment_id: Mapped[str | None] = fk("assessments.id", nullable=True)
    subscription_id: Mapped[str | None] = fk("subscriptions.id", nullable=True)
    template: Mapped[str] = mapped_column(String(40))
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    marketing: Mapped[bool] = mapped_column(Boolean)
    send_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    status: Mapped[str] = mapped_column(String(16), default="scheduled", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(200))
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = created()


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(200), unique=True)
    website: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="contacted")
    minimum_order_units: Mapped[int | None] = mapped_column(Integer)
    unit_cost_cents: Mapped[int | None] = mapped_column(Integer)
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class ProductBatch(Base):
    __tablename__ = "product_batches"
    __table_args__ = (
        UniqueConstraint("product_id", "batch_code"),
        CheckConstraint("quantity_available >= 0", name="ck_batch_quantity"),
    )
    id: Mapped[str] = pk()
    product_id: Mapped[str] = fk("products.id", ondelete="RESTRICT")
    supplier_id: Mapped[str] = fk("suppliers.id", ondelete="RESTRICT")
    batch_code: Mapped[str] = mapped_column(String(64))
    manufactured_on: Mapped[date] = mapped_column(Date)
    expires_on: Mapped[date] = mapped_column(Date)
    quantity_available: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="quarantined")
    created_at: Mapped[datetime] = created()


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = pk()
    assessment_id: Mapped[str | None] = fk("assessments.id", ondelete="SET NULL", nullable=True)
    user_id: Mapped[str | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    referral_code: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    subtotal_cents: Mapped[int] = mapped_column(Integer)
    refunded_cents: Mapped[int] = mapped_column(Integer, default=0)
    refund_reason: Mapped[str | None] = mapped_column(String(40))
    interval_days: Mapped[int | None] = mapped_column(Integer)
    marketing_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    shipping_address: Mapped[dict | None] = mapped_column(JSON)
    tracking_code: Mapped[str | None] = mapped_column(String(120))
    stripe_session_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    stripe_payment_intent: Mapped[str | None] = mapped_column(String(255), index=True)
    stripe_invoice_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    subscription_id: Mapped[str | None] = fk("subscriptions.id", ondelete="SET NULL", nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = created()
    items: Mapped[list["OrderItem"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[str] = pk()
    order_id: Mapped[str] = fk("orders.id")
    product_id: Mapped[str] = fk("products.id", ondelete="RESTRICT")
    batch_id: Mapped[str | None] = fk("product_batches.id", ondelete="RESTRICT", nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_cents: Mapped[int] = mapped_column(Integer)
    product: Mapped[Product] = relationship()


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = pk()
    user_id: Mapped[str | None] = fk("users.id", ondelete="SET NULL", nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    manage_token: Mapped[str] = mapped_column(String(64), unique=True)
    stripe_subscription_id: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[str] = mapped_column(String(24), default="active")
    interval_days: Mapped[int] = mapped_column(Integer)
    items: Mapped[list] = mapped_column(JSON)
    # Earlier contents as {"until": unix time, "items": [...]}, for invoices already in progress.
    item_history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = created()


class StripeEvent(Base):
    __tablename__ = "stripe_events"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    created_at: Mapped[datetime] = created()


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (CheckConstraint("spend_cents <= budget_cents", name="ck_campaign_budget"),)
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(160))
    channel: Mapped[str] = mapped_column(String(32))
    referral_code: Mapped[str] = mapped_column(String(64), unique=True)
    budget_cents: Mapped[int] = mapped_column(Integer)
    spend_cents: Mapped[int] = mapped_column(Integer, default=0)
    sponsored: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()


class MarketingDraft(Base):
    __tablename__ = "marketing_drafts"
    id: Mapped[str] = pk()
    format: Mapped[str] = mapped_column(String(32))
    topic: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    generated_by: Mapped[str] = mapped_column(String(16))
    claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = created()


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"
    id: Mapped[str] = pk()
    algorithm_version: Mapped[str] = mapped_column(String(32))
    cases: Mapped[int] = mapped_column(Integer)
    passed: Mapped[bool] = mapped_column(Boolean)
    metrics: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = pk()
    actor: Mapped[str] = mapped_column(String(320))
    action: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = created()
