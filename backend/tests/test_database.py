import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_demo_user_scope
from app.config import database
from app.config.settings import settings
from app.models import (
    AIInsight, Base, BudgetAllocation, Product, ProductSKU, ReceiptItem, SKUCadenceProfile,
    SKUCatalogPrice, SmartCartItem, SmartCartOrder, Transaction, User,
)
from app.models.enums import ProductUnit, SmartCartStatus, TransactionType
from app.schemas.cart import SmartCartItemRead, SmartCartOrderRead
from app.schemas.expense import BudgetAllocationRead, ReceiptItemRead, TransactionRead
from app.schemas.insight import AIInsightRead
from app.schemas.product import ProductRead, ProductSKURead, SKUCadenceProfileRead, SKUCatalogPriceRead
from app.schemas.user import UserRead

BACKEND = Path(__file__).resolve().parents[1]
PURCHASE_DATE = date(2026, 7, 16)
DUE_DATE = date(2026, 7, 30)


@pytest.fixture(scope="module")
def migrated_engine(tmp_path_factory):
    filename = tmp_path_factory.mktemp("phase2") / "migrated.db"
    engine = database.create_database_engine(URL.create("sqlite", database=str(filename)))
    with engine.connect() as connection:
        config = Config(str(BACKEND / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session(migrated_engine):
    with Session(migrated_engine) as session:
        yield session


@pytest.fixture
def records(session):
    user = User(name="Test User", city="Test City", monthly_income=Decimal("1000.10"), currency="INR")
    product = Product(comparison_key="plain-oats", name="Plain oats", base_unit=ProductUnit.GRAM)
    sku = ProductSKU(sku_code="OAT-A", product=product, item_name="Oats 500 g", brand="Brand A", package_quantity=500)
    alternative = ProductSKU(
        sku_code="OAT-B", product=product, item_name="Oats 1 kg", brand="Brand B", package_quantity=1000,
    )
    price = SKUCatalogPrice(
        sku=sku, item_name=sku.item_name, platform="Test Shop", brand=sku.brand, unit="pack",
        currency=user.currency, price=Decimal("65.25"), in_stock=True,
    )
    transaction = Transaction(
        user=user, date=PURCHASE_DATE, merchant="Test Shop", category="groceries",
        amount=Decimal("65.25"), transaction_type=TransactionType.CONSUMPTION_EXPENSE,
    )
    receipt = ReceiptItem(
        transaction=transaction, sku=sku, item_name=sku.item_name, category="groceries", quantity=1,
        unit="pack", unit_price=Decimal("65.25"), total_price=Decimal("65.25"),
    )
    budget = BudgetAllocation(user=user, category="groceries", allocated_amount=200, weekly_cap_amount=50)
    cadence = SKUCadenceProfile(
        user=user, sku=sku, item_name=sku.item_name, median_interval_days=14, std_dev_days=2,
        last_purchased_date=PURCHASE_DATE, next_predicted_due_date=DUE_DATE, confidence_score=Decimal("0.8500"),
    )
    cart = SmartCartOrder(user=user)
    cart_item = SmartCartItem(
        cart=cart, sku=sku, item_name=sku.item_name, quantity=1, selected_price=Decimal("65.25"),
        alternative_sku=alternative, alternative_brand=alternative.brand, alternative_price=120,
    )
    insight = AIInsight(
        user=user, insight_type="spending", severity="info", title="Test insight", description="Test description",
        potential_savings=Decimal("5.40"), action_payload_json={"options": ["review", {"available": True}]},
    )
    result = {
        "user": user, "product": product, "sku": sku, "alternative": alternative, "price": price,
        "transaction": transaction, "receipt": receipt, "budget": budget, "cadence": cadence,
        "cart": cart, "cart_item": cart_item, "insight": insight,
    }
    session.add_all(result.values())
    session.flush()
    session.expire_all()
    return result


def test_initial_migration_has_all_tables_and_constraints(migrated_engine):
    schema = inspect(migrated_engine)
    assert set(schema.get_table_names()) == {
        "ai_insights", "alembic_version", "budget_allocations", "product_skus", "products",
        "receipt_items", "sku_cadence_profiles", "sku_catalog_prices", "smart_cart_items",
        "smart_cart_approvals", "smart_cart_orders", "transactions", "users",
    }
    for table in Base.metadata.sorted_tables:
        assert schema.get_pk_constraint(table.name)["constrained_columns"] == list(table.primary_key.columns.keys())
        assert {
            key["name"]: (key["constrained_columns"], key["referred_table"], key["referred_columns"])
            for key in schema.get_foreign_keys(table.name)
        } == {
            fk.name: (list(fk.column_keys), fk.referred_table.name, [element.column.name for element in fk.elements])
            for fk in table.foreign_key_constraints
        }
        assert all(key["options"]["ondelete"] == "RESTRICT" for key in schema.get_foreign_keys(table.name))
        assert {index["name"] for index in schema.get_indexes(table.name)} == {index.name for index in table.indexes}
        assert {key["name"] for key in schema.get_unique_constraints(table.name)} == {
            constraint.name for constraint in table.constraints if isinstance(constraint, UniqueConstraint)
        }
        assert {check["name"] for check in schema.get_check_constraints(table.name)} == {
            constraint.name for constraint in table.constraints if isinstance(constraint, CheckConstraint)
        }
    with migrated_engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0003"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []


def test_sqlite_export_can_create_schema():
    sql = (BACKEND.parent / "database" / "schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.executescript(sql)
        assert connection.execute("PRAGMA foreign_keys").fetchone() == (1,)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == ("0003",)
        assert {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")} == {
            *Base.metadata.tables, "alembic_version",
        }


def test_relationships_and_read_schemas(records):
    user = records["user"]
    assert user.budget_allocations == [records["budget"]]
    assert user.transactions == [records["transaction"]]
    assert user.sku_cadence_profiles == [records["cadence"]]
    assert user.smart_cart_orders == [records["cart"]]
    assert user.ai_insights == [records["insight"]]
    assert records["transaction"].receipt_items == [records["receipt"]]
    assert records["cart"].items == [records["cart_item"]]

    sku = records["sku"]
    assert sku.receipt_items == [records["receipt"]]
    assert sku.cadence_profiles == [records["cadence"]]
    assert sku.catalog_prices == [records["price"]]
    assert sku.cart_items == [records["cart_item"]]
    assert records["alternative"].alternative_cart_items == [records["cart_item"]]
    assert records["cart_item"].alternative_sku is records["alternative"]
    assert set(records["product"].skus) == {sku, records["alternative"]}

    schemas = {
        "user": UserRead, "product": ProductRead, "sku": ProductSKURead, "price": SKUCatalogPriceRead,
        "transaction": TransactionRead, "receipt": ReceiptItemRead, "budget": BudgetAllocationRead,
        "cadence": SKUCadenceProfileRead, "cart": SmartCartOrderRead, "cart_item": SmartCartItemRead,
        "insight": AIInsightRead,
    }
    for key, schema in schemas.items():
        assert schema.model_validate(records[key]).model_dump(mode="json")
    assert TransactionRead.model_validate(records["transaction"]).amount == Decimal("65.25")
    assert AIInsightRead.model_validate(records["insight"]).action_payload_json == {
        "options": ["review", {"available": True}],
    }


def test_comparison_uses_product_family_package_quantity_and_currency(session, records):
    alt = records["alternative"]
    session.add_all([
        SKUCatalogPrice(
            sku=alt, item_name=alt.item_name, brand=alt.brand, platform="Other Shop", unit="pack",
            currency="INR", price=Decimal("120.00"),
        ),
        SKUCatalogPrice(
            sku=alt, item_name=alt.item_name, brand=alt.brand, platform="Other Shop", unit="pack",
            currency="USD", price=Decimal("1.00"),
        ),
    ])
    quotes = session.scalars(
        select(SKUCatalogPrice).join(SKUCatalogPrice.sku).where(
            ProductSKU.product_id == records["sku"].product_id,
            SKUCatalogPrice.currency == records["user"].currency,
        )
    ).all()
    assert {quote.sku.brand: quote.price / quote.sku.package_quantity for quote in quotes} == {
        "Brand A": Decimal("0.1305"), "Brand B": Decimal("0.12"),
    }


@pytest.mark.parametrize("record", ["user", "transaction", "cart", "product", "sku", "alternative"])
def test_linked_history_restricts_parent_deletion(session, records, record):
    parent = records[record]
    for relationship in inspect(type(parent)).relationships:
        if relationship.uselist:
            getattr(parent, relationship.key)
    session.delete(parent)
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.flush()


@pytest.mark.parametrize(
    ("record", "column", "value"),
    [
        ("user", "monthly_income", -1),
        ("budget", "allocated_amount", -1),
        ("budget", "auto_calibrated_amount", -1),
        ("budget", "weekly_cap_amount", -1),
        ("transaction", "amount", -1),
        ("transaction", "amount", 0.001),
        ("transaction", "amount", "invalid"),
        ("transaction", "transaction_type", "OTHER"),
        ("transaction", "is_essential", 2),
        ("receipt", "quantity", 0),
        ("receipt", "quantity", 0.0001),
        ("receipt", "unit_price", -1),
        ("receipt", "total_price", -1),
        ("price", "price", -1),
        ("price", "delivery_fee", -1),
        ("cadence", "median_interval_days", -1),
        ("cadence", "std_dev_days", -1),
        ("cadence", "confidence_score", 2),
        ("cadence", "next_predicted_due_date", "2026-07-15"),
        ("cart", "status", "APPROVED"),
        ("cart", "approved_at", "2026-07-16 12:00:00"),
        ("cart", "total_amount", -1),
        ("cart", "total_savings", -1),
        ("cart_item", "quantity", -1),
        ("cart_item", "selected_price", -1),
        ("cart_item", "alternative_price", -1),
        ("cart_item", "alternative_sku_code", "OAT-A"),
        ("insight", "potential_savings", -1),
        ("sku", "package_quantity", 0),
        ("product", "base_unit", "UNKNOWN"),
    ],
)
def test_sqlite_rejects_invalid_values(session, records, record, column, value):
    row = records[record]
    table = row.__table__
    primary_key = list(table.primary_key.columns)[0].name
    with pytest.raises(IntegrityError, match="CHECK"):
        session.connection().exec_driver_sql(
            f"UPDATE {table.name} SET {column} = ? WHERE {primary_key} = ?", (value, getattr(row, primary_key))
        )


@pytest.mark.parametrize(
    ("record", "field"),
    [
        ("transaction", "user_id"), ("receipt", "transaction_id"), ("cart_item", "cart_id"),
        ("insight", "user_id"), ("budget", "user_id"), ("cart", "user_id"),
        ("cadence", "sku_code"), ("price", "sku_code"), ("receipt", "sku_code"), ("sku", "product_id"),
    ],
)
def test_foreign_keys_reject_orphans(session, records, record, field):
    row = records[record]
    setattr(row, field, "unknown" if field == "sku_code" else 99999)
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.flush()


def test_cart_rejects_alternative_from_another_product_family(session, records):
    coffee = Product(comparison_key="coffee", name="Coffee", base_unit=ProductUnit.GRAM)
    alternative = ProductSKU(sku_code="COFFEE", product=coffee, item_name="Coffee", brand="Brand B", package_quantity=500)
    session.add(alternative)
    records["cart_item"].alternative_sku = alternative
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.flush()


@pytest.mark.parametrize("record", ["budget", "cadence", "price", "product"])
def test_unique_business_keys(session, records, record):
    row = records[record]
    values = {column.key: getattr(row, column.key) for column in row.__table__.columns if not column.primary_key}
    session.add(type(row)(**values))
    with pytest.raises(IntegrityError, match="UNIQUE"):
        session.flush()


def test_cart_can_be_approved_and_transactions_have_distinct_types(session, records):
    cart = records["cart"]
    assert cart.status is SmartCartStatus.DRAFT
    assert cart.approved_at is None
    cart.status = SmartCartStatus.APPROVED
    cart.approved_at = datetime.now(timezone.utc)
    for transaction_type in [TransactionType.INCOME, TransactionType.INVESTMENT_CONTRIBUTION]:
        session.add(Transaction(
            user=records["user"], date=PURCHASE_DATE, merchant="Test Merchant", category="other",
            amount=0, transaction_type=transaction_type,
        ))
    session.flush()
    session.expire_all()
    assert cart.status is SmartCartStatus.APPROVED
    assert cart.approved_at is not None
    assert {row.transaction_type for row in records["user"].transactions} == set(TransactionType)


def test_demo_scope_filters_direct_and_parent_owned_records(session, records, monkeypatch):
    other = User(name="Other User", city="Test City", monthly_income=0, currency="INR")
    session.add(other)
    session.flush()
    for key in ["budget", "transaction", "cadence", "cart", "insight", "receipt", "cart_item"]:
        row = records[key]
        values = {column.key: getattr(row, column.key) for column in row.__table__.columns if not column.primary_key}
        if "user_id" in values:
            values["user_id"] = other.id
        elif "transaction_id" in values:
            values["transaction_id"] = other.transactions[0].id
        else:
            values["cart_id"] = other.smart_cart_orders[0].id
        session.add(type(row)(**values))
        session.flush()

    monkeypatch.setattr(settings, "demo_user_id", records["user"].id)
    scope = get_demo_user_scope(session)
    for key in ["user", "budget", "transaction", "cadence", "cart", "insight", "receipt", "cart_item"]:
        row = records[key]
        assert session.scalars(scope.select(type(row))).all() == [row]
    with pytest.raises(ValueError, match="ownership"):
        scope.select(Product)
    monkeypatch.setattr(settings, "demo_user_id", 99999)
    with pytest.raises(HTTPException) as error:
        get_demo_user_scope(session)
    assert error.value.status_code == 404


def test_database_dependency_rolls_back_uncommitted_changes(migrated_engine, monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(migrated_engine))
    dependency = database.get_db()
    session = next(dependency)
    session.add(User(name="Uncommitted", city="Test City", monthly_income=0, currency="INR"))
    session.flush()
    dependency.close()
    with Session(migrated_engine) as session:
        assert session.scalar(select(User).where(User.name == "Uncommitted")) is None
