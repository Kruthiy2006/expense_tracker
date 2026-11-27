from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.models import ProductSKU, ReceiptItem, SKUCadenceProfile, Transaction
from app.models.enums import TransactionType
from app.schemas.expense_api import CENT
from app.schemas.lifestyle import CadencePrediction
from app.services.demo_user import DemoUserScope
from app.utils.dates import today_in_bengaluru

MIN_PURCHASE_DATES = 3
DELIVERY_FEE_CATEGORY = "delivery fee"
SCORE_PRECISION = Decimal("0.0001")


@dataclass(frozen=True)
class CadenceEstimate:
    median_interval_days: Decimal
    std_dev_days: Decimal
    last_purchased_date: date
    next_predicted_due_date: date
    confidence_score: Decimal


def estimate_cadence(purchase_dates: Iterable[date | None], *, as_of: date) -> CadenceEstimate | None:
    days = sorted({day for day in purchase_dates if day is not None and day <= as_of})
    if len(days) < MIN_PURCHASE_DATES:
        return None

    gaps = np.diff([day.toordinal() for day in days])
    median = float(np.median(gaps))
    deviation = float(np.std(gaps, ddof=0))
    frequency = 30 / (30 + median)
    sample = min(len(gaps) / 8, 1)
    consistency = 1 / (1 + deviation / median)
    confidence = sample * (0.25 * frequency + 0.75 * consistency)
    median_decimal = Decimal(str(median))
    rounded_days = int(median_decimal.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    last = days[-1]

    return CadenceEstimate(
        median_interval_days=median_decimal.quantize(CENT),
        std_dev_days=Decimal(str(deviation)).quantize(CENT, rounding=ROUND_HALF_UP),
        last_purchased_date=last,
        next_predicted_due_date=last + timedelta(days=min(rounded_days, (date.max - last).days)),
        confidence_score=Decimal(str(confidence)).quantize(SCORE_PRECISION, rounding=ROUND_HALF_UP),
    )


def eligible_purchase_history(scope: DemoUserScope, as_of: date):
    return scope.select(Transaction).join(Transaction.receipt_items).where(
        Transaction.transaction_type == TransactionType.CONSUMPTION_EXPENSE,
        Transaction.date <= as_of,
        ReceiptItem.sku_code.is_not(None),
        func.lower(ReceiptItem.category) != DELIVERY_FEE_CATEGORY,
    )


def refresh_cadence_profiles(
    session: Session, scope: DemoUserScope, sku_codes: Iterable[str], *, as_of: date | None = None,
) -> None:
    """Recalculate selected SKUs in the caller's transaction using all eligible history."""
    codes = set(sku_codes)
    if not codes:
        return
    as_of = as_of or today_in_bengaluru()
    scope.lock_for_write(session)
    history = defaultdict(list)
    rows = eligible_purchase_history(scope, as_of).with_only_columns(ReceiptItem.sku_code, Transaction.date).where(
        ReceiptItem.sku_code.in_(codes),
    ).distinct()
    for code, purchase_date in session.execute(rows):
        history[code].append(purchase_date)

    profiles = {
        profile.sku_code: profile
        for profile in session.scalars(scope.select(SKUCadenceProfile).where(SKUCadenceProfile.sku_code.in_(codes)))
    }
    names = dict(session.execute(select(ProductSKU.sku_code, ProductSKU.item_name).where(ProductSKU.sku_code.in_(codes))).all())
    for code in sorted(codes & names.keys()):
        estimate = estimate_cadence(history[code], as_of=as_of)
        profile = profiles.get(code)
        if estimate is None:
            if profile is not None:
                session.delete(profile)
            continue
        if profile is None:
            profile = SKUCadenceProfile(user_id=scope.user_id, sku_code=code)
            session.add(profile)
        profile.item_name = names[code]
        profile.median_interval_days = estimate.median_interval_days
        profile.std_dev_days = estimate.std_dev_days
        profile.last_purchased_date = estimate.last_purchased_date
        profile.next_predicted_due_date = estimate.next_predicted_due_date
        profile.confidence_score = estimate.confidence_score


def current_predictions(session: Session, scope: DemoUserScope, *, as_of: date) -> list[CadencePrediction]:
    """Backfill missing derived profiles for existing ledgers, then return their current status."""
    profiled_codes = scope.select(SKUCadenceProfile).with_only_columns(SKUCadenceProfile.sku_code)
    unprofiled = eligible_purchase_history(scope, as_of).with_only_columns(ReceiptItem.sku_code).where(
        ReceiptItem.sku_code.not_in(profiled_codes),
    ).group_by(ReceiptItem.sku_code).having(func.count(distinct(Transaction.date)) >= MIN_PURCHASE_DATES)
    if missing := session.scalars(unprofiled).all():
        refresh_cadence_profiles(session, scope, missing, as_of=as_of)
        session.flush()

    rows = session.scalars(scope.select(SKUCadenceProfile).order_by(
        SKUCadenceProfile.next_predicted_due_date, SKUCadenceProfile.item_name, SKUCadenceProfile.sku_code,
    ))
    return [_with_status(profile, as_of) for profile in rows]


def _with_status(profile: SKUCadenceProfile, as_of: date) -> CadencePrediction:
    days_until_due = (profile.next_predicted_due_date - as_of).days
    span = (profile.next_predicted_due_date - profile.last_purchased_date).days
    elapsed = (as_of - profile.last_purchased_date).days
    progress = min(100, max(0, elapsed * 100 // max(1, span)))
    status = "overdue" if days_until_due < 0 else "due" if days_until_due == 0 else "upcoming"
    return CadencePrediction(
        sku_code=profile.sku_code, item_name=profile.item_name, median_interval_days=profile.median_interval_days,
        std_dev_days=profile.std_dev_days, last_purchased_date=profile.last_purchased_date,
        next_predicted_due_date=profile.next_predicted_due_date, confidence_score=profile.confidence_score,
        status=status, days_until_due=days_until_due, progress_percent=progress,
    )
