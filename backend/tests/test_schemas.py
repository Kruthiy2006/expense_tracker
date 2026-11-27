from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.enums import TransactionType
from app.schemas.cart import SmartCartItemCreate, SmartCartOrderCreate, SmartCartOrderUpdate
from app.schemas.expense import ReceiptItemCreate, TransactionCreate, TransactionUpdate
from app.schemas.insight import AIInsightCreate
from app.schemas.product import ProductSKUUpdate, SKUCadenceProfileUpdate
from app.schemas.user import UserUpdate


def test_transaction_creation_parses_decimal_and_rejects_untrusted_ownership():
    data = {
        "date": "2026-07-16", "merchant": "  Market  ", "category": "groceries",
        "amount": "12.35", "transaction_type": "CONSUMPTION_EXPENSE",
    }
    record = TransactionCreate.model_validate(data)
    assert record.amount == Decimal("12.35")
    assert record.merchant == "Market"
    assert record.transaction_type is TransactionType.CONSUMPTION_EXPENSE
    with pytest.raises(ValidationError, match="user_id"):
        TransactionCreate.model_validate(data | {"user_id": 42})


@pytest.mark.parametrize("amount", ["-1", "0.001", "1000000000000.00", "NaN", "Infinity"])
def test_money_rejects_invalid_amounts(amount):
    with pytest.raises(ValidationError, match="amount"):
        TransactionUpdate(amount=amount)


def test_patch_distinguishes_omitted_fields_from_explicit_null():
    assert TransactionUpdate().model_dump(exclude_unset=True) == {}
    assert TransactionUpdate(notes=None).model_dump(exclude_unset=True) == {"notes": None}
    with pytest.raises(ValidationError, match="cannot be null"):
        TransactionUpdate(amount=None)


@pytest.mark.parametrize(
    ("schema", "payload", "field"),
    [
        (UserUpdate, {"currency": "USD"}, "currency"),
        (ProductSKUUpdate, {"package_quantity": "100"}, "package_quantity"),
        (SmartCartOrderCreate, {"status": "APPROVED"}, "status"),
        (SmartCartOrderUpdate, {"approved_at": "2026-07-16T00:00:00Z"}, "approved_at"),
    ],
)
def test_write_schemas_reject_protected_fields(schema, payload, field):
    with pytest.raises(ValidationError, match=field):
        schema.model_validate(payload)


def test_receipt_validates_quantity_and_disallows_parent_in_payload():
    data = {"item_name": "Oats", "category": "food", "unit": "pack", "unit_price": "2.50", "total_price": "2.50"}
    assert ReceiptItemCreate(**data, quantity="0.125").quantity == Decimal("0.125")
    with pytest.raises(ValidationError, match="quantity"):
        ReceiptItemCreate(**data, quantity="0")
    with pytest.raises(ValidationError, match="transaction_id"):
        ReceiptItemCreate(**data, quantity="1", transaction_id=8)


def test_cart_item_and_cadence_validate_related_fields():
    with pytest.raises(ValidationError, match="alternative SKU"):
        SmartCartItemCreate(sku_code="A", alternative_sku_code="A", item_name="Oats", quantity=1, selected_price=10)
    with pytest.raises(ValidationError, match="next due date"):
        SKUCadenceProfileUpdate(last_purchased_date="2026-07-17", next_predicted_due_date="2026-07-16")


def test_insight_payload_requires_json_object():
    data = {"insight_type": "spending", "severity": "info", "title": "Insight", "description": "Description"}
    assert AIInsightCreate(**data, action_payload_json={"enabled": [True]}).action_payload_json == {"enabled": [True]}
    with pytest.raises(ValidationError, match="action_payload_json"):
        AIInsightCreate(**data, action_payload_json=["invalid"])
    with pytest.raises(ValidationError, match="finite"):
        AIInsightCreate(**data, action_payload_json={"value": float("nan")})
