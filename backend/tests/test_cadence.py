from datetime import date, timedelta
from decimal import Decimal

from app.services.cadence import estimate_cadence

BASE = date(2026, 7, 1)
AS_OF = BASE + timedelta(days=60)


def days(*offsets):
    return [BASE + timedelta(days=offset) for offset in offsets]


def test_median_uses_distinct_dates_and_rounds_half_up():
    estimate = estimate_cadence([*days(5, 0, 2, 2, 100), None], as_of=AS_OF)
    assert estimate.median_interval_days == Decimal("2.50")
    assert estimate.std_dev_days == Decimal("0.50")
    assert estimate.last_purchased_date == days(5)[0]
    assert estimate.next_predicted_due_date == days(8)[0]
    assert estimate.confidence_score == Decimal("0.2139")


def test_irregular_intervals_lower_confidence_without_discarding_the_median():
    regular = estimate_cadence(days(0, 7, 14, 21, 28), as_of=AS_OF)
    irregular = estimate_cadence(days(0, 2, 9, 16, 34), as_of=AS_OF)
    more_observations = estimate_cadence(days(0, 7, 14, 21, 28, 35, 42), as_of=AS_OF)
    more_frequent = estimate_cadence(days(0, 2, 4, 6, 8), as_of=AS_OF)
    assert irregular.median_interval_days == regular.median_interval_days == 7
    assert irregular.std_dev_days > regular.std_dev_days == 0
    assert 0 < irregular.confidence_score < regular.confidence_score < more_observations.confidence_score <= 1
    assert more_frequent.confidence_score > regular.confidence_score


def test_insufficient_distinct_dates_produce_no_prediction():
    assert estimate_cadence([], as_of=AS_OF) is None
    assert estimate_cadence([None, *days(0, 0, 3, 3, 100)], as_of=AS_OF) is None
