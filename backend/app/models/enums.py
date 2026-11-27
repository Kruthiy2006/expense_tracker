from enum import StrEnum


class BudgetCategory(StrEnum):
    RENT = "Rent / PG"
    FOOD = "Food & Groceries"
    TRANSPORT = "Transport"
    BILLS = "Bills & Essentials"
    PERSONAL = "Personal & Entertainment"
    SAVINGS = "Savings & Investments"
    EMERGENCY = "Emergency / Flexible Fund"


class TransactionType(StrEnum):
    CONSUMPTION_EXPENSE = "CONSUMPTION_EXPENSE"
    INVESTMENT_CONTRIBUTION = "INVESTMENT_CONTRIBUTION"
    INCOME = "INCOME"


class SmartCartStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"


class ProductUnit(StrEnum):
    GRAM = "GRAM"
    MILLILITER = "MILLILITER"
    EACH = "EACH"
