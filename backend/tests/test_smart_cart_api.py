import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config.database import create_database_engine, get_db
from app.config.settings import settings
from app.main import app
from app.models import (
    BudgetAllocation, Product, ProductSKU, ReceiptItem, SKUCatalogPrice, SKUCadenceProfile, SmartCartApproval,
    SmartCartOrder, Transaction, User,
)
from app.models.enums import ProductUnit, SmartCartStatus, TransactionType
from app.services import smart_cart

pytestmark = pytest.mark.anyio
TODAY = date(2026, 11, 27)
MONTH = "2026-11"
GROCERIES = "Food & Groceries"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "smart-cart.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


def _history(session, user, sku, days, quantities):
    for day, quantity in zip(days, quantities, strict=True):
        session.add(Transaction(
            user=user, date=TODAY.replace(day=day), amount=quantity * 25, merchant="Purchase history",
            category=GROCERIES, transaction_type=TransactionType.CONSUMPTION_EXPENSE, is_essential=True,
            receipt_items=[ReceiptItem(
                sku=sku, item_name=sku.item_name, unit="pack", category=GROCERIES,
                quantity=quantity, unit_price=25, total_price=quantity * 25,
            )],
        ))


@pytest.fixture
async def client(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        user = User(id=17, name="Demo User", city="Bengaluru", monthly_income=2000, currency="INR")
        other = User(id=18, name="Other User", city="Bengaluru", monthly_income=2000, currency="INR")
        session.add_all([user, other, BudgetAllocation(user=user, category=GROCERIES, allocated_amount=1000)])
        milk = Product(comparison_key="milk", name="Milk", base_unit=ProductUnit.MILLILITER)
        eggs = Product(comparison_key="eggs", name="Eggs", base_unit=ProductUnit.EACH)
        coffee = Product(comparison_key="coffee", name="Coffee", base_unit=ProductUnit.GRAM)
        flour = Product(comparison_key="flour", name="Flour", base_unit=ProductUnit.GRAM)
        small = ProductSKU(sku_code="MILK-S", item_name="Milk 500 ml", brand="Small", product=milk, package_quantity=500)
        large = ProductSKU(sku_code="MILK-L", item_name="Milk 1 L", brand="Large", product=milk, package_quantity=1000)
        egg = ProductSKU(sku_code="EGG", item_name="Eggs", brand="Farm", product=eggs, package_quantity=12)
        coffee_sku = ProductSKU(sku_code="COFFEE", item_name="Coffee", brand="Ground", product=coffee, package_quantity=100)
        flour_sku = ProductSKU(sku_code="FLOUR", item_name="Flour", brand="Mill", product=flour, package_quantity=1000)
        _history(session, user, small, (21, 24, 26), (3, 2, 2))
        _history(session, user, egg, (19, 22, 25), (1, 1, 1))
        _history(session, user, coffee_sku, (16, 18, 20), (1, 1, 1))
        _history(session, user, flour_sku, (12, 19, 26), (1, 1, 1))
        _history(session, other, small, (23, 25, 27), (50, 50, 50))
        for sku, prices in (
            (small, [(45, 100, True), (40, 60, True), (35, 25, True)]),
            (large, [(80, 35, True), (75, 70, True), (73, 25, True)]),
            (egg, [(65, 30, True), (50, 24, True), (60, 25, False)]),
        ):
            for channel, (price, fee, available) in zip(
                ("Blinkit", "Zepto", "Swiggy Instamart"), prices, strict=True,
            ):
                session.add(SKUCatalogPrice(
                    sku=sku, platform=channel, item_name=sku.item_name, brand=sku.brand, unit="pack",
                    currency="INR", price=price, delivery_fee=fee, in_stock=available,
                ))
        session.add(SKUCatalogPrice(
            sku=small, platform="Blinkit", item_name=small.item_name, brand=small.brand, unit="pack",
            currency="USD", price=1, delivery_fee=0, in_stock=True,
        ))

    monkeypatch.setattr(settings, "demo_user_id", 17)
    monkeypatch.setattr(smart_cart, "today_in_bengaluru", lambda: TODAY)

    def test_session():
        with Session(engine) as session:
            yield session

    overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = test_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides = overrides


async def _new_draft(client):
    response = await client.post("/api/smart-cart/draft")
    assert response.status_code == 200, response.text
    view = response.json()["cart"]
    assert view["id"]
    return view


def _edit(cart, platform, **changes):
    return {
        "selected_platform": platform,
        "items": [
            {key: row[key] for key in ("sku_code", "quantity", "preferred_sku_code", "is_included")}
            | changes.get(row["sku_code"], {}) for row in cart["items"]
        ],
    }


def _approval(cart):
    return {"cart_id": cart["id"], "quote_token": cart["quote_token"], "confirm": True}


async def test_suggestions_and_full_baskets_optimize_package_price_and_one_delivery_fee(client):
    response = await client.get("/api/smart-cart")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["simulated"] is True
    cart = data["cart"]
    assert cart["id"] is None and cart["quote_token"] is None
    assert {row["sku_code"]: row["quantity"] for row in cart["items"]} == {"MILK-S": 2, "EGG": 1}
    assert cart["selected_platform"] == "Blinkit"
    quotes = {row["platform"]: row for row in cart["platforms"]}
    blinkit, zepto, instamart = (quotes[name] for name in ("Blinkit", "Zepto", "Swiggy Instamart"))
    assert (Decimal(blinkit["merchandise_total"]), Decimal(blinkit["delivery_fee"]), Decimal(blinkit["total"])) == (145, 35, 180)
    assert (Decimal(zepto["merchandise_total"]), Decimal(zepto["delivery_fee"]), Decimal(zepto["total"])) == (130, 60, 190)
    assert instamart["total"] is None and instamart["unavailable_skus"] == ["EGG"]
    milk = next(row for row in blinkit["items"] if row["anchor_sku_code"] == "MILK-S")
    assert (milk["sku_code"], milk["package_count"], Decimal(milk["price_per_base_unit"])) == ("MILK-L", 1, Decimal("0.08"))
    assert Decimal(cart["baseline_total"]) == 190 and Decimal(cart["potential_savings"]) == 10


async def test_cart_updates_validate_quantities_brands_and_unavailable_items(client):
    cart = await _new_draft(client)
    assert (await _new_draft(client))["id"] == cart["id"]
    url = f"/api/smart-cart/{cart['id']}"
    for count in (0, -1, 1.5, "2", 10000):
        response = await client.put(url, json=_edit(cart, "Blinkit", **{"MILK-S": {"quantity": count}}))
        assert response.status_code == 422
    wrong_brand = await client.put(url, json=_edit(cart, "Blinkit", **{"MILK-S": {"preferred_sku_code": "EGG"}}))
    assert wrong_brand.status_code == 422
    fake_price = _edit(cart, "Blinkit") | {"total_amount": 1}
    assert (await client.put(url, json=fake_price)).status_code == 422

    unavailable = (await client.put(url, json=_edit(cart, "Swiggy Instamart"))).json()["cart"]
    assert unavailable["quote_token"] is None
    assert (await client.post("/api/smart-cart/approve", json=_approval(cart))).status_code == 409
    changed = await client.put(url, json=_edit(
        cart, "Swiggy Instamart", **{"EGG": {"is_included": False}, "MILK-S": {"preferred_sku_code": "MILK-L", "quantity": 3}},
    ))
    assert changed.status_code == 200, changed.text
    view = changed.json()["cart"]
    quote = next(row for row in view["platforms"] if row["platform"] == "Swiggy Instamart")
    assert quote["items"][0]["package_count"] == 2
    assert Decimal(quote["total"]) == 171
    assert (await client.post("/api/smart-cart/approve", json=_approval(view) | {"confirm": False})).status_code == 422


async def test_overdue_predictions_qualify_at_the_confidence_threshold(client, engine):
    first = (await client.get("/api/smart-cart")).json()["cart"]
    assert "COFFEE" not in {row["sku_code"] for row in first["items"]}
    with Session(engine) as session, session.begin():
        profile = session.scalar(select(SKUCadenceProfile).where(SKUCadenceProfile.sku_code == "COFFEE"))
        assert profile.next_predicted_due_date < TODAY
        profile.confidence_score = Decimal("0.40")
    changed = (await client.get("/api/smart-cart")).json()["cart"]
    assert "COFFEE" in {row["sku_code"] for row in changed["items"]}
    assert all(quote["total"] is None and "COFFEE" in quote["unavailable_skus"] for quote in changed["platforms"])


async def test_approval_rejects_price_changes_and_refreshes_the_quote(client, engine):
    cart = await _new_draft(client)
    with engine.begin() as connection:
        connection.execute(text("""
            UPDATE sku_catalog_prices SET price=81
            WHERE sku_code='MILK-L' AND platform='Blinkit' AND currency='INR'
        """))
    stale = await client.post("/api/smart-cart/approve", json=_approval(cart))
    assert stale.status_code == 409 and "changed" in stale.json()["detail"]
    updated = (await client.get("/api/smart-cart")).json()["cart"]
    assert updated["quote_token"] != cart["quote_token"]
    assert (await client.post("/api/smart-cart/approve", json=_approval(updated))).status_code == 200


async def test_atomic_approval_updates_receipts_cadence_and_budget_and_is_idempotent(client, engine):
    cart = await _new_draft(client)
    result = await client.put(
        f"/api/smart-cart/{cart['id']}", json=_edit(cart, "Blinkit", **{"MILK-S": {"preferred_sku_code": "MILK-S"}}),
    )
    assert result.status_code == 200, result.text
    cart = result.json()["cart"]
    dashboard_before = (await client.get("/api/dashboard", params={"month": MONTH})).json()
    with Session(engine) as session:
        last_before = session.scalar(select(SKUCadenceProfile.last_purchased_date).where(SKUCadenceProfile.sku_code == "MILK-S"))
    responses = await asyncio.gather(
        *(client.post("/api/smart-cart/approve", json=_approval(cart)) for _ in range(2)),
    )
    assert [response.status_code for response in responses] == [200, 200], [row.text for row in responses]
    invoice = responses[0].json()["approval"]
    assert responses[1].json() == responses[0].json()
    assert Decimal(invoice["quote"]["total"]) == 255
    receipt = (await client.get(f"/api/transactions/{invoice['transaction_id']}")).json()
    assert Decimal(receipt["amount"]) == 255
    assert [(item["sku_code"], Decimal(item["total_price"])) for item in receipt["receipt_items"]] == [
        (sku["sku_code"], Decimal(sku["subtotal"])) for sku in invoice["quote"]["items"]
    ] + [(None, Decimal(100))]
    assert receipt["receipt_items"][-1]["category"] == "Delivery Fee"

    with Session(engine) as session:
        assert session.get(SmartCartOrder, cart["id"]).status == SmartCartStatus.APPROVED
        assert session.scalar(select(func.count()).select_from(SmartCartApproval)) == 1
        assert session.scalar(select(func.count()).select_from(Transaction).where(Transaction.notes == "Simulated grocery order")) == 1
        assert session.scalar(select(BudgetAllocation.allocated_amount)) == 1000
        profile = session.scalar(select(SKUCadenceProfile).where(SKUCadenceProfile.sku_code == "MILK-S"))
        assert last_before < profile.last_purchased_date == TODAY
        assert profile.next_predicted_due_date > TODAY
    after = (await client.get("/api/dashboard", params={"month": MONTH})).json()
    assert Decimal(after["consumption_expenses"]) - Decimal(dashboard_before["consumption_expenses"]) == 255
    allocation = next(row for row in after["remaining_allocations"] if row["category"] == GROCERIES)
    assert allocation == responses[0].json()["grocery_budget"]
    planner = (await client.get("/api/budget", params={"month": MONTH})).json()
    grocery = next(row for row in planner["categories"] if row["category"] == GROCERIES)
    assert {key: grocery[key] for key in allocation} == allocation
    assert (await client.get("/api/smart-cart")).json()["latest_approval"] == invoice
    assert (await client.put(f"/api/smart-cart/{cart['id']}", json=_edit(cart, "Zepto"))).status_code == 409

    with Session(engine) as session, pytest.raises(IntegrityError):
        duplicate = SmartCartOrder(user_id=17)
        session.add(duplicate)
        session.flush()
        session.add(SmartCartApproval(cart_id=duplicate.id, transaction_id=invoice["transaction_id"], invoice={}))
        session.flush()


async def test_approval_failure_rolls_back_cart_ledger_receipts_and_predictions(client, engine):
    cart = await _new_draft(client)
    with engine.begin() as connection:
        baseline = connection.execute(text(
            "SELECT (SELECT count(*) FROM transactions), (SELECT count(*) FROM receipt_items)",
        )).one()
        connection.exec_driver_sql("""
            CREATE TRIGGER reject_approval BEFORE INSERT ON smart_cart_approvals
            BEGIN SELECT RAISE(ABORT, 'reject demo approval'); END
        """)
    response = await client.post("/api/smart-cart/approve", json=_approval(cart))
    assert response.status_code == 409
    with engine.connect() as connection:
        assert connection.execute(text(
            "SELECT (SELECT count(*) FROM transactions), (SELECT count(*) FROM receipt_items)",
        )).one() == baseline
        assert connection.scalar(text("SELECT status FROM smart_cart_orders")) == "DRAFT"
        assert connection.scalar(text("SELECT count(*) FROM smart_cart_approvals")) == 0
        assert connection.scalar(text("SELECT last_purchased_date FROM sku_cadence_profiles WHERE sku_code='EGG'")) == "2026-11-25"


async def test_cart_is_scoped_to_the_active_user_and_put_preflight_is_allowed(client, monkeypatch):
    cart = await _new_draft(client)
    monkeypatch.setattr(settings, "demo_user_id", 18)
    assert (await client.put(f"/api/smart-cart/{cart['id']}", json=_edit(cart, "Blinkit"))).status_code == 404
    assert (await client.post("/api/smart-cart/approve", json=_approval(cart))).status_code == 404
    preflight = await client.options(f"/api/smart-cart/{cart['id']}", headers={
        "Origin": settings.cors_origins[0], "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type",
    })
    assert preflight.status_code == 200
