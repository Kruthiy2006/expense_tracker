import logging
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.services.demo_user import DemoUserScope
from app.services.insights import refresh_insights

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TransactionCreated:
    user_id: int
    transaction_id: int
    date: date
    receipt_sku_codes: tuple[str, ...]


def refresh_after_commit(user_id: int, bind) -> None:
    try:
        with Session(bind) as session, session.begin():
            refresh_insights(session, DemoUserScope(user_id))
    except Exception:
        # The financial write is durable. The next feed read also refreshes insights.
        logger.exception("Could not refresh derived insights for demo user %s", user_id)


def recalculate_insights(event: TransactionCreated, bind) -> None:
    refresh_after_commit(event.user_id, bind)
