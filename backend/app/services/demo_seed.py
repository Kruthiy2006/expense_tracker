from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from random import Random

from sqlalchemy import exists, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Base, BudgetAllocation, Product, ProductSKU, ReceiptItem, SKUCatalogPrice, Transaction, User
from app.models.enums import TransactionType
from app.utils.dates import today_in_bengaluru
from app.services.demo_seed_data import (
    BILLS, BUDGETS, DELIVERY_FEE, FOOD, FOOD_PLATFORMS, GROCERIES, GROCERY_PLATFORMS,
    INVESTMENTS, MENUS, MONTHLY_INCOME, PERSONAL, RENT, SALARY, TRANSPORT,
)

WINDOW_DAYS = 90
RANDOM_SEED = 3619
CENT = Decimal("0.01")
DAY = timedelta(days=1)
INR = "INR"


@dataclass(frozen=True)
class SeedSummary:
    reference_date: date
    start_date: date
    status: str
    user_id: int | None = None
    users: int = 0
    budget_allocations: int = 0
    transactions: int = 0
    receipt_items: int = 0
    products: int = 0
    product_skus: int = 0
    sku_catalog_prices: int = 0
    grocery_orders: int = 0
    food_delivery_orders: int = 0


def seed_demo(database: Engine, user_id: int, reference_date: date | None = None) -> SeedSummary:
    today = today_in_bengaluru()
    end = reference_date or today
    if end > today:
        raise ValueError("The reference date cannot be in the future")
    if end.toordinal() <= WINDOW_DAYS:
        raise ValueError("The reference date must allow a full 90-day window")
    start = end - timedelta(days=WINDOW_DAYS - 1)

    # Serialize the empty check and insert so parallel startup workers cannot both seed.
    with Session(database) as session, session.begin():
        if database.dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        elif database.dialect.name == "postgresql":
            quote = database.dialect.identifier_preparer.quote
            tables = ", ".join(quote(table.name) for table in sorted(Base.metadata.tables.values(), key=lambda t: t.name))
            session.execute(text(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE"))

        if any(session.scalar(select(exists().select_from(table))) for table in Base.metadata.sorted_tables):
            return SeedSummary(end, start, "skipped_nonempty")

        summary = _populate(session, user_id, start, end)
        session.flush()
        if database.dialect.name == "postgresql":
            # The configured demo ID is inserted explicitly, so reserve it in the user ID sequence.
            session.execute(text("""
                SELECT setval(
                    pg_get_serial_sequence('users', 'id'),
                    greatest(:demo_id, nextval(pg_get_serial_sequence('users', 'id')))
                )
            """), {"demo_id": user_id})
        return summary


def _populate(session: Session, user_id: int, start: date, end: date) -> SeedSummary:
    rng = Random(RANDOM_SEED)
    user = User(
        id=user_id, name="Aarav Rao (Demo)", city="Bengaluru", monthly_income=Decimal(MONTHLY_INCOME),
        currency=INR, created_at=datetime.combine(start, time.min, tzinfo=timezone.utc),
    )
    budgets = [
        BudgetAllocation(
            user=user, category=category, allocated_amount=Decimal(amount),
            updated_at=datetime.combine(end, time.min, tzinfo=timezone.utc),
        )
        for category, amount in BUDGETS
    ]
    products, skus, offers = _catalog(rng)
    grocery_orders = _groceries(rng, user, start, end, skus, offers)
    food_orders, other_spend = _daily_spend(rng, user, start, end)
    transactions = _monthly(rng, user, start, end) + grocery_orders + food_orders + other_spend
    session.add_all([user, *budgets, *products, *skus.values(), *offers.values(), *transactions])
    return SeedSummary(
        end, start, "seeded", user_id=user.id, users=1, budget_allocations=len(budgets),
        transactions=len(transactions), receipt_items=sum(len(row.receipt_items) for row in transactions),
        products=len(products), product_skus=len(skus), sku_catalog_prices=len(offers),
        grocery_orders=len(grocery_orders), food_delivery_orders=len(food_orders),
    )


def _catalog(rng: Random) -> tuple[list[Product], dict[str, ProductSKU], dict[tuple[str, str], SKUCatalogPrice]]:
    products = []
    skus = {}
    prices = {}
    for index, grocery in enumerate(GROCERIES):
        product = Product(comparison_key=grocery.key, name=grocery.name, base_unit=grocery.unit)
        products.append(product)
        for variant_index, variant in enumerate((grocery.main, grocery.alternative)):
            sku = ProductSKU(
                sku_code=variant.code, product=product, item_name=variant.name,
                brand=variant.brand, package_quantity=variant.package_quantity,
            )
            skus[variant.code] = sku
            multipliers = rng.sample(range(92, 109), k=len(GROCERY_PLATFORMS))
            for platform_index, (platform, multiplier) in enumerate(zip(GROCERY_PLATFORMS, multipliers, strict=True)):
                # Each SKU has at least two available offers and some platforms carry a different mix.
                in_stock = (index + 2 * variant_index + platform_index) % 5 != 0
                prices[variant.code, platform] = SKUCatalogPrice(
                    sku=sku, platform=platform, item_name=sku.item_name, brand=sku.brand, unit="pack",
                    currency=INR, price=(Decimal(variant.price_rupees) * multiplier / 100).quantize(CENT),
                    delivery_fee=Decimal((24, 27, 30)[platform_index]), in_stock=in_stock,
                )
    return products, skus, prices


def _varied_price(rng: Random, base: Decimal, percent: int) -> Decimal:
    return (base * rng.randint(100 - percent, 100 + percent) / 100).quantize(CENT)


def _expense(user: User, day: date, merchant: str, category: str, amount: int | Decimal, **fields) -> Transaction:
    fields.setdefault("transaction_type", TransactionType.CONSUMPTION_EXPENSE)
    return Transaction(user=user, date=day, merchant=merchant, category=category, amount=Decimal(amount), **fields)


def _receipt(name: str, quantity: int, price: Decimal, *, sku: ProductSKU | None = None, unit: str) -> ReceiptItem:
    return ReceiptItem(
        sku=sku, item_name=name, brand=sku.brand if sku else None, category=FOOD,
        quantity=quantity, unit=unit, unit_price=price, total_price=price * quantity,
    )


def _order(
    user: User, day: date, merchant: str, platform: str, lines: list[ReceiptItem], fee: Decimal,
    *, meal_slot: str | None = None,
) -> Transaction:
    if fee:
        delivery = _receipt("Delivery fee", 1, fee, unit="fee")
        delivery.category = DELIVERY_FEE
        lines.append(delivery)
    amount = sum((line.total_price for line in lines), Decimal("0.00"))
    return _expense(
        user, day, merchant, FOOD, amount, platform=platform, order_meal_slot=meal_slot,
        is_essential=meal_slot is None, receipt_items=lines,
    )


def _groceries(
    rng: Random, user: User, start: date, end: date, skus: dict[str, ProductSKU],
    offers: dict[tuple[str, str], SKUCatalogPrice],
) -> list[Transaction]:
    baskets = defaultdict(list)
    for grocery in GROCERIES:
        day = start + timedelta(days=rng.randint(0, min(4, grocery.interval[0] - 1)))
        purchase_number = 0
        while day <= end:
            purchase_number += 1
            variant = grocery.main
            if grocery.interval[0] < 29 and purchase_number % 5 == 0:
                variant = grocery.alternative
            quantity = rng.choices((1, 2, 3), weights=(8, 2, 1))[0] if grocery.interval[0] < 10 else 1
            baskets[day].append((skus[variant.code], quantity))
            day += timedelta(days=rng.randint(*grocery.interval))

    orders = []
    for day, basket in sorted(baskets.items()):
        # Historical purchases can exist even if today's synthetic offer is out of stock.
        platform = rng.choice(GROCERY_PLATFORMS)
        lines = [
            _receipt(sku.item_name, quantity, _varied_price(rng, offers[sku.sku_code, platform].price, 6), sku=sku, unit="pack")
            for sku, quantity in basket
        ]
        if rng.random() < 0.28:
            name, price = rng.choice((("Curd 400g", 55), ("Robusta bananas 6pc", 53), ("Toor dal 1kg", 188)))
            lines.append(_receipt(name, 1, _varied_price(rng, Decimal(price), 7), unit="pack"))
        fee = Decimal(rng.choices((0, 19, 25, 32, 39), weights=(4, 2, 2, 1, 1))[0])
        orders.append(_order(user, day, platform, platform, lines, fee))
    return orders


def _monthly(rng: Random, user: User, start: date, end: date) -> list[Transaction]:
    rows = []
    month = start.replace(day=1)
    while month <= end:
        last_day = (month.replace(day=28) + timedelta(days=4)).replace(day=1) - DAY
        payday = last_day
        while payday.weekday() >= 5:
            payday -= DAY
        recurring = (
            (month + timedelta(days=rng.randint(0, 2)), "Apartment rent / PG", RENT, 20_000),
            (month.replace(day=8), "BESCOM electricity", BILLS, rng.randint(2320, 2770)),
            (month.replace(day=10), "Home Wi-Fi", BILLS, 1299),
            (month.replace(day=15), "Mobile plan", BILLS, 999),
        )
        rows.extend(
            _expense(user, day, merchant, category, amount, is_essential=True)
            for day, merchant, category, amount in recurring if start <= day <= end
        )
        investment_day = month.replace(day=5)
        if start <= investment_day <= end:
            rows.append(_expense(
                user, investment_day, "Monthly investment contribution", INVESTMENTS, 30_000,
                transaction_type=TransactionType.INVESTMENT_CONTRIBUTION,
            ))
        if start <= payday <= end:
            rows.append(_expense(
                user, payday, "Kaveri Software Works payroll", SALARY, MONTHLY_INCOME,
                transaction_type=TransactionType.INCOME,
            ))
        month = last_day + DAY
    return rows


def _daily_spend(
    rng: Random, user: User, start: date, end: date,
) -> tuple[list[Transaction], list[Transaction]]:
    food_orders = []
    expenses = []
    # Two higher-spend weeks give later budget logic a signal in the underlying purchases.
    high_spend_weeks = (2, 7)
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        weekend = day.weekday() >= 5
        busier_week = offset // 7 in high_spend_weeks
        if rng.random() < (0.86 if busier_week else 0.65 if weekend else 0.52):
            meal_slot = rng.choices(tuple(MENUS), weights=(1, 3, 1, 6))[0]
            merchant, main, side = rng.choice(MENUS[meal_slot])
            platform = rng.choice(FOOD_PLATFORMS)
            portions = rng.choices((1, 2), weights=(6, 5) if weekend or busier_week else (9, 3))[0]
            lines = [_receipt(main[0], portions, _varied_price(rng, Decimal(main[1]), 7), unit="portion")]
            if rng.random() < 0.72:
                lines.append(_receipt(side[0], 1, _varied_price(rng, Decimal(side[1]), 7), unit="portion"))
            fee = Decimal(rng.choices((0, 24, 39, 49, 65), weights=(2, 2, 3, 3, 1))[0])
            food_orders.append(_order(user, day, merchant, platform, lines, fee, meal_slot=meal_slot))

        if not weekend and rng.random() < 0.76:
            public_transport, fare = rng.choice((
                ("Namma Metro", (30, 40, 50, 60, 70)), ("BMTC bus", (15, 20, 25, 30)),
            ))
            expenses.append(_expense(user, day, public_transport, TRANSPORT, rng.choice(fare) * 2, is_essential=True))
        if rng.random() < (0.42 if weekend else 0.16):
            cab = rng.choice(("Uber", "Ola", "Rapido"))
            expenses.append(_expense(user, day, cab, TRANSPORT, rng.randint(140, 560), platform=cab))
        if rng.random() < (0.58 if weekend else 0.10):
            merchant, low, high = rng.choice((
                ("Cinema tickets", 320, 1100), ("Bookshop", 280, 850),
                ("Salon", 480, 1600), ("Live music tickets", 650, 1850),
                ("Clothing store", 900, 2700),
            ))
            expenses.append(_expense(user, day, merchant, PERSONAL, rng.randint(low, high)))
    return food_orders, expenses
