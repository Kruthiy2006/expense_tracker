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
from app.models import AIInsight, BudgetAllocation, Product, ProductSKU, ReceiptItem, SKUCatalogPrice, Transaction, User
from app.models.enums import BudgetCategory, ProductUnit, TransactionType
from app.services import insights
from app.services.insight_rules import (
    ALTERNATIVE_SKU, CATEGORY_UTILISATION, FOOD_DELIVERY_SURGE, GROCERY_BUNDLING, WEEKLY_ORDERING,
)

pytestmark = pytest.mark.anyio
TODAY = date(2026, 11, 27)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "insights.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


def _row(user, day, amount, *, category=BudgetCategory.FOOD, platform=None, items=None):
    return Transaction(
        user=user, date=day, category=category, amount=amount, merchant=platform or "Demo merchant",
        platform=platform, transaction_type=TransactionType.CONSUMPTION_EXPENSE, receipt_items=items or [],
    )


def _grocery(user, day, sku, include_fee=True):
    items = [ReceiptItem(
        sku=sku, item_name=sku.item_name, category=BudgetCategory.FOOD, quantity=1, unit="pack",
        unit_price=60, total_price=60,
    )]
    fee = 25 if include_fee else 0
    if fee:
        items.append(ReceiptItem(
            item_name="Delivery fee", category="Delivery Fee", quantity=1, unit="fee", unit_price=fee, total_price=fee,
        ))
    return _row(user, TODAY.replace(day=day), 60 + fee, platform="Blinkit", items=items)


