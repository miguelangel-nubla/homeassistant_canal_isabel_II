"""What the water costs, hour by hour, by Canal de Isabel II's domestic tariff.

Pure Python on purpose (no Home Assistant, no relative imports) so it can be
tested on its own.

The rules are those of Decreto 29/2025 (BOCM 129, 31-05-2025, BOCM-20250531-1)
and the prices those of Orden 2107/2025 (same bulletin, BOCM-20250531-3), which
fixes them for every year from 1 June 2025 on, 2030 included. A later order
means a new entry in PRICES and a new TARIFF_SOURCE, which makes every entry
work out its history again.

How a bill is made up, for a domestic supply:

- Four services: aducción, distribución, alcantarillado and depuración. Some
  town halls provide some of them themselves; those are left out
  (TariffSettings.services).
- Each charges the m³ of the billing period in four blocks: the first 20 m³
  per dwelling, the next 20, the next 20 and the rest. The limits are for 60
  days and follow the real length of the period, rounded to whole m³
  (art. 5.4).
- Aducción charges blocks 2 to 4 dearer in summer (1 June to 30 September).
  A period with days of both seasons splits its consumption between them by
  the number of days of each (art. 7.1.a). A period that spans a change of
  prices (1 January) is split the same way.
- Each service has a fixed service charge per 60 days, prorated to the real
  days (art. 6.5), by meter size (⌀ in mm) and dwellings (N): aducción and
  distribución C × (⌀² + 225 × N), or C × (15² + 225) × N for a meter that
  supplies several dwellings; alcantarillado and depuración C × N.
- Some town halls add a supplementary charge per m³.
- VAT on all of it.

Discounts (Orden 2107/2025, "Quinto"; Orden 3922/2025 for wildfires), for a
supply to a single dwelling, and only on Canal's own services, never on the
town hall's supplements:

- Large family or household, general (1.1.1, 1.1.3): block 2 at the price of
  block 1 and the first 10 m³ of block 3 at that of block 2; then 20 % off
  the rest of the variable part. Special (1.1.2, 1.1.3): block 2 at the
  price of block 1, all of block 3 at that of block 2 and the first 20 m³ of
  block 4 at that of block 3; then 25 % off. The order's tables of prices
  to discount are exactly those differences between blocks.
- Social exemption (2.1): the variable part of block 1 free, and half the
  service charges.
- Widow's pension (4.1): half the service charges.
- Squatted home (5.2): the service charges and the variable part free.
- Wildfire (Orden 3922/2025): 80 % off the prices per m³.
- Which can be combined is in point 7 (discount_conflict).

The order does not say whether the 10 and 20 m³ of the large-family
discount ("al bimestre") follow the length of the period as the block
limits do; they are taken as they are written.

The billing periods are the real ones, read from the bills the portal lists
(invoice_parser.py). The period after the last bill is not over yet: it is
taken to last 60 days, and worked out again when its bill comes. Without any
bill, calendar pairs of months stand in (January-February, March-April...).

Each hour is charged at the price of the block its period's consumption is
in at that hour, so the hours where most water goes are the dearest, and the
hours of a period add up to what the period's bill says, before the rounding
to cents of each line and without discounts. The service charges are spread
evenly over the hours of each day, with or without consumption.

Checked against the examples of Canal's leaflet "Tarifas 2026" (edition
01/2026): a two-month bill for a 15 mm meter of 7, 20 and 40 m³ (25, 38 and
69 euros, VAT included) and, with the 2025 prices, of 50 m³ (100 euros).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

Blocks = Tuple[float, float, float, float]

# Billing periods and seasons go by the dates in Madrid, wherever Home
# Assistant thinks it is.
PORTAL_TZ = ZoneInfo("Europe/Madrid")

# Where the prices come from. Part of the key that decides when the costs
# already stored have to be worked out again.
TARIFF_SOURCE = "BOCM-20250531-3"


@dataclass(frozen=True)
class Prices:
    """Prices in force from valid_from until the next entry. €/m³, no VAT."""

    valid_from: date
    aduccion_winter: Blocks
    aduccion_summer: Blocks
    distribucion: Blocks
    alcantarillado: Blocks
    depuracion: Blocks
    # Coefficients of the service charges (C_AD, C_DT, C_AL, C_DP).
    c_aduccion: float
    c_distribucion: float
    c_alcantarillado: float
    c_depuracion: float


# Orden 2107/2025, "Usos domésticos o asimilados a doméstico". Block 1 of
# aducción has a single price for both seasons.
PRICES: Tuple[Prices, ...] = (
    Prices(
        valid_from=date(2025, 6, 1),
        aduccion_winter=(0.3054, 0.6103, 1.5727, 1.8086),
        aduccion_summer=(0.3054, 0.7625, 2.3592, 2.7131),
        distribucion=(0.1375, 0.2339, 0.5994, 0.6893),
        alcantarillado=(0.1127, 0.1338, 0.1759, 0.2023),
        depuracion=(0.3208, 0.3955, 0.6489, 0.7462),
        c_aduccion=0.0183,
        c_distribucion=0.0083,
        c_alcantarillado=1.1022,
        c_depuracion=3.2312,
    ),
    Prices(
        valid_from=date(2026, 1, 1),
        aduccion_winter=(0.3146, 0.6286, 1.6199, 1.8629),
        aduccion_summer=(0.3146, 0.7854, 2.4300, 2.7945),
        distribucion=(0.1416, 0.2409, 0.6174, 0.7100),
        alcantarillado=(0.1161, 0.1378, 0.1812, 0.2084),
        depuracion=(0.3304, 0.4074, 0.6684, 0.7686),
        c_aduccion=0.0188,
        c_distribucion=0.0085,
        c_alcantarillado=1.1353,
        c_depuracion=3.3281,
    ),
    Prices(
        valid_from=date(2027, 1, 1),
        aduccion_winter=(0.3240, 0.6475, 1.6685, 1.9188),
        aduccion_summer=(0.3240, 0.8090, 2.5029, 2.8783),
        distribucion=(0.1458, 0.2481, 0.6359, 0.7313),
        alcantarillado=(0.1196, 0.1419, 0.1866, 0.2147),
        depuracion=(0.3403, 0.4196, 0.6885, 0.7917),
        c_aduccion=0.0194,
        c_distribucion=0.0088,
        c_alcantarillado=1.1694,
        c_depuracion=3.4279,
    ),
    Prices(
        valid_from=date(2028, 1, 1),
        aduccion_winter=(0.3337, 0.6669, 1.7186, 1.9764),
        aduccion_summer=(0.3337, 0.8333, 2.5780, 2.9646),
        distribucion=(0.1502, 0.2555, 0.6550, 0.7532),
        alcantarillado=(0.1232, 0.1462, 0.1922, 0.2211),
        depuracion=(0.3505, 0.4322, 0.7092, 0.8155),
        c_aduccion=0.0200,
        c_distribucion=0.0091,
        c_alcantarillado=1.2045,
        c_depuracion=3.5307,
    ),
    Prices(
        valid_from=date(2029, 1, 1),
        aduccion_winter=(0.3437, 0.6869, 1.7702, 2.0357),
        aduccion_summer=(0.3437, 0.8583, 2.6553, 3.0535),
        distribucion=(0.1547, 0.2632, 0.6747, 0.7758),
        alcantarillado=(0.1269, 0.1506, 0.1980, 0.2277),
        depuracion=(0.3610, 0.4452, 0.7305, 0.8400),
        c_aduccion=0.0206,
        c_distribucion=0.0094,
        c_alcantarillado=1.2406,
        c_depuracion=3.6366,
    ),
    Prices(
        valid_from=date(2030, 1, 1),
        aduccion_winter=(0.3540, 0.7075, 1.8233, 2.0968),
        aduccion_summer=(0.3540, 0.8840, 2.7350, 3.1451),
        distribucion=(0.1593, 0.2711, 0.6949, 0.7991),
        alcantarillado=(0.1307, 0.1551, 0.2039, 0.2345),
        depuracion=(0.3718, 0.4586, 0.7524, 0.8652),
        c_aduccion=0.0212,
        c_distribucion=0.0097,
        c_alcantarillado=1.2778,
        c_depuracion=3.7457,
    ),
)

# Changes whenever the way the costs are worked out does, so that costs
# already stored are worked out again. 2: real billing periods, seasons and
# price changes split by days, service charges by day, services that can be
# left out, the service charge of a meter for several dwellings.
RULES = 2

# m³ per dwelling at which blocks 1, 2 and 3 end, for a 60-day period.
BLOCK_LIMITS = (20, 40, 60)
PERIOD_DAYS = 60

ADUCCION = "aduccion"
DISTRIBUCION = "distribucion"
ALCANTARILLADO = "alcantarillado"
DEPURACION = "depuracion"
SERVICES: Tuple[str, ...] = (ADUCCION, DISTRIBUCION, ALCANTARILLADO, DEPURACION)
# Meter size taken for each dwelling of a meter that supplies several.
PLURIVIVIENDA_MM = 15

# Large family or household (Orden 2107/2025, point 1).
NO_LARGE_FAMILY = "none"
LARGE_FAMILY_GENERAL = "general"
LARGE_FAMILY_SPECIAL = "special"
LARGE_FAMILY = (NO_LARGE_FAMILY, LARGE_FAMILY_GENERAL, LARGE_FAMILY_SPECIAL)
# m³ of block 3 (general) and of block 4 (special) charged at the price of
# the block before, and what is then taken off the rest of the variable part.
LARGE_FAMILY_GENERAL_M3 = 10
LARGE_FAMILY_SPECIAL_M3 = 20
LARGE_FAMILY_OFF = {LARGE_FAMILY_GENERAL: 0.20, LARGE_FAMILY_SPECIAL: 0.25}
# Of the prices per m³, what a wildfire takes off (Orden 3922/2025).
WILDFIRE_OFF = 0.80

# Why a set of discounts cannot be had together, for the options form.
CONFLICT_SQUATTED = "squatted_alone"
CONFLICT_EXEMPTION_WIDOW = "exemption_or_widow"
CONFLICT_SEVERAL_DWELLINGS = "one_dwelling"


@dataclass(frozen=True)
class TariffSettings:
    """What of the bill depends on the supply, as printed on it."""

    # Meter size (calibre) in mm.
    meter_mm: int = 15
    # Dwellings, premises and common uses the meter supplies (N).
    dwellings: int = 1
    # Supplementary charges of the town hall, €/m³ in all.
    supplement_per_m3: float = 0.0
    vat_percent: float = 10.0
    # The services Canal provides and bills, in SERVICES order.
    services: Tuple[str, ...] = SERVICES
    # Discounts.
    large_family: str = NO_LARGE_FAMILY
    social_exemption: bool = False
    widow_pension: bool = False
    squatted: bool = False
    wildfire: bool = False

    def __post_init__(self) -> None:
        # Always in the same order, whatever order they were given in, so
        # that equal settings have equal keys.
        object.__setattr__(
            self, "services", tuple(service for service in SERVICES if service in self.services)
        )

    def key(self) -> str:
        """Changes whenever the costs worked out with these settings would."""
        return (
            f"{TARIFF_SOURCE}|r{RULES}|{self.meter_mm}|{self.dwellings}|"
            f"{self.supplement_per_m3:g}|{self.vat_percent:g}|{','.join(self.services)}|"
            f"{self.large_family}|{int(self.social_exemption)}{int(self.widow_pension)}"
            f"{int(self.squatted)}{int(self.wildfire)}"
        )

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> "TariffSettings":
        """The settings in an entry's options, which use the names of the fields."""
        default = cls()
        return cls(
            meter_mm=int(options.get("meter_mm", default.meter_mm)),
            dwellings=int(options.get("dwellings", default.dwellings)),
            supplement_per_m3=float(options.get("supplement_per_m3", default.supplement_per_m3)),
            vat_percent=float(options.get("vat_percent", default.vat_percent)),
            services=tuple(options.get("services", default.services)),
            large_family=str(options.get("large_family", default.large_family)),
            social_exemption=bool(options.get("social_exemption", False)),
            widow_pension=bool(options.get("widow_pension", False)),
            squatted=bool(options.get("squatted", False)),
            wildfire=bool(options.get("wildfire", False)),
        )

    def service_share(self) -> float:
        """The part of the service charges that is paid."""
        if self.squatted:
            return 0.0
        if self.social_exemption or self.widow_pension:
            return 0.5
        return 1.0


