FOOD_PLATFORMS = ("Swiggy", "Zomato")
GROCERY_PLATFORMS = ("Blinkit", "Zepto", "Instamart")
PLATFORM_ALIASES = {
    **{name.casefold(): name for name in (*FOOD_PLATFORMS, *GROCERY_PLATFORMS)},
    "swiggyinstamart": "Instamart",
}


def delivery_platform(value: str | None) -> str | None:
    key = "".join(char for char in (value or "").casefold() if char.isalnum())
    return PLATFORM_ALIASES.get(key)
