from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app import main
from app.config.database import create_database_engine
from app.models import Base, BudgetAllocation, Product, ProductSKU, SKUCatalogPrice, Transaction, User
from app.models.enums import ProductUnit, TransactionType
from app.services.demo_seed import seed_demo

REFERENCE_DATE = date(2026, 7, 16)
ALEMBIC_CONFIG = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture
def make_database(tmp_path):
    engines = []

    def make(name="seed"):
        engine = create_database_engine(URL.create("sqlite", database=str(tmp_path / f"{name}.db")))
        engines.append(engine)
        with engine.connect() as connection:
            config = Config(str(ALEMBIC_CONFIG))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        return engine

    yield make
    for engine in engines:
        engine.dispose()


@pytest.fixture
def engine(make_database):
    return make_database()


@pytest.fixture
def seeded(engine):
    return seed_demo(engine, 17, REFERENCE_DATE)


def _snapshot(engine):
    with engine.connect() as connection:
        return {
            table.name: connection.execute(select(table).order_by(*table.primary_key.columns)).all()
            for table in Base.metadata.sorted_tables
        }


def test_seed_is_repeatable_and_idempotent(engine, seeded, make_database):
    assert seeded.status == "seeded"
    assert seeded.start_date == REFERENCE_DATE - timedelta(days=89)
    before = _snapshot(engine)
    other = make_database("other")
    assert seed_demo(other, 17, REFERENCE_DATE) == seeded
    assert _snapshot(other) == before

    for user_id, reference_date in [(17, REFERENCE_DATE), (5, REFERENCE_DATE - timedelta(days=13))]:
        skipped = seed_demo(engine, user_id, reference_date)
        assert skipped.status == "skipped_nonempty"
        assert skipped.transactions == skipped.users == 0
        assert _snapshot(engine) == before

    assert len(before["transactions"]) == seeded.transactions
    assert len(before["receipt_items"]) == seeded.receipt_items
    assert all(not before[name] for name in ("sku_cadence_profiles", "smart_cart_orders", "smart_cart_items", "ai_insights"))


def test_seed_writes_expected_allocations_and_recurring_income(engine, seeded):
    with Session(engine) as session:
        user = session.get(User, 17)
        assert (user.city, user.currency, user.monthly_income) == ("Bengaluru", "INR", Decimal("100000"))
        allocations = session.scalars(select(BudgetAllocation)).all()
        assert {row.category: row.allocated_amount for row in allocations} == {
            "Rent / PG": 20_000,
            "Food & Groceries": 12_000,
            "Transport": 5_000,
            "Bills & Essentials": 5_000,
            "Personal & Entertainment": 8_000,
            "Savings & Investments": 30_000,
            "Emergency / Flexible Fund": 20_000,
        }
        assert all(row.auto_calibrated_amount is None for row in allocations)
        by_month = defaultdict(list)
        for transaction in user.transactions:
            assert seeded.start_date <= transaction.date <= seeded.reference_date
            by_month[(transaction.date.year, transaction.date.month)].append(transaction)
        for month in ((2026, 5), (2026, 6)):
            transactions = by_month[month]
            assert [row.amount for row in transactions if row.category == "Rent / PG"] == [20_000]
            assert [row.amount for row in transactions if row.transaction_type is TransactionType.INCOME] == [100_000]
            assert [row.amount for row in transactions if row.transaction_type is TransactionType.INVESTMENT_CONTRIBUTION] == [30_000]
            bills = [row for row in transactions if row.category == "Bills & Essentials"]
            assert len(bills) == 3
            assert 4_600 <= sum(row.amount for row in bills) <= 5_100
        assert any(sum(row.amount for row in by_month[month] if row.category == "Food & Groceries") > 12_000
                   for month in ((2026, 5), (2026, 6)))
        merchants = {row.merchant for row in user.transactions}
        assert {"Namma Metro", "BMTC bus"} <= merchants
        assert {"Uber", "Ola", "Rapido"} & merchants
        assert any(row.category == "Personal & Entertainment" for row in user.transactions)


