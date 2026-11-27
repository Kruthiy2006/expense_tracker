import hashlib
import json
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import ProductSKU, ReceiptItem, SKUCatalogPrice, SmartCartApproval, SmartCartItem
from app.models import SmartCartOrder, Transaction, User
from app.models.enums import BudgetCategory, SmartCartStatus
from app.schemas.expense_api import ReceiptEntry, TransactionWithReceiptCreate
from app.schemas.lifestyle import CadencePrediction
from app.schemas.shopping import (
    MAX_CART_LINES, MAX_CART_PACKS, ApprovalInvoice, CartApprovalRequest, CartApprovalResponse, CartEdit, CartItemEdit,
    CartView, ProductChoice, ShoppingLine, ShoppingPlatform, ShoppingResponse,
)
from app.services.budget import monthly_category_balance
from app.services.cadence import current_predictions, eligible_purchase_history
from app.services.cart_pricing import ZERO, quote_platform
from app.services.demo_user import DemoUserScope
from app.services.transactions import stage_transaction
from app.utils.dates import today_in_bengaluru

OVERDUE_CONFIDENCE = Decimal("0.40")
MAX_MONEY = Decimal("999999999999.99")


class CartError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def _currency(session: Session, scope: DemoUserScope) -> str:
    return session.scalar(scope.select(User).with_only_columns(User.currency))


def _draft(session: Session, scope: DemoUserScope, cart_id: int | None = None) -> SmartCartOrder | None:
    query = scope.select(SmartCartOrder).options(selectinload(SmartCartOrder.items))
    if cart_id is not None:
        result = session.scalar(query.where(SmartCartOrder.id == cart_id))
        if result is None:
            raise CartError("Cart not found", 404)
        return result
    return session.scalar(query.where(SmartCartOrder.status == SmartCartStatus.DRAFT).order_by(
        SmartCartOrder.id.desc(),
    ).limit(1))


def _anchors(session: Session, codes) -> dict[str, ProductSKU]:
    return {
        row.sku_code: row for row in session.scalars(select(ProductSKU).where(
            ProductSKU.sku_code.in_(codes),
        ).options(joinedload(ProductSKU.product)))
    }


def _pack_quantities(session: Session, scope: DemoUserScope, today: date, codes) -> dict[str, int]:
    history = eligible_purchase_history(scope, today).where(
        ReceiptItem.sku_code.in_(codes), func.lower(ReceiptItem.unit).in_(("pack", "item", "each")),
    ).with_only_columns(ReceiptItem.sku_code, Transaction.date, ReceiptItem.quantity)
    by_sku = {}
    for code, day, amount in session.execute(history):
        days = by_sku.setdefault(code, {})
        days[day] = days.get(day, ZERO) + amount
    return {
        code: min(MAX_CART_PACKS, max(1, int(median(
            [days[day] for day in sorted(days, reverse=True)[:8]],
        ).quantize(Decimal(1), rounding=ROUND_HALF_UP))))
        for code, days in by_sku.items()
    }


def _suggest(
    session: Session, scope: DemoUserScope, today: date, predictions: list[CadencePrediction],
) -> list[CartItemEdit]:
    due = sorted(
        (row for row in predictions if row.days_until_due <= 3
         and (row.days_until_due >= 0 or row.confidence_score >= OVERDUE_CONFIDENCE)),
        key=lambda row: (row.days_until_due, -row.confidence_score, row.sku_code),
    )
    anchors = _anchors(session, [row.sku_code for row in due])
    by_family = {}
    for row in due:
        if sku := anchors.get(row.sku_code):
            by_family.setdefault(sku.product_id, sku.sku_code)
    codes = list(by_family.values())[:MAX_CART_LINES]
    quantities = _pack_quantities(session, scope, today, codes)
    return [CartItemEdit(sku_code=code, quantity=quantities.get(code, 1), is_included=True) for code in codes]


def _edits(cart: SmartCartOrder) -> list[CartItemEdit]:
    return [
        CartItemEdit(
            sku_code=row.sku_code, quantity=min(MAX_CART_PACKS, max(1, int(row.quantity.to_integral_value(rounding=ROUND_HALF_UP)))),
            is_included=row.is_included,
            preferred_sku_code=None if row.use_best_equivalent else row.alternative_sku_code or row.sku_code,
        )
        for row in cart.items
    ]


def _selected_platform(cart: SmartCartOrder) -> ShoppingPlatform | None:
    return next((platform for platform in ShoppingPlatform if platform == cart.selected_platform), None)


