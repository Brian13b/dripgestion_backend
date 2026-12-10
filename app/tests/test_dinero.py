"""Dinero en Numeric(12,2) (BUG-19)."""
import pytest
from sqlalchemy import Numeric

from app.db.base import Base
from app.tests.conftest import detalle_para_total

API = "/api/v1"
ENORME = 10_000_000_000  # no entra en Numeric(12,2)

COLUMNAS = [
    ("clientes", "saldo_dinero"),
    ("movimientos", "monto_total"),
    ("movimientos", "monto_cobrado"),
    ("productos", "precio_actual"),
    ("tipos_envase", "valor_reposicion"),
]


@pytest.mark.parametrize("tabla,columna", COLUMNAS)
def test_las_columnas_de_dinero_son_numeric_12_2(tabla, columna):
    tipo = Base.metadata.tables[tabla].columns[columna].type
    assert isinstance(tipo, Numeric) and (tipo.precision, tipo.scale) == (12, 2)
    # La API sigue entregando números: Decimal se serializaría como texto.
    assert tipo.asdecimal is False


@pytest.mark.parametrize("ruta,cuerpo", [
    ("/productos", {"nombre": "Caro", "codigo": "CARO", "precio_actual": ENORME}),
    ("/productos/tipos-envase", {"nombre": "Caro", "codigo": "CARO", "valor_reposicion": ENORME}),
    ("/logistica/movimientos/pago/{cliente}", {"monto": ENORME, "metodo_pago": "efectivo"}),
    ("/logistica/movimientos", {"monto_total": 1, "monto_cobrado": ENORME, "metodo_pago": "efectivo"}),
])
def test_un_importe_que_no_entra_en_la_columna_422(mundo, ruta, cuerpo):
    if ruta == "/logistica/movimientos":
        cuerpo = {**cuerpo, "cliente_id": mundo.cli_a.id, "detalles": detalle_para_total(1)}
    res = mundo.client.post(API + ruta.format(cliente=mundo.cli_a.id), json=cuerpo, headers=mundo.h_admin_a)
    assert res.status_code == 422
