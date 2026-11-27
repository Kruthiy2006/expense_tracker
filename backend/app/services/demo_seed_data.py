from dataclasses import dataclass

from app.models.enums import BudgetCategory, ProductUnit

RENT = BudgetCategory.RENT.value
FOOD = BudgetCategory.FOOD.value
TRANSPORT = BudgetCategory.TRANSPORT.value
BILLS = BudgetCategory.BILLS.value
PERSONAL = BudgetCategory.PERSONAL.value
INVESTMENTS = BudgetCategory.SAVINGS.value
EMERGENCY = BudgetCategory.EMERGENCY.value
SALARY = "Salary"

MONTHLY_INCOME = 100_000
BUDGETS = (
    (RENT, 20_000), (FOOD, 12_000), (TRANSPORT, 5_000), (BILLS, 5_000),
    (PERSONAL, 8_000), (INVESTMENTS, 30_000), (EMERGENCY, 20_000),
)
GROCERY_PLATFORMS = ("Blinkit", "Zepto", "Swiggy Instamart")
FOOD_PLATFORMS = ("Swiggy", "Zomato")
DELIVERY_FEE = "Delivery Fee"


@dataclass(frozen=True)
class Variant:
    code: str
    name: str
    brand: str
    package_quantity: int
    price_rupees: int


@dataclass(frozen=True)
class Grocery:
    key: str
    name: str
    unit: ProductUnit
    interval: tuple[int, int]
    main: Variant
    alternative: Variant


# Prices are synthetic estimates in rupees per package.
GROCERIES = (
    Grocery(
        "toned-uht-milk", "UHT toned milk", ProductUnit.MILLILITER, (2, 4),
        Variant("MILK-NANDINI-1000", "Nandini GoodLife Milk 1L", "Nandini", 1000, 76),
        Variant("MILK-AMUL-1000", "Amul Taaza Milk 1L", "Amul", 1000, 79),
    ),
    Grocery(
        "white-eggs", "White eggs", ProductUnit.EACH, (6, 8),
        Variant("EGGS-FARM-FRESH-12", "Farm Fresh Eggs 12pc", "Farm Fresh", 12, 128),
        Variant("EGGS-EGGOZ-6", "Eggoz White Eggs 6pc", "Eggoz", 6, 73),
    ),
    Grocery(
        "whole-wheat-bread", "Whole wheat bread", ProductUnit.GRAM, (6, 8),
        Variant("BREAD-HARVEST-400", "Whole Wheat Bread 400g", "Harvest Gold", 400, 58),
        Variant("BREAD-BRITANNIA-450", "Britannia Whole Wheat Bread 450g", "Britannia", 450, 64),
    ),
    Grocery(
        "vegetable-combo", "Fresh vegetables combo", ProductUnit.GRAM, (3, 4),
        Variant("VEG-FARM-1000", "Fresh Vegetables Combo 1kg", "City Harvest", 1000, 149),
        Variant("VEG-LOCAL-750", "Seasonal Vegetables Combo 750g", "Green Basket", 750, 115),
    ),
    Grocery(
        "sona-masoori-rice", "Sona Masoori rice", ProductUnit.GRAM, (29, 31),
        Variant("RICE-SUMO-5000", "Sona Masoori Rice 5kg", "Sumo", 5000, 395),
        Variant("RICE-INDIA-GATE-1000", "India Gate Sona Masoori Rice 1kg", "India Gate", 1000, 89),
    ),
    Grocery(
        "filter-coffee-blend", "Filter coffee and chicory blend", ProductUnit.GRAM, (17, 23),
        Variant("COFFEE-COTHAS-200", "Cothas Filter Coffee Powder 200g", "Cothas", 200, 148),
        Variant("COFFEE-BRU-500", "Bru Green Label Filter Coffee 500g", "Bru", 500, 335),
    ),
    Grocery(
        "refined-sunflower-oil", "Refined sunflower oil", ProductUnit.MILLILITER, (21, 27),
        Variant("OIL-SUNPURE-1000", "Sunpure Sunflower Oil 1L", "Sunpure", 1000, 142),
        Variant("OIL-FORTUNE-2000", "Fortune Sunflower Oil 2L", "Fortune", 2000, 272),
    ),
)

# Fictional restaurants and synthetic menu prices.
MENUS = {
    "Breakfast": (
        ("Malleswaram Tiffin Kitchen", ("Benne masala dosa and vada combo", 245), ("Filter coffee", 69)),
        ("Jayanagar Morning Cafe", ("Idli, vada and pongal platter", 235), ("Cold coffee", 119)),
    ),
    "Lunch": (
        ("Indiranagar Bowl Kitchen", ("Grilled paneer rice bowl", 349), ("Masala buttermilk", 75)),
        ("Koramangala Lunch House", ("Andhra chicken meals", 379), ("Chilli baby corn", 175)),
    ),
    "Snack": (
        ("Ulsoor Chaat Counter", ("Dahi puri and samosa chaat combo", 219), ("Sweet lassi", 95)),
        ("Church Street Bakehouse", ("Grilled mushroom sandwich", 255), ("Iced latte", 145)),
    ),
    "Dinner": (
        ("HSR Biryani Kitchen", ("Chicken dum biryani", 389), ("Paneer tikka", 229)),
        ("JP Nagar Pizza Kitchen", ("Medium garden vegetable pizza", 459), ("Garlic bread", 159)),
    ),
}