def discount_conflict(settings: TariffSettings) -> Optional[str]:
    """Why the discounts chosen cannot be had together. None if they can.

    Orden 2107/2025, point 7: the squatted home goes with no other; the
    social exemption and the widow's pension do not go together. The
    discounts for households apply here only to a meter for one dwelling:
    for several, they go by how many of them have the right (1.2, 2.2, 4.2,
    5.3).
    """
    household = (
        settings.large_family != NO_LARGE_FAMILY
        or settings.social_exemption
        or settings.widow_pension
        or settings.squatted
    )
    if settings.squatted and (
        settings.large_family != NO_LARGE_FAMILY
        or settings.social_exemption
        or settings.widow_pension
        or settings.wildfire
    ):
        return CONFLICT_SQUATTED
    if settings.social_exemption and settings.widow_pension:
        return CONFLICT_EXEMPTION_WIDOW
    if household and settings.dwellings > 1:
        return CONFLICT_SEVERAL_DWELLINGS
    return None


def prices_on(day: date) -> Optional[Prices]:
    """The prices in force on a day. None before the first known ones."""
    found = None
    for prices in PRICES:
        if prices.valid_from <= day:
            found = prices
    return found


def is_summer(day: date) -> bool:
    """1 June to 30 September."""
    return 6 <= day.month <= 9


