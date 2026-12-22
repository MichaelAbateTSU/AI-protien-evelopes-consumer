import hashlib
import hmac
import json
import time
import uuid
from datetime import date, timedelta

import jwt
import pytest
from sqlalchemy import func, select

from app import worker
from app.models import (
    AdverseEvent,
    AffiliateClick,
    Assessment,
    Campaign,
    ConsentRecord,
    Feedback,
    Order,
    Product,
    ProductBatch,
    ScheduledMessage,
    Subscriber,
    Subscription,
    now,
)
from app.services import privacy
from app.services.retention import add_business_days
from tests.conftest import ANSWERS

API = "/api/v1"


def bearer(subject="user-1", **claims):
    payload = {
        "sub": subject,
        "aud": "authenticated",
        "exp": int(time.time()) + 600,
        "email": f"{subject}@example.com",
        **claims,
    }
    secret = "test-jwt-secret-that-is-long-enough-for-hs256"
    return {"Authorization": f"Bearer {jwt.encode(payload, secret, 'HS256')}"}


def webhook(client, kind, obj, event_id=None, secret="whsec_test"):
    body = json.dumps(
        {"id": event_id or f"evt_{uuid.uuid4()}", "type": kind, "data": {"object": obj}}
    )
    stamp = int(time.time())
    signature = hmac.new(secret.encode(), f"{stamp}.{body}".encode(), hashlib.sha256).hexdigest()
    return client.post(
        f"{API}/webhooks/stripe",
        content=body,
        headers={"Stripe-Signature": f"t={stamp},v1={signature}"},
    )


