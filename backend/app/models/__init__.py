"""Import all ORM models so Alembic sees the complete metadata."""

from app.models.base import Base
from app.models.cart import SmartCartApproval, SmartCartItem, SmartCartOrder
from app.models.expense import BudgetAllocation, ReceiptItem, Transaction
from app.models.insight import AIInsight
from app.models.product import Product, ProductSKU, SKUCadenceProfile, SKUCatalogPrice
from app.models.user import User

__all__ = [
    "AIInsight",
    "Base",
    "BudgetAllocation",
    "Product",
    "ProductSKU",
    "ReceiptItem",
    "SKUCadenceProfile",
    "SKUCatalogPrice",
    "SmartCartApproval",
    "SmartCartItem",
    "SmartCartOrder",
    "Transaction",
    "User",
]
