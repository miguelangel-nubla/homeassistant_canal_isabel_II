"""What the water costs, hour by hour, by Canal de Isabel II's domestic tariff.

Pure Python on purpose (no Home Assistant, no relative imports) so it can be
tested on its own.

The rules are those of Decreto 29/2025 (BOCM 129, 31-05-2025, BOCM-20250531-1)
and the prices those of Orden 2107/2025 (same bulletin, BOCM-20250531-3), which
fixes them for every year from 1 June 2025 on, 2030 included. A later order
means a new entry in PRICES and a new TARIFF_SOURCE, which makes every entry
work out its history again.

How a bill is made up, for a domestic supply:

- Four services: aducción, distribución, alcantarillado and depuración.
- Each charges the m³ of the billing period in four blocks: the first 20 m³
  per dwelling, the next 20, the next 20 and the rest. The limits are for 60
  days and follow the real length of the period, rounded to whole m³.
- Aducción charges blocks 2 to 4 dearer in summer (1 June to 30 September).
- Each service has a fixed service charge per 60 days, by meter size (⌀ in
  mm) and dwellings (N): aducción and distribución C × (⌀² + 225 × N),
  alcantarillado and depuración C × N.
- Some town halls add a supplementary charge per m³.
- VAT on all of it.

What it does not know:

- The real billing periods. Canal reads the meter about every two months, on
  dates of its own; calendar pairs of months are taken (January-February,
  March-April...). Within a period the costs match a bill; the split between
  two periods may differ.
- Discounts (large families, social exemption, savings...).
- Supplies to several dwellings through one meter (the service charge there
  uses ⌀ = 15 for each dwelling).

Checked against the examples of Canal's leaflet "Tarifas 2026" (edition
01/2026): a two-month bill for a 15 mm meter of 7, 20 and 40 m³ (25, 38 and
69 euros, VAT included) and, with the 2025 prices, of 50 m³ (100 euros).

Each hour is charged at the price of the block the period's consumption is in
at that hour, so an hour once costed does not change when later hours come
in, and the hours of a period add up to what the period's bill would say
(before the rounding to cents of each line). The service charges are spread
evenly over the hours of the period, with or without consumption.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Dict, Optional, Tuple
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

# m³ per dwelling at which blocks 1, 2 and 3 end, for a 60-day period.
BLOCK_LIMITS = (20, 40, 60)
PERIOD_DAYS = 60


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

    def key(self) -> str:
        """Changes whenever the costs worked out with these settings would."""
        return (
            f"{TARIFF_SOURCE}|{self.meter_mm}|{self.dwellings}|"
            f"{self.supplement_per_m3:g}|{self.vat_percent:g}"
        )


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


def billing_period(day: date) -> Tuple[date, date]:
    """The calendar pair of months a day falls in: [start, end)."""
    first_month = day.month - (day.month - 1) % 2
    start = date(day.year, first_month, 1)
    if first_month == 11:
        return start, date(day.year + 1, 1, 1)
    return start, date(day.year, first_month + 2, 1)


def block_limits(days: int, dwellings: int) -> Tuple[int, int, int]:
    """Upper limits of blocks 1-3 in m³ for a period of so many days.

    The limit for 60 days is divided by 60, multiplied by the days and
    rounded to whole m³ (Decreto 29/2025, art. 5.4).
    """
    return tuple(  # type: ignore[return-value]
        math.floor(limit * dwellings * days / PERIOD_DAYS + 0.5) for limit in BLOCK_LIMITS
    )


def service_charge(prices: Prices, settings: TariffSettings, days: float) -> float:
    """The four service charges for so many days, no VAT."""
    by_size = settings.meter_mm**2 + 225 * settings.dwellings
    per_period = (prices.c_aduccion + prices.c_distribucion) * by_size + (
        prices.c_alcantarillado + prices.c_depuracion
    ) * settings.dwellings
    return per_period * days / PERIOD_DAYS


def variable_charge(
    prices: Prices,
    settings: TariffSettings,
    limits: Tuple[int, int, int],
    summer: bool,
    before_m3: float,
    after_m3: float,
) -> float:
    """What the m³ between before_m3 and after_m3 of a period cost, no VAT."""
    aduccion = prices.aduccion_summer if summer else prices.aduccion_winter
    edges = (0.0, *map(float, limits), math.inf)
    total = 0.0
    for block in range(4):
        low, high = edges[block], edges[block + 1]
        m3 = max(0.0, min(after_m3, high) - max(before_m3, low))
        if m3:
            total += m3 * (
                aduccion[block]
                + prices.distribucion[block]
                + prices.alcantarillado[block]
                + prices.depuracion[block]
            )
    return total + (after_m3 - before_m3) * settings.supplement_per_m3


def _local_midnight(day: date, zone: tzinfo) -> datetime:
    return datetime.combine(day, time(), tzinfo=zone)


def period_start(moment: datetime, zone: tzinfo = PORTAL_TZ) -> datetime:
    """Start of the billing period an hour falls in, local midnight."""
    return _local_midnight(billing_period(moment.astimezone(zone).date())[0], zone)


def hourly_costs(
    liters: Dict[datetime, float],
    settings: TariffSettings,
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
    hours = sorted(liters)
    first, last = hours[0], hours[-1]
    vat = 1 + settings.vat_percent / 100

    costs: Dict[datetime, float] = {}
    period: Optional[Tuple[date, date]] = None
    used_m3 = 0.0
    limits: Tuple[int, int, int] = (0, 0, 0)
    period_hours = 1.0
    days = 0
    hour = first
    while hour <= last:
        day = hour.astimezone(zone).date()
        prices = prices_on(day)
        if prices is not None:
            this_period = billing_period(day)
            if this_period != period:
                period, used_m3 = this_period, 0.0
                days = (this_period[1] - this_period[0]).days
                limits = block_limits(days, settings.dwellings)
                # Not 24 × days: a period with a clock change has an hour
                # more or less. In UTC, because Python subtracts two times
                # of the same zone by their clock and misses the change.
                period_hours = (
                    _local_midnight(this_period[1], zone).astimezone(timezone.utc)
                    - _local_midnight(this_period[0], zone).astimezone(timezone.utc)
                ) / timedelta(hours=1)
            m3 = (liters.get(hour) or 0.0) / 1000
            cost = service_charge(prices, settings, days) / period_hours + variable_charge(
                prices, settings, limits, is_summer(day), used_m3, used_m3 + m3
            )
            used_m3 += m3
            costs[hour] = cost * vat
        hour += timedelta(hours=1)
    return costs