@pytest.fixture
async def client(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        user = User(id=17, name="Demo Insights", city="Bengaluru", currency="INR", monthly_income=100000)
        other = User(id=18, name="Other User", city="Bengaluru", currency="INR", monthly_income=100000)
        milk = Product(comparison_key="milk", name="Milk", base_unit=ProductUnit.MILLILITER)
        eggs = Product(comparison_key="eggs", name="Eggs", base_unit=ProductUnit.EACH)
        original = ProductSKU(sku_code="MILK-L", item_name="Milk 1L", brand="Regular", package_quantity=1000, product=milk)
        alt = ProductSKU(sku_code="MILK-S", item_name="Milk 500 ml", brand="Alt", package_quantity=500, product=milk)
        egg = ProductSKU(sku_code="EGGS", item_name="Eggs 12", brand="Regular", package_quantity=12, product=eggs)
        session.add_all([
            user, other,
            BudgetAllocation(user=user, category=BudgetCategory.FOOD, allocated_amount=9000),
            BudgetAllocation(user=user, category=BudgetCategory.TRANSPORT, allocated_amount=1000),
            _row(user, date(2026, 10, 20), 1000, platform="Zomato"),
            _row(user, date(2026, 10, 29), 8000, platform="Swiggy"),
            _row(user, TODAY.replace(day=24), 800, category=BudgetCategory.TRANSPORT),
            _row(other, TODAY, 100000, platform="Swiggy"),
        ])
        session.add_all([_row(user, TODAY.replace(day=day), 600, platform="Swiggy") for day in (23, 24, 25)])
        for left, right in [(4, 5), (11, 12), (18, 19)]:
            session.add(_grocery(user, left, original))
            session.add(_grocery(user, right, egg))
        session.add(_grocery(user, 21, original, include_fee=False))
        for sku, price, fee in [(original, 76, 25), (alt, 40, 10), (egg, 58, 20)]:
            session.add(SKUCatalogPrice(
                sku=sku, platform="Blinkit", item_name=sku.item_name, brand=sku.brand,
                unit="pack", price=price, delivery_fee=fee, in_stock=True, currency="INR",
            ))
        session.add(SKUCatalogPrice(
            sku=alt, platform="Zepto", item_name=alt.item_name, brand=alt.brand,
            unit="pack", price=1, delivery_fee=0, in_stock=False, currency="INR",
        ))

    monkeypatch.setattr(settings, "demo_user_id", 17)
    monkeypatch.setattr(insights, "today_in_bengaluru", lambda: TODAY)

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


async def _feed(client):
    result = await client.get("/api/insights")
    assert result.status_code == 200, result.text
    return result.json()


def _insight(feed, kind, state="active"):
    return next(row for row in feed[state] if row["insight_type"] == kind)


async def test_all_rules_use_live_evidence_and_delivery_costs(client):
    feed = await _feed(client)
    assert {row["insight_type"] for row in feed["active"]} == {
        FOOD_DELIVERY_SURGE, WEEKLY_ORDERING, CATEGORY_UTILISATION, GROCERY_BUNDLING, ALTERNATIVE_SKU,
    }
    surge = _insight(feed, FOOD_DELIVERY_SURGE)
    assert surge["severity"] == "high"
    assert "80.0%" in surge["description"]
    assert "INR 1800.00" in surge["calculation"] and "INR 1000.00" in surge["calculation"]
    assert "2026-10-27" in surge["calculation"]
    cap = _insight(feed, WEEKLY_ORDERING)
    assert cap["action"] == {"type": "set_weekly_food_delivery_cap", "amount": "1500.00"}
    assert "3 food delivery orders" in cap["description"]
    assert "80.00%" in _insight(feed, CATEGORY_UTILISATION)["calculation"]
    assert Decimal(_insight(feed, GROCERY_BUNDLING)["potential_savings"]) == 25
    equivalent = _insight(feed, ALTERNATIVE_SKU)
    assert Decimal(equivalent["potential_savings"]) == 11
    assert "for 2 pack(s)" in equivalent["calculation"] and "Blinkit" in equivalent["calculation"]
    assert feed["counts"] == {"active": 5, "resolved": 0, "info": 3, "warning": 1, "high": 1}
    limited = (await client.get("/api/insights?limit=2")).json()
    assert len(limited["active"]) == 2 and limited["counts"] == feed["counts"]


async def test_zero_baseline_reports_recorded_change_without_percentage(client, engine):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM transactions WHERE user_id=17 AND date='2026-10-20'"))
    insight = _insight(await _feed(client), FOOD_DELIVERY_SURGE)
    assert insight["severity"] == "info" and "%" not in insight["description"]
    assert "zero baseline" in insight["calculation"]
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM transactions WHERE user_id=17 AND date >= '2026-11-23' AND platform='Swiggy'"))
    result = await _feed(client)
    assert not any(row["insight_type"] == FOOD_DELIVERY_SURGE for row in result["active"])
    assert _insight(result, FOOD_DELIVERY_SURGE, "resolved")["status"] == "resolved"


async def test_deduplication_and_dismissal_survive_reconciliation(client, engine):
    first, second = await asyncio.gather(_feed(client), _feed(client))
    assert [row["id"] for row in first["active"]] == [row["id"] for row in second["active"]]
    target = _insight(first, GROCERY_BUNDLING)
    with Session(engine) as session:
        existing = session.get(AIInsight, target["id"])
        session.add(AIInsight(
            user_id=17, condition_key=existing.condition_key, title="Duplicate", description="Duplicate",
            severity="info", insight_type=GROCERY_BUNDLING,
        ))
        with pytest.raises(IntegrityError):
            session.flush()
    url = f"/api/insights/{target['id']}/dismiss"
    assert (await client.post(url)).json()["status"] == "dismissed"
    assert (await client.post(url)).json()["status"] == "dismissed"
    feed = await _feed(client)
    assert all(row["id"] != target["id"] for row in feed["active"])
    assert _insight(feed, GROCERY_BUNDLING, "resolved")["id"] == target["id"]


async def test_apply_requires_confirmation_valid_payload_and_current_budget_support(client, engine, monkeypatch):
    feed = await _feed(client)
    weekly = _insight(feed, WEEKLY_ORDERING)
    url = f"/api/insights/{weekly['id']}/apply"
    proposed = {"confirm": True, "amount": "1500.00"}
    assert (await client.post(url, json=proposed | {"confirm": False})).status_code == 422
    assert (await client.post(url, json=proposed | {"amount": "1550"})).status_code == 409
    other = _insight(feed, ALTERNATIVE_SKU)
    assert (await client.post(f"/api/insights/{other['id']}/apply", json=proposed)).status_code == 422
    with Session(engine) as session, session.begin():
        session.get(AIInsight, weekly["id"]).action_payload_json = {"type": "unsupported", "argument": "untrusted"}
    assert (await client.post(url, json=proposed)).status_code == 422
    assert (await client.get("/api/budget")).json()["weekly_food_delivery"]["cap_amount"] is None
    await _feed(client)  # Restore the validated rule-generated action.
    with engine.begin() as connection:
        connection.execute(text("UPDATE budget_allocations SET allocated_amount=1000 WHERE category='Food & Groceries'"))
    assert (await client.post(url, json=proposed)).status_code == 409
    updated = _insight(await _feed(client), WEEKLY_ORDERING)
    assert updated["id"] == weekly["id"] and updated["action"]["amount"] == "230.76"
    result = await client.post(url, json={"confirm": True, "amount": updated["action"]["amount"]})
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "applied"
    assert (await client.post(url, json={"confirm": True, "amount": "230.76"})).json()["status"] == "applied"
    budget = (await client.get("/api/budget")).json()
    assert budget["weekly_food_delivery"]["cap_amount"] == "230.76"
    assert _insight(await _feed(client), WEEKLY_ORDERING, "resolved")["status"] == "applied"
    monkeypatch.setattr(settings, "demo_user_id", 18)
    assert (await client.post(url, json=proposed)).status_code == 404


async def test_new_expense_refreshes_existing_rule_after_commit(client, engine):
    old = _insight(await _feed(client), CATEGORY_UTILISATION)
    response = await client.post("/api/transactions", json={
        "date": TODAY.isoformat(), "merchant": "Test fare", "category": "Transport", "amount": "300",
    })
    assert response.status_code == 201, response.text
    with Session(engine) as session:
        stored = session.get(AIInsight, old["id"])
        assert stored.severity == "high"
        assert "INR 1100.00" in stored.description
        assert session.scalar(select(func.count()).select_from(AIInsight).where(
            AIInsight.user_id == 17, AIInsight.insight_type == CATEGORY_UTILISATION,
        )) == 1
    assert (await client.put("/api/budget", json={
        "allocations": [{"category": "Transport", "allocated_amount": "2000"}],
    })).status_code == 200
    assert _insight(await _feed(client), CATEGORY_UTILISATION, "resolved")["status"] == "resolved"


async def test_cart_approval_refreshes_purchased_sku_insight_and_food_utilisation(client, engine):
    before = _insight(await _feed(client), ALTERNATIVE_SKU)
    draft_response = await client.post("/api/smart-cart/draft")
    assert draft_response.status_code == 200, draft_response.text
    overview = draft_response.json()
    cart = overview["cart"]
    preferred = [{
        "sku_code": row["sku_code"], "quantity": 1, "is_included": row["sku_code"] == "MILK-L",
        "preferred_sku_code": "MILK-S" if row["sku_code"] == "MILK-L" else None,
    } for row in cart["items"]]
    assert any(row["is_included"] for row in preferred)
    saved = await client.put(f"/api/smart-cart/{cart['id']}", json={"items": preferred, "selected_platform": "Blinkit"})
    assert saved.status_code == 200, saved.text
    token = saved.json()["cart"]["quote_token"]
    assert token
    with engine.begin() as connection:
        allocation = overview["grocery_budget"]["used_amount"]
        connection.execute(text("""
            UPDATE budget_allocations SET allocated_amount=:amount WHERE user_id=17 AND category='Food & Groceries'
        """), {"amount": allocation})
    approval = await client.post("/api/smart-cart/approve", json={"cart_id": cart["id"], "confirm": True, "quote_token": token})
    assert approval.status_code == 200, approval.text
    with Session(engine) as session:
        assert session.get(AIInsight, before["id"]).resolved_at is not None
        warnings = session.scalars(select(AIInsight).where(
            AIInsight.insight_type == CATEGORY_UTILISATION, AIInsight.severity == "high",
        )).all()
        assert any(row.title == "Food & Groceries is over budget" for row in warnings)


async def test_shopping_rules_require_recorded_fees_and_available_alternative(client, engine):
    first = await _feed(client)
    bundle = _insight(first, GROCERY_BUNDLING)
    substitute = _insight(first, ALTERNATIVE_SKU)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM receipt_items WHERE category='Delivery Fee'"))
        connection.execute(text("UPDATE sku_catalog_prices SET in_stock=0 WHERE sku_code='MILK-S'"))
    updated = await _feed(client)
    assert _insight(updated, GROCERY_BUNDLING, "resolved")["id"] == bundle["id"]
    assert _insight(updated, ALTERNATIVE_SKU, "resolved")["id"] == substitute["id"]


async def test_zero_historical_spending_returns_empty_feed(client, engine, monkeypatch):
    with Session(engine) as session, session.begin():
        fresh = User(id=19, name="Empty History", city="Bengaluru", currency="INR", monthly_income=50000)
        session.add_all([
            fresh,
            BudgetAllocation(user=fresh, category=BudgetCategory.FOOD, allocated_amount=10000),
        ])
    monkeypatch.setattr(settings, "demo_user_id", 19)
    feed = await _feed(client)
    assert feed["active"] == [] and feed["resolved"] == []
    assert feed["counts"] == {"active": 0, "resolved": 0, "info": 0, "warning": 0, "high": 0}


async def test_severity_ordering_thresholds_and_configurable_cap(client, engine, monkeypatch):
    feed = await _feed(client)
    severities = [row["severity"] for row in feed["active"]]
    rank = {"high": 0, "warning": 1, "info": 2}
    assert [rank[level] for level in severities] == sorted(rank[level] for level in severities)
    top_two = (await client.get("/api/insights?limit=2")).json()
    assert [row["severity"] for row in top_two["active"]] == ["high", "warning"]

    # Lower configurable suggested cap applies when budget supports it.
    monkeypatch.setattr(settings, "weekly_food_delivery_cap_suggestion", Decimal("1200.00"))
    weekly = _insight(await _feed(client), WEEKLY_ORDERING)
    assert weekly["severity"] == "info"
    assert weekly["action"] == {"type": "set_weekly_food_delivery_cap", "amount": "1200.00"}

    # Reaching 5 weekly orders escalates weekly frequency severity to warning; 100% category utilisation says reached.
    with Session(engine) as session, session.begin():
        user = session.get(User, 17)
        session.add_all([
            _row(user, TODAY.replace(day=26), 200, platform="Zomato"),
            _row(user, TODAY.replace(day=27), 200, platform="Swiggy"),
            _row(user, TODAY.replace(day=26), 200, category=BudgetCategory.TRANSPORT),
            _row(user, TODAY.replace(day=26), 500, category=BudgetCategory.PERSONAL),
        ])
    escalated = await _feed(client)
    assert _insight(escalated, WEEKLY_ORDERING)["severity"] == "warning"
    categories = {row["title"]: row for row in escalated["active"] if row["insight_type"] == CATEGORY_UTILISATION}
    assert categories["Transport has reached its allocation"]["severity"] == "warning"
    assert categories[f"{BudgetCategory.PERSONAL} is over budget"]["severity"] == "high"
    assert "allocation is zero" in categories[f"{BudgetCategory.PERSONAL} is over budget"]["calculation"]

    # Food delivery surge between 20% and 50% produces warning; below 20% produces no surge insight.
    with engine.begin() as connection:
        connection.execute(text("UPDATE transactions SET amount=1750 WHERE user_id=17 AND date='2026-10-20'"))
    warning_surge = _insight(await _feed(client), FOOD_DELIVERY_SURGE)
    assert warning_surge["severity"] == "warning"
    with engine.begin() as connection:
        connection.execute(text("UPDATE transactions SET amount=2100 WHERE user_id=17 AND date='2026-10-20'"))
    below_threshold = await _feed(client)
    assert not any(row["insight_type"] == FOOD_DELIVERY_SURGE for row in below_threshold["active"])
    assert _insight(below_threshold, FOOD_DELIVERY_SURGE, "resolved")["status"] == "resolved"


async def test_dismissed_and_applied_state_guards_and_overallocated_budget(client, engine):
    feed = await _feed(client)
    weekly = _insight(feed, WEEKLY_ORDERING)
    assert (await client.post(f"/api/insights/{weekly['id']}/dismiss")).json()["status"] == "dismissed"
    assert (await client.post(
        f"/api/insights/{weekly['id']}/apply", json={"confirm": True, "amount": weekly["action"]["amount"]},
    )).status_code == 409

    # Overallocated budget does not suggest a weekly cap.
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET monthly_income=5000 WHERE id=17"))
        connection.execute(text("UPDATE ai_insights SET is_dismissed=0, resolved_at=NULL WHERE id=:id"), {"id": weekly["id"]})
    over = await _feed(client)
    assert not any(row["insight_type"] == WEEKLY_ORDERING for row in over["active"])

    # Restoring income reactivates suggestion; once applied, it cannot be dismissed.
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET monthly_income=100000 WHERE id=17"))
    restored = _insight(await _feed(client), WEEKLY_ORDERING)
    assert (await client.post(
        f"/api/insights/{restored['id']}/apply", json={"confirm": True, "amount": restored["action"]["amount"]},
    )).json()["status"] == "applied"
    assert (await client.post(f"/api/insights/{restored['id']}/dismiss")).status_code == 409


def test_migration_0003_roundtrip_preserves_existing_insights(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "roundtrip.db")))
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0002")
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO users (id, name, city, monthly_income, currency) "
                "VALUES (1, 'Migration User', 'Bengaluru', 100000, 'INR')"
            ))
            connection.execute(text(
                "INSERT INTO ai_insights (user_id, insight_type, severity, title, description) "
                "VALUES (1, 'manual', 'info', 'Existing', 'Persisted row')"
            ))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            command.downgrade(config, "0002")
            command.upgrade(config, "head")
        with Session(engine) as session:
            row = session.scalar(select(AIInsight))
            assert row is not None and row.title == "Existing" and row.condition_key is None
    finally:
        engine.dispose()