def buy(client, db, product, quantity=1, headers=None, **changes):
    response = client.post(
        f"{API}/checkout",
        json={"items": [{"product_id": product.id, "quantity": quantity}], **changes},
        headers=headers or {},
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    return db.scalars(select(Order).order_by(Order.created_at.desc())).first()


def completed(order, **changes):
    return {
        "id": order.stripe_session_id,
        "client_reference_id": order.id,
        "payment_status": "paid",
        "payment_intent": f"pi_{order.id}",
        "amount_subtotal": order.subtotal_cents,
        "customer_details": {"email": "Buyer@Example.com"},
        **changes,
    }


# Assessment and privacy


def test_assessment_returns_a_routine_within_the_customers_limits(assess):
    recommendation, _ = assess(budget=40, excluded_groups=["silk"])
    assert 1 <= len(recommendation["items"]) <= 3
    assert recommendation["total_cents"] <= 4000
    assert all("Fibroin" not in i["ingredients"] for i in recommendation["items"])
    assert all(i["reasons"] for i in recommendation["items"])


def test_impossible_requirements_get_an_honest_empty_result(assess):
    recommendation, _ = assess(budget=5)
    assert recommendation["items"] == []
    assert "not recommending anything" in recommendation["explanation"]


@pytest.mark.parametrize(
    "changes",
    [
        {"is_adult": False},
        {"service_consent": False},
        {"excluded_ingredients": ["not-a-real-one"]},
        {"medical_history": "anything"},
    ],
)
def test_invalid_assessments_are_refused(client, changes):
    response = client.post(f"{API}/assessments", json={**ANSWERS, **changes})
    assert response.status_code == 422
    assert "anything" not in response.text


def test_assessments_are_private(client, assess):
    recommendation, headers = assess()
    url = f"{API}/assessments/{recommendation['assessment_id']}"
    assert client.get(url).status_code == 404
    assert client.get(url, headers={"X-Assessment-Token": "wrong"}).status_code == 404
    assert client.get(url, headers=headers).json()[0]["id"] == recommendation["id"]


def test_deleting_an_assessment_removes_everything_derived_from_it(client, db, assess):
    recommendation, headers = assess()
    url = f"{API}/assessments/{recommendation['assessment_id']}"
    client.post(f"{url}/feedback", json={"rating": 4}, headers=headers)
    client.post(
        f"{url}/reminders", json={"email": "a@example.com", "marketing_consent": True},
        headers=headers,
    )  # fmt: skip
    assert client.delete(url, headers=headers).status_code == 204
    for model in (Assessment, Feedback, ConsentRecord):
        assert db.scalar(select(func.count()).select_from(model)) == 0
    assert set(db.scalars(select(ScheduledMessage.template))) == {"confirm_subscription"}


def test_saving_to_an_account(client, db, assess):
    recommendation, headers = assess()
    url = f"{API}/assessments/{recommendation['assessment_id']}"
    assert client.post(f"{url}/claim", headers={**headers, **bearer()}).status_code == 204
    assert client.post(f"{url}/claim", headers={**headers, **bearer("user-2")}).status_code == 409
    assert len(client.get(f"{API}/me", headers=bearer()).json()["routines"]) == 1
    assert client.get(url, headers=bearer("user-2")).status_code == 404
    assert client.delete(f"{API}/me", headers=bearer()).status_code == 204
    assert db.scalar(select(func.count()).select_from(Assessment)) == 0


def test_account_deletion_leaves_other_peoples_records(client, db, first_party, assess):
    victim = {"email": "buyer@example.com", "marketing_consent": True}
    client.post(f"{API}/waitlist", json=victim)
    order = buy(client, db, first_party[0])
    webhook(client, "checkout.session.completed", completed(order))
    before = db.scalar(select(func.count()).select_from(ScheduledMessage))

    recommendation, headers = assess()
    url = f"{API}/assessments/{recommendation['assessment_id']}"
    client.post(f"{url}/claim", headers={**headers, **bearer()})
    client.post(f"{url}/reminders", json=victim, headers=headers)
    assert client.delete(f"{API}/me", headers=bearer()).status_code == 204
    assert db.scalar(select(func.count()).select_from(ScheduledMessage)) == before
    assert db.scalars(select(Subscriber.email)).all() == ["buyer@example.com"]


def test_account_deletion_covers_a_different_checkout_email(client, db, first_party):
    order = buy(client, db, first_party[0], headers=bearer(), marketing_consent=True)
    webhook(client, "checkout.session.completed", completed(order))
    assert client.delete(f"{API}/me", headers=bearer()).status_code == 409
    order.status = "shipped"
    db.commit()
    assert client.delete(f"{API}/me", headers=bearer()).status_code == 204
    db.expire_all()
    assert order.email is None and order.shipping_address is None
    for model in (ScheduledMessage, Subscriber, ConsentRecord):
        assert db.scalar(select(func.count()).select_from(model)) == 0


@pytest.mark.parametrize("claims", [{"exp": 1}, {"aud": "other"}])
def test_bad_sessions_are_refused(client, claims):
    assert client.get(f"{API}/me", headers=bearer(**claims)).status_code == 401


def test_old_anonymous_assessments_are_purged(db, assess):
    old, _ = assess()
    recent, _ = assess()
    db.get(Assessment, old["assessment_id"]).created_at = now() - timedelta(days=400)
    db.commit()
    assert privacy.purge_expired(db, 365) == 1
    assert db.scalars(select(Assessment.id)).all() == [recent["assessment_id"]]


def test_rate_limit(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    codes = [client.post(f"{API}/assessments", json={}).status_code for _ in range(3)]
    assert codes == [422, 422, 429]


# Safety and email


def test_reaction_goes_to_a_person_and_stops_marketing(client, admin, db, assess):
    recommendation, headers = assess()
    assessment_id = recommendation["assessment_id"]
    client.post(
        f"{API}/assessments/{assessment_id}/reminders",
        json={"email": "a@example.com", "marketing_consent": True}, headers=headers,
    )  # fmt: skip
    body = {"description": "Redness after use", "serious": True, "assessment_id": assessment_id}
    assert client.post(f"{API}/reactions", json=body).status_code == 404
    response = client.post(f"{API}/reactions", json=body, headers=headers)
    assert response.status_code == 202 and "person will review" in response.text
    marketing = select(ScheduledMessage.status).where(ScheduledMessage.marketing.is_(True))
    assert set(db.scalars(marketing)) == {"cancelled"}

    event = db.scalar(select(AdverseEvent))
    url = f"{API}/admin/reactions/{event.id}/review"
    assert admin.post(url, json={"reviewer": "Pat", "status": "closed"}).status_code == 422
    review = {"reviewer": "Pat", "status": "closed", "resolution": "Contacted the customer"}
    assert admin.post(url, json=review).json()["status"] == "closed"


def test_ambiguous_batch_code_is_left_for_the_reviewer(client, db, first_party):
    for batch in db.scalars(select(ProductBatch)):
        batch.batch_code = "2026-01"
    db.commit()
    client.post(f"{API}/reactions", json={"description": "Itchy", "batch_code": "2026-01"})
    event = db.scalar(select(AdverseEvent))
    assert event.batch_id is None and event.product_id is None
    assert "2026-01" in event.description


def test_business_day_deadline():
    assert add_business_days(date(2026, 12, 18), 1) == date(2026, 12, 21)
    assert add_business_days(date(2026, 12, 21), 15) == date(2027, 1, 11)


def test_marketing_email_needs_confirmation_and_respects_unsubscribe(client, db, settings, assess):
    recommendation, headers = assess()
    client.post(
        f"{API}/assessments/{recommendation['assessment_id']}/reminders",
        json={"email": "A@example.com", "marketing_consent": True}, headers=headers,
    )  # fmt: skip
    sent = []

    def capture(_settings, to, subject, body, unsubscribe):
        sent.append((subject, body, unsubscribe))

    def make_due(template):
        message = db.scalar(select(ScheduledMessage).where(ScheduledMessage.template == template))
        message.send_at = now()
        db.commit()
        worker.send_due(db, settings, capture)
        db.refresh(message)
        return message.status

    assert make_due("satisfaction_survey") == "cancelled"
    token = db.scalar(select(Subscriber.token))
    assert [s for s, *_ in sent] == ["Confirm your email"] and token in sent[0][1]

    assert client.post(f"{API}/email/confirm", json={"token": token}).status_code == 204
    db.expire_all()
    assert make_due("routine_review") == "sent"
    assert sent[-1][2] == token and "Unsubscribe" in sent[-1][1]

    client.post(f"{API}/email/unsubscribe", json={"token": token})
    db.expire_all()
    assert db.scalar(select(Subscriber.unsubscribed_at)) is not None


def test_correcting_a_reminder_address_moves_the_reminders(client, db, assess):
    recommendation, headers = assess()
    url = f"{API}/assessments/{recommendation['assessment_id']}/reminders"
    for email in ("tpyo@example.com", "typo@example.com", "typo@example.com"):
        client.post(url, json={"email": email, "marketing_consent": True}, headers=headers)
    waiting = select(ScheduledMessage.email).where(
        ScheduledMessage.marketing.is_(True), ScheduledMessage.status == "scheduled"
    )
    assert db.scalars(waiting).all() == ["typo@example.com"] * 2


def test_a_crash_while_sending_loses_at_most_one_message(client, db, settings):
    for name in "abc":
        body = {"email": f"{name}@example.com", "marketing_consent": True}
        client.post(f"{API}/waitlist", json=body)

    def crash(*_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        worker.send_due(db, settings, crash)
    db.rollback()
    assert worker.send_due(db, settings, lambda *_: None) == 2


def test_failed_email_is_retried_then_abandoned(client, db, settings):
    client.post(f"{API}/waitlist", json={"email": "a@example.com", "marketing_consent": True})
    message = db.scalar(select(ScheduledMessage))

    def broken(*_):
        raise ConnectionRefusedError

    for expected in ("scheduled", "scheduled", "failed"):
        message.send_at = now()
        db.commit()
        worker.send_due(db, settings, broken)
        assert message.status == expected


# Commerce


def test_affiliate_click_is_recorded_and_redirects(client, db, assess):
    recommendation, _ = assess(referral_code="shop-1", preferred_texture="medium")
    item = next(i for i in recommendation["items"] if i["seller_type"] == "affiliate")
    response = client.get(
        f"{API}/out/{item['product_id']}?r={recommendation['id']}", follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["location"].startswith("https://example.com/demo/")
    assert db.scalar(select(AffiliateClick)).referral_code == "shop-1"


def test_paid_order_allocates_stock_once(client, db, first_party):
    order = buy(client, db, first_party[0], quantity=2)
    event = completed(order)
    assert webhook(client, "checkout.session.completed", event, secret="wrong").status_code == 400
    for event_id in ("evt_1", "evt_1", "evt_2"):
        assert webhook(client, "checkout.session.completed", event, event_id).status_code == 204
    db.expire_all()
    assert order.status == "paid" and order.email == "buyer@example.com"
    batch = db.get(ProductBatch, order.items[0].batch_id)
    assert batch.quantity_available == 98
    templates = db.scalars(select(ScheduledMessage.template)).all()
    assert sorted(templates) == [
        "experience_check",
        "product_instructions",
        "purchase_confirmation",
    ]


def test_order_can_span_batches_and_short_stock_is_flagged(client, admin, db, first_party):
    product = first_party[0]
    batch = db.scalar(select(ProductBatch).where(ProductBatch.product_id == product.id))
    batch.quantity_available = 2
    second = ProductBatch(
        product_id=product.id,
        supplier_id=batch.supplier_id,
        batch_code="B2",
        manufactured_on=date.today(),
        expires_on=batch.expires_on + timedelta(days=1),
        quantity_available=2,
        status="released",
    )
    db.add(second)
    db.commit()
    first, late = buy(client, db, product, 3), buy(client, db, product, 3)
    webhook(client, "checkout.session.completed", completed(first))
    webhook(client, "checkout.session.completed", completed(late))
    db.expire_all()
    assert sorted(i.quantity for i in first.items) == [1, 2] and first.status == "paid"
    assert late.status == "needs_attention"

    url = f"{API}/admin/orders/{late.id}"
    assert admin.patch(url, json={"status": "shipped"}).status_code == 409
    second.quantity_available = 5
    db.commit()
    assert admin.patch(url, json={"status": "shipped"}).status_code == 204
    db.expire_all()
    assert second.quantity_available == 3
    assert sum(i.quantity for i in late.items) == 3 and all(i.batch_id for i in late.items)


def test_affiliate_or_unstocked_products_cannot_be_checked_out(client, db, first_party):
    affiliate = db.scalar(select(Product).where(Product.seller_type == "affiliate"))
    for product_id, quantity in ((affiliate.id, 1), (first_party[0].id, 10)):
        if quantity == 10:
            db.scalar(
                select(ProductBatch).where(ProductBatch.product_id == product_id)
            ).status = "quarantined"
            db.commit()
        body = {"items": [{"product_id": product_id, "quantity": quantity}]}
        assert client.post(f"{API}/checkout", json=body).status_code == 409


def test_amount_mismatch_needs_a_person(client, db, first_party):
    order = buy(client, db, first_party[0])
    webhook(client, "checkout.session.completed", completed(order, amount_subtotal=1))
    db.expire_all()
    assert order.status == "needs_attention"


def test_stock_that_expired_before_dispatch_is_replaced(client, admin, db, first_party):
    product = first_party[0]
    order = buy(client, db, product)
    webhook(client, "checkout.session.completed", completed(order))
    old = db.get(ProductBatch, order.items[0].batch_id)
    old.expires_on = date.today()
    fresh = ProductBatch(
        product_id=product.id,
        supplier_id=old.supplier_id,
        batch_code="NEW",
        manufactured_on=date.today(),
        expires_on=date.today() + timedelta(days=90),
        quantity_available=1,
        status="released",
    )
    db.add(fresh)
    db.commit()
    assert admin.patch(f"{API}/admin/orders/{order.id}", json={"status": "shipped"}).is_success
    db.expire_all()
    assert order.items[0].batch_id == fresh.id
    assert (old.quantity_available, fresh.quantity_available) == (100, 0)


def test_recall_warns_about_orders_that_were_sent_then_refunded(client, admin, db, first_party):
    order = buy(client, db, first_party[0])
    webhook(client, "checkout.session.completed", completed(order))
    url = f"{API}/admin/orders/{order.id}"
    for status in ("shipped", "refunded"):
        assert admin.patch(url, json={"status": status}).is_success
    batch_id = db.scalar(select(ProductBatch.id).where(ProductBatch.batch_code == "DEMO-001"))
    recall = admin.put(f"{API}/admin/batches/{batch_id}/status", json={"status": "recalled"})
    assert [o["sent"] for o in recall.json()["affected_orders"]] == [True]


def test_expired_checkout_and_refund(client, db, first_party):
    abandoned = buy(client, db, first_party[0])
    webhook(client, "checkout.session.expired", completed(abandoned))
    order = buy(client, db, first_party[0])
    webhook(client, "checkout.session.completed", completed(order))
    refund = {"payment_intent": f"pi_{order.id}", "amount_refunded": 2400, "refunded": True}
    webhook(client, "charge.refunded", refund)
    db.expire_all()
    assert abandoned.status == "abandoned"
    assert (order.status, order.refunded_cents) == ("refunded", 2400)
    assert set(db.scalars(select(ScheduledMessage.status))) == {"cancelled"}
    webhook(client, "charge.refunded", refund)
    db.expire_all()
    stock = select(ProductBatch.quantity_available).where(
        ProductBatch.product_id == first_party[0].id
    )
    assert db.scalar(stock) == 100


def test_subscription_lifecycle(client, db, gateway, first_party):
    order = buy(client, db, first_party[0], interval_days=30)
    invoice = {
        "id": "in_2",
        "billing_reason": "subscription_cycle",
        "amount_paid": 2400,
        "subtotal": 2400,
        "parent": {"subscription_details": {"subscription": "sub_1"}},
    }
    # Stripe does not guarantee order; an early renewal must be retried, not lost.
    assert webhook(client, "invoice.paid", invoice, "evt_early").status_code == 409
    webhook(client, "checkout.session.completed", completed(order, subscription="sub_1"))
    assert webhook(client, "invoice.paid", invoice, "evt_early").status_code == 204
    assert db.scalar(select(func.count()).select_from(Order)) == 2

    token = {"token": db.scalar(select(Subscription.manage_token))}
    assert client.post(f"{API}/subscription", json=token).json()["interval_days"] == 30
    assert client.post(f"{API}/subscription/skip", json=token).json()["next_charge"] == "2027-01-15"
    change = {**token, "interval_days": 60, "items": [{"product_id": first_party[1].id}]}
    assert client.post(f"{API}/subscription/change", json=change).status_code == 204
    assert client.post(f"{API}/subscription/cancel", json=token).status_code == 204
    assert client.post(f"{API}/subscription/skip", json=token).status_code == 409
    assert [c[0] for c in gateway.calls] == ["checkout", "skip", "change", "cancel"]
    ended = {"id": "sub_1", "status": "canceled", "cancel_at_period_end": True}
    webhook(client, "customer.subscription.deleted", ended)
    late = {"id": "sub_1", "status": "active", "cancel_at_period_end": False}
    webhook(client, "customer.subscription.updated", late)
    assert client.post(f"{API}/subscription", json=token).json()["status"] == "canceled"


def test_renewal_ships_what_was_invoiced(client, db, first_party):
    order = buy(client, db, first_party[0], interval_days=30)
    webhook(client, "checkout.session.completed", completed(order, subscription="sub_1"))
    token = db.scalar(select(Subscription.manage_token))
    drafted = int(time.time()) - 60
    change = {
        "token": token, "interval_days": 30,
        "items": [{"product_id": first_party[1].id, "quantity": 3}],
    }  # fmt: skip
    client.post(f"{API}/subscription/change", json=change)

    def renew(invoice_id, created, subtotal):
        invoice = {
            "id": invoice_id, "billing_reason": "subscription_cycle", "created": created,
            "amount_paid": subtotal, "subtotal": subtotal, "subscription": "sub_1",
        }  # fmt: skip
        webhook(client, "invoice.paid", invoice)
        renewal = db.scalar(select(Order).where(Order.stripe_invoice_id == invoice_id))
        return renewal.status, [(i.product_id, i.quantity) for i in renewal.items]

    assert renew("in_1", drafted, 2400) == ("paid", [(first_party[0].id, 1)])
    assert renew("in_2", drafted + 9999, 8700) == ("paid", [(first_party[1].id, 3)])
    assert renew("in_3", drafted + 9999, 100)[0] == "needs_attention"


def test_each_subscription_gets_its_own_renewal_reminder(client, db, first_party):
    for reference in ("sub_1", "sub_2"):
        order = buy(client, db, first_party[0], interval_days=30)
        webhook(client, "checkout.session.completed", completed(order, subscription=reference))
    for reference in ("sub_1", "sub_2", "sub_2"):
        webhook(client, "invoice.upcoming", {"subscription": reference})
    reminders = select(ScheduledMessage).where(ScheduledMessage.template == "renewal_reminder")
    assert len(db.scalars(reminders).all()) == 2


def test_only_buyers_influence_ratings(client, db, first_party, assess):
    recommendation, headers = assess(owned_categories=["cleanser", "shave", "serum"])
    assessment_id = recommendation["assessment_id"]
    product_id = recommendation["items"][0]["product_id"]
    url = f"{API}/assessments/{assessment_id}/feedback"
    rating = {"rating": 5, "product_id": product_id}
    assert client.post(url, json=rating, headers=headers).status_code == 204
    assert db.scalar(select(Feedback.verified_purchase)) is False
    bought = db.get(Product, product_id)
    bought.seller_type = "first_party"
    batch = db.scalar(select(ProductBatch))
    batch.product_id = product_id
    db.commit()
    order = buy(client, db, bought, headers=headers, assessment_id=assessment_id)
    webhook(client, "checkout.session.completed", completed(order))
    client.post(url, json=rating, headers=headers)
    db.expire_all()
    assert db.scalars(select(Feedback.verified_purchase)).all() == [True]


# Administration


def test_admin_requires_a_server_controlled_role(client):
    url = f"{API}/admin/overview"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"X-Admin-Key": "wrong"}).status_code == 401
    forged = bearer(user_metadata={"role": "admin"}, email="admin@example.com")
    assert client.get(url, headers=forged).status_code == 401
    assert client.get(url, headers=bearer(app_metadata={"role": "admin"})).status_code == 200


def test_claim_approval_needs_safe_wording_and_reviewed_evidence(admin):
    def claim(text):
        return admin.post(f"{API}/admin/claims", json={"text": text}).json()["id"]

    def approve(claim_id, **extra):
        body = {"reviewer": "Pat", "decision": "approved", **extra}
        return admin.post(f"{API}/admin/claims/{claim_id}/review", json=body)

    source = admin.post(
        f"{API}/admin/evidence",
        json={
            "technology": "silk", "source_type": "supplier", "title": "Panel test",
            "url": "https://supplier.test/panel",
        },
    ).json()["id"]  # fmt: skip
    good = claim("Leaves skin feeling softer")
    assert approve(good).status_code == 409
    assert approve(good, evidence_ids=[source]).status_code == 409

    review = f"{API}/admin/evidence/{source}/review"
    accepted = {
        "reviewer": "Pat", "decision": "accepted",
        "evidence_level": "finished_product", "stance": "supports",
    }  # fmt: skip
    admin.post(review, json=accepted)
    assert approve(claim("Treats eczema"), evidence_ids=[source]).status_code == 409
    assert approve(good, evidence_ids=[source]).json()["status"] == "approved"

    admin.post(review, json={**accepted, "decision": "rejected"})
    claims = {c["id"]: c for c in admin.get(f"{API}/admin/claims").json()}
    assert claims[good]["status"] == "pending"


def test_flagged_marketing_cannot_be_approved(admin):
    draft = admin.post(
        f"{API}/admin/marketing/drafts", json={"format": "email", "topic": "Cures acne fast"}
    ).json()
    assert draft["issues"] and "commission" in draft["content"]
    url = f"{API}/admin/marketing/drafts/{draft['id']}/review"
    body = {"reviewer": "Pat", "decision": "approved"}
    assert admin.post(url, json=body).status_code == 409
    fixed = {**body, "content": "Find a simple routine within your budget."}
    assert admin.post(url, json=fixed).json()["status"] == "approved"


def test_batch_release_needs_supplier_documents_and_recall_lists_orders(
    client, admin, db, first_party
):
    documents = dict.fromkeys(
        [
            "ingredient_transparency", "stability_documentation", "microbiological_testing",
            "safety_substantiation", "batch_traceability", "recall_procedure",
            "liability_insurance",
        ],
        True,
    )  # fmt: skip
    supplier = {"name": "Acme", "status": "shortlisted"}
    assert admin.post(f"{API}/admin/suppliers", json=supplier).status_code == 409
    supplier["status"] = "in_discussion"
    saved = admin.post(f"{API}/admin/suppliers", json=supplier).json()
    batch = admin.post(
        f"{API}/admin/batches",
        json={
            "product_id": first_party[0].id, "supplier_id": saved["id"], "batch_code": "A1",
            "manufactured_on": "2026-01-01", "expires_on": str(date.today() + timedelta(days=30)),
            "quantity": 5,
        },
    ).json()  # fmt: skip
    url = f"{API}/admin/batches/{batch['id']}/status"
    assert batch["status"] == "quarantined"
    assert admin.put(url, json={"status": "released"}).status_code == 409
    supplier.update(status="active", checklist=documents)
    assert admin.put(f"{API}/admin/suppliers/{saved['id']}", json=supplier).status_code == 200
    assert admin.put(url, json={"status": "released"}).status_code == 200

    order = buy(client, db, first_party[0])
    webhook(client, "checkout.session.completed", completed(order))
    recalled = admin.put(url, json={"status": "recalled"}).json()
    assert [(o["order_id"], o["sent"]) for o in recalled["affected_orders"]] == [(order.id, False)]
    db.expire_all()
    assert order.status == "needs_attention"
    # The demo batch is still released, so the order ships from that instead.
    assert admin.patch(f"{API}/admin/orders/{order.id}", json={"status": "shipped"}).is_success
    db.expire_all()
    assert order.items[0].batch_id not in (None, batch["id"])
    assert admin.put(url, json={"status": "released"}).status_code == 409


def test_insights_hide_small_groups_and_find_gaps(admin, assess):
    for _ in range(4):
        assess()
    assert admin.get(f"{API}/admin/insights").json()["goals"] == {}
    assess()
    insights = admin.get(f"{API}/admin/insights").json()
    assert insights["goals"] == {"less_greasy": 5}
    assert insights["opportunities"][0]["people"] == 5


def test_campaign_attribution_and_budget(client, admin, db, assess):
    campaign = {
        "name": "Shop", "channel": "barbershop", "referral_code": "shop-1", "budget_cents": 1000,
    }  # fmt: skip
    created = admin.post(f"{API}/admin/campaigns", json=campaign).json()
    assert admin.post(f"{API}/admin/campaigns", json=campaign).status_code == 409
    spend = f"{API}/admin/campaigns/{created['id']}/spend"
    assert admin.put(spend, json={"spend_cents": 1001}).status_code == 409
    assert admin.put(spend, json={"spend_cents": 900}).status_code == 204

    recommendation, _ = assess(referral_code="shop-1", preferred_texture="medium")
    item = next(i for i in recommendation["items"] if i["seller_type"] == "affiliate")
    client.get(f"{API}/out/{item['product_id']}?r={recommendation['id']}", follow_redirects=False)
    sale = {
        "network_reference": "N1", "click_id": db.scalar(select(AffiliateClick.id)),
        "sale_cents": 2000, "commission_cents": 100, "status": "approved",
    }  # fmt: skip
    assert admin.put(f"{API}/admin/affiliate-conversions", json=sale).status_code == 204
    report = admin.get(f"{API}/admin/campaigns").json()[0]
    assert (report["assessments"], report["clicks"], report["purchases"]) == (1, 1, 1)
    assert report["cost_per_purchase_cents"] == 900
    assert db.scalar(select(Campaign.spend_cents)) == 900


def test_every_admin_read_endpoint_responds(admin, assess):
    assess()
    paths = [
        "overview", "insights", "products", "evidence", "claims", "marketing/drafts", "campaigns",
        "reactions", "suppliers", "batches", "orders", "research/dossier?technology=silk",
    ]  # fmt: skip
    assert {p: admin.get(f"{API}/admin/{p}").status_code for p in paths} == dict.fromkeys(
        paths, 200
    )
    assert admin.post(f"{API}/admin/evaluations").json()["passed"] is True
