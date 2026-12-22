import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TextIO
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import Settings
from ..models import Ingredient, Product, ProductIngredient, now
from ..taxonomy import (
    Category,
    Encapsulation,
    EvidenceLevel,
    Goal,
    IngredientGroup,
    SkinFeel,
    Texture,
    is_protein_shell,
)

MAX_ROWS = 5000


class CatalogError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _list(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split("|") if part.strip()]


def _bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered not in {"true", "false"}:
        raise ValueError(f"expected true or false, got {value!r}")
    return lowered == "true"


def _choices(kind, values: list[str], name: str) -> list[str]:
    if not values:
        raise ValueError(f"{name} is required")
    return [kind(v).value for v in values]


def https_url(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    parts = urlsplit(value.strip())
    if parts.scheme != "https" or not parts.hostname or parts.username:
        raise ValueError("URLs must be plain https links")
    return value.strip()


def load_ingredients(db: Session, path: Path) -> int:
    existing = {i.slug: i for i in db.scalars(select(Ingredient))}
    count = 0
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            item = existing.get(row["slug"]) or Ingredient(slug=row["slug"])
            item.inci_name = row["inci_name"]
            item.groups = [IngredientGroup(g).value for g in _list(row["groups"])]
            item.aliases = _list(row["aliases"])
            db.add(item)
            count += 1
    db.flush()
    return count


def ingredient_lookup(db: Session) -> dict[str, Ingredient]:
    lookup = {}
    for item in db.scalars(select(Ingredient)):
        for name in [item.slug, item.inci_name, *item.aliases]:
            lookup[name.casefold()] = item
    return lookup


def _verified_at(value: str | None, *, demo: bool) -> datetime | None:
    if demo:
        return now()
    if not value:
        return None
    verified = datetime.strptime(value.strip(), "%Y-%m-%d").replace(tzinfo=UTC)
    if verified > now():
        raise ValueError("verified_on is in the future")
    return verified


def _apply_row(product: Product, row: dict, lookup: dict, *, demo: bool) -> None:
    names = _list(row["ingredients"])
    if not names:
        raise ValueError("ingredients are required")
    unknown = [n for n in names if n.casefold() not in lookup]
    if unknown:
        raise ValueError(f"unknown ingredients: {', '.join(unknown)}")
    ingredients = list({lookup[n.casefold()].id: lookup[n.casefold()] for n in names}.values())
    groups = {g for i in ingredients for g in i.groups}

    product.name = row["name"].strip()
    product.brand = row["brand"].strip()
    if not product.name or not product.brand:
        raise ValueError("name and brand are required")
    product.category = Category(row["category"]).value
    product.texture = Texture(row["texture"]).value
    product.price_cents = round(float(row["price"]) * 100)
    if product.price_cents <= 0:
        raise ValueError("price must be positive")
    product.fragrance_free = _bool(row["fragrance_free"])
    if product.fragrance_free and groups & {"fragrance", "essential_oil"}:
        raise ValueError("listed as fragrance-free but contains a fragrance ingredient")
    product.skin_feels = _choices(SkinFeel, _list(row["skin_feels"]), "skin_feels")
    product.goals = _choices(Goal, _list(row["goals"]), "goals")
    product.routine_times = _list(row["routine_times"])
    if not product.routine_times or set(product.routine_times) - {"morning", "evening"}:
        raise ValueError("routine_times must be morning and/or evening")
    product.evidence_level = EvidenceLevel(row["evidence_level"]).value
    product.seller_type = row["seller_type"]
    if product.seller_type not in {"affiliate", "first_party"}:
        raise ValueError("seller_type must be affiliate or first_party")
    product.affiliate_url = https_url(row.get("affiliate_url"))
    if product.seller_type == "affiliate" and not product.affiliate_url:
        raise ValueError("affiliate products need an affiliate_url")
    commission = (row.get("commission_percent") or "").strip()
    product.commission_percent = float(commission) if commission else None
    product.source_url = https_url(row.get("source_url"))
    product.verified_at = _verified_at(row.get("verified_on"), demo=demo)
    product.available = _bool(row["available"])
    product.requires_medical_guidance = _bool(row.get("requires_medical_guidance") or "false")
    product.encapsulation = Encapsulation(row.get("encapsulation") or "none").value
    product.shell_material = (row.get("shell_material") or "").strip() or None
    if product.encapsulation == "protein" and not is_protein_shell(product.shell_material):
        raise ValueError("protein encapsulation needs a protein shell_material")
    product.is_demo = demo
    product.ingredients = [
        ProductIngredient(ingredient_id=i.id, position=n) for n, i in enumerate(ingredients)
    ]


def import_products(db: Session, handle: TextIO, *, demo: bool = False) -> int:
    """All-or-nothing upsert by SKU. The caller commits."""
    lookup = ingredient_lookup(db)
    existing = {
        p.sku: p for p in db.scalars(select(Product).options(selectinload(Product.ingredients)))
    }
    errors: list[str] = []
    seen: set[str] = set()
    rows = list(csv.DictReader(handle))
    if len(rows) > MAX_ROWS:
        raise CatalogError([f"at most {MAX_ROWS} rows per import"])
    pending: list[tuple[Product, dict]] = []
    for line, row in enumerate(rows, start=2):
        try:
            sku = (row.get("sku") or "").strip()
            if not sku or sku in seen:
                raise ValueError("sku is missing or duplicated")
            seen.add(sku)
            product = existing.get(sku)
            if product and product.is_demo != demo:
                raise ValueError("sku already used by a product of the other (demo/real) type")
            _apply_row(Product(sku=sku), row, lookup, demo=demo)
            pending.append((product or Product(sku=sku), row))
        except KeyError as error:
            errors.append(f"line {line}: missing column {error.args[0]}")
        except (ValueError, TypeError, AttributeError, OverflowError) as error:
            errors.append(f"line {line}: {error}")
    if errors:
        raise CatalogError(errors)
    for product, _ in pending:
        if product.ingredients:
            product.ingredients.clear()
    db.flush()
    for product, row in pending:
        _apply_row(product, row, lookup, demo=demo)
        db.add(product)
    db.flush()
    return len(pending)


def documentation_gaps(product: Product, settings: Settings) -> list[str]:
    gaps = []
    if not product.ingredients:
        gaps.append("ingredient list")
    if not product.source_url:
        gaps.append("source document")
    if not product.verified_at:
        gaps.append("verification date")
    elif product.verified_at < now() - timedelta(days=settings.product_verification_max_age_days):
        gaps.append("verification is out of date")
    if product.encapsulation == "unknown":
        gaps.append("encapsulation material")
    return gaps


def visible_products(db: Session, settings: Settings) -> list[Product]:
    query = select(Product).options(selectinload(Product.ingredients)).order_by(Product.sku)
    if not settings.demo_catalog_allowed:
        query = query.where(Product.is_demo.is_(False))
    return list(db.scalars(query))
