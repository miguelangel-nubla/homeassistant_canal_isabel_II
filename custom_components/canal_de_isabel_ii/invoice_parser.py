"""Read the billing periods from the list of bills the portal exports.

Pure Python on purpose (no Home Assistant, no relative imports) so it can be
tested on its own.

The portal's "Facturas" page (group/ovir/facturas-y-consumo) exports every
bill of the account as CSV, one row per bill:

    "TITULAR","CONTRATO","SUMINISTRO","FACTURA","FECHA","IMPORTE",...,
    "CONSUMO","LECTURA","TARIFA","TIPO","PERIODO DESDE","PERIODO HASTA",
    "TIPO CALCULO","ESTADO","DIR. FINCA"
    "...","999000001","...","260000000001","01/12/2026","30.00",...,
    "20","120","VIVIENDAS","C","25/09/2026","24/11/2026","DFI","Pendiente pago","..."

PERIODO HASTA is the day of the reading, and the next bill's PERIODO DESDE
is that same day: the meter reading at the start of that day is the one on
the bill (checked 2026-12 against the hourly data). A bill that was
cancelled ("Anulada") is left out; the bills that correct it repeat its
period.

Only the periods are taken. What a bill charged depends on the discounts of
each supply, so the cost is worked out from the tariff instead (tariff.py).
"""
from __future__ import annotations

import csv
from datetime import date, datetime
from io import StringIO
from typing import Dict, List, Optional, Tuple

Periods = Dict[str, List[Tuple[date, date]]]


def _date(value: str) -> Optional[date]:
    try:
        return datetime.strptime(value.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _delimiter(text: str) -> str:
    header = text.lstrip().split("\n", 1)[0]
    return ";" if header.count(";") > header.count(",") else ","


def parse_invoice_csv(text: str) -> Periods:
    """{contract: [(start, end), ...]} of the bills, oldest first, each once.

    Rows without a contract or readable dates are skipped. Raises ValueError
    if the text is not the list of bills.
    """
    reader = csv.DictReader(StringIO(text.lstrip("﻿")), delimiter=_delimiter(text))
    columns = {(name or "").strip().upper(): name for name in reader.fieldnames or []}
    try:
        contract_col = columns["CONTRATO"]
        start_col = columns["PERIODO DESDE"]
        end_col = columns["PERIODO HASTA"]
    except KeyError as err:
        raise ValueError(f"Not the list of bills: no column {err}") from err
    state_col = columns.get("ESTADO")

    found: Dict[str, set] = {}
    for row in reader:
        contract = (row.get(contract_col) or "").strip()
        if not contract:
            continue
        if state_col and "anulad" in (row.get(state_col) or "").lower():
            continue
        start, end = _date(row.get(start_col) or ""), _date(row.get(end_col) or "")
        if start is None or end is None or end <= start:
            continue
        found.setdefault(contract, set()).add((start, end))
    return {contract: sorted(periods) for contract, periods in found.items()}
