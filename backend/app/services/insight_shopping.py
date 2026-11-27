from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import ProductSKU, ReceiptItem, SKUCatalogPrice, Transaction
from app.models.enums import TransactionType
from app.schemas.expense_api import CENT
from app.schemas.shopping import ProductChoice, ShoppingLine, ShoppingPlatform
from app.services.cadence import DELIVERY_FEE_CATEGORY
from app.services.cart_pricing import quote_platform
from app.services.demo_user import DemoUserScope
from app.services.insight_rules import ALTERNATIVE_SKU, GROCERY_BUNDLING, ZERO, InsightCandidate, RuleContext
from app.utils.platforms import delivery_platform

PLATFORMS = {delivery_platform(channel): channel for channel in ShoppingPlatform}


@dataclass(frozen=True)
class GroceryOrder:
    id: int
    date: date
    platform: ShoppingPlatform
    skus: frozenset[str]
    fee: Decimal


def _history(session: Session, scope: DemoUserScope, context: RuleContext) -> list[GroceryOrder]:
    transactions = {
        row.id: row for row in context.transactions
        if row.date >= context.today - timedelta(days=59)
        and row.transaction_type == TransactionType.CONSUMPTION_EXPENSE
        and delivery_platform(row.platform) in PLATFORMS
    }
    if not transactions:
        return []
    fees = defaultdict(lambda: ZERO)
    skus = defaultdict(set)
    # Only IDs selected through the demo-user scope above are eligible.
    lines = session.execute(select(
        ReceiptItem.transaction_id, ReceiptItem.sku_code, ReceiptItem.category, ReceiptItem.total_price,
    ).join(Transaction).where(Transaction.user_id == scope.user_id, ReceiptItem.transaction_id.in_(transactions)))
    for order_id, code, category, price in lines:
        if category.casefold() == DELIVERY_FEE_CATEGORY:
            fees[order_id] += price
        elif code:
            skus[order_id].add(code)
    return [
        GroceryOrder(
            id=row.id, date=row.date, platform=PLATFORMS[delivery_platform(row.platform)],
            skus=frozenset(skus[row.id]), fee=fees[row.id],
        )
        for row in transactions.values() if skus[row.id]
    ]


def _bundles(context, orders, originals, prices):
    purchase_days = defaultdict(set)
    for order in orders:
        for code in order.skus:
            purchase_days[code].add(order.date)
    recurring = {code for code, days in purchase_days.items() if len(days) >= 3}
    observed = defaultdict(dict)
    used_orders = defaultdict(set)
    fee_orders = sorted((order for order in orders if order.fee > 0), key=lambda row: (row.platform, row.date, row.id))
    for platform, group in groupby(fee_orders, key=lambda order: order.platform):
        channel_orders = list(group)
        for position, first in enumerate(channel_orders):
            for second in channel_orders[position + 1:]:
                if (second.date - first.date).days > 2:
                    break
                week = first.date - timedelta(days=first.date.weekday())
                for left in sorted((first.skus - second.skus) & recurring):
                    for right in sorted((second.skus - first.skus) & recurring):
                        if originals[left].product_id == originals[right].product_id:
                            continue
                        pair = tuple(sorted((left, right)))
                        key = (platform, pair)
                        if week not in observed[key] and not ({first.id, second.id} & used_orders[key]):
                            observed[key][week] = first.fee + second.fee
                            used_orders[key].update((first.id, second.id))

    candidates = {}
    for (platform, pair), pairs in sorted(observed.items()):
        left, right = (prices.get((code, platform)) for code in pair)
        if len(pairs) < 2 or left is None or right is None:
            continue
        separate = median(pairs.values()).quantize(CENT, rounding=ROUND_HALF_UP)
        combined = max(left.delivery_fee, right.delivery_fee)
        saving = separate - combined
        prior = candidates.get(pair)
        if saving <= 0 or (prior is not None and saving <= prior.potential_savings):
            continue
        names = " and ".join(originals[code].item_name for code in pair)
        candidates[pair] = InsightCandidate(
            GROCERY_BUNDLING, context.month, "info", "Bundle recurring grocery purchases",
            f"{names} were repeatedly ordered separately on {platform}. Consider ordering them together when both are needed.",
            f"At least three recorded purchase dates per SKU. The last 60 days contain {len(pairs)} non-overlapping "
            f"same-platform pairs in distinct weeks, each within two days and with both fees recorded. Median separate fees "
            f"of {context.money(separate)} minus one simulated delivery fee of {context.money(combined)} "
            "estimates savings per bundle, assuming unchanged item prices.",
            subjects=pair, potential_savings=saving,
        )
    return list(candidates.values())