def block_limits(days: int, dwellings: int) -> Tuple[int, int, int]:
    """Upper limits of blocks 1-3 in m³ for a period of so many days.

    The limit for 60 days is divided by 60, multiplied by the days and
    rounded to whole m³ (Decreto 29/2025, art. 5.4).
    """
    return tuple(  # type: ignore[return-value]
        math.floor(limit * dwellings * days / PERIOD_DAYS + 0.5) for limit in BLOCK_LIMITS
    )


def service_charge(prices: Prices, settings: TariffSettings, days: float) -> float:
    """The service charges of the services billed, for so many days, no VAT."""
    if settings.dwellings > 1:
        # A meter for several dwellings (plurivivienda).
        by_size = (PLURIVIVIENDA_MM**2 + 225) * settings.dwellings
    else:
        by_size = settings.meter_mm**2 + 225 * settings.dwellings
    coefficients = {
        ADUCCION: prices.c_aduccion * by_size,
        DISTRIBUCION: prices.c_distribucion * by_size,
        ALCANTARILLADO: prices.c_alcantarillado * settings.dwellings,
        DEPURACION: prices.c_depuracion * settings.dwellings,
    }
    per_period = sum(coefficients[service] for service in settings.services)
    return per_period * days / PERIOD_DAYS


def block_prices(prices: Prices, settings: TariffSettings, summer: bool) -> Blocks:
    """€/m³ of each block, every service billed by Canal, no VAT.

    The town hall's supplements are not in it: no discount touches them.
    """
    tables = {
        ADUCCION: prices.aduccion_summer if summer else prices.aduccion_winter,
        DISTRIBUCION: prices.distribucion,
        ALCANTARILLADO: prices.alcantarillado,
        DEPURACION: prices.depuracion,
    }
    return tuple(  # type: ignore[return-value]
        sum(tables[service][block] for service in settings.services) for block in range(4)
    )


