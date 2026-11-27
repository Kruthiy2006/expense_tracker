from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.api.routes import budget as budget_route
from app.config.database import create_database_engine, get_db
from app.config.settings import settings
from app.main import app
from app.models import BudgetAllocation, Transaction, User
from app.models.enums import BudgetCategory, TransactionType
from app.services.demo_seed_data import BUDGETS

pytestmark = pytest.mark.anyio
TODAY = date(2026, 11, 27)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "budget.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


def _expense(session, user, day, category, amount, *, essential=False, platform=None,
             kind=TransactionType.CONSUMPTION_EXPENSE):
    session.add(Transaction(
        user=user, date=day, category=category, amount=amount, merchant=platform or "Demo merchant",
        is_essential=essential, platform=platform, transaction_type=kind,
    ))


@pytest.fixture
async def client(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        user = User(id=17, name="Budget Test", city="Bengaluru", monthly_income=100000, currency="INR")
        another = User(id=18, name="Another Test", city="Bengaluru", monthly_income=80000, currency="INR")
        session.add_all([
            user, another, *(BudgetAllocation(user=user, category=category, allocated_amount=amount) for category, amount in BUDGETS),
        ])
        _expense(session, user, date(2026, 6, 16), BudgetCategory.RENT, 95000)
        for month, rent in [(7, 22000), (8, 20000), (9, 20000), (10, 28000)]:
            for category, amount, essential in [
                (BudgetCategory.RENT, rent, False), (BudgetCategory.BILLS, 4000, False),
                (BudgetCategory.FOOD, 8000, True), (BudgetCategory.FOOD, month * 500, False),
                (BudgetCategory.PERSONAL, 3500, False), (BudgetCategory.TRANSPORT, 1500, True),
            ]:
                _expense(session, user, date(2026, month, 1), category, amount, essential=essential)
            _expense(session, user, date(2026, month, 15), BudgetCategory.SAVINGS, 15000,
                     kind=TransactionType.INVESTMENT_CONTRIBUTION)
        _expense(session, user, date(2026, 11, 1), BudgetCategory.RENT, 50000)
        _expense(session, user, date(2026, 11, 22), BudgetCategory.FOOD, 600, platform="Swiggy")
        _expense(session, user, date(2026, 11, 23), BudgetCategory.FOOD, 320, platform=" swiggy ")
        _expense(session, user, date(2026, 11, 27), BudgetCategory.FOOD, 280, platform="Zomato")
        _expense(session, user, date(2026, 11, 26), BudgetCategory.FOOD, 800, platform="Swiggy Instamart")
        _expense(session, user, date(2026, 11, 26), BudgetCategory.FOOD, 50000, platform="Swiggy",
                 kind=TransactionType.INCOME)
        _expense(session, another, date(2026, 11, 23), BudgetCategory.FOOD, 400, platform="Swiggy")

    monkeypatch.setattr(settings, "demo_user_id", 17)
    monkeypatch.setattr(budget_route, "today_in_bengaluru", lambda: TODAY)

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


def _category(result, category):
    return next(row for row in result["categories"] if row["category"] == category)


def _proposal(result, category):
    return next(row for row in result["allocations"] if row["category"] == category)


def _manual(result, category, value, **fields):
    return {"revision": result["revision"], "allocations": [{"category": category, "allocated_amount": value}]} | fields


async def test_balanced_budget_uses_seeded_amounts_and_matches_dashboard(client):
    response = await client.get("/api/budget")
    assert response.status_code == 200, response.text
    plan = response.json()
    assert Decimal(plan["monthly_income"]) == Decimal(plan["total_allocated"]) == 100000
    assert Decimal(plan["unallocated_amount"]) == 0
    assert plan["is_overallocated"] is False
    assert [(row["category"], Decimal(row["allocated_amount"])) for row in plan["categories"]] == list(BUDGETS)
    rent = _category(plan, BudgetCategory.RENT)
    assert Decimal(rent["utilisation_percent"]) == 250 and rent["is_overspent"]
    assert Decimal(rent["remaining_amount"]) == -30000
    assert Decimal(_category(plan, BudgetCategory.FOOD)["used_amount"]) == 2000
    history = (await client.get("/api/budget?month=2026-10")).json()
    assert Decimal(_category(history, BudgetCategory.SAVINGS)["used_amount"]) == 15000
    assert history["weekly_food_delivery"] == plan["weekly_food_delivery"]
    dash = (await client.get("/api/dashboard?month=2026-11")).json()
    for allocation in dash["remaining_allocations"]:
        row = _category(plan, allocation["category"])
        assert all(Decimal(row[field]) == Decimal(allocation[field]) for field in [
            "allocated_amount", "used_amount", "remaining_amount",
        ])


async def test_overallocation_validation_leaves_saved_budget_intact(client):
    original = (await client.get("/api/budget")).json()
    edits = _manual(original, BudgetCategory.RENT, "21000", weekly_food_delivery_cap="500")
    preview = await client.put("/api/budget", json=edits | {"mode": "validate"})
    assert preview.status_code == 200
    assert preview.json()["is_overallocated"] is True
    assert Decimal(preview.json()["unallocated_amount"]) == -1000
    rejected = await client.put("/api/budget", json=edits)
    assert rejected.status_code == 422 and "exceed monthly income" in rejected.json()["detail"]
    assert (await client.get("/api/budget")).json() == original

    for bad in ("-1", "20.001", "1000000000000"):
        assert (await client.put("/api/budget", json=_manual(original, BudgetCategory.RENT, bad))).status_code == 422
    duplicate = edits | {"allocations": edits["allocations"] * 2}
    assert (await client.put("/api/budget", json=duplicate)).status_code == 422
    assert (await client.get("/api/budget?month=0000-01")).status_code == 422


async def test_weekly_food_delivery_cap_uses_monday_to_sunday_and_excludes_groceries(client, engine, monkeypatch):
    saved = await client.put("/api/budget", json={"weekly_food_delivery_cap": "500"})
    assert saved.status_code == 200, saved.text
    week = saved.json()["weekly_food_delivery"]
    assert (week["start_date"], week["end_date"]) == ("2026-11-23", "2026-11-29")
    assert Decimal(week["spent_amount"]) == 600
    assert Decimal(week["remaining_amount"]) == -100
    assert week["is_exceeded"] and Decimal(week["utilisation_percent"]) == 120
    with Session(engine) as session, session.begin():
        user = session.get(User, 17)
        _expense(session, user, date(2026, 11, 29), BudgetCategory.FOOD, "177.20", platform="Zomato")
        _expense(session, user, date(2026, 11, 30), BudgetCategory.FOOD, 190, platform="Swiggy")
    monkeypatch.setattr(budget_route, "today_in_bengaluru", lambda: date(2026, 11, 29))
    sunday = (await client.get("/api/budget")).json()["weekly_food_delivery"]
    assert Decimal(sunday["spent_amount"]) == Decimal("777.20")
    monkeypatch.setattr(budget_route, "today_in_bengaluru", lambda: date(2026, 11, 30))
    monday = (await client.get("/api/budget")).json()["weekly_food_delivery"]
    assert (monday["start_date"], monday["end_date"]) == ("2026-11-30", "2026-12-06")
    assert Decimal(monday["spent_amount"]) == 190 and not monday["is_exceeded"]
    cleared = (await client.put("/api/budget", json={"weekly_food_delivery_cap": None})).json()
    assert cleared["weekly_food_delivery"]["remaining_amount"] is None


async def test_changed_rent_preview_preserves_goals_and_requires_confirmation(client):
    original = (await client.get("/api/budget")).json()
    preview = (await client.post("/api/budget/auto-calibrate")).json()
    assert preview["status"] == "ready" and preview["history_count"] == 3
    assert preview["months_used"] == ["2026-08", "2026-09", "2026-10"]
    rent = _proposal(preview, BudgetCategory.RENT)
    assert Decimal(rent["median_spending"]) == 20000
    assert Decimal(rent["recommended_amount"]) == 28000
    assert Decimal(_proposal(preview, BudgetCategory.SAVINGS)["recommended_amount"]) == 30000
    assert Decimal(_proposal(preview, BudgetCategory.EMERGENCY)["recommended_amount"]) == 20000
    assert Decimal(preview["recommended_total"]) <= 100000
    assert (await client.get("/api/budget")).json() == original
    apply = {"mode": "apply_recommendation", "preview_token": preview["preview_token"], "confirm": True}
    assert (await client.put("/api/budget", json=apply | {"confirm": False})).status_code == 422
    result = await client.put("/api/budget", json=apply)
    assert result.status_code == 200, result.text
    applied = result.json()
    assert applied["revision"] != original["revision"]
    assert Decimal(_category(applied, BudgetCategory.RENT)["auto_calibrated_amount"]) == 28000
    assert (await client.get("/api/budget")).json() == applied


async def test_insufficient_history_skips_a_partial_first_month_and_uses_no_proposal(client, engine):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "DELETE FROM transactions WHERE user_id=17 AND date < '2026-10-01'",
        )
        connection.exec_driver_sql(
            "UPDATE transactions SET date='2026-10-02' WHERE user_id=17 AND date='2026-10-01'",
        )
    insufficient = (await client.post("/api/budget/auto-calibrate")).json()
    assert insufficient["status"] == "insufficient_history" and insufficient["history_count"] == 0
    assert insufficient["recommended_total"] is None and insufficient["preview_token"] is None
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE transactions SET date='2026-10-01' WHERE user_id=17 AND date='2026-10-02' AND category='Rent / PG'",
        )
    one_month = (await client.post("/api/budget/auto-calibrate")).json()
    assert one_month["history_count"] == 1 and one_month["months_used"] == ["2026-10"]
    assert one_month["status"] == "insufficient_history" and one_month["preview_token"] is None


