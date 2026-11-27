from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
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
from app.models import BudgetAllocation, Transaction, User
from app.models.enums import TransactionType
from app.services import transaction_hooks
from app.services.demo_seed import seed_demo
from app.utils.dates import today_in_bengaluru

pytestmark = pytest.mark.anyio
REFERENCE = date(2026, 7, 16)
MONTH = "2026-06"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "expenses.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
async def client(engine, monkeypatch):
    seed_demo(engine, 17, REFERENCE)
    with Session(engine) as session, session.begin():
        other = User(id=18, name="Other User", city="Bengaluru", monthly_income=0, currency="INR")
        session.add(Transaction(
            user=other, date=date(2026, 6, 15), amount=50000, merchant="Private merchant", platform="Private platform",
            category="Private category", transaction_type=TransactionType.CONSUMPTION_EXPENSE,
        ))
    monkeypatch.setattr(settings, "demo_user_id", 17)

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


def paise(value):
    return int(Decimal(value) * 100)


def expense_payload(**kwargs):
    return {
        "merchant": "Test Receipt Shop", "platform": "Blinkit", "category": "Food & Groceries",
        "date": "2026-06-15", "amount": "42.51", "is_essential": True, "order_meal_slot": "Lunch", "notes": "Test cart",
        "receipt_items": [
            {"item_name": "Weighted groceries", "quantity": "0.505", "unit": "kg", "unit_price": "50.50"},
            {"item_name": "Delivery fee", "category": "Delivery Fee", "quantity": "1", "unit": "fee", "unit_price": "17.01"},
        ],
    } | kwargs


async def test_dashboard_totals_and_breakdowns_match_direct_database_calculations(client, engine):
    response = await client.get("/api/dashboard", params={"month": MONTH})
    assert response.status_code == 200, response.text
    result = response.json()
    with engine.connect() as connection:
        totals = dict(connection.execute(text("""
            SELECT transaction_type, SUM(CAST(ROUND(amount * 100) AS INTEGER))
            FROM transactions WHERE user_id = 17 AND date BETWEEN '2026-06-01' AND '2026-06-30'
            GROUP BY transaction_type
        """)).all())
        categories = dict(connection.execute(text("""
            SELECT category, SUM(CAST(ROUND(amount * 100) AS INTEGER))
            FROM transactions WHERE user_id = 17 AND date BETWEEN '2026-06-01' AND '2026-06-30'
              AND transaction_type = 'CONSUMPTION_EXPENSE' GROUP BY category
        """)).all())
        merchants = connection.execute(text("""
            SELECT merchant, SUM(CAST(ROUND(amount * 100) AS INTEGER)) AS amount
            FROM transactions WHERE user_id = 17 AND date BETWEEN '2026-06-01' AND '2026-06-30'
              AND transaction_type = 'CONSUMPTION_EXPENSE' GROUP BY merchant ORDER BY amount DESC, merchant LIMIT 5
        """)).all()

    income, consumed, invested = (totals[kind] for kind in ("INCOME", "CONSUMPTION_EXPENSE", "INVESTMENT_CONTRIBUTION"))
    assert paise(result["income"]) == income
    assert paise(result["consumption_expenses"]) == consumed
    assert paise(result["investment_contributions"]) == invested
    assert paise(result["unallocated_cash"]) == income - consumed - invested
    assert Decimal(result["savings_rate"]) == (Decimal(income - consumed) * 100 / income).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    assert {row["name"]: paise(row["amount"]) for row in result["category_spending"]} == categories
    assert [(row["name"], paise(row["amount"])) for row in result["top_merchants"]] == merchants
    for series in ("weekly_trend", "monthly_trend"):
        assert sum(paise(row["amount"]) for row in result[series]) == consumed
        assert result[series][0]["start_date"] == "2026-06-01"
        assert result[series][-1]["end_date"] == "2026-06-30"
    investment = next(row for row in result["remaining_allocations"] if row["category"] == "Savings & Investments")
    assert paise(investment["used_amount"]) == invested
    assert paise(investment["remaining_amount"]) == 0
    assert len(result["recent_transactions"]) == 5


async def test_partial_range_prorates_allocations_and_empty_month_has_no_rate(client):
    response = await client.get("/api/dashboard", params={"start_date": "2026-06-30", "end_date": "2026-07-01"})
    data = response.json()
    food = next(row for row in data["remaining_allocations"] if row["category"] == "Food & Groceries")
    assert food["allocated_amount"] == "787.10"
    assert len(data["monthly_trend"]) == 2
    empty = (await client.get("/api/dashboard", params={"month": "2000-01"})).json()
    assert paise(empty["income"]) == paise(empty["consumption_expenses"]) == 0
    assert empty["savings_rate"] is None
    assert empty["category_spending"] == empty["top_merchants"] == empty["recent_transactions"] == []
    assert all(paise(row["amount"]) == 0 for row in empty["weekly_trend"])