# (from m³, to m³, €/m³) of a period's consumption.
Segment = Tuple[float, float, float]


def segments(rates: Blocks, limits: Tuple[int, int, int], settings: TariffSettings) -> List[Segment]:
    """What each m³ of a period costs, its discounts applied, no VAT.

    rates: €/m³ of the four blocks for the period, limits: where blocks 1-3
    end. The town hall's supplements are not in it.
    """
    one, two, three = (float(limit) for limit in limits)
    if settings.large_family == LARGE_FAMILY_SPECIAL:
        parts = [
            (0.0, one, rates[0]),
            (one, two, rates[0]),
            (two, three, rates[1]),
            (three, three + LARGE_FAMILY_SPECIAL_M3, rates[2]),
            (three + LARGE_FAMILY_SPECIAL_M3, math.inf, rates[3]),
        ]
    elif settings.large_family == LARGE_FAMILY_GENERAL:
        cheap = min(two + LARGE_FAMILY_GENERAL_M3, three)
        parts = [
            (0.0, one, rates[0]),
            (one, two, rates[0]),
            (two, cheap, rates[1]),
            (cheap, three, rates[2]),
            (three, math.inf, rates[3]),
        ]
    else:
        parts = [
            (0.0, one, rates[0]),
            (one, two, rates[1]),
            (two, three, rates[2]),
            (three, math.inf, rates[3]),
        ]
    factor = 1 - LARGE_FAMILY_OFF.get(settings.large_family, 0.0)
    if settings.wildfire:
        factor *= 1 - WILDFIRE_OFF
    if settings.squatted:
        factor = 0.0
    return [
        (low, high, 0.0 if settings.social_exemption and high <= one else price * factor)
        for low, high, price in parts
        if high > low
    ]