async def test_essential_obligations_can_make_plan_infeasible_or_reduce_goals(client, engine):
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET monthly_income=60000 WHERE id=17"))
    reduced = (await client.post("/api/budget/auto-calibrate")).json()
    assert reduced["status"] == "ready" and reduced["warnings"]
    assert Decimal(reduced["recommended_total"]) == 60000
    assert Decimal(_proposal(reduced, BudgetCategory.RENT)["recommended_amount"]) == 28000
    assert Decimal(_proposal(reduced, BudgetCategory.SAVINGS)["recommended_amount"]) < 30000
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET monthly_income=30000 WHERE id=17"))
    infeasible = (await client.post("/api/budget/auto-calibrate")).json()
    assert infeasible["status"] == "infeasible" and infeasible["recommended_total"] is None
    assert Decimal(infeasible["essential_obligations"]) > 30000
    assert "essential obligations exceed" in infeasible["warnings"][0]
    assert infeasible["preview_token"] is None
    assert all(row["recommended_amount"] is None for row in infeasible["allocations"])


async def test_saving_edits_invalidates_stale_preview_and_manages_manual_revision(client):
    original = (await client.get("/api/budget")).json()
    preview = (await client.post("/api/budget/auto-calibrate")).json()
    change = _manual(original, BudgetCategory.FOOD, "11000", weekly_food_delivery_cap="2000")
    applied = await client.put("/api/budget", json=change)
    assert applied.status_code == 200, applied.text
    assert Decimal(applied.json()["unallocated_amount"]) == 1000
    assert (await client.put("/api/budget", json=change)).status_code == 409
    assert (await client.put("/api/budget", json={
        "mode": "apply_recommendation", "confirm": True, "preview_token": preview["preview_token"],
    })).status_code == 409
    assert (await client.get("/api/budget")).json() == applied.json()


async def test_essential_expenses_outside_configured_categories_reserve_income(client, engine):
    with Session(engine) as session, session.begin():
        user = session.get(User, 17)
        for month in (8, 9, 10):
            _expense(session, user, date(2026, month, 15), "Health", 5000, essential=True)
    preview = (await client.post("/api/budget/auto-calibrate")).json()
    assert preview["status"] == "ready"
    assert Decimal(preview["essential_obligations"]) == 46500
    assert Decimal(preview["unallocated_amount"]) >= 5000
    assert any("outside the seven budget categories" in warning for warning in preview["warnings"])