async def test_list_combines_filters_paginates_and_protects_other_users(client, engine):
    params = {"month": MONTH, "category": "food & groceries", "platform": "blinkit", "search": "BLINK", "page_size": 2}
    first = (await client.get("/api/transactions", params=params)).json()
    second = (await client.get("/api/transactions", params=params | {"page": 2})).json()
    assert first["total"] > 2 and first["total"] == second["total"]
    combined = first["items"] + second["items"]
    assert all(row["platform"] == "Blinkit" and row["has_receipt"] and row["user_id"] == 17 for row in combined)
    keys = [(row["date"], row["id"]) for row in combined]
    assert keys == sorted(set(keys), reverse=True)
    assert "Private platform" not in first["platforms"] and "Private category" not in first["categories"]
    assert "Emergency / Flexible Fund" in first["categories"]
    empty = (await client.get("/api/transactions", params={"search": "%"})).json()
    assert empty["items"] == [] and empty["total"] == 0
    one_day = (await client.get("/api/transactions", params={
        "start_date": "2026-06-15", "end_date": "2026-06-15",
    })).json()
    assert all(row["date"] == "2026-06-15" for row in one_day["items"])
    with Session(engine) as session:
        private_id = session.scalar(select(Transaction.id).where(Transaction.user_id == 18))
    assert (await client.get(f"/api/transactions/{private_id}")).status_code == 404


async def test_create_reconciles_receipts_refreshes_dashboard_and_dispatches_after_commit(client, engine, monkeypatch):
    events = []

    def check_committed(event, bind):
        with Session(engine) as session:
            row = session.get(Transaction, event.transaction_id)
            assert row.user_id == event.user_id and len(row.receipt_items) == 2
            events.append(event)

    monkeypatch.setattr(transaction_hooks, "recalculate_insights", check_committed)
    before = (await client.get("/api/dashboard", params={"month": MONTH})).json()
    response = await client.post("/api/transactions", json=expense_payload())
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["user_id"] == 17
    assert created["transaction_type"] == "CONSUMPTION_EXPENSE"
    assert created["receipt_items"][0]["category"] == "Food & Groceries"
    assert [paise(item["total_price"]) for item in created["receipt_items"]] == [2550, 1701]
    assert len(events) == 1
    assert (await client.get(f"/api/transactions/{created['id']}")).json() == created
    after = (await client.get("/api/dashboard", params={"month": MONTH})).json()
    assert paise(after["consumption_expenses"]) - paise(before["consumption_expenses"]) == 4251
    assert paise(before["unallocated_cash"]) - paise(after["unallocated_cash"]) == 4251


async def test_create_without_items_and_post_cors(client):
    origin = settings.cors_origins[0]
    preflight = await client.options("/api/transactions", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type",
    })
    assert preflight.status_code == 200
    response = await client.post("/api/transactions", json=expense_payload(amount="2", receipt_items=[]))
    assert response.status_code == 201
    assert response.json()["receipt_items"] == []


@pytest.mark.parametrize("update", [
    {"merchant": " "}, {"amount": "-1"}, {"amount": "42.5101"}, {"amount": "42.50"}, {"is_essential": "true"},
    {"transaction_type": "INCOME"}, {"user_id": 18}, {"receipt_items": [
        {"item_name": "a", "quantity": "0.0001", "unit_price": "1", "unit": "pack"},
    ]}, {"receipt_items": [
        {"item_name": "a", "quantity": "1", "unit_price": "42.51", "unit": "pack", "total_price": "40.00"},
    ]}, {"receipt_items": [
        {"item_name": "a", "quantity": "1", "unit_price": "42.51", "unit": "pack", "sku_code": "UNKNOWN"},
    ]},
])
async def test_invalid_writes_return_422_without_creating_rows(client, update):
    response = await client.post("/api/transactions", json=expense_payload(**update))
    assert response.status_code == 422, response.text
    result = await client.get("/api/transactions", params={"search": "Test Receipt Shop"})
    assert result.json()["total"] == 0


async def test_future_dates_and_bad_filters(client):
    future = today_in_bengaluru() + timedelta(days=1)
    assert (await client.post("/api/transactions", json=expense_payload(date=future.isoformat()))).status_code == 422
    for params in [
        {"month": "2026-13"}, {"month": "0000-01"}, {"start_date": "2026-05-01"},
        {"month": MONTH, "start_date": "2026-05-01", "end_date": "2026-05-02"},
        {"start_date": "2026-05-02", "end_date": "2026-05-01"}, {"page": 0}, {"page_size": 101},
    ]:
        assert (await client.get("/api/transactions", params=params)).status_code == 422


async def test_database_error_rolls_back_whole_receipt_and_skips_hooks(client, engine, monkeypatch):
    events = []
    monkeypatch.setattr(transaction_hooks, "recalculate_insights", lambda event, bind: events.append(event))
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER fail_second_line BEFORE INSERT ON receipt_items
            WHEN NEW.item_name = 'Reject this line'
            BEGIN SELECT RAISE(ABORT, 'test insert failure'); END
        """)
        before = connection.scalar(text("SELECT count(*) FROM receipt_items"))
    payload = expense_payload()
    payload["receipt_items"][-1]["item_name"] = "Reject this line"
    assert (await client.post("/api/transactions", json=payload)).status_code == 409
    assert (await client.get("/api/transactions", params={"search": "Test Receipt Shop"})).json()["total"] == 0
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM receipt_items")) == before
    assert events == []
