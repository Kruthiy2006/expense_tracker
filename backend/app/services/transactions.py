from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import BudgetAllocation, ProductSKU, ReceiptItem, Transaction
from app.schemas.expense_api import (
    ReceiptSKUOption, TransactionDetail, TransactionFilters, TransactionPage, TransactionSummary,
    TransactionWithReceiptCreate,
)
from app.schemas.expense import TransactionRead
from app.services.cadence import DELIVERY_FEE_CATEGORY, refresh_cadence_profiles
from app.services.demo_user import DemoUserScope


class UnknownReceiptSKU(ValueError):
    pass


def in_period(query, bounds):
    if bounds is None:
        return query
    return query.where(Transaction.date.between(*bounds))


def transaction_summaries(session, query, *, limit, offset=0) -> list[TransactionSummary]:
    has_receipt = Transaction.receipt_items.any().label("has_receipt")
    rows = session.execute(
        query.add_columns(has_receipt).order_by(Transaction.date.desc(), Transaction.id.desc()).limit(limit).offset(offset)
    )
    return [
        TransactionSummary(**TransactionRead.model_validate(row).model_dump(), has_receipt=has_receipt)
        for row, has_receipt in rows
    ]


def list_transactions(session: Session, scope: DemoUserScope, filters: TransactionFilters) -> TransactionPage:
    owned = scope.select(Transaction)
    query = in_period(owned, filters.bounds())
    if filters.category:
        query = query.where(func.lower(Transaction.category) == filters.category.lower())
    if filters.platform:
        query = query.where(func.lower(Transaction.platform) == filters.platform.lower())
    if filters.transaction_type:
        query = query.where(Transaction.transaction_type == filters.transaction_type)
    if filters.search:
        query = query.where(or_(*(
            column.icontains(filters.search, autoescape=True)
            for column in (Transaction.merchant, Transaction.category, Transaction.platform, Transaction.notes)
        )))

    total = session.scalar(query.with_only_columns(func.count(Transaction.id)))
    categories = set(session.scalars(owned.with_only_columns(Transaction.category).distinct()))
    categories.update(session.scalars(scope.select(BudgetAllocation).with_only_columns(BudgetAllocation.category)))
    platforms = session.scalars(
        owned.with_only_columns(Transaction.platform).where(Transaction.platform.is_not(None)).distinct()
    ).all()
    skus = session.execute(select(ProductSKU.sku_code, ProductSKU.item_name).order_by(ProductSKU.item_name, ProductSKU.sku_code))
    return TransactionPage(
        total=total, page=filters.page, page_size=filters.page_size,
        items=transaction_summaries(
            session, query, limit=filters.page_size, offset=(filters.page - 1) * filters.page_size,
        ),
        categories=sorted(categories, key=lambda name: (name.casefold(), name)),
        platforms=sorted(platforms, key=lambda name: (name.casefold(), name)),
        receipt_skus=[ReceiptSKUOption(sku_code=code, item_name=name) for code, name in skus],
    )


def get_transaction(session: Session, scope: DemoUserScope, transaction_id: int) -> Transaction | None:
    return session.scalar(
        scope.select(Transaction).where(Transaction.id == transaction_id).options(selectinload(Transaction.receipt_items))
    )


def stage_transaction(
    session: Session, scope: DemoUserScope, payload: TransactionWithReceiptCreate,
) -> Transaction:
    sku_codes = {item.sku_code for item in payload.receipt_items if item.sku_code}
    if sku_codes:
        found = set(session.scalars(select(ProductSKU.sku_code).where(ProductSKU.sku_code.in_(sku_codes))))
        if missing := sku_codes - found:
            raise UnknownReceiptSKU(f"Unknown receipt SKU: {', '.join(sorted(missing))}")

    transaction = Transaction(user_id=scope.user_id, **payload.model_dump(exclude={"receipt_items"}))
    transaction.receipt_items = [
        ReceiptItem(
            **item.model_dump(exclude={"category", "total_price"}),
            category=item.category or payload.category,
            total_price=item.line_total(),
        )
        for item in payload.receipt_items
    ]
    session.add(transaction)
    session.flush()
    refresh_cadence_profiles(session, scope, {
        item.sku_code for item in transaction.receipt_items
        if item.sku_code and item.category.casefold() != DELIVERY_FEE_CATEGORY
    })
    session.flush()
    return transaction


def create_transaction(
    session: Session, scope: DemoUserScope, payload: TransactionWithReceiptCreate,
) -> TransactionDetail:
    try:
        scope.lock_for_write(session)
        transaction = stage_transaction(session, scope, payload)
        session.expire_all()
        result = TransactionDetail.model_validate(transaction)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return result