def _alternative(context, anchor, options, prices) -> InsightCandidate | None:
    choices = [
        ProductChoice(
            sku_code=row.sku_code, item_name=row.item_name, brand=row.brand, package_quantity=row.package_quantity,
            available_platforms=[channel for channel in ShoppingPlatform if (row.sku_code, channel) in prices],
        )
        for row in options
    ]
    line = ShoppingLine(
        sku_code=anchor.sku_code, item_name=anchor.item_name, base_unit=anchor.product.base_unit,
        package_quantity=anchor.package_quantity, next_predicted_due_date=None, confidence_score=None,
        quantity=1, is_included=True, preferred_sku_code=anchor.sku_code, choices=choices,
    )
    alternative = line.model_copy(update={
        "preferred_sku_code": None, "choices": [row for row in choices if row.sku_code != anchor.sku_code],
    })

    def cheapest(item):
        quotes = [quote_platform(channel, [item], prices) for channel in ShoppingPlatform]
        return min((quote for quote in quotes if quote.total is not None), key=lambda quote: quote.total, default=None)

    original, substitute = cheapest(line), cheapest(alternative)
    if original is None or substitute is None or substitute.total >= original.total:
        return None
    matched = substitute.items[0]
    return InsightCandidate(
        ALTERNATIVE_SKU, context.month, "info", "Compare an equivalent grocery SKU",
        f"{matched.item_name} is a lower-cost equivalent for a pack of {anchor.item_name} in the simulated catalogue.",
        f"Cheapest in-stock original standalone quote is {context.money(original.total)} on {original.platform}. "
        f"The equivalent costs {context.money(substitute.total)} on {substitute.platform} for {matched.package_count} pack(s), "
        "rounded up to cover the original pack size. Both totals include one delivery fee in the same currency.",
        subjects=(str(anchor.product_id),), potential_savings=original.total - substitute.total,
    )


def shopping_insights(session: Session, scope: DemoUserScope, context: RuleContext) -> list[InsightCandidate]:
    orders = _history(session, scope, context)
    codes = {code for row in orders for code in row.skus}
    if not codes:
        return []
    originals = {
        item.sku_code: item for item in session.scalars(select(ProductSKU).where(
            ProductSKU.sku_code.in_(codes),
        ).options(joinedload(ProductSKU.product)))
    }
    offers = session.scalars(select(SKUCatalogPrice).join(SKUCatalogPrice.sku).where(
        ProductSKU.product_id.in_({sku.product_id for sku in originals.values()}),
        SKUCatalogPrice.in_stock.is_(True),
        SKUCatalogPrice.platform.in_(list(ShoppingPlatform)),
        SKUCatalogPrice.currency == context.budget.currency,
    ).options(joinedload(SKUCatalogPrice.sku)))
    prices = {(offer.sku_code, offer.platform): offer for offer in offers}
    families = defaultdict(dict)
    for offer in prices.values():
        families[offer.sku.product_id][offer.sku_code] = offer.sku
    recent = {}
    for order in sorted(orders, key=lambda row: (row.date, row.id), reverse=True):
        for code in sorted(order.skus):
            sku = originals[code]
            recent.setdefault(sku.product_id, sku)
    result = _bundles(context, orders, originals, prices)
    for family_id, sku in sorted(recent.items()):
        if candidate := _alternative(context, sku, families[family_id].values(), prices):
            result.append(candidate)
    return result
