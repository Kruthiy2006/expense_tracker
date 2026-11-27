import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.models.enums import BudgetCategory
from app.schemas.assistant import AssistantIntent
from app.schemas.expense_api import CENT

MAX_MONEY = Decimal("999999999999.99")

MONTH_NAMES = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

CATEGORY_ALIASES: tuple[tuple[BudgetCategory, tuple[str, ...]], ...] = (
    (BudgetCategory.FOOD, ("food & groceries", "food and groceries", "groceries", "grocery", "food")),
    (BudgetCategory.RENT, ("rent / pg", "rent/pg", "rent", "pg", "housing", "apartment")),
    (BudgetCategory.TRANSPORT, ("transport", "transportation", "commute", "cabs", "cab", "metro", "uber", "ola", "rapido", "bus")),
    (BudgetCategory.BILLS, ("bills & essentials", "bills and essentials", "bills", "bill", "utilities", "electricity", "wifi", "wi-fi", "internet", "mobile plan", "essentials")),
    (BudgetCategory.PERSONAL, ("personal & entertainment", "personal and entertainment", "entertainment", "leisure", "personal", "cinema", "movies", "bookshop", "salon")),
    (BudgetCategory.SAVINGS, ("savings & investments", "savings and investments", "investments", "investment", "sip")),
    (BudgetCategory.EMERGENCY, ("emergency / flexible fund", "emergency fund", "flexible fund", "emergency")),
)

MUTATION_PATTERNS = (
    r"\b(?:set|change|update|modify|edit|adjust|increase|decrease|raise|lower)\b.*\b(?:budgets?|allocations?|caps?|limits?)\b",
    r"\b(?:place|submit|approve|checkout|check out|confirm)\b.*\b(?:orders?|carts?)\b",
    r"\b(?:add|create|record|log|delete|remove|drop|truncate|alter|insert)\b.*\b(?:transactions?|expenses?|receipts?|tables?|rows?|records?|budgets?|users?)\b",
)

SQL_INJECTION_PATTERNS = (
    r";\s*(?:select|drop|delete|insert|update|alter|union|exec|pragma)\b",
    r"\bunion\s+all\s+select\b",
    r"\bunion\s+select\b",
    r"\bdrop\s+table\b",
    r"\bdelete\s+from\b",
    r"\bselect\s+\*?\s*from\b",
    r"'\s*or\s+['\d]+\s*=\s*['\d]+",
    r"--\s*$",
)

