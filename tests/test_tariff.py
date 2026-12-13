from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from tariff import (
    PRICES,
    TariffSettings,
    billing_period,
    block_limits,
    hourly_costs,
    period_start,
    prices_on,
    service_charge,
    variable_charge,
)

MADRID = ZoneInfo("Europe/Madrid")
DEFAULT = TariffSettings()


def bill(day, m3, settings=DEFAULT, days=60):
    """A whole bill of `days` days, VAT included, as Canal's leaflet works it out."""
    prices = prices_on(day)
    limits = block_limits(days, settings.dwellings)
    summer = 6 <= day.month <= 9
    net = service_charge(prices, settings, days) + variable_charge(prices, settings, limits, summer, 0, m3)
    return net * (1 + settings.vat_percent / 100)


# Canal's own examples ("Tarifas 2026" leaflet, edition 01/2026): a two-month
# bill for a 15 mm meter, rounded to the euro, VAT included.
@pytest.mark.parametrize(
    ("m3", "euros"),
    [(7, 25), (20, 38), (40, 69)],
)
def test_matches_the_examples_of_canals_2026_leaflet(m3, euros):
    assert round(bill(date(2026, 3, 1), m3)) == euros


def test_matches_the_leaflets_50_m3_example_which_still_uses_2025_prices():
    assert round(bill(date(2025, 11, 1), 50)) == 100


def test_summer_charges_more_only_above_the_first_block():
    winter, summer = date(2026, 3, 1), date(2026, 7, 1)
    assert bill(winter, 20) == pytest.approx(bill(summer, 20))
    assert bill(summer, 30) - bill(winter, 30) == pytest.approx(10 * (0.7854 - 0.6286) * 1.1)


def test_prices_follow_the_order():
    assert prices_on(date(2025, 5, 31)) is None
    assert prices_on(date(2025, 6, 1)).aduccion_winter[0] == 0.3054
    assert prices_on(date(2025, 12, 31)).aduccion_winter[0] == 0.3054
    assert prices_on(date(2026, 1, 1)).aduccion_winter[0] == 0.3146
    assert prices_on(date(2035, 1, 1)) is PRICES[-1]
    assert [p.valid_from for p in PRICES] == sorted(p.valid_from for p in PRICES)


def test_block_limits_follow_the_length_of_the_period_and_the_dwellings():
    assert block_limits(60, 1) == (20, 40, 60)
    assert block_limits(59, 1) == (20, 39, 59)  # 19.67 -> 20, 39.33 -> 39
    assert block_limits(61, 1) == (20, 41, 61)
    assert block_limits(60, 3) == (60, 120, 180)


def test_billing_periods_are_calendar_pairs_of_months():
    assert billing_period(date(2026, 1, 15)) == (date(2026, 1, 1), date(2026, 3, 1))
    assert billing_period(date(2026, 2, 28)) == (date(2026, 1, 1), date(2026, 3, 1))
    assert billing_period(date(2026, 6, 1)) == (date(2026, 5, 1), date(2026, 7, 1))
    assert billing_period(date(2026, 12, 31)) == (date(2026, 11, 1), date(2027, 1, 1))


def madrid_hours(start: date, end: date):
    hour = datetime.combine(start, datetime.min.time(), tzinfo=MADRID).astimezone(timezone.utc)
    stop = datetime.combine(end, datetime.min.time(), tzinfo=MADRID).astimezone(timezone.utc)
    while hour < stop:
        yield hour
        hour += timedelta(hours=1)


def test_the_hours_of_a_period_add_up_to_its_bill():
    # March-April 2026: 61 days and the change to summer time (one hour
    # fewer). 50 m³ spread evenly, so every block is reached.
    hours = list(madrid_hours(date(2026, 3, 1), date(2026, 5, 1)))
    assert len(hours) == 61 * 24 - 1
    liters = {hour: 50_000 / len(hours) for hour in hours}
    costs = hourly_costs(liters, DEFAULT, MADRID)
    assert sorted(costs) == hours
    assert sum(costs.values()) == pytest.approx(bill(date(2026, 3, 1), 50, days=61))


def test_an_hour_is_charged_at_the_block_the_period_is_in():
    hours = list(madrid_hours(date(2026, 1, 1), date(2026, 1, 3)))
    liters = {hours[0]: 20_000.0, hours[1]: 1_000.0, hours[-1]: 0.0}
    costs = hourly_costs(liters, DEFAULT, MADRID)
    fixed = costs[hours[2]]
    # The first hour fills block 1 (20 m³ in a 59-day period), the second
    # pays block 2.
    assert costs[hours[0]] - fixed == pytest.approx(20 * 0.9027 * 1.1)
    assert costs[hours[1]] - fixed == pytest.approx(1 * 1.4147 * 1.1)


def test_hours_without_data_still_pay_the_service_charges():
    hours = list(madrid_hours(date(2026, 1, 1), date(2026, 3, 1)))
    costs = hourly_costs({hours[0]: 0.0, hours[-1]: 0.0}, DEFAULT, MADRID)
    assert len(costs) == len(hours)
    assert sum(costs.values()) == pytest.approx(bill(date(2026, 1, 1), 0, days=59))


def test_each_period_starts_its_blocks_again():
    hours = list(madrid_hours(date(2026, 2, 28), date(2026, 3, 2)))
    liters = {hour: 0.0 for hour in hours}
    liters[hours[0]] = 30_000.0  # block 2 reached in January-February
    liters[hours[30]] = 1_000.0  # 1 March: block 1 again
    costs = hourly_costs(liters, DEFAULT, MADRID)
    fixed = costs[hours[31]]
    assert costs[hours[30]] - fixed == pytest.approx(0.9027 * 1.1)


def test_settings_change_the_charges():
    big = TariffSettings(meter_mm=20, dwellings=1, supplement_per_m3=0.1, vat_percent=10)
    prices = prices_on(date(2026, 1, 1))
    assert service_charge(prices, big, 60) == pytest.approx((0.0188 + 0.0085) * (400 + 225) + 1.1353 + 3.3281)
    assert variable_charge(prices, big, (20, 40, 60), False, 0, 10) == pytest.approx(10 * (0.9027 + 0.1))
    assert big.key() != DEFAULT.key()
    assert TariffSettings().key() == DEFAULT.key()


def test_hours_before_the_first_prices_have_no_cost():
    hours = list(madrid_hours(date(2025, 5, 31), date(2025, 6, 2)))
    costs = hourly_costs({hours[0]: 10.0, hours[-1]: 10.0}, DEFAULT, MADRID)
    assert min(costs) == datetime(2025, 5, 31, 22, tzinfo=timezone.utc)  # 1 June, Madrid


def test_period_start_is_local_midnight():
    moment = datetime(2026, 2, 28, 23, 30, tzinfo=timezone.utc)  # 1 March in Madrid
    assert period_start(moment, MADRID) == datetime(2026, 3, 1, tzinfo=MADRID)
