import io
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..config import Settings, get_settings
from ..db import get_db
from ..evaluation import run_evaluation
from ..models import (
    AdverseEvent,
    AffiliateClick,
    AffiliateConversion,
    AuditLog,
    Campaign,
    Claim,
    EvidenceSource,
    MarketingDraft,
    ModelEvaluation,
    Order,
    OrderItem,
    Product,
    ProductBatch,
    Supplier,
    now,
)
from ..schemas import (
    BatchIn,
    BatchStatusIn,
    CampaignIn,
    ClaimIn,
    ClaimOut,
    ClaimReviewIn,
    ConversionIn,
    DraftIn,
    DraftOut,
    DraftReviewIn,
    EvidenceIn,
    EvidenceOut,
    EvidenceReviewIn,
    OrderUpdateIn,
    ProductUpdateIn,
    ReactionOut,
    ReactionReviewIn,
    ResearchIn,
    SpendIn,
    SupplierIn,
    SupplierOut,
)
from ..security import require_admin
from ..services import commerce, economics, intelligence, marketing, research, retention
from ..services.catalog import CatalogError, documentation_gaps, import_products
from ..services.claims import find_issues

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])
MAX_UPLOAD_BYTES = 5_000_000
REQUIRED_SUPPLIER_DOCUMENTS = (
    "ingredient_transparency",
    "stability_documentation",
    "microbiological_testing",
    "safety_substantiation",
    "batch_traceability",
    "recall_procedure",
    "liability_insurance",
)


def audit(db: Session, actor: str, action: str, entity_id: str | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, entity_id=entity_id))


def find(db: Session, model, entity_id: str, **kwargs):
    entity = db.get(model, entity_id, **kwargs)
    if entity is None:
        raise HTTPException(404, "Not found")
    return entity


def commit_unique(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, message) from error


# Overview


@router.get("/overview")
def overview(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    since = now() - timedelta(days=days)
    latest = db.scalar(select(ModelEvaluation).order_by(ModelEvaluation.created_at.desc()))

    def waiting(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions))

    return {
        "funnel": intelligence.funnel(db, since),
        "repeat_purchases": intelligence.repeat_purchases(db),
        "decision_gates": intelligence.decision_gates(db),
        "needs_review": {
            "safety_reports": waiting(AdverseEvent, AdverseEvent.status.in_(("open", "in_review"))),
            "orders": waiting(Order, Order.status == "needs_attention"),
            "claims": waiting(Claim, Claim.status == "pending"),
            "evidence": waiting(EvidenceSource, EvidenceSource.status == "pending"),
            "marketing_drafts": waiting(MarketingDraft, MarketingDraft.status == "draft"),
        },
        "latest_evaluation": latest
        and {
            "passed": latest.passed,
            "cases": latest.cases,
            "metrics": latest.metrics,
            "created_at": latest.created_at.isoformat(),
        },
    }


