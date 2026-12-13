from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from tariff import (
    ADUCCION,
    ALCANTARILLADO,
    DEPURACION,
    DISTRIBUCION,
    PRICES,
    SERVICES,
    BillingPeriods,
    Period,
    TariffSettings,
    LARGE_FAMILY_GENERAL,
    LARGE_FAMILY_SPECIAL,
    block_limits,
    block_prices,
    calendar_period,
    charge_between,
    discount_conflict,
    hourly_costs,
    period_rates,
    period_start,
    prices_on,
    segments,
    service_charge,
)

MADRID = ZoneInfo("Europe/Madrid")
DEFAULT = TariffSettings()
# 2026 prices of a domestic supply, every service, €/m³ (Orden 2107/2025).
WINTER_2026 = (0.3146 + 0.1416 + 0.1161 + 0.3304, 0.6286 + 0.2409 + 0.1378 + 0.4074)
SUMMER_BLOCK_2_2026 = 0.7854 + 0.2409 + 0.1378 + 0.4074


def bill(period, m3, settings=DEFAULT):
    """A whole bill, VAT included, worked out by the decree's own rules.

    Seasons and prices are split by days (art. 7.1.a); the service charges
    are those of 60 days prorated to the days (art. 6.5). Not rounded to
    cents.
    """
    fixed = sum(service_charge(prices_on(day), settings, 1) for day in period.dates())
    rates = period_rates(period, settings)
    parts = segments(rates, block_limits(period.days, settings.dwellings), settings)
    variable = charge_between(parts, 0, m3) + m3 * settings.supplement_per_m3
    return (fixed * settings.service_share() + variable) * (1 + settings.vat_percent / 100)


def winter_bill(start, m3, settings=DEFAULT):
    """A 60-day bill wholly in winter, as Canal's leaflet works its examples."""
    return bill(Period(start, start + timedelta(days=60)), m3, settings)


# Canal's own examples ("Tarifas 2026" leaflet, edition 01/2026): a two-month
# bill for a 15 mm meter, rounded to the euro, VAT included.
@pytest.mark.parametrize(
    ("m3", "euros"),
    [(7, 25), (20, 38), (40, 69)],
)
def test_matches_the_examples_of_canals_2026_leaflet(m3, euros):
    assert round(winter_bill(date(2026, 2, 1), m3)) == euros


def test_matches_the_leaflets_50_m3_example_which_still_uses_2025_prices():
    assert round(winter_bill(date(2025, 10, 1), 50)) == 100


def test_prices_follow_the_order():
    assert prices_on(date(2025, 5, 31)) is None
    assert prices_on(date(2025, 6, 1)).aduccion_winter[0] == 0.3054
    assert prices_on(date(2025, 12, 31)).aduccion_winter[0] == 0.3054
    assert prices_on(date(2026, 1, 1)).aduccion_winter[0] == 0.3146
    assert prices_on(date(2030, 1, 1)).aduccion_summer[3] == 3.1451
    assert prices_on(date(2035, 1, 1)) is PRICES[-1]
    assert [p.valid_from for p in PRICES] == sorted(p.valid_from for p in PRICES)


def test_block_limits_follow_the_length_of_the_period_and_the_dwellings():
    assert block_limits(60, 1) == (20, 40, 60)
    assert block_limits(59, 1) == (20, 39, 59)  # 19.67 -> 20, 39.33 -> 39
    assert block_limits(61, 1) == (20, 41, 61)
    assert block_limits(68, 1) == (23, 45, 68)
    assert block_limits(60, 3) == (60, 120, 180)


# --- Billing periods ---------------------------------------------------------

BILLED = [
    (date(2026, 7, 28), date(2026, 9, 25)),
    (date(2026, 5, 29), date(2026, 7, 28)),
    (date(2026, 9, 25), date(2026, 11, 24)),
]