def charge_between(parts: List[Segment], before_m3: float, after_m3: float) -> float:
    """What the m³ between before_m3 and after_m3 of a period cost, no VAT."""
    total = 0.0
    for low, high, price in parts:
        m3 = max(0.0, min(after_m3, high) - max(before_m3, low))
        if m3:
            total += m3 * price
    return total


@dataclass(frozen=True)
class Period:
    """A billing period: the days from start until end, end not included."""

    start: date
    end: date
    # Not billed yet: its end is a guess.
    estimated: bool = False

    @property
    def days(self) -> int:
        return (self.end - self.start).days

    def dates(self) -> Iterable[date]:
        day = self.start
        while day < self.end:
            yield day
            day += timedelta(days=1)


def calendar_period(day: date) -> Period:
    """The calendar pair of months a day falls in."""
    first_month = day.month - (day.month - 1) % 2
    start = date(day.year, first_month, 1)
    end = date(day.year + 1, 1, 1) if first_month == 11 else date(day.year, first_month + 2, 1)
    return Period(start, end, estimated=True)


class BillingPeriods:
    """Where each billing period starts and ends.

    billed: the (start, end) of the periods on the bills. A bill's end is the
    day of the reading, and the next period starts that same day. Days after
    the last bill fall in periods of 60 days from its end, those before the
    first bill in periods of 60 days back from its start, and any gap between
    two bills is one period of its own. Without bills, calendar pairs of
    months.
    """

    def __init__(self, billed: Iterable[Tuple[date, date]] = ()) -> None:
        periods: List[Period] = []
        for start, end in sorted(set(billed)):
            if end <= start:
                continue
            if periods and start < periods[-1].end:
                continue  # overlaps the one before: keep the earlier
            if periods and start > periods[-1].end:
                periods.append(Period(periods[-1].end, start, estimated=True))
            periods.append(Period(start, end))
        self._periods: Sequence[Period] = periods

    def __bool__(self) -> bool:
        return bool(self._periods)

    def containing(self, day: date) -> Period:
        """The period a day falls in."""
        if not self._periods:
            return calendar_period(day)
        first, last = self._periods[0], self._periods[-1]
        step = timedelta(days=PERIOD_DAYS)
        if day >= last.end:
            start = last.end + step * ((day - last.end).days // PERIOD_DAYS)
            return Period(start, start + step, estimated=True)
        if day < first.start:
            end = first.start - step * ((first.start - day - timedelta(days=1)).days // PERIOD_DAYS)
            return Period(end - step, end, estimated=True)
        low, high = 0, len(self._periods) - 1
        while low < high:  # the last period that starts on or before day
            middle = (low + high + 1) // 2
            if self._periods[middle].start <= day:
                low = middle
            else:
                high = middle - 1
        return self._periods[low]


def period_rates(period: Period, settings: TariffSettings) -> Optional[Blocks]:
    """€/m³ of each block over a whole period, no VAT.

    Summer and winter, and the prices of each year, each count for the share
    of the period's days they cover (art. 7.1.a). Days before the first known
    prices do not count. None if no day of the period has prices.
    """
    weighted = [0.0, 0.0, 0.0, 0.0]
    days = 0
    for day in period.dates():
        prices = prices_on(day)
        if prices is None:
            continue
        days += 1
        for block, price in enumerate(block_prices(prices, settings, is_summer(day))):
            weighted[block] += price
    if not days:
        return None
    return tuple(total / days for total in weighted)  # type: ignore[return-value]


def _local_midnight(day: date, zone: tzinfo) -> datetime:
    return datetime.combine(day, time(), tzinfo=zone)


def _hours_between(start: date, end: date, zone: tzinfo) -> float:
    """Hours from the local midnight of start to that of end.

    In UTC: Python subtracts two times of the same zone by their clock, and
    would miss a change of the clock.
    """
    return (
        _local_midnight(end, zone).astimezone(timezone.utc)
        - _local_midnight(start, zone).astimezone(timezone.utc)
    ) / timedelta(hours=1)


def period_start(
    moment: datetime, periods: Optional[BillingPeriods] = None, zone: tzinfo = PORTAL_TZ
) -> datetime:
    """Start of the billing period an hour falls in, local midnight."""
    day = moment.astimezone(zone).date()
    return _local_midnight((periods or BillingPeriods()).containing(day).start, zone)


def hourly_costs(
    liters: Dict[datetime, float],
    settings: TariffSettings,
    periods: Optional[BillingPeriods] = None,
    zone: tzinfo = PORTAL_TZ,
) -> Dict[datetime, float]:
    """{hour start: €, VAT included} for {hour start: liters}.

    Every hour from the first to the last one given gets a cost: an hour
    missing from liters used no water but still pays its share of the
    service charges. Hours before the first known prices get none. The
    block an hour is charged at counts only the liters given for its period,
    so pass the period's earlier hours too (period_start tells where it
    starts).
    """
    if not liters:
        return {}
    periods = periods or BillingPeriods()
    hours = sorted(liters)
    first, last = hours[0], hours[-1]
    vat = 1 + settings.vat_percent / 100

    costs: Dict[datetime, float] = {}
    period: Optional[Period] = None
    parts: List[Segment] = []
    used_m3 = 0.0
    day: Optional[date] = None
    per_hour_fixed = 0.0
    hour = first
    while hour <= last:
        local_day = hour.astimezone(zone).date()
        prices = prices_on(local_day)
        if prices is not None:
            if local_day != day:
                day = local_day
                # A day's share of the 60-day service charges, over its
                # 23, 24 or 25 hours.
                per_hour_fixed = (
                    service_charge(prices, settings, 1)
                    * settings.service_share()
                    / _hours_between(day, day + timedelta(days=1), zone)
                )
                this_period = periods.containing(day)
                if this_period != period:
                    period, used_m3 = this_period, 0.0
                    rates = period_rates(this_period, settings)
                    parts = (
                        segments(rates, block_limits(this_period.days, settings.dwellings), settings)
                        if rates
                        else []
                    )
            m3 = (liters.get(hour) or 0.0) / 1000
            variable = charge_between(parts, used_m3, used_m3 + m3) + m3 * settings.supplement_per_m3
            used_m3 += m3
            costs[hour] = (per_hour_fixed + variable) * vat
        hour += timedelta(hours=1)
    return costs