def _cart_view(
    session: Session, currency: str, predictions: list[CadencePrediction], edits: list[CartItemEdit],
    *, cart_id: int | None = None, platform: ShoppingPlatform | None = None,
) -> CartView:
    anchors = _anchors(session, [row.sku_code for row in edits])
    families = {}
    for row in session.scalars(select(ProductSKU).where(
        ProductSKU.product_id.in_({sku.product_id for sku in anchors.values()}),
    ).order_by(ProductSKU.item_name, ProductSKU.sku_code)):
        families.setdefault(row.product_id, []).append(row)
    offers = session.scalars(select(SKUCatalogPrice).where(
        SKUCatalogPrice.sku_code.in_([row.sku_code for rows in families.values() for row in rows]),
        SKUCatalogPrice.currency == currency,
        SKUCatalogPrice.platform.in_(list(ShoppingPlatform)),
    ).options(joinedload(SKUCatalogPrice.sku)))
    prices = {(offer.sku_code, offer.platform): offer for offer in offers}
    forecasts = {row.sku_code: row for row in predictions}

    lines = []
    for edit in edits:
        sku = anchors[edit.sku_code]
        prediction = forecasts.get(sku.sku_code)
        choices = [
            ProductChoice(
                sku_code=choice.sku_code, item_name=choice.item_name, brand=choice.brand,
                package_quantity=choice.package_quantity,
                available_platforms=[
                    channel for channel in ShoppingPlatform
                    if (offer := prices.get((choice.sku_code, channel))) and offer.in_stock
                ],
            )
            for choice in families[sku.product_id]
        ]
        if edit.preferred_sku_code and edit.preferred_sku_code not in {row.sku_code for row in choices}:
            raise CartError("The selected SKU is outside the suggested product family")
        lines.append(ShoppingLine(
            **edit.model_dump(), item_name=sku.item_name, package_quantity=sku.package_quantity, base_unit=sku.product.base_unit,
            next_predicted_due_date=prediction.next_predicted_due_date if prediction else None,
            confidence_score=prediction.confidence_score if prediction else None, choices=choices,
        ))

    quotes = [quote_platform(channel, lines, prices) for channel in ShoppingPlatform]
    complete = [quote for quote in quotes if quote.total is not None]
    if platform is None and lines:
        platform = min(complete, key=lambda quote: quote.total).platform if complete else min(
            quotes, key=lambda quote: len(quote.unavailable_skus),
        ).platform
    selected = next((quote for quote in complete if quote.platform == platform), None)
    baseline = max((quote.total for quote in complete), default=None)
    savings = baseline - selected.total if selected is not None else None
    token = None
    if selected is not None and cart_id is not None:
        reviewed = json.dumps({
            "cart_id": cart_id, "currency": currency, "quote": selected.model_dump(mode="json"),
            "included": [edit.model_dump(mode="json") for edit in edits if edit.is_included],
            "baseline": str(baseline),
        }, sort_keys=True)
        token = hashlib.sha256(reviewed.encode("utf-8")).hexdigest()
    return CartView(
        id=cart_id, selected_platform=platform, items=lines, platforms=quotes,
        baseline_total=baseline, potential_savings=savings, quote_token=token,
    )


def _store_quote(cart: SmartCartOrder, view: CartView) -> None:
    selected = next((quote for quote in view.platforms if quote.platform == view.selected_platform), None)
    lines = {line.anchor_sku_code: line for line in selected.items} if selected else {}
    amount = selected.total if selected and selected.total is not None else ZERO
    if amount > MAX_MONEY or (view.potential_savings or ZERO) > MAX_MONEY:
        raise CartError("The quoted amount exceeds the supported total. Reduce package quantities.")
    cart.selected_platform = view.selected_platform
    cart.total_amount = amount
    cart.total_savings = view.potential_savings or ZERO
    for item in cart.items:
        line = lines.get(item.sku_code)
        item.selected_price = line.package_price if line else ZERO
        item.alternative_price = line.package_price if line and line.sku_code != item.sku_code else None
        item.alternative_brand = line.brand if line and line.sku_code != item.sku_code else None


def _overview(session: Session, scope: DemoUserScope, today: date, currency: str, cart: CartView) -> ShoppingResponse:
    last = session.scalar(scope.select(SmartCartOrder).join(
        SmartCartApproval, SmartCartApproval.cart_id == SmartCartOrder.id,
    ).with_only_columns(SmartCartApproval).order_by(
        SmartCartOrder.approved_at.desc(), SmartCartOrder.id.desc(),
    ).limit(1))
    return ShoppingResponse(
        as_of=today, currency=currency, cart=cart,
        grocery_budget=monthly_category_balance(session, scope, BudgetCategory.FOOD, today),
        latest_approval=ApprovalInvoice.model_validate(last.invoice) if last else None,
    )