def test_a_day_falls_in_the_period_of_its_bill():
    periods = BillingPeriods(BILLED)
    assert periods.containing(date(2026, 5, 29)) == Period(date(2026, 5, 29), date(2026, 7, 28))
    assert periods.containing(date(2026, 7, 27)) == Period(date(2026, 5, 29), date(2026, 7, 28))
    # The reading day starts the next period.
    assert periods.containing(date(2026, 7, 28)) == Period(date(2026, 7, 28), date(2026, 9, 25))


def test_after_the_last_bill_periods_of_60_days_are_estimated():
    periods = BillingPeriods(BILLED)
    current = Period(date(2026, 11, 24), date(2027, 1, 23), estimated=True)
    assert periods.containing(date(2026, 11, 24)) == current
    assert periods.containing(date(2027, 1, 22)) == current
    # A bill that is late: the next 60 days.
    assert periods.containing(date(2027, 1, 23)) == Period(
        date(2027, 1, 23), date(2027, 3, 24), estimated=True
    )


def test_before_the_first_bill_periods_of_60_days_are_estimated():
    periods = BillingPeriods(BILLED)
    assert periods.containing(date(2026, 5, 1)) == Period(
        date(2026, 3, 30), date(2026, 5, 29), estimated=True
    )
    assert periods.containing(date(2026, 3, 30)) == Period(
        date(2026, 3, 30), date(2026, 5, 29), estimated=True
    )
    assert periods.containing(date(2026, 3, 29)) == Period(
        date(2026, 1, 29), date(2026, 3, 30), estimated=True
    )


def test_a_gap_between_bills_is_a_period_of_its_own_and_overlaps_are_dropped():
    periods = BillingPeriods(
        [
            (date(2026, 1, 1), date(2026, 3, 1)),
            (date(2026, 2, 1), date(2026, 4, 1)),  # overlaps: dropped
            (date(2026, 4, 1), date(2026, 6, 1)),
        ]
    )
    assert periods.containing(date(2026, 3, 15)) == Period(
        date(2026, 3, 1), date(2026, 4, 1), estimated=True
    )


def test_without_bills_calendar_pairs_of_months_stand_in():
    periods = BillingPeriods()
    assert not periods
    assert periods.containing(date(2026, 1, 15)) == calendar_period(date(2026, 1, 15))
    assert calendar_period(date(2026, 2, 28)) == Period(date(2026, 1, 1), date(2026, 3, 1), True)
    assert calendar_period(date(2026, 6, 1)) == Period(date(2026, 5, 1), date(2026, 7, 1), True)
    assert calendar_period(date(2026, 12, 31)) == Period(date(2026, 11, 1), date(2027, 1, 1), True)


def test_period_start_is_local_midnight():
    moment = datetime(2026, 2, 28, 23, 30, tzinfo=timezone.utc)  # 1 March in Madrid
    assert period_start(moment, zone=MADRID) == datetime(2026, 3, 1, tzinfo=MADRID)
    periods = BillingPeriods(BILLED)
    assert period_start(moment.replace(month=8), periods, MADRID) == datetime(
        2026, 7, 28, tzinfo=MADRID
    )


# --- Seasons and price changes split by days ---------------------------------


def test_a_period_with_summer_and_winter_days_splits_aduccion_by_days():
    # 29 May - 28 July: 3 days of winter, 57 of summer.
    period = Period(date(2026, 5, 29), date(2026, 7, 28))
    rates = period_rates(period, DEFAULT)
    assert rates[0] == pytest.approx(WINTER_2026[0])
    assert rates[1] == pytest.approx((3 * WINTER_2026[1] + 57 * SUMMER_BLOCK_2_2026) / 60)


def test_summer_charges_more_only_above_the_first_block():
    winter = Period(date(2026, 2, 1), date(2026, 4, 2))
    summer = Period(date(2026, 6, 1), date(2026, 7, 31))
    assert bill(winter, 20) == pytest.approx(bill(summer, 20))
    assert bill(summer, 30) - bill(winter, 30) == pytest.approx(10 * (0.7854 - 0.6286) * 1.1)


