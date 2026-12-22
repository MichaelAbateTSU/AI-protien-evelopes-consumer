import math

from pydantic import BaseModel, Field


class UnitEconomics(BaseModel):
    """Defaults are the assumptions from the original business plan, not measured costs."""

    price_cents: int = Field(5900, gt=0, le=1_000_000)
    product_cents: int = Field(1600, ge=0, le=1_000_000)
    packaging_cents: int = Field(300, ge=0, le=1_000_000)
    shipping_cents: int = Field(600, ge=0, le=1_000_000)
    fulfillment_cents: int = Field(300, ge=0, le=1_000_000)
    returns_cents: int = Field(300, ge=0, le=1_000_000)
    software_cents: int = Field(50, ge=0, le=1_000_000)
    payment_percent: float = Field(2.9, ge=0, le=100)
    payment_fixed_cents: int = Field(30, ge=0, le=10_000)
    acquisition_cents: int = Field(1800, ge=0, le=1_000_000)
    new_customer_percent: float = Field(40, ge=0, le=100)
    monthly_orders: int = Field(100, ge=0, le=10_000_000)
    monthly_fixed_cents: int = Field(22_000, ge=0, le=1_000_000_000)


def calculate(x: UnitEconomics) -> dict:
    processing = round(x.price_cents * x.payment_percent / 100 + x.payment_fixed_cents)
    contribution = (
        x.price_cents
        - processing
        - x.product_cents
        - x.packaging_cents
        - x.shipping_cents
        - x.fulfillment_cents
        - x.returns_cents
        - x.software_cents
    )
    blended = contribution - x.acquisition_cents * x.new_customer_percent / 100
    monthly = round(blended * x.monthly_orders)
    return {
        "payment_processing_cents": processing,
        "contribution_before_acquisition_cents": contribution,
        "first_order_contribution_cents": contribution - x.acquisition_cents,
        "maximum_acquisition_cents": max(contribution, 0),
        "monthly_revenue_cents": x.price_cents * x.monthly_orders,
        "monthly_contribution_cents": monthly,
        "monthly_after_fixed_cents": monthly - x.monthly_fixed_cents,
        "break_even_orders": math.ceil(x.monthly_fixed_cents / blended) if blended > 0 else None,
        "acquisition_sensitivity": [
            {"acquisition_cents": cost, "first_order_contribution_cents": contribution - cost}
            for cost in (500, 1000, 1500, 2000, 2500, 3000, 4000)
        ],
    }
