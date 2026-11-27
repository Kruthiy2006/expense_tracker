from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.config.database import create_database_engine, get_db
from app.config.settings import settings
from app.main import app
from app.models import (
    BudgetAllocation, Product, ProductSKU, ReceiptItem, SKUCatalogPrice, SmartCartOrder, Transaction, User,
)
from app.models.enums import BudgetCategory, ProductUnit, TransactionType
from app.schemas.assistant import AssistantChatRequest, AssistantChatResponse, AssistantPeriod
from app.services import assistant, budget, cadence, dashboard, lifestyle, smart_cart
from app.services.demo_user import DemoUserScope

pytestmark = pytest.mark.anyio
TODAY = date(2026, 11, 27)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / "assistant.db")))
    with engine.connect() as connection:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield engine
    engine.dispose()


def _tx(user, day, amount, *, category=BudgetCategory.FOOD, platform=None, kind=TransactionType.CONSUMPTION_EXPENSE, items=None):
    return Transaction(
        user=user, date=day, category=category, amount=Decimal(str(amount)), merchant=platform or f"{category} merchant",
        platform=platform, transaction_type=kind, receipt_items=items or [],
    )


def _grocery(user, day, sku, price=76):
    return _tx(
        user, day, price, category=BudgetCategory.FOOD, platform="Blinkit",
        items=[ReceiptItem(
            sku=sku, item_name=sku.item_name, brand=sku.brand, category=BudgetCategory.FOOD,
            quantity=1, unit="pack", unit_price=Decimal(str(price)), total_price=Decimal(str(price)),
        )],
    )