def test_a_period_across_new_year_splits_the_prices_by_days():
    # 25 November 2025 - 26 January 2026: 37 days at 2025 prices, 25 at 2026's.
    period = Period(date(2025, 11, 25), date(2026, 1, 26))
    old, new = prices_on(date(2025, 12, 1)), prices_on(date(2026, 1, 1))
    expected = [
        (37 * a + 25 * b) / 62
        for a, b in zip(block_prices(old, DEFAULT, False), block_prices(new, DEFAULT, False))
    ]
    assert period_rates(period, DEFAULT) == pytest.approx(expected)
    fixed = service_charge(old, DEFAULT, 37) + service_charge(new, DEFAULT, 25)
    assert bill(period, 0) == pytest.approx(fixed * 1.1)


def test_days_without_prices_do_not_count():
    period = Period(date(2025, 5, 1), date(2025, 6, 30))  # prices from 1 June
    assert period_rates(period, DEFAULT) == pytest.approx(
        block_prices(prices_on(date(2025, 6, 1)), DEFAULT, True)
    )
    assert period_rates(Period(date(2025, 1, 1), date(2025, 3, 1)), DEFAULT) is None


# --- Hour by hour -------------------------------------------------------------


def madrid_hours(start: date, end: date):
    hour = datetime.combine(start, datetime.min.time(), tzinfo=MADRID).astimezone(timezone.utc)
    stop = datetime.combine(end, datetime.min.time(), tzinfo=MADRID).astimezone(timezone.utc)
    while hour < stop:
        yield hour
        hour += timedelta(hours=1)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2026, 3, 20), date(2026, 5, 21)),  # the change to summer time
        (date(2026, 5, 29), date(2026, 7, 28)),  # winter and summer
        (date(2025, 9, 26), date(2025, 11, 25)),  # the change to winter time
        (date(2025, 11, 25), date(2026, 1, 26)),  # the prices of two years
    ],
)
def test_the_hours_of_a_billed_period_add_up_to_its_bill(start, end):
    periods = BillingPeriods([(start, end)])
    hours = list(madrid_hours(start, end))
    # 75 m³ spread evenly, so every block is reached.
    liters = {hour: 75_000 / len(hours) for hour in hours}
    costs = hourly_costs(liters, DEFAULT, periods, MADRID)
    assert sorted(costs) == hours
    assert sum(costs.values()) == pytest.approx(bill(Period(start, end), 75))


def test_an_hour_is_charged_at_the_block_the_period_is_in():
    hours = list(madrid_hours(date(2026, 1, 1), date(2026, 1, 3)))
    liters = {hours[0]: 20_000.0, hours[1]: 1_000.0, hours[-1]: 0.0}
    costs = hourly_costs(liters, DEFAULT, zone=MADRID)
    fixed = costs[hours[2]]
    # The first hour fills block 1 (20 m³ in a 59-day period), the second
    # pays block 2.
    assert costs[hours[0]] - fixed == pytest.approx(20 * WINTER_2026[0] * 1.1)
    assert costs[hours[1]] - fixed == pytest.approx(1 * WINTER_2026[1] * 1.1)


def test_a_may_hour_of_a_mostly_summer_period_pays_the_blended_price():
    periods = BillingPeriods([(date(2026, 5, 29), date(2026, 7, 28))])
    hours = list(madrid_hours(date(2026, 5, 29), date(2026, 5, 31)))
    liters = {hours[0]: 25_000.0, hours[1]: 1_000.0, hours[-1]: 0.0}
    costs = hourly_costs(liters, DEFAULT, periods, MADRID)
    fixed = costs[hours[2]]
    # Block 1 ends at 20 m³ in a 60-day period.
    blended = (3 * WINTER_2026[1] + 57 * SUMMER_BLOCK_2_2026) / 60
    assert costs[hours[1]] - fixed == pytest.approx(blended * 1.1)


