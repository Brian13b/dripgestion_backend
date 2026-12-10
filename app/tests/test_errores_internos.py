"""Un fallo interno responde un mensaje genérico y deja el detalle en el log."""
import logging

import pytest

from app import main
from app.core.config import settings
from app.crud import crud_logistica
from app.services import dashboard_service
from app.tests.conftest import detalle_para_total

API = "/api/v1"
SECRETO = "password authentication failed for user 'drip' at db.interna:5432"


def _fallar(*args, **kwargs):
    raise RuntimeError(SECRETO)


def _assert_generico(res, caplog, codigo=500):
    assert res.status_code == codigo
    assert SECRETO not in res.text
    assert SECRETO in caplog.text  # con el traceback, para poder diagnosticar


def _entrega(mundo):
    return {"cliente_id": mundo.cli_a.id, "detalles": detalle_para_total(500), "monto_total": 500, "monto_cobrado": 500, "metodo_pago": "efectivo"}


@pytest.mark.parametrize("ruta,cuerpo", [
    ("/logistica/movimientos", _entrega),
    ("/logistica/movimientos/pago/{cliente}", lambda mundo: {"monto": 100, "metodo_pago": "efectivo"}),
])
def test_fallo_al_guardar_no_expone_el_error(mundo, monkeypatch, caplog, ruta, cuerpo):
    monkeypatch.setattr(crud_logistica, "create_movimiento", _fallar)
    with caplog.at_level(logging.ERROR):
        res = mundo.client.post(API + ruta.format(cliente=mundo.cli_a.id), json=cuerpo(mundo), headers=mundo.h_admin_a)
    _assert_generico(res, caplog)


def test_fallo_del_dashboard_no_expone_el_error(mundo, monkeypatch, caplog):
    monkeypatch.setattr(dashboard_service, "obtener_metricas_dashboard", _fallar)
    with caplog.at_level(logging.ERROR):
        res = mundo.client.get(f"{API}/dashboard/resumen", headers=mundo.h_admin_a)
    _assert_generico(res, caplog)


def test_health_no_expone_el_error_de_la_base(client, monkeypatch, caplog):
    monkeypatch.setattr(main, "SessionLocal", _fallar)
    with caplog.at_level(logging.ERROR):
        res = client.get("/health")
    _assert_generico(res, caplog, 503)
    assert res.json()["database"] == "error"


def test_health_no_expone_el_error_de_redis(client, monkeypatch, caplog):
    monkeypatch.setattr(settings, "REDIS_URL", "redis://redis.interna:6379")
    monkeypatch.setattr(main.redis, "from_url", _fallar)
    with caplog.at_level(logging.ERROR):
        res = client.get("/health")
    _assert_generico(res, caplog, 200)
    assert res.json()["redis"] == "error"
