from datetime import date, datetime
from zoneinfo import ZoneInfo


def today_in_bengaluru() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