def test_hours_without_data_still_pay_the_service_charges():
    hours = list(madrid_hours(date(2026, 1, 1), date(2026, 3, 1)))
    costs = hourly_costs({hours[0]: 0.0, hours[-1]: 0.0}, DEFAULT, zone=MADRID)
    assert len(costs) == len(hours)
    assert sum(costs.values()) == pytest.approx(bill(Period(date(2026, 1, 1), date(2026, 3, 1)), 0))


def test_each_period_starts_its_blocks_again():
    periods = BillingPeriods([(date(2026, 1, 20), date(2026, 3, 20))])
    hours = list(madrid_hours(date(2026, 3, 19), date(2026, 3, 21)))
    liters = {hour: 0.0 for hour in hours}
    liters[hours[0]] = 30_000.0  # block 2 reached in the billed period
    liters[hours[30]] = 1_000.0  # 20 March: the next period, block 1 again
    costs = hourly_costs(liters, DEFAULT, periods, MADRID)
    fixed = costs[hours[31]]
    assert costs[hours[30]] - fixed == pytest.approx(WINTER_2026[0] * 1.1)


def test_hours_before_the_first_prices_have_no_cost():
    hours = list(madrid_hours(date(2025, 5, 31), date(2025, 6, 2)))
    costs = hourly_costs({hours[0]: 10.0, hours[-1]: 10.0}, DEFAULT, zone=MADRID)
    assert min(costs) == datetime(2025, 5, 31, 22, tzinfo=timezone.utc)  # 1 June, Madrid


# --- Settings -----------------------------------------------------------------


def test_settings_change_the_charges():
    big = TariffSettings(meter_mm=20, dwellings=1, supplement_per_m3=0.1, vat_percent=10)
    prices = prices_on(date(2026, 1, 1))
    assert service_charge(prices, big, 60) == pytest.approx(
        (0.0188 + 0.0085) * (400 + 225) + 1.1353 + 3.3281
    )
    assert block_prices(prices, big, False)[0] == pytest.approx(WINTER_2026[0])
    plain = TariffSettings(meter_mm=20)
    start = date(2026, 2, 1)
    assert winter_bill(start, 30, big) - winter_bill(start, 30, plain) == pytest.approx(
        30 * 0.1 * 1.1
    )
    assert big.key() != DEFAULT.key()
    assert TariffSettings().key() == DEFAULT.key()


def test_a_meter_for_several_dwellings_charges_15_mm_for_each():
    prices = prices_on(date(2026, 1, 1))
    three = TariffSettings(meter_mm=40, dwellings=3)
    assert service_charge(prices, three, 60) == pytest.approx(
        (0.0188 + 0.0085) * (15**2 + 225) * 3 + (1.1353 + 3.3281) * 3
    )


def test_services_the_town_hall_provides_are_left_out():
    prices = prices_on(date(2026, 1, 1))
    supply_only = TariffSettings(services=(DISTRIBUCION, ADUCCION))
    assert supply_only.services == (ADUCCION, DISTRIBUCION)
    assert block_prices(prices, supply_only, False)[0] == pytest.approx(0.3146 + 0.1416)
    assert service_charge(prices, supply_only, 60) == pytest.approx((0.0188 + 0.0085) * 450)
    assert supply_only.key() != DEFAULT.key()
    assert TariffSettings(services=(DEPURACION, ALCANTARILLADO, DISTRIBUCION, ADUCCION)) == DEFAULT
    assert DEFAULT.services == SERVICES


# --- Discounts (Orden 2107/2025, "Quinto"; Orden 3922/2025) -----------------


# Canal's leaflet, a two-month bill for a 15 mm meter with and without each
# discount, rounded to the euro, VAT included.
def test_matches_the_leaflets_large_family_example_with_2025_prices():
    general = TariffSettings(large_family=LARGE_FAMILY_GENERAL)
    assert round(winter_bill(date(2025, 10, 1), 50, general)) == 61


