from datetime import date

import pytest

from invoice_parser import parse_invoice_csv

HEADER = (
    '"TITULAR","CONTRATO","SUMINISTRO","FACTURA","FECHA","IMPORTE",'
    '"BASE IMPONIBLE SOMETIDA AL 10% DE IVA","IMPORTE IVA","BASE EXENTA DE IVA",'
    '"CONSUMO","LECTURA","TARIFA","TIPO","PERIODO DESDE","PERIODO HASTA",'
    '"TIPO CALCULO","ESTADO","DIR. FINCA"\n'
)


def row(contract, start, end, state="Pagada", amount="41.25"):
    return (
        f'"TITULAR","{contract}","1","2600000","01/04/2026","{amount}","37.50","3.50","0.0",'
        f'"20","100","VIVIENDAS","C","{start}","{end}","DFI","{state}","C/ Ejemplo"\n'
    )


def test_each_period_once_oldest_first():
    text = HEADER + (
        row("999000001", "25/09/2026", "24/11/2026", "Pendiente pago")
        + row("999000001", "28/07/2026", "25/09/2026")
        # A bill cancelled, its correction and the new bill: one period.
        + row("999000001", "29/01/2026", "27/03/2026")
        + row("999000001", "29/01/2026", "27/03/2026", amount="-41.25")
        + row("999000001", "29/01/2026", "27/03/2026", "Anulada")
    )
    assert parse_invoice_csv(text) == {
        "999000001": [
            (date(2026, 1, 29), date(2026, 3, 27)),
            (date(2026, 7, 28), date(2026, 9, 25)),
            (date(2026, 9, 25), date(2026, 11, 24)),
        ]
    }


def test_a_cancelled_bill_with_a_period_of_its_own_is_left_out():
    text = HEADER + row("999000001", "01/01/2026", "02/03/2026", "Anulada")
    assert parse_invoice_csv(text) == {}


def test_contracts_are_kept_apart_and_odd_rows_skipped():
    text = "﻿" + HEADER + (
        row("999000001", "25/09/2026", "24/11/2026")
        + row("999000002", "01/10/2026", "30/11/2026")
        + row("", "01/10/2026", "30/11/2026")
        + row("999000002", "", "30/11/2026")
        + row("999000002", "30/11/2026", "01/10/2026")
    )
    assert parse_invoice_csv(text) == {
        "999000001": [(date(2026, 9, 25), date(2026, 11, 24))],
        "999000002": [(date(2026, 10, 1), date(2026, 11, 30))],
    }


def test_semicolons_are_read_too():
    text = (HEADER + row("999000001", "25/09/2026", "24/11/2026")).replace('","', '";"')
    assert parse_invoice_csv(text) == {"999000001": [(date(2026, 9, 25), date(2026, 11, 24))]}


def test_something_else_is_refused():
    with pytest.raises(ValueError):
        parse_invoice_csv('"Contrato","Fecha/Hora","Consumo (litros)"\n"1","x","2"\n')
