from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Path, Query
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.expense_api import (
    DashboardResponse, DateFilters, TransactionDetail, TransactionFilters, TransactionPage,
    TransactionWithReceiptCreate,
)
from app.services import dashboard, transaction_hooks, transactions

router = APIRouter(tags=["Expense Intelligence"])


@router.get("/dashboard")
def read_dashboard(
    filters: Annotated[DateFilters, Query()], session: DatabaseSession, scope: ActiveDemoUser,
) -> DashboardResponse:
    return dashboard.get_dashboard(session, scope, filters)


@router.get("/transactions")
def list_transactions(
    filters: Annotated[TransactionFilters, Query()], session: DatabaseSession, scope: ActiveDemoUser,
) -> TransactionPage:
    return transactions.list_transactions(session, scope, filters)


@router.get("/transactions/{transaction_id}")
def read_transaction(
    transaction_id: Annotated[int, Path(ge=1, le=2_147_483_647)], session: DatabaseSession, scope: ActiveDemoUser,
) -> TransactionDetail:
    transaction = transactions.get_transaction(session, scope, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return TransactionDetail.model_validate(transaction)


@router.post("/transactions", status_code=201)
def add_transaction(
    payload: TransactionWithReceiptCreate, session: DatabaseSession, scope: ActiveDemoUser,
    background: BackgroundTasks,
) -> TransactionDetail:
    try:
        result = transactions.create_transaction(session, scope, payload)
    except transactions.UnknownReceiptSKU as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail="The transaction could not be saved with these receipt entries") from error

    event = transaction_hooks.TransactionCreated(
        user_id=scope.user_id, transaction_id=result.id, date=result.date,
        receipt_sku_codes=tuple(sorted({item.sku_code for item in result.receipt_items if item.sku_code})),
    )
    background.add_task(transaction_hooks.recalculate_insights, event, session.get_bind())
    return result