@router.get("/insights")
def insights(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return intelligence.customer_insights(db, settings)


@router.post("/economics")
def unit_economics(body: economics.UnitEconomics):
    return economics.calculate(body)


@router.post("/evaluations", status_code=201)
def evaluate(
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    result = run_evaluation(db, settings)
    audit(db, actor, "evaluation.run", result.id)
    db.commit()
    return {"passed": result.passed, "cases": result.cases, "metrics": result.metrics}


# Catalog


@router.get("/products")
def list_products(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    products = db.scalars(
        select(Product).options(selectinload(Product.ingredients)).order_by(Product.sku)
    )
    return [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "brand": p.brand,
            "category": p.category,
            "price_cents": p.price_cents,
            "available": p.available,
            "seller_type": p.seller_type,
            "is_demo": p.is_demo,
            "encapsulation": p.encapsulation,
            "documentation_gaps": documentation_gaps(p, settings),
            "stock": (
                commerce.sellable_stock(db, p.id) if p.seller_type == "first_party" else None
            ),
        }
        for p in products
    ]


@router.post("/products/import")
def import_catalog(
    file: UploadFile, actor: str = Depends(require_admin), db: Session = Depends(get_db)
):
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB")
    try:
        count = import_products(db, io.StringIO(content.decode("utf-8-sig"), newline=""))
    except UnicodeDecodeError as error:
        raise HTTPException(422, "The file must be UTF-8 CSV") from error
    except CatalogError as error:
        db.rollback()
        raise HTTPException(422, {"errors": error.errors[:100]}) from error
    audit(db, actor, "catalog.import")
    db.commit()
    return {"imported": count}


@router.patch("/products/{product_id}", status_code=204)
def update_product(
    product_id: str,
    body: ProductUpdateIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    product = find(db, Product, product_id)
    if body.available is not None:
        product.available = body.available
    if body.price_cents is not None:
        product.price_cents = body.price_cents
    if body.verified_today:
        product.verified_at = now()
    audit(db, actor, "product.update", product.id)
    db.commit()


# Research and claims


@router.post("/research/pubmed", status_code=201)
def pubmed(
    body: ResearchIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[EvidenceOut]:
    try:
        added = research.collect(db, settings, body.technology, body.query, body.limit)
    except research.ResearchUnavailable as error:
        raise HTTPException(502, str(error)) from error
    audit(db, actor, "research.pubmed")
    db.commit()
    return added


@router.get("/research/dossier")
def technology_dossier(
    technology: str = Query(min_length=1, max_length=120), db: Session = Depends(get_db)
):
    return research.dossier(db, technology)


@router.get("/evidence")
def list_evidence(db: Session = Depends(get_db)) -> list[EvidenceOut]:
    return db.scalars(
        select(EvidenceSource).order_by(EvidenceSource.created_at.desc()).limit(500)
    ).all()


@router.post("/evidence", status_code=201)
def add_evidence(
    body: EvidenceIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)
) -> EvidenceOut:
    source = EvidenceSource(**body.model_dump())
    db.add(source)
    commit_unique(db, "That source has already been added")
    audit(db, actor, "evidence.add", source.id)
    db.commit()
    return source


@router.post("/evidence/{evidence_id}/review")
def review_evidence(
    evidence_id: str,
    body: EvidenceReviewIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    source = find(db, EvidenceSource, evidence_id)
    source.status, source.evidence_level = body.decision, body.evidence_level
    source.stance = body.stance
    source.reviewed_by, source.reviewed_at = body.reviewer, now()
    db.flush()
    if not _usable(source):
        # A claim must never outlive the evidence that justified it.
        for claim in db.scalars(select(Claim).where(Claim.status == "approved")):
            if not any(_usable(e) for e in claim.evidence):
                claim.status = "pending"
                claim.review_note = "Returned to review: supporting evidence was withdrawn"
    audit(db, actor, f"evidence.{body.decision}", source.id)
    db.commit()
    return source


def _usable(source: EvidenceSource) -> bool:
    return (
        source.status == "accepted"
        and source.stance in ("supports", "mixed")
        and source.evidence_level != "none"
    )


def _claim_out(claim: Claim) -> ClaimOut:
    out = ClaimOut.model_validate(claim)
    out.evidence_ids = [e.id for e in claim.evidence]
    out.issues = find_issues(claim.text)
    return out


def _evidence(db: Session, ids: list[str]) -> list[EvidenceSource]:
    found = list(db.scalars(select(EvidenceSource).where(EvidenceSource.id.in_(ids))))
    if len(found) != len(set(ids)):
        raise HTTPException(422, "Unknown evidence source")
    return found


@router.get("/claims")
def list_claims(db: Session = Depends(get_db)) -> list[ClaimOut]:
    return [_claim_out(c) for c in db.scalars(select(Claim).order_by(Claim.created_at.desc()))]


@router.post("/claims", status_code=201)
def propose_claim(
    body: ClaimIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)
) -> ClaimOut:
    if body.product_id:
        find(db, Product, body.product_id)
    claim = Claim(
        text=body.text, product_id=body.product_id, evidence=_evidence(db, body.evidence_ids)
    )
    db.add(claim)
    db.flush()
    audit(db, actor, "claim.propose", claim.id)
    db.commit()
    return _claim_out(claim)


@router.post("/claims/{claim_id}/review")
def review_claim(
    claim_id: str,
    body: ClaimReviewIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ClaimOut:
    claim = find(db, Claim, claim_id)
    if body.evidence_ids is not None:
        claim.evidence = _evidence(db, body.evidence_ids)
    if body.decision == "approved":
        if find_issues(claim.text):
            raise HTTPException(
                409, "This wording may make the product a drug or is unqualified. Reword it."
            )
        if not any(_usable(e) for e in claim.evidence):
            raise HTTPException(409, "Attach at least one accepted source that supports the claim")
    claim.status, claim.review_note = body.decision, body.note
    claim.reviewed_by, claim.reviewed_at = body.reviewer, now()
    audit(db, actor, f"claim.{body.decision}", claim.id)
    db.commit()
    return _claim_out(claim)


# Marketing


@router.get("/marketing/drafts")
def list_drafts(db: Session = Depends(get_db)) -> list[DraftOut]:
    return db.scalars(
        select(MarketingDraft).order_by(MarketingDraft.created_at.desc()).limit(200)
    ).all()


@router.post("/marketing/drafts", status_code=201)
def create_draft(
    body: DraftIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DraftOut:
    draft = marketing.create_draft(db, settings, body.format, body.topic, sponsored=body.sponsored)
    audit(db, actor, "marketing.draft", draft.id)
    db.commit()
    return draft


@router.post("/marketing/drafts/{draft_id}/review")
def review_draft(
    draft_id: str,
    body: DraftReviewIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DraftOut:
    """Approval records a decision. Publishing is always a manual step outside this system."""
    draft = find(db, MarketingDraft, draft_id)
    if body.content:
        draft.content = body.content
    draft.issues = marketing.screen(
        draft.content, [c.text for c in marketing.approved_general_claims(db)]
    )
    if body.decision == "approved" and draft.issues:
        db.commit()
        raise HTTPException(409, "Fix the flagged wording before approving this draft")
    draft.status, draft.reviewed_by = body.decision, body.reviewer
    audit(db, actor, f"marketing.{body.decision}", draft.id)
    db.commit()
    return draft


@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db)):
    return intelligence.campaigns(db)


@router.post("/campaigns", status_code=201)
def create_campaign(
    body: CampaignIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)
):
    campaign = Campaign(**body.model_dump())
    db.add(campaign)
    commit_unique(db, "That referral code is already used")
    audit(db, actor, "campaign.create", campaign.id)
    db.commit()
    return {"id": campaign.id}


@router.put("/campaigns/{campaign_id}/spend", status_code=204)
def record_spend(
    campaign_id: str,
    body: SpendIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    campaign = find(db, Campaign, campaign_id)
    if body.spend_cents > campaign.budget_cents:
        raise HTTPException(409, "Spend would exceed the campaign budget")
    campaign.spend_cents = body.spend_cents
    audit(db, actor, "campaign.spend", campaign.id)
    db.commit()


@router.put("/affiliate-conversions", status_code=204)
def record_conversion(
    body: ConversionIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)
):
    """Enter or update a sale from an affiliate network report."""
    find(db, AffiliateClick, body.click_id)
    conversion = db.scalar(
        select(AffiliateConversion).where(
            AffiliateConversion.network_reference == body.network_reference
        )
    ) or AffiliateConversion(network_reference=body.network_reference)
    for name, value in body.model_dump(exclude={"network_reference"}).items():
        setattr(conversion, name, value)
    db.add(conversion)
    audit(db, actor, "affiliate.conversion", body.click_id)
    commit_unique(db, "That sale was just recorded by someone else")


# Safety


@router.get("/reactions")
def list_reactions(db: Session = Depends(get_db)) -> list[ReactionOut]:
    return db.scalars(
        select(AdverseEvent).order_by(AdverseEvent.reported_serious.desc(), AdverseEvent.review_due)
    ).all()


@router.post("/reactions/{event_id}/review")
def review_reaction(
    event_id: str,
    body: ReactionReviewIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ReactionOut:
    event = find(db, AdverseEvent, event_id)
    event.status, event.reviewer = body.status, body.reviewer
    event.resolution = body.resolution or event.resolution
    audit(db, actor, f"reaction.{body.status}", event.id)
    db.commit()
    return event


# Suppliers, stock and orders


def _supplier_out(supplier: Supplier) -> SupplierOut:
    out = SupplierOut.model_validate(supplier)
    out.missing_documents = [
        d for d in REQUIRED_SUPPLIER_DOCUMENTS if not supplier.checklist.get(d)
    ]
    return out


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db)) -> list[SupplierOut]:
    rows = [_supplier_out(s) for s in db.scalars(select(Supplier))]
    return sorted(
        rows, key=lambda s: (len(s.missing_documents), s.unit_cost_cents or 10**9, s.name)
    )


def _save_supplier(db: Session, supplier: Supplier, body: SupplierIn, actor: str) -> SupplierOut:
    for name, value in body.model_dump().items():
        setattr(supplier, name, value)
    missing = [d for d in REQUIRED_SUPPLIER_DOCUMENTS if not supplier.checklist[d]]
    if supplier.status in ("shortlisted", "active") and missing:
        db.rollback()
        raise HTTPException(409, f"Collect these documents first: {', '.join(missing)}")
    db.add(supplier)
    commit_unique(db, "A supplier with that name already exists")
    audit(db, actor, "supplier.save", supplier.id)
    db.commit()
    return _supplier_out(supplier)


@router.post("/suppliers", status_code=201)
def add_supplier(
    body: SupplierIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)
) -> SupplierOut:
    return _save_supplier(db, Supplier(), body, actor)


@router.put("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: str,
    body: SupplierIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SupplierOut:
    return _save_supplier(db, find(db, Supplier, supplier_id), body, actor)


@router.get("/batches")
def list_batches(db: Session = Depends(get_db)):
    rows = db.scalars(select(ProductBatch).order_by(ProductBatch.expires_on)).all()
    return [
        {
            "id": b.id,
            "product_id": b.product_id,
            "supplier_id": b.supplier_id,
            "batch_code": b.batch_code,
            "expires_on": b.expires_on,
            "quantity_available": b.quantity_available,
            "status": b.status,
        }
        for b in rows
    ]


@router.post("/batches", status_code=201)
def add_batch(body: BatchIn, actor: str = Depends(require_admin), db: Session = Depends(get_db)):
    product = find(db, Product, body.product_id)
    find(db, Supplier, body.supplier_id)
    if product.seller_type != "first_party":
        raise HTTPException(422, "Only your own products have batches")
    batch = ProductBatch(quantity_available=body.quantity, **body.model_dump(exclude={"quantity"}))
    db.add(batch)
    commit_unique(db, "That batch is already recorded")
    audit(db, actor, "batch.add", batch.id)
    db.commit()
    return {"id": batch.id, "status": batch.status}


@router.put("/batches/{batch_id}/status")
def set_batch_status(
    batch_id: str,
    body: BatchStatusIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    batch = find(db, ProductBatch, batch_id)
    if batch.status == "recalled" and body.status != "recalled":
        raise HTTPException(409, "A recalled batch cannot be returned to sale")
    if body.status == "released":
        supplier = db.get(Supplier, batch.supplier_id)
        missing = _supplier_out(supplier).missing_documents
        if missing:
            raise HTTPException(409, f"Supplier documents missing: {', '.join(missing)}")
    batch.status = body.status
    affected = []
    if body.status == "recalled":
        rows = db.execute(
            select(Order.id, Order.email, Order.status)
            .join(OrderItem)
            .where(OrderItem.batch_id == batch.id)
            .distinct()
        )
        affected = [
            {"order_id": i, "email": e, "sent": s not in commerce.UNSENT_STATUSES}
            for i, e, s in rows
        ]
        commerce.withdraw_batch(db, batch)
    audit(db, actor, f"batch.{body.status}", batch.id)
    db.commit()
    return {"status": batch.status, "affected_orders": affected}


@router.get("/orders")
def list_orders(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Order)
        .where(Order.paid_at.is_not(None))
        .options(selectinload(Order.items).joinedload(OrderItem.product))
        .order_by(Order.paid_at.desc())
        .limit(500)
    ).all()
    return [
        {
            "id": o.id,
            "status": o.status,
            "email": o.email,
            "paid_at": o.paid_at,
            "subtotal_cents": o.subtotal_cents,
            "refunded_cents": o.refunded_cents,
            "refund_reason": o.refund_reason,
            "shipping_address": o.shipping_address,
            "tracking_code": o.tracking_code,
            "recurring": bool(o.subscription_id),
            "items": [
                {"name": i.product.name, "quantity": i.quantity, "batch_id": i.batch_id}
                for i in o.items
            ],
        }
        for o in rows
    ]


@router.patch("/orders/{order_id}", status_code=204)
def update_order(
    order_id: str,
    body: OrderUpdateIn,
    actor: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = find(db, Order, order_id, with_for_update=True)
    if not order.paid_at:
        raise HTTPException(409, "This order has not been paid")
    changes = body.model_dump(exclude_none=True)
    if body.status == "shipped" and order.status != "shipped":
        if not commerce.ready_to_ship(db, order):
            db.rollback()
            raise HTTPException(409, "Every unit needs released, unexpired stock before shipping")
        if order.email:
            context = retention.order_context(order)
            context["tracking"] = body.tracking_code or order.tracking_code or "not provided"
            retention.queue(db, order.email, "order_shipped", order_id=order.id, context=context)
    if body.status == "refunded" and order.status != "refunded":
        commerce.record_refund(db, order)
    for name, value in changes.items():
        setattr(order, name, value)
    audit(db, actor, "order.update", order.id)
    db.commit()
