"""Checks request shapes against stripe-mock. Skipped unless STRIPE_MOCK_URL is set."""

import os

import pytest

from app.config import Settings
from app.models import Order, OrderItem
from app.services.commerce import StripeGateway

URL = os.environ.get("STRIPE_MOCK_URL")
pytestmark = pytest.mark.skipif(not URL, reason="STRIPE_MOCK_URL is not set")


@pytest.fixture
def gateway():
    return StripeGateway(Settings(stripe_secret_key="sk_test_123", stripe_api_base=URL))


@pytest.mark.parametrize("interval", [None, 45])
def test_checkout(gateway, first_party, interval):
    order = Order(id="order-1", interval_days=interval, subtotal_cents=2400)
    order.items = [OrderItem(product=first_party[0], quantity=1, unit_cents=2400)]
    session_id, url = gateway.create_checkout(order)
    assert session_id and url


def test_subscription_changes(gateway, first_party):
    gateway.cancel("sub_1")
    assert gateway.skip("sub_1", 30) > 30 * 86_400
    gateway.change("sub_1", [(first_party[0], 1)], 60)
