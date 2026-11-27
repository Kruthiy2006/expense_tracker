from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.config.database import create_database_engine, get_db
from app.config.settings import settings
from app.main import app
from app.models import Product, ProductSKU, ReceiptItem, SKUCadenceProfile, Transaction, User
from app.models.enums import ProductUnit, TransactionType
from app.services import lifestyle

pytestmark = pytest.mark.anyio
MONTH = "2026-07"
TODAY = date(2026, 7, 10)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "lifestyle.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


def _add_transaction(
    session, user, day, amount, *, platform=None, essential=False, slot=None, lines=(),
    kind=TransactionType.CONSUMPTION_EXPENSE,
):
    transaction = Transaction(
        user=user, date=date(2026, 7, day), platform=platform, merchant=platform or "Direct",
        category="Food & Groceries", amount=amount, transaction_type=kind,
        is_essential=essential, order_meal_slot=slot,
    )
    transaction.receipt_items = [
        ReceiptItem(
            sku_code=code, item_name=label, category=category, quantity=1, unit="item",
            unit_price=price, total_price=price,
        )
        for code, label, category, price in lines
    ]
    session.add(transaction)


@pytest.fixture
async def client(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        user = User(id=17, name="Demo Tester", city="Bengaluru", monthly_income=1000, currency="INR")
        other = User(id=18, name="Other User", city="Bengaluru", monthly_income=1000, currency="INR")
        product = Product(comparison_key="milk", name="Milk", base_unit=ProductUnit.MILLILITER)
        session.add_all([user, other, *[
            ProductSKU(sku_code=code, item_name=code, brand=code, product=product, package_quantity=1000)
            for code in ("MILK", "ALT", "TEA")
        ]])
        session.flush()
        milk = ("MILK", "Milk pack", "Grocery", 20)
        alt = ("ALT", "Other milk", "Grocery", 31)
        _add_transaction(session, user, 1, 30, platform="Blinkit", essential=True, lines=[
            milk, (None, "Delivery fee", "Delivery Fee", 10),
        ])
        _add_transaction(session, user, 4, 40, platform="Zepto", essential=True, lines=[milk, milk])
        _add_transaction(session, user, 7, 20, platform="Swiggy Instamart", lines=[milk])
        _add_transaction(session, user, 5, 31, platform="INSTAMART", lines=[alt])
        _add_transaction(session, user, 8, 31, lines=[alt])
        _add_transaction(session, user, 9, 20, platform="Blinkit", lines=[("MILK", "Fee", "Delivery Fee", 20)])
        _add_transaction(session, user, 9, 220, platform="swiggy", slot="lunch")
        _add_transaction(session, user, 10, 130, platform="Zomato")
        _add_transaction(session, user, 10, 50, slot="LUNCH")
        _add_transaction(session, user, 10, 1000, platform="Swiggy", kind=TransactionType.INCOME)
        _add_transaction(session, user, 10, 300, platform="Blinkit", kind=TransactionType.INVESTMENT_CONTRIBUTION)
        _add_transaction(session, other, 10, 20, platform="Blinkit", lines=[milk])

    monkeypatch.setattr(settings, "demo_user_id", 17)
    monkeypatch.setattr(lifestyle, "today_in_bengaluru", lambda: TODAY)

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


def _totals(row):
    return (row["count"], Decimal(row["spending"]),
            Decimal(row["average_order_value"]) if row["average_order_value"] is not None else None)


def _purchase(code="MILK", day=10):
    return {
        "merchant": "Test grocery order", "platform": "Blinkit", "category": "Food & Groceries",
        "date": date(2026, 7, day).isoformat(), "amount": "40",
        "receipt_items": [
            {"sku_code": code, "item_name": "Linked item", "quantity": "2", "unit": "pack", "unit_price": "20"},
        ],
    }


async def test_lifestyle_uses_transaction_totals_and_keeps_delivery_segments_distinct(client, engine):
    response = await client.get("/api/lifestyle", params={"month": MONTH})
    assert response.status_code == 200, response.text
    data = response.json()
    delivery = data["delivery"]
    assert _totals(delivery["food_delivery"]) == (2, 350, 175)
    assert _totals(delivery["grocery_delivery"]) == (5, 141, Decimal("28.20"))
    assert _totals(delivery["total"]) == (7, 491, Decimal("70.14"))
    assert {row["label"]: _totals(row) for row in delivery["food_platforms"]} == {
        "Swiggy": (1, 220, 220), "Zomato": (1, 130, 130),
    }
    assert {row["label"]: _totals(row) for row in delivery["grocery_platforms"]} == {
        "Blinkit": (2, 50, 25), "Zepto": (1, 40, 40), "Instamart": (2, 51, Decimal("25.50")),
    }
    meals = {row["label"]: _totals(row) for row in data["meal_slots"]}
    assert meals["Lunch"] == (2, 270, 135)
    assert meals["Unspecified"] == (1, 130, 130)
    assert meals["Breakfast"] == (0, 0, None)
    with engine.connect() as connection:
        count, direct_total = connection.execute(text("""
            SELECT COUNT(*), SUM(amount) FROM transactions
            WHERE user_id=17 AND transaction_type='CONSUMPTION_EXPENSE'
        """)).one()
    assert sum(row["total"]["count"] for row in data["weekdays"]) == count
    assert sum(Decimal(row["total"]["spending"]) for row in data["weekdays"]) == direct_total
    assert sum(Decimal(row["spending_percent"]) for row in data["expense_split"]) == 100
    assert _totals(data["expense_split"][0]) == (2, 70, 35)
    for row in data["weekdays"]:
        assert sum(row[key]["count"] for key in ("food_delivery", "grocery_delivery", "other_expenses")) == row["total"]["count"]


async def test_existing_history_backfills_and_purchase_updates_prediction_before_post_returns(client, engine):
    first = (await client.get("/api/lifestyle", params={"month": MONTH})).json()
    assert [profile["sku_code"] for profile in first["cadence_profiles"]] == ["MILK"]
    profile = first["cadence_profiles"][0]
    assert profile["last_purchased_date"] == "2026-07-07"
    assert profile["next_predicted_due_date"] == "2026-07-10"
    assert profile["status"] == "due" and profile["progress_percent"] == 100
    response = await client.post("/api/transactions", json=_purchase())
    assert response.status_code == 201, response.text
    assert response.json()["receipt_items"][0]["sku_code"] == "MILK"
    with Session(engine) as session:
        updated = session.scalar(select(SKUCadenceProfile))
        assert updated.last_purchased_date == TODAY
        assert updated.next_predicted_due_date == date(2026, 7, 13)

    repeated = await client.post("/api/transactions", json=_purchase())
    assert repeated.status_code == 201
    filtered = (await client.get("/api/lifestyle", params={"month": "2000-01"})).json()
    assert _totals(filtered["delivery"]["total"]) == (0, 0, None)
    assert filtered["expense_split"][0]["spending_percent"] is None
    current = filtered["cadence_profiles"][0]
    assert current["status"] == "upcoming" and current["progress_percent"] == 0
    assert current["next_predicted_due_date"] == "2026-07-13"
    ledger = (await client.get("/api/transactions", params={"month": MONTH})).json()
    assert {"sku_code": "MILK", "item_name": "MILK"} in ledger["receipt_skus"]


async def test_third_distinct_purchase_creates_profile_without_visiting_lifestyle(client, engine):
    response = await client.post("/api/transactions", json=_purchase(code="ALT"))
    assert response.status_code == 201, response.text
    with Session(engine) as session:
        tracked = session.scalar(select(SKUCadenceProfile))
        assert tracked.sku_code == "ALT"
        assert tracked.median_interval_days == Decimal("2.50")
        assert tracked.next_predicted_due_date == date(2026, 7, 13)


async def test_past_prediction_is_overdue_without_sliding_the_estimated_date(client, monkeypatch):
    monkeypatch.setattr(lifestyle, "today_in_bengaluru", lambda: date(2026, 7, 12))
    result = (await client.get("/api/lifestyle", params={"start_date": "2026-07-01", "end_date": "2026-07-07"})).json()
    profile = result["cadence_profiles"][0]
    assert profile["status"] == "overdue"
    assert profile["next_predicted_due_date"] == "2026-07-10"
    assert profile["days_until_due"] == -2 and profile["progress_percent"] == 100
    assert _totals(result["delivery"]["grocery_delivery"]) == (4, 121, Decimal("30.25"))


async def test_profile_write_failure_rolls_back_receipt_and_transaction(client, engine):
    assert (await client.get("/api/lifestyle")).status_code == 200
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER abort_prediction BEFORE UPDATE ON sku_cadence_profiles
            BEGIN SELECT RAISE(ABORT, 'test profile failure'); END
        """)
    response = await client.post("/api/transactions", json=_purchase())
    assert response.status_code == 409
    with Session(engine) as session:
        assert session.scalar(select(Transaction).where(Transaction.merchant == "Test grocery order")) is None
        assert session.scalar(select(SKUCadenceProfile)).last_purchased_date == date(2026, 7, 7)