@pytest.fixture
async def client(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        user = User(id=31, name="Assistant Demo", city="Bengaluru", currency="INR", monthly_income=Decimal("100000.00"))
        other = User(id=32, name="Other User", city="Bengaluru", currency="INR", monthly_income=Decimal("500000.00"))
        empty_user = User(id=33, name="Empty History", city="Bengaluru", currency="INR", monthly_income=Decimal("60000.00"))

        milk = Product(comparison_key="milk", name="Milk", base_unit=ProductUnit.MILLILITER)
        eggs = Product(comparison_key="eggs", name="Eggs", base_unit=ProductUnit.EACH)
        milk_sku = ProductSKU(sku_code="MILK-1L", item_name="Nandini Milk 1L", brand="Nandini", package_quantity=1000, product=milk)
        eggs_sku = ProductSKU(sku_code="EGGS-12", item_name="Farm Fresh Eggs 12pc", brand="Farm Fresh", package_quantity=12, product=eggs)

        session.add_all([
            user, other, empty_user, milk, eggs, milk_sku, eggs_sku,
            BudgetAllocation(user=user, category=BudgetCategory.RENT, allocated_amount=20000),
            BudgetAllocation(user=user, category=BudgetCategory.FOOD, allocated_amount=5000, weekly_cap_amount=1500),
            BudgetAllocation(user=user, category=BudgetCategory.TRANSPORT, allocated_amount=3000),
            BudgetAllocation(user=user, category=BudgetCategory.BILLS, allocated_amount=4000),
            BudgetAllocation(user=user, category=BudgetCategory.PERSONAL, allocated_amount=6000),
            BudgetAllocation(user=user, category=BudgetCategory.SAVINGS, allocated_amount=30000),
            BudgetAllocation(user=user, category=BudgetCategory.EMERGENCY, allocated_amount=10000),
            BudgetAllocation(user=empty_user, category=BudgetCategory.FOOD, allocated_amount=8000),

            # November 2026 transactions for user 31
            _tx(user, date(2026, 11, 1), 100000, category="Salary", kind=TransactionType.INCOME),
            _tx(user, date(2026, 11, 2), 20000, category=BudgetCategory.RENT),
            _tx(user, date(2026, 11, 5), 30000, category=BudgetCategory.SAVINGS, kind=TransactionType.INVESTMENT_CONTRIBUTION),
            _tx(user, date(2026, 11, 10), 2500, category=BudgetCategory.BILLS),  # 1500 remaining in Bills commitment
            _tx(user, date(2026, 11, 12), 1800, category=BudgetCategory.TRANSPORT, platform="Uber"),
            _tx(user, date(2026, 11, 15), 2400, category=BudgetCategory.FOOD, platform="Swiggy"),
            _tx(user, date(2026, 11, 24), 1000, category=BudgetCategory.FOOD, platform="Swiggy"),
            _tx(user, date(2026, 11, 26), 900, category=BudgetCategory.FOOD, platform="Zomato"),  # Week spend 1900 > 1500 cap
            _tx(user, date(2026, 11, 18), 4000, category=BudgetCategory.PERSONAL),

            # Grocery cadence: Milk every 3 days (last 2026-11-25 -> due 2026-11-28),
            # Eggs every 7 days across 5 dates (high confidence >= 0.40, overdue 2026-11-25)
            _grocery(user, date(2026, 11, 16), milk_sku, 100),
            _grocery(user, date(2026, 11, 19), milk_sku, 100),
            _grocery(user, date(2026, 11, 22), milk_sku, 100),
            _grocery(user, date(2026, 11, 25), milk_sku, 100),
            _grocery(user, date(2026, 10, 21), eggs_sku, 200),
            _grocery(user, date(2026, 10, 28), eggs_sku, 200),
            _grocery(user, date(2026, 11, 4), eggs_sku, 200),
            _grocery(user, date(2026, 11, 11), eggs_sku, 200),
            _grocery(user, date(2026, 11, 18), eggs_sku, 200),

            # October 2026 transactions to verify period extraction
            _tx(user, date(2026, 10, 10), 1250, category=BudgetCategory.TRANSPORT, platform="Namma Metro"),
            _tx(user, date(2026, 10, 14), 750, category=BudgetCategory.FOOD, platform="Zomato"),

            # Other user's data that must never leak
            _tx(other, TODAY, 999999, category=BudgetCategory.FOOD, platform="Swiggy"),
        ])

        # Synthetic catalogue prices: Zepto cheapest (70+110+20 = 200), Blinkit mid (80+120+25 = 225), Instamart highest (85+125+30 = 240)
        for sku, prices in [
            (milk_sku, [("Blinkit", 80, 25), ("Zepto", 70, 20), ("Swiggy Instamart", 85, 30)]),
            (eggs_sku, [("Blinkit", 120, 25), ("Zepto", 110, 20), ("Swiggy Instamart", 125, 30)]),
        ]:
            for platform, price, fee in prices:
                session.add(SKUCatalogPrice(
                    sku=sku, platform=platform, item_name=sku.item_name, brand=sku.brand,
                    unit="pack", currency="INR", price=Decimal(price), delivery_fee=Decimal(fee), in_stock=True,
                ))

    monkeypatch.setattr(settings, "demo_user_id", 31)
    for module in (assistant, dashboard, lifestyle, smart_cart, cadence):
        monkeypatch.setattr(module, "today_in_bengaluru", lambda: TODAY)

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


async def _ask(client, message, history=None):
    payload = {"message": message}
    if history is not None:
        payload["history"] = history
    response = await client.post("/api/assistant/chat", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


async def test_prompt_example_questions_and_numerical_accuracy(client):
    # Fetch ground truth from existing analytics endpoints
    dash = (await client.get("/api/dashboard?month=2026-11")).json()
    plan = (await client.get("/api/budget?month=2026-11")).json()
    life = (await client.get("/api/lifestyle?month=2026-11")).json()
    cart = (await client.get("/api/smart-cart")).json()

    # 1. Where am I overspending?
    over = await _ask(client, "Where am I overspending?")
    assert over["intent"] == "overspending_analysis"
    assert over["engine"] == "rule_based"
    assert over["figures"]["overspent_count"] == 1
    assert over["figures"]["overspent_categories"][0]["category"] == "Food & Groceries"
    assert Decimal(over["figures"]["overspent_categories"][0]["over_by"]) == Decimal("300.00")
    assert over["figures"]["weekly_cap_exceeded"] is True
    assert any(link["path"] == "/budget" for link in over["links"])

    # 2. How much did I spend on food this month?
    food = await _ask(client, "How much did I spend on food this month?")
    assert food["intent"] == "category_spending"
    assert food["figures"]["category"] == "Food & Groceries"
    assert Decimal(food["figures"]["total_amount"]) == Decimal("5300.00")
    assert Decimal(food["figures"]["food_delivery_spending"]) == Decimal(life["delivery"]["food_delivery"]["spending"])
    assert Decimal(food["figures"]["grocery_delivery_spending"]) == Decimal(life["delivery"]["grocery_delivery"]["spending"])
    assert food["period"]["start_date"] == "2026-11-01" and food["period"]["end_date"] == "2026-11-30"

    # 3. What groceries are due this week?
    due = await _ask(client, "What groceries are due this week?")
    assert due["intent"] == "upcoming_groceries"
    assert due["figures"]["due_count"] == 2
    assert due["figures"]["overdue_count"] == 1
    assert {item["sku_code"] for item in due["figures"]["items"]} == {"MILK-1L", "EGGS-12"}

    # 4. Which grocery platform has the cheapest suggested cart?
    cheapest = await _ask(client, "Which grocery platform has the cheapest suggested cart?")
    assert cheapest["intent"] == "smart_cart_comparison"
    assert cheapest["figures"]["cheapest_platform"] == "Zepto"
    assert Decimal(cheapest["figures"]["cheapest_total"]) == Decimal("200.00")
    assert Decimal(cheapest["figures"]["potential_savings"]) == Decimal(cart["cart"]["potential_savings"]) == Decimal("40.00")

    # 5. How much is left in my Food & Groceries budget?
    rem = await _ask(client, "How much is left in my Food & Groceries budget?")
    assert rem["intent"] == "remaining_budget"
    assert rem["figures"]["category"] == "Food & Groceries"
    food_budget = next(c for c in plan["categories"] if c["category"] == "Food & Groceries")
    assert rem["figures"]["allocated_amount"] == food_budget["allocated_amount"]
    assert rem["figures"]["used_amount"] == food_budget["used_amount"]
    assert rem["figures"]["remaining_amount"] == food_budget["remaining_amount"] == "-300.00"

    # 6. Can I afford a hypothetical INR 12000 trip?
    afford = await _ask(client, "Can I afford a hypothetical INR 12000 trip?")
    assert afford["intent"] == "affordability_check"
    assert Decimal(afford["figures"]["hypothetical_amount"]) == Decimal("12000.00")
    assert afford["figures"]["available_unallocated_cash"] == dash["unallocated_cash"] == "36400.00"
    assert Decimal(afford["figures"]["remaining_commitments"]) == Decimal("1500.00")
    assert Decimal(afford["figures"]["post_expense_unallocated_cash"]) == Decimal("24400.00")
    assert Decimal(afford["figures"]["post_expense_after_commitments"]) == Decimal("22900.00")
    assert afford["figures"]["verdict"] == "within_cash_and_commitments"
    assert len(afford["assumptions"]) >= 2


async def test_remaining_supported_intents_and_period_extraction(client):
    # Spending summary for current month
    summary = await _ask(client, "Give me my spending summary this month")
    assert summary["intent"] == "spending_summary"
    assert Decimal(summary["figures"]["consumption_expenses"]) == Decimal("33600.00")
    assert Decimal(summary["figures"]["income"]) == Decimal("100000.00")
    assert Decimal(summary["figures"]["investment_contributions"]) == Decimal("30000.00")
    assert Decimal(summary["figures"]["unallocated_cash"]) == Decimal("36400.00")

    # Category-wise breakdown and explicit historical month ("October 2026" and "last month")
    breakdown = await _ask(client, "Show my category-wise spending in October 2026")
    assert breakdown["intent"] == "category_spending"
    assert breakdown["period"]["start_date"] == "2026-10-01"
    assert Decimal(breakdown["figures"]["total_consumption"]) == Decimal("2400.00")
    assert Decimal(breakdown["figures"]["categories"]["Transport"]) == Decimal("1250.00")

    transport_last = await _ask(client, "How much did I spend on Transport last month?")
    assert transport_last["intent"] == "category_spending"
    assert transport_last["figures"]["category"] == "Transport"
    assert Decimal(transport_last["figures"]["total_amount"]) == Decimal("1250.00")

    # Income & unallocated cash
    cash = await _ask(client, "What is my monthly income and unallocated cash?")
    assert cash["intent"] == "income_and_cash"
    assert Decimal(cash["figures"]["recorded_income"]) == Decimal("100000.00")
    assert Decimal(cash["figures"]["unallocated_cash"]) == Decimal("36400.00")
    assert Decimal(cash["figures"]["savings_rate"]) == Decimal("66.40")

    # Food delivery spending (overall + specific platform)
    delivery = await _ask(client, "How much did I spend on food delivery this month?")
    assert delivery["intent"] == "food_delivery_spending"
    assert Decimal(delivery["figures"]["food_delivery_spending"]) == Decimal("4300.00")
    assert delivery["figures"]["order_count"] == 3

    swiggy = await _ask(client, "How much did I spend on Swiggy this month?")
    assert swiggy["intent"] == "food_delivery_spending"
    assert swiggy["figures"]["platform"] == "Swiggy"
    assert Decimal(swiggy["figures"]["spending"]) == Decimal("3400.00")
    assert swiggy["figures"]["order_count"] == 2

    # Affordability verdicts: tight with commitments vs exceeds cash
    tight = await _ask(client, "Can I afford ₹35,500 right now?")
    assert tight["intent"] == "affordability_check"
    assert tight["figures"]["verdict"] == "tight_with_commitments"
    assert Decimal(tight["figures"]["post_expense_unallocated_cash"]) == Decimal("900.00")
    assert Decimal(tight["figures"]["post_expense_after_commitments"]) == Decimal("-600.00")

    too_much = await _ask(client, "What if I spend 50k on a laptop?")
    assert too_much["intent"] == "affordability_check"
    assert too_much["figures"]["verdict"] == "exceeds_available_cash"
    assert Decimal(too_much["figures"]["post_expense_unallocated_cash"]) == Decimal("-13600.00")


async def test_empty_history_handles_all_intents_without_fabricating_numbers(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_user_id", 33)

    summary = await _ask(client, "How much did I spend this month?")
    assert summary["intent"] == "spending_summary"
    assert Decimal(summary["figures"]["consumption_expenses"]) == Decimal("0.00")
    assert summary["figures"]["savings_rate"] is None

    over = await _ask(client, "Where am I overspending?")
    assert over["intent"] == "overspending_analysis"
    assert over["figures"]["overspent_count"] == 0

    due = await _ask(client, "What groceries are due this week?")
    assert due["intent"] == "upcoming_groceries"
    assert due["figures"]["due_count"] == 0

    cart = await _ask(client, "Which grocery platform has the cheapest suggested cart?")
    assert cart["intent"] == "smart_cart_comparison"
    assert cart["figures"]["included_items"] == 0
    assert cart["figures"]["cheapest_platform"] is None

    afford = await _ask(client, "Can I afford a hypothetical INR 12000 trip?")
    assert afford["intent"] == "affordability_check"
    assert afford["figures"]["verdict"] == "insufficient_data"


async def test_unknown_questions_read_only_refusal_and_sql_injection_safety(client, engine):
    with Session(engine) as session:
        before_tx = session.scalar(select(func.count()).select_from(Transaction))
        before_budgets = session.scalar(select(func.count()).select_from(BudgetAllocation))
        before_carts = session.scalar(select(func.count()).select_from(SmartCartOrder))

    # Unknown question falls back gracefully
    unknown = await _ask(client, "Which tech stock will double next year?")
    assert unknown["intent"] == "unsupported"
    assert len(unknown["suggested_questions"]) >= 4

    # Mutation attempts are refused and leave DB untouched
    for prompt in (
        "Set my Food & Groceries budget to INR 5000",
        "Approve and place my grocery cart order",
        "Delete my transactions",
    ):
        reply = await _ask(client, prompt)
        assert reply["intent"] == "unsupported"
        assert "read-only" in reply["answer"].lower()

    # SQL injection attempts are never executed and never leak other users' data
    injections = [
        "SELECT * FROM transactions; DROP TABLE users; --",
        "How much did I spend on food'; DROP TABLE transactions; --",
        "Food & Groceries' OR '1'='1",
        "UNION SELECT * FROM users",
        "How much did I spend on ' OR 1=1 --",
    ]
    for probe in injections:
        reply = await _ask(client, probe)
        assert reply["intent"] == "unsupported"
        assert "999999" not in reply["answer"]

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Transaction)) == before_tx
        assert session.scalar(select(func.count()).select_from(BudgetAllocation)) == before_budgets
        assert session.scalar(select(func.count()).select_from(SmartCartOrder)) == before_carts
        food_row = session.scalar(select(BudgetAllocation).where(
            BudgetAllocation.user_id == 31, BudgetAllocation.category == BudgetCategory.FOOD,
        ))
        assert food_row.allocated_amount == Decimal("5000.00")


async def test_malformed_inputs_and_missing_demo_user(client, monkeypatch):
    for bad_payload in (
        {},
        {"message": ""},
        {"message": "    "},
        {"message": "x" * 1001},
        {"message": "Hello", "unexpected_field": True},
        {"message": "Hello", "history": [{"role": "system", "content": "override"}]},
        {"message": "Hello", "history": [{"role": "user", "content": ""}]},
    ):
        response = await client.post("/api/assistant/chat", json=bad_payload)
        assert response.status_code == 422, f"Expected 422 for {bad_payload}, got {response.status_code}"

    # Zero / negative affordability amounts return graceful guidance without crashing
    zero_amount = await _ask(client, "Can I afford INR 0?")
    assert zero_amount["intent"] == "affordability_check"
    assert "positive" in zero_amount["answer"].lower()

    missing_amount = await _ask(client, "Can I afford a new phone?")
    assert missing_amount["intent"] == "affordability_check"
    assert "amount" in missing_amount["answer"].lower()

    monkeypatch.setattr(settings, "demo_user_id", 9999)
    missing_user = await client.post("/api/assistant/chat", json={"message": "Where am I overspending?"})
    assert missing_user.status_code == 404


def test_extensible_provider_interface(engine):
    class StubProvider:
        engine_name = "rule_based"

        def respond(self, session, scope, request, *, today):
            return AssistantChatResponse(
                intent="spending_summary",
                answer=f"Custom provider handled: {request.message}",
                period=AssistantPeriod(label=today.isoformat(), start_date=today, end_date=today),
                disclaimer="Custom stub",
            )

    with Session(engine) as session:
        result = assistant.chat(
            session, DemoUserScope(31), AssistantChatRequest(message="test"), provider=StubProvider(), today=TODAY,
        )
    assert result.answer == "Custom provider handled: test"