def test_matches_the_leaflets_social_exemption_example():
    exemption = TariffSettings(social_exemption=True)
    assert round(winter_bill(date(2026, 2, 1), 20, exemption)) == 9


def test_matches_the_leaflets_widow_pension_example():
    widow = TariffSettings(widow_pension=True)
    assert round(winter_bill(date(2026, 2, 1), 7, widow)) == 16


# The order's tables of the large-family discount for 2026, €/m³ by service:
# the price taken off block 2, block 3 and block 4.
LARGE_FAMILY_TABLES_2026 = {
    (ADUCCION, False): (0.3140, 0.9913, 0.2430),
    (ADUCCION, True): (0.4708, 1.6446, 0.3645),
    (DISTRIBUCION, False): (0.0993, 0.3765, 0.0926),
    (ALCANTARILLADO, False): (0.0217, 0.0434, 0.0272),
    (DEPURACION, False): (0.0770, 0.2610, 0.1002),
}


@pytest.mark.parametrize(("service", "summer"), list(LARGE_FAMILY_TABLES_2026))
def test_the_orders_large_family_tables_are_the_differences_between_blocks(service, summer):
    rates = block_prices(prices_on(date(2026, 1, 1)), TariffSettings(services=(service,)), summer)
    differences = tuple(round(rates[k] - rates[k - 1], 4) for k in (1, 2, 3))
    assert differences == LARGE_FAMILY_TABLES_2026[(service, summer)]


def test_general_large_family_moves_block_2_and_10_m3_of_block_3_down_then_takes_20_percent():
    rates = (1.0, 2.0, 3.0, 4.0)
    general = TariffSettings(large_family=LARGE_FAMILY_GENERAL)
    parts = segments(rates, (20, 40, 60), general)
    assert charge_between(parts, 0, 40) == pytest.approx(40 * 1.0 * 0.8)
    assert charge_between(parts, 40, 50) == pytest.approx(10 * 2.0 * 0.8)
    assert charge_between(parts, 50, 60) == pytest.approx(10 * 3.0 * 0.8)
    assert charge_between(parts, 60, 70) == pytest.approx(10 * 4.0 * 0.8)


def test_special_large_family_moves_three_blocks_down_then_takes_25_percent():
    rates = (1.0, 2.0, 3.0, 4.0)
    special = TariffSettings(large_family=LARGE_FAMILY_SPECIAL)
    parts = segments(rates, (20, 40, 60), special)
    assert charge_between(parts, 0, 40) == pytest.approx(40 * 1.0 * 0.75)
    assert charge_between(parts, 40, 60) == pytest.approx(20 * 2.0 * 0.75)
    assert charge_between(parts, 60, 80) == pytest.approx(20 * 3.0 * 0.75)
    assert charge_between(parts, 80, 90) == pytest.approx(10 * 4.0 * 0.75)


def test_large_family_with_short_block_3_does_not_reach_block_4():
    # Block 3 of a 20-day period is 7 m³: fewer than the 10 m³ moved down.
    general = TariffSettings(large_family=LARGE_FAMILY_GENERAL)
    parts = segments((1.0, 2.0, 3.0, 4.0), block_limits(20, 1), general)
    assert block_limits(20, 1) == (7, 13, 20)
    assert charge_between(parts, 13, 20) == pytest.approx(7 * 2.0 * 0.8)
    assert charge_between(parts, 20, 21) == pytest.approx(4.0 * 0.8)


def test_social_exemption_frees_block_1_and_halves_the_service_charges():
    exemption = TariffSettings(social_exemption=True)
    start = date(2026, 2, 1)
    assert winter_bill(start, 0, exemption) == pytest.approx(winter_bill(start, 0) / 2)
    assert winter_bill(start, 20, exemption) == pytest.approx(winter_bill(start, 0) / 2)
    assert winter_bill(start, 25, exemption) - winter_bill(start, 20, exemption) == pytest.approx(
        winter_bill(start, 25) - winter_bill(start, 20)
    )