def test_orders_reconcile_and_primary_products_have_expected_cadence(engine, seeded):
    grocery_platforms = {"Blinkit", "Zepto", "Swiggy Instamart"}
    meal_platforms = {"Swiggy", "Zomato"}
    with Session(engine) as session:
        transactions = session.scalars(select(Transaction).options(selectinload(Transaction.receipt_items))).all()
        orders = [row for row in transactions if row.receipt_items]
        assert {row.platform for row in orders} == grocery_platforms | meal_platforms
        assert Counter(row.platform in grocery_platforms for row in orders) == {
            True: seeded.grocery_orders, False: seeded.food_delivery_orders,
        }
        assert {row.order_meal_slot for row in orders if row.platform in meal_platforms} == {
            "Breakfast", "Lunch", "Snack", "Dinner",
        }
        assert all(row.order_meal_slot is None for row in orders if row.platform in grocery_platforms)
        days_by_sku = defaultdict(list)
        fees_seen = set()
        quantities_seen = set()
        for order in orders:
            goods = [item for item in order.receipt_items if item.category != "Delivery Fee"]
            fees = [item for item in order.receipt_items if item.category == "Delivery Fee"]
            assert goods and len(fees) <= 1
            assert all(item.sku_code is None and item.quantity == 1 and item.unit == "fee" for item in fees)
            assert sum(item.total_price for item in goods) + sum(item.total_price for item in fees) == order.amount
            fees_seen.add(sum(item.total_price for item in fees))
            for item in order.receipt_items:
                assert item.quantity > 0
                assert item.unit_price * item.quantity == item.total_price
                quantities_seen.add(item.quantity)
                if item.sku_code:
                    days_by_sku[item.sku_code].append(order.date)
        assert 0 in fees_seen and len(fees_seen) >= 4
        assert len(quantities_seen) >= 2
        expected = {
            "MILK-NANDINI-1000": (2, 4, 20), "EGGS-FARM-FRESH-12": (6, 8, 8),
            "BREAD-HARVEST-400": (6, 8, 8), "VEG-FARM-1000": (3, 5, 18),
            "RICE-SUMO-5000": (29, 31, 3), "COFFEE-COTHAS-200": (17, 23, 3),
            "OIL-SUNPURE-1000": (21, 27, 3),
        }
        for sku, (low, high, count) in expected.items():
            days = sorted(days_by_sku[sku])
            assert len(days) >= count
            assert low <= median((later - earlier).days for earlier, later in zip(days, days[1:])) <= high


def test_catalog_groups_brand_and_size_alternatives_and_has_stock_variation(engine, seeded):
    with Session(engine) as session:
        products = session.scalars(select(Product)).all()
        assert len(products) == seeded.products == 7
        quotes = session.scalars(select(SKUCatalogPrice)).all()
        assert len(quotes) == seeded.sku_catalog_prices == 42
        assert {quote.in_stock for quote in quotes} == {True, False}
        assert {quote.currency for quote in quotes} == {"INR"}
        for product in products:
            assert len(product.skus) == 2
            assert len({sku.brand for sku in product.skus}) == 2
            for sku in product.skus:
                assert {quote.platform for quote in sku.catalog_prices} == {"Blinkit", "Zepto", "Swiggy Instamart"}
                assert sum(quote.in_stock for quote in sku.catalog_prices) >= 2
                assert len({quote.price for quote in sku.catalog_prices}) >= 2
        rice = next(product for product in products if product.comparison_key == "sona-masoori-rice")
        assert rice.base_unit is ProductUnit.GRAM
        assert {sku.package_quantity for sku in rice.skus} == {1000, 5000}
        assert session.scalar(select(func.count()).select_from(ProductSKU)) == seeded.product_skus == 14


def test_existing_catalog_only_blocks_seed(engine):
    with Session(engine) as session, session.begin():
        session.add(Product(comparison_key="existing", name="Existing product", base_unit=ProductUnit.EACH))
    before = _snapshot(engine)
    assert seed_demo(engine, 17, REFERENCE_DATE).status == "skipped_nonempty"
    assert _snapshot(engine) == before


def test_concurrent_seed_attempts_create_one_dataset(engine):
    barrier = Barrier(2)

    def run():
        barrier.wait(timeout=5)
        return seed_demo(engine, 17, REFERENCE_DATE)

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(run) for _ in range(2)]
        summaries = [attempt.result(timeout=10) for attempt in attempts]
    assert {summary.status for summary in summaries} == {"seeded", "skipped_nonempty"}
    assert len(_snapshot(engine)["users"]) == 1


def test_seed_failure_rolls_back_every_table(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER reject_transaction BEFORE INSERT ON transactions
            BEGIN SELECT RAISE(ABORT, 'test failure'); END
        """)
    with pytest.raises(IntegrityError, match="test failure"):
        seed_demo(engine, 17, REFERENCE_DATE)
    assert not any(_snapshot(engine).values())


def test_future_reference_date_is_rejected(engine):
    tomorrow = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
    with pytest.raises(ValueError, match="future"):
        seed_demo(engine, 17, tomorrow)
    assert not any(_snapshot(engine).values())


@pytest.mark.anyio
async def test_startup_seeding_is_opt_in_and_keeps_existing_records(engine, monkeypatch):
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main.settings, "demo_user_id", 17)
    monkeypatch.setattr(main.settings, "demo_mode", False)
    async with main.app.router.lifespan_context(main.app):
        assert not any(_snapshot(engine).values())
    monkeypatch.setattr(main.settings, "demo_mode", True)
    async with main.app.router.lifespan_context(main.app):
        before = _snapshot(engine)
        assert len(before["users"]) == 1
        assert before["users"][0].id == 17
    async with main.app.router.lifespan_context(main.app):
        assert _snapshot(engine) == before


@pytest.fixture
def anyio_backend():
    return "asyncio"