AFFORDABILITY_RE = re.compile(
    r"\b(?:afford|hypothetical|what if i (?:spend|buy|pay|book|take)|can i (?:buy|spend|pay for|book|manage)|"
    r"enough cash (?:for|to)|fit (?:a|an|the)?\s*(?:purchase|expense|trip))\b",
    re.IGNORECASE,
)
SMART_CART_RE = re.compile(
    r"\b(?:smart[- ]?cart|suggested cart|grocery cart|cheapest|lowest|compare|comparison|best platform|which(?: grocery)? platform)\b",
    re.IGNORECASE,
)
SMART_CART_CONTEXT_RE = re.compile(
    r"\b(?:cart|platform|platforms|blinkit|zepto|instamart|grocery|groceries|shopping|basket)\b",
    re.IGNORECASE,
)
UPCOMING_GROCERIES_RE = re.compile(
    r"\b(?:due|upcoming|repurchase|reorder|re-order|run(?:ning)?\s+(?:out|low)|need to buy|buy next|next purchase|cadence|restock)\b",
    re.IGNORECASE,
)
GROCERY_SUBJECT_RE = re.compile(
    r"\b(?:grocer(?:y|ies)|sku|skus|item|items|staple|staples|milk|eggs?|bread|rice|coffee|oil|vegetables?|shopping|purchases?)\b",
    re.IGNORECASE,
)
OVERSPENDING_RE = re.compile(
    r"\b(?:overspend\w*|over[- ]?budget|exceed\w*|above budget|breach\w*|going over|spending too much)\b",
    re.IGNORECASE,
)
REMAINING_BUDGET_RE = re.compile(
    r"\b(?:left|remaining|balance|room left|still available|budget left|allocation left|how much (?:is )?left)\b",
    re.IGNORECASE,
)
BUDGET_WORD_RE = re.compile(r"\b(?:budget|allocation|allocations|cap|limit)\b", re.IGNORECASE)
FOOD_DELIVERY_RE = re.compile(
    r"\b(?:food delivery|swiggy|zomato|takeout|takeaway|food orders?|ordering food|ordered food|meal delivery|delivery orders?)\b",
    re.IGNORECASE,
)
INCOME_CASH_RE = re.compile(
    r"\b(?:income|salary|unallocated|available cash|cash left|cash available|free cash|savings rate|earn(?:ed|ing)?|surplus|deficit|cash ?flow)\b|"
    r"\bcash\b.*\b(?:left|remaining|available)\b",
    re.IGNORECASE,
)
SPENDING_WORD_RE = re.compile(
    r"\b(?:spend\w*|spent|expense\w*|cost\w*|paid|outflow|how much|total|summary|overview|breakdown)\b",
    re.IGNORECASE,
)
CATEGORY_BREAKDOWN_RE = re.compile(
    r"\b(?:category[- ]?wise|by category|per category|each category|top categories|spending categories|categories)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedPeriod:
    kind: str
    label: str
    start_date: date
    end_date: date
    explicit: bool = False


@dataclass(frozen=True)
class ParsedQuery:
    intent: AssistantIntent
    period: ParsedPeriod
    category: str | None = None
    amount: Decimal | None = None
    amount_error: str | None = None
    platform: str | None = None
    is_mutation_request: bool = False


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def _month_label(first: date) -> str:
    return first.strftime("%B %Y")


def _short_range_label(start: date, end: date) -> str:
    if start == end:
        return start.strftime("%d %b %Y").lstrip("0")
    if start.year == end.year:
        return f"{start.strftime('%d %b').lstrip('0')} – {end.strftime('%d %b %Y').lstrip('0')}"
    return f"{start.strftime('%d %b %Y').lstrip('0')} – {end.strftime('%d %b %Y').lstrip('0')}"


def extract_period(message: str, today: date) -> ParsedPeriod:
    lower = message.casefold()

    # 1. Explicit ISO date range: YYYY-MM-DD to YYYY-MM-DD
    range_match = re.search(
        r"\b(\d{4}-\d{2}-\d{2})\s*(?:to|through|until|-|–)\s*(\d{4}-\d{2}-\d{2})\b",
        lower,
    )
    if range_match:
        try:
            start = date.fromisoformat(range_match.group(1))
            end = date.fromisoformat(range_match.group(2))
            if start <= end and (end - start).days <= 366:
                return ParsedPeriod("date_range", _short_range_label(start, end), start, end, explicit=True)
        except ValueError:
            pass

    # 2. Explicit YYYY-MM month
    ym_match = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", lower)
    if ym_match:
        year, month = int(ym_match.group(1)), int(ym_match.group(2))
        start, end = _month_bounds(year, month)
        return ParsedPeriod("explicit_month", _month_label(start), start, end, explicit=True)

    # 3. Relative day / week / month expressions
    if re.search(r"\btoday\b", lower):
        return ParsedPeriod("today", f"Today ({_short_range_label(today, today)})", today, today, explicit=True)
    if re.search(r"\byesterday\b", lower):
        day = today - timedelta(days=1)
        return ParsedPeriod("yesterday", f"Yesterday ({_short_range_label(day, day)})", day, day, explicit=True)

    if re.search(r"\b(?:this|current)\s+week\b", lower):
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
        return ParsedPeriod("this_week", f"This week ({_short_range_label(start, end)})", start, end, explicit=True)
    if re.search(r"\b(?:last|previous)\s+week\b", lower):
        end = today - timedelta(days=today.weekday() + 1)
        start = end - timedelta(days=6)
        return ParsedPeriod("last_week", f"Last week ({_short_range_label(start, end)})", start, end, explicit=True)
    if re.search(r"\b(?:next|coming)\s+week\b", lower):
        end = today + timedelta(days=7)
        return ParsedPeriod("next_week", f"Next 7 days ({_short_range_label(today, end)})", today, end, explicit=True)

    next_days = re.search(r"\bnext\s+(\d{1,3})\s+days?\b", lower)
    if next_days:
        count = max(1, min(90, int(next_days.group(1))))
        end = today + timedelta(days=count)
        return ParsedPeriod("next_days", f"Next {count} days ({_short_range_label(today, end)})", today, end, explicit=True)

    last_days = re.search(r"\b(?:last|past)\s+(\d{1,3})\s+days?\b", lower)
    if last_days:
        count = max(1, min(366, int(last_days.group(1))))
        start = today - timedelta(days=count - 1)
        return ParsedPeriod("last_days", f"Last {count} days ({_short_range_label(start, today)})", start, today, explicit=True)

    if re.search(r"\b(?:last|previous)\s+month\b", lower):
        prev_end = today.replace(day=1) - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        return ParsedPeriod("last_month", _month_label(prev_start), prev_start, prev_end, explicit=True)

    if re.search(r"\b(?:this|current)\s+month\b", lower):
        start, end = _month_bounds(today.year, today.month)
        return ParsedPeriod("this_month", _month_label(start), start, end, explicit=True)

    # 4. Named month, with optional 4-digit year (e.g., "October 2026", "in Oct")
    month_pattern = "|".join(sorted(MONTH_NAMES, key=len, reverse=True))
    named_month = re.search(rf"\b({month_pattern})\b(?:\s+(20\d{{2}}))?", lower)
    if named_month:
        token = named_month.group(1)
        # Avoid interpreting modal verb "may" (e.g. "may I afford") as May unless preceded by in/for/of/during or followed by a year.
        prefix = lower[: named_month.start()]
        if token != "may" or named_month.group(2) or re.search(r"\b(?:in|for|of|during)\s+$", prefix):
            month = MONTH_NAMES[token]
            if named_month.group(2):
                year = int(named_month.group(2))
            else:
                year = today.year if month <= today.month else today.year - 1
            start, end = _month_bounds(year, month)
            return ParsedPeriod("explicit_month", _month_label(start), start, end, explicit=True)

    start, end = _month_bounds(today.year, today.month)
    return ParsedPeriod("default", _month_label(start), start, end, explicit=False)


def extract_category(message: str, known_categories: tuple[str, ...] = ()) -> str | None:
    lower = message.casefold()
    # Check full canonical names first.
    for category in BudgetCategory:
        if category.value.casefold() in lower:
            return category.value

    # Check curated aliases (longest phrases first within each category).
    for category, aliases in CATEGORY_ALIASES:
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lower):
                return category.value

    # Check any additional custom categories from the user's ledger (strictly matched against DB strings).
    for name in sorted(known_categories, key=len, reverse=True):
        if name and re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", lower):
            return name
    return None