def test_widow_pension_halves_only_the_service_charges():
    widow = TariffSettings(widow_pension=True)
    start = date(2026, 2, 1)
    fixed = winter_bill(start, 0)
    assert winter_bill(start, 30, widow) == pytest.approx(winter_bill(start, 30) - fixed / 2)


def test_a_squatted_home_pays_only_the_town_halls_supplements():
    squatted = TariffSettings(squatted=True, supplement_per_m3=0.2)
    assert winter_bill(date(2026, 2, 1), 30, squatted) == pytest.approx(30 * 0.2 * 1.1)


def test_wildfire_takes_80_percent_off_the_prices_per_m3_only():
    wildfire = TariffSettings(wildfire=True, supplement_per_m3=0.2)
    plain = TariffSettings(supplement_per_m3=0.2)
    start = date(2026, 2, 1)
    fixed = winter_bill(start, 0)
    canal = winter_bill(start, 50) - fixed
    assert winter_bill(start, 50, wildfire) == pytest.approx(fixed + canal * 0.2 + 50 * 0.2 * 1.1)
    assert winter_bill(start, 50, plain) == pytest.approx(fixed + canal + 50 * 0.2 * 1.1)


def test_wildfire_adds_to_the_large_family_discount():
    both = TariffSettings(large_family=LARGE_FAMILY_GENERAL, wildfire=True)
    general = TariffSettings(large_family=LARGE_FAMILY_GENERAL)
    start = date(2026, 2, 1)
    fixed = winter_bill(start, 0)
    assert winter_bill(start, 50, both) - fixed == pytest.approx(
        (winter_bill(start, 50, general) - fixed) * 0.2
    )


def test_discounts_change_the_key():
    keys = {
        TariffSettings(**change).key()
        for change in (
            {},
            {"large_family": LARGE_FAMILY_GENERAL},
            {"large_family": LARGE_FAMILY_SPECIAL},
            {"social_exemption": True},
            {"widow_pension": True},
            {"squatted": True},
            {"wildfire": True},
        )
    }
    assert len(keys) == 7


@pytest.mark.parametrize(
    ("change", "conflict"),
    [
        ({}, None),
        ({"large_family": LARGE_FAMILY_SPECIAL, "social_exemption": True, "wildfire": True}, None),
        ({"large_family": LARGE_FAMILY_GENERAL, "widow_pension": True}, None),
        ({"wildfire": True, "dwellings": 4}, None),
        ({"squatted": True}, None),
        ({"squatted": True, "wildfire": True}, "squatted_alone"),
        ({"squatted": True, "large_family": LARGE_FAMILY_GENERAL}, "squatted_alone"),
        ({"social_exemption": True, "widow_pension": True}, "exemption_or_widow"),
        ({"social_exemption": True, "dwellings": 2}, "one_dwelling"),
        ({"large_family": LARGE_FAMILY_GENERAL, "dwellings": 2}, "one_dwelling"),
    ],
)
def test_which_discounts_go_together(change, conflict):
    assert discount_conflict(TariffSettings(**change)) == conflict


def test_settings_from_options():
    options = {
        "meter_mm": 20,
        "dwellings": 1,
        "supplement_per_m3": 0.1,
        "vat_percent": 10,
        "services": ["aduccion"],
        "large_family": "special",
        "wildfire": True,
    }
    settings = TariffSettings.from_options(options)
    assert settings == TariffSettings(
        meter_mm=20,
        supplement_per_m3=0.1,
        services=(ADUCCION,),
        large_family=LARGE_FAMILY_SPECIAL,
        wildfire=True,
    )
    assert TariffSettings.from_options({}) == DEFAULT
