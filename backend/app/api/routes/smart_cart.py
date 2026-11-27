from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Path
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.shopping import CartApprovalRequest, CartApprovalResponse, CartEdit, ShoppingResponse
from app.services import smart_cart, transaction_hooks

router = APIRouter(prefix="/smart-cart", tags=["Smart Shopping"])


def _commit(session, operation, *args, **kwargs):
    try:
        result = operation(session, *args, **kwargs)
        session.commit()
        return result
    except smart_cart.CartError as error:
        session.rollback()
        raise HTTPException(error.status, str(error)) from error
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "The cart could not be saved. Review the cart and try again.") from error


@router.get("")
def read_cart(session: DatabaseSession, scope: ActiveDemoUser) -> ShoppingResponse:
    return _commit(session, smart_cart.get_cart, scope)


@router.post("/draft")
def draft_cart(session: DatabaseSession, scope: ActiveDemoUser) -> ShoppingResponse:
    return _commit(session, smart_cart.get_cart, scope, create=True)


@router.post("/approve")
def approve_cart(
    payload: CartApprovalRequest, session: DatabaseSession, scope: ActiveDemoUser, background: BackgroundTasks,
) -> CartApprovalResponse:
    result = _commit(session, smart_cart.approve_cart, scope, payload)
    background.add_task(transaction_hooks.refresh_after_commit, scope.user_id, session.get_bind())
    return result


@router.put("/{cart_id}")
def update_cart(
    cart_id: Annotated[int, Path(ge=1, le=2_147_483_647)], payload: CartEdit,
    session: DatabaseSession, scope: ActiveDemoUser,
) -> ShoppingResponse:
    return _commit(session, smart_cart.update_cart, scope, cart_id, payload)