def _parse_number(raw: str, suffix: str | None) -> Decimal | None:
    cleaned = raw.replace(",", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    scale = (suffix or "").casefold()
    if scale == "k":
        value *= Decimal("1000")
    elif scale in {"lakh", "lakhs", "lac", "lacs"}:
        value *= Decimal("100000")
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def extract_amount(message: str) -> tuple[Decimal | None, str | None]:
    # Strip ISO dates so YYYY-MM-DD numbers are not misparsed as currency amounts.
    scrubbed = re.sub(r"\b\d{4}-\d{2}(?:-\d{2})?\b", " ", message)

    # 1. Explicit currency prefix: INR 12000, Rs. 12,000, ₹12000, ₹ 12.5k
    prefix_match = re.search(
        r"(?:₹|\b(?:inr|rs\.?|rupees?)\b)\s*(-?\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?)?\b",
        scrubbed,
        re.IGNORECASE,
    )
    if prefix_match:
        amount = _parse_number(prefix_match.group(1), prefix_match.group(2))
        return _validate_amount(amount)

    # 2. Explicit currency suffix: 12000 INR, 12,000 rupees, 1.5 lakh
    suffix_match = re.search(
        r"(-?\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?)?\s*(?:₹|\b(?:inr|rs\.?|rupees?)\b)",
        scrubbed,
        re.IGNORECASE,
    )
    if suffix_match:
        amount = _parse_number(suffix_match.group(1), suffix_match.group(2))
        return _validate_amount(amount)

    # 3. Bare number with k/lakh suffix (e.g. "afford a 12k trip")
    scaled_match = re.search(r"(-?\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?)\b", scrubbed, re.IGNORECASE)
    if scaled_match:
        amount = _parse_number(scaled_match.group(1), scaled_match.group(2))
        return _validate_amount(amount)

    # 4. Bare number in affordability phrasing (excluding "N days/weeks/months" and 4-digit years next to month names)
    if AFFORDABILITY_RE.search(scrubbed):
        no_durations = re.sub(r"\b\d+\s+(?:days?|weeks?|months?|years?)\b", " ", scrubbed, flags=re.IGNORECASE)
        month_pattern = "|".join(sorted(MONTH_NAMES, key=len, reverse=True))
        no_durations = re.sub(rf"\b(?:{month_pattern})\s+20\d{{2}}\b", " ", no_durations, flags=re.IGNORECASE)
        bare_match = re.search(r"(-?\d[\d,]*(?:\.\d+)?)", no_durations)
        if bare_match:
            amount = _parse_number(bare_match.group(1), None)
            return _validate_amount(amount)

    return None, None


def _validate_amount(amount: Decimal | None) -> tuple[Decimal | None, str | None]:
    if amount is None:
        return None, "Please enter a valid rupee amount."
    if amount <= 0:
        return None, "Please enter a positive rupee amount greater than zero."
    if amount > MAX_MONEY:
        return None, "That amount exceeds the supported calculation range."
    return amount, None


def _extract_platform(message: str) -> str | None:
    lower = message.casefold()
    if "swiggy instamart" in lower or "instamart" in lower:
        return "Swiggy Instamart"
    for name in ("Swiggy", "Zomato", "Blinkit", "Zepto"):
        if re.search(rf"\b{name.casefold()}\b", lower):
            return name
    return None


def _is_sql_injection_probe(message: str) -> bool:
    return any(re.search(pattern, message, re.IGNORECASE) for pattern in SQL_INJECTION_PATTERNS)


def _is_mutation_request(message: str) -> bool:
    return any(re.search(pattern, message, re.IGNORECASE) for pattern in MUTATION_PATTERNS)


def parse_question(message: str, today: date, known_categories: tuple[str, ...] = ()) -> ParsedQuery:
    period = extract_period(message, today)
    if _is_sql_injection_probe(message):
        return ParsedQuery(intent="unsupported", period=period)
    if _is_mutation_request(message):
        return ParsedQuery(intent="unsupported", period=period, is_mutation_request=True)

    category = extract_category(message, known_categories)
    amount, amount_error = extract_amount(message)
    platform = _extract_platform(message)

    # 1. Hypothetical expense affordability
    if AFFORDABILITY_RE.search(message):
        return ParsedQuery(
            intent="affordability_check", period=period, category=category, amount=amount, amount_error=amount_error,
        )

    # 2. Smart-cart price comparisons
    if SMART_CART_RE.search(message) and (SMART_CART_CONTEXT_RE.search(message) or "smart" in message.casefold()):
        return ParsedQuery(intent="smart_cart_comparison", period=period, platform=platform)

    # 3. Upcoming grocery purchases
    if UPCOMING_GROCERIES_RE.search(message) and (GROCERY_SUBJECT_RE.search(message) or "due" in message.casefold()):
        return ParsedQuery(intent="upcoming_groceries", period=period)

    # 4. Overspending analysis
    if OVERSPENDING_RE.search(message):
        return ParsedQuery(intent="overspending_analysis", period=period, category=category)

    # 5. Remaining category budget
    if (REMAINING_BUDGET_RE.search(message) and (BUDGET_WORD_RE.search(message) or category is not None)) or (
        BUDGET_WORD_RE.search(message) and category is not None and not SPENDING_WORD_RE.search(message)
    ):
        return ParsedQuery(intent="remaining_budget", period=period, category=category)

    # 6. Food delivery spending (explicit Swiggy / Zomato / food delivery queries)
    if FOOD_DELIVERY_RE.search(message):
        return ParsedQuery(intent="food_delivery_spending", period=period, platform=platform)

    # 7. Monthly income and unallocated cash
    if INCOME_CASH_RE.search(message) and category != BudgetCategory.SAVINGS.value:
        return ParsedQuery(intent="income_and_cash", period=period)

    # 8. Category-wise spending (specific category or category breakdown)
    if CATEGORY_BREAKDOWN_RE.search(message) or (category is not None and SPENDING_WORD_RE.search(message)):
        return ParsedQuery(intent="category_spending", period=period, category=category)

    # 9. General current spending summary
    if SPENDING_WORD_RE.search(message):
        return ParsedQuery(intent="spending_summary", period=period)

    # Secondary budget catch-all (e.g. "How is my budget looking?")
    if BUDGET_WORD_RE.search(message):
        return ParsedQuery(intent="remaining_budget", period=period, category=category)

    return ParsedQuery(intent="unsupported", period=period)