def get_cart(
    session: Session, scope: DemoUserScope, *, create: bool = False, today: date | None = None,
) -> ShoppingResponse:
    if create:
        scope.lock_for_write(session)
    today = today or today_in_bengaluru()
    currency = _currency(session, scope)
    predictions = current_predictions(session, scope, as_of=today)
    existing = _draft(session, scope)
    if existing:
        view = _cart_view(
            session, currency, predictions, _edits(existing), cart_id=existing.id,
            platform=_selected_platform(existing),
        )
    else:
        edits = _suggest(session, scope, today, predictions)
        view = _cart_view(session, currency, predictions, edits)
        if create and edits:
            anchors = _anchors(session, [row.sku_code for row in edits])
            existing = SmartCartOrder(user_id=scope.user_id)
            existing.items = [
                SmartCartItem(
                    sku_code=row.sku_code, product_id=anchors[row.sku_code].product_id,
                    item_name=anchors[row.sku_code].item_name, quantity=row.quantity, selected_price=ZERO,
                )
                for row in edits
            ]
            session.add(existing)
            _store_quote(existing, view)
            session.flush()
            view = _cart_view(session, currency, predictions, edits, cart_id=existing.id, platform=view.selected_platform)
    return _overview(session, scope, today, currency, view)


def update_cart(session: Session, scope: DemoUserScope, cart_id: int, payload: CartEdit) -> ShoppingResponse:
    scope.lock_for_write(session)
    cart = _draft(session, scope, cart_id)
    if cart.status != SmartCartStatus.DRAFT:
        raise CartError("Approved carts cannot be changed", 409)
    edits = {row.sku_code: row for row in payload.items}
    if edits.keys() != {row.sku_code for row in cart.items}:
        raise CartError("Edits must match the draft's original SKU list")

    today = today_in_bengaluru()
    currency = _currency(session, scope)
    predictions = current_predictions(session, scope, as_of=today)
    view = _cart_view(
        session, currency, predictions, [edits[item.sku_code] for item in cart.items],
        cart_id=cart.id, platform=payload.selected_platform,
    )
    for item in cart.items:
        edit = edits[item.sku_code]
        item.quantity = edit.quantity
        item.is_included = edit.is_included
        item.use_best_equivalent = edit.preferred_sku_code is None
        item.alternative_sku_code = edit.preferred_sku_code if edit.preferred_sku_code != item.sku_code else None
    _store_quote(cart, view)
    return _overview(session, scope, today, currency, view)


def approve_cart(session: Session, scope: DemoUserScope, payload: CartApprovalRequest) -> CartApprovalResponse:
    scope.lock_for_write(session)
    cart = _draft(session, scope, payload.cart_id)
    today = today_in_bengaluru()
    if saved := session.get(SmartCartApproval, cart.id):
        return CartApprovalResponse(
            approval=ApprovalInvoice.model_validate(saved.invoice),
            grocery_budget=monthly_category_balance(session, scope, BudgetCategory.FOOD, today),
        )
    if cart.status != SmartCartStatus.DRAFT:
        raise CartError("This cart is already approved", 409)

    view = _cart_view(
        session, _currency(session, scope), [], _edits(cart), cart_id=cart.id, platform=_selected_platform(cart),
    )
    quote = next((row for row in view.platforms if row.platform == view.selected_platform), None)
    if quote is None or quote.total is None:
        raise CartError("Choose a platform that can fulfil all included items", 409)
    if payload.quote_token != view.quote_token:
        raise CartError("The cart quote changed. Review the updated prices before approving.", 409)
    if len(quote.items) > MAX_CART_LINES:
        raise CartError("Include at most 49 products to leave room for the delivery receipt line")
    _store_quote(cart, view)

    receipt = [
        ReceiptEntry(
            sku_code=line.sku_code, item_name=line.item_name, brand=line.brand,
            quantity=line.package_count, unit="pack", unit_price=line.package_price,
        )
        for line in quote.items
    ]
    if quote.delivery_fee:
        receipt.append(ReceiptEntry(
            item_name="Delivery fee", category="Delivery Fee", quantity=1, unit="fee", unit_price=quote.delivery_fee,
        ))
    transaction = stage_transaction(session, scope, TransactionWithReceiptCreate(
        date=today, merchant=f"{quote.platform} demo cart #{cart.id} (simulated)", platform=quote.platform,
        category=BudgetCategory.FOOD, amount=quote.total, is_essential=True, receipt_items=receipt,
        notes="Simulated grocery order",
    ))
    cart.status = SmartCartStatus.APPROVED
    cart.approved_at = datetime.now(timezone.utc)
    invoice = ApprovalInvoice(
        cart_id=cart.id, transaction_id=transaction.id, transaction_date=today, approved_at=cart.approved_at,
        quote=quote, baseline_total=view.baseline_total, potential_savings=cart.total_savings,
    )
    session.add(SmartCartApproval(cart_id=cart.id, transaction_id=transaction.id, invoice=invoice.model_dump(mode="json")))
    session.flush()
    return CartApprovalResponse(
        approval=invoice, grocery_budget=monthly_category_balance(session, scope, BudgetCategory.FOOD, today),
    )
