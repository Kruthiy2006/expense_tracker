from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from app.models import SKUCatalogPrice
from app.schemas.shopping import PlatformQuote, QuotedLine, ShoppingLine, ShoppingPlatform

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class _Offer:
    line: QuotedLine
    delivery_fee: Decimal
    excess_quantity: Decimal


def _offered_line(item: ShoppingLine, price: SKUCatalogPrice) -> _Offer:
    sku = price.sku
    requested = item.quantity * item.package_quantity
    count = int((requested / sku.package_quantity).to_integral_value(rounding=ROUND_CEILING))
    return _Offer(
        line=QuotedLine(
            anchor_sku_code=item.sku_code, sku_code=sku.sku_code, item_name=sku.item_name, brand=sku.brand,
            base_unit=item.base_unit, package_quantity=sku.package_quantity, package_count=count,
            package_price=price.price, price_per_base_unit=(price.price / sku.package_quantity).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP,
            ),
            subtotal=price.price * count,
        ),
        delivery_fee=price.delivery_fee, excess_quantity=sku.package_quantity * count - requested,
    )


def quote_platform(
    platform: ShoppingPlatform, lines: list[ShoppingLine], prices: dict[tuple[str, str], SKUCatalogPrice],
) -> PlatformQuote:
    groups = []
    missing = []
    for item in lines:
        if not item.is_included:
            continue
        codes = [item.preferred_sku_code] if item.preferred_sku_code else [choice.sku_code for choice in item.choices]
        offers = [
            offer
            for code in codes
            if (price := prices.get((code, platform))) is not None and price.in_stock
            if (offer := _offered_line(item, price)).line.package_count <= 999_999_999
        ]
        if offers:
            groups.append(offers)
        else:
            missing.append(item.sku_code)

    if not groups or missing:
        return PlatformQuote(
            platform=platform, items=[], unavailable_skus=missing, merchandise_total=ZERO, delivery_fee=ZERO, total=None,
        )

    def line_key(offer):
        return (offer.line.subtotal, offer.excess_quantity,
                offer.line.sku_code != offer.line.anchor_sku_code, offer.line.sku_code)

    # A feasible cart's fee is one of the quoted fees. Check each possible fee ceiling.
    first_full_fee = max(min(offer.delivery_fee for offer in group) for group in groups)
    fee_caps = sorted({offer.delivery_fee for group in groups for offer in group if offer.delivery_fee >= first_full_fee})
    baskets = [
        [min((offer for offer in group if offer.delivery_fee <= cap), key=line_key) for group in groups]
        for cap in fee_caps
    ]

    def basket_key(basket):
        subtotal = sum((offer.line.subtotal for offer in basket), ZERO)
        fee = max(offer.delivery_fee for offer in basket)
        return (subtotal + fee, fee, tuple(line_key(offer) for offer in basket))

    chosen = min(baskets, key=basket_key)
    total, fee, _ = basket_key(chosen)
    return PlatformQuote(
        platform=platform, items=[offer.line for offer in chosen], unavailable_skus=[],
        merchandise_total=total - fee, delivery_fee=fee, total=total,
    )
