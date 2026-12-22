"""Loads reference data. Safe to run repeatedly.

Production receives ingredient names and unreviewed claim proposals only. The fictional demo
catalog, with demo stock, is loaded in development and test.
"""

import csv
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import session_factory
from .models import Claim, Product, ProductBatch, Supplier
from .services.catalog import import_products, load_ingredients

DEMO_SUPPLIER = "Demo Supplier (fictional)"


def seed(db: Session, settings: Settings) -> dict[str, int]:
    catalog = settings.data_dir / "product_catalog"
    loaded = {"ingredients": load_ingredients(db, catalog / "ingredients.csv"), "demo_products": 0}

    proposals = settings.data_dir / "approved_claims" / "proposed_claims.csv"
    existing = set(db.scalars(select(Claim.text)))
    with proposals.open(newline="", encoding="utf-8") as handle:
        db.add_all(
            Claim(text=r["text"]) for r in csv.DictReader(handle) if r["text"] not in existing
        )

    if settings.demo_catalog_allowed:
        with (catalog / "demo_products.csv").open(newline="", encoding="utf-8") as handle:
            loaded["demo_products"] = import_products(db, handle, demo=True)
        if not db.scalar(select(Supplier.id).where(Supplier.name == DEMO_SUPPLIER)):
            supplier = Supplier(name=DEMO_SUPPLIER, status="contacted", checklist={})
            db.add(supplier)
            db.flush()
            for product in db.scalars(
                select(Product).where(Product.is_demo, Product.seller_type == "first_party")
            ):
                db.add(
                    ProductBatch(
                        product_id=product.id,
                        supplier_id=supplier.id,
                        batch_code=f"DEMO-{product.sku[-3:]}",
                        manufactured_on=date.today(),
                        expires_on=date.today() + timedelta(days=730),
                        quantity_available=100,
                        status="released",
                    )
                )
    db.commit()
    return loaded


if __name__ == "__main__":
    with session_factory()() as session:
        print(seed(session, get_settings()))
