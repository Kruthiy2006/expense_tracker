from dataclasses import dataclass
from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import (
    AIInsight,
    Base,
    BudgetAllocation,
    ReceiptItem,
    SKUCadenceProfile,
    SmartCartItem,
    SmartCartOrder,
    Transaction,
    User,
)

Model = TypeVar("Model", bound=Base)
DIRECT_USER_MODELS = {AIInsight, BudgetAllocation, SKUCadenceProfile, SmartCartOrder, Transaction}


@dataclass(frozen=True)
class DemoUserScope:
    user_id: int

    def lock_for_write(self, session: Session) -> None:
        connection = session.connection()
        if connection.dialect.name == "sqlite":
            if not connection.connection.driver_connection.in_transaction:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif connection.dialect.name == "postgresql":
            # A NO KEY UPDATE lock is compatible with foreign-key checks against this user.
            session.execute(self.select(User).with_only_columns(User.id).with_for_update(key_share=True))

    def select(self, model: type[Model]) -> Select[tuple[Model]]:
        if model is User:
            return select(model).where(User.id == self.user_id)
        if model in DIRECT_USER_MODELS:
            return select(model).where(model.user_id == self.user_id)
        if model is ReceiptItem:
            return select(model).where(ReceiptItem.transaction.has(Transaction.user_id == self.user_id))
        if model is SmartCartItem:
            return select(model).where(SmartCartItem.cart.has(SmartCartOrder.user_id == self.user_id))
        raise ValueError(f"No demo-user ownership rule for {model.__name__}")
