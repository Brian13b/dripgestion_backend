"""Errores a Sentry: que lleguen, con la empresa afectada, y sin claves, PIN ni tokens."""
import json
import logging
import random

import pytest
import sentry_sdk

from app.core import monitoreo
from app.services import cliente_service


@pytest.fixture
def eventos():
    """Sentry activo; `before_send` guarda cada evento y devuelve None, así no se envía nada."""
    recibidos = []
    monitoreo.iniciar("https://clave@o0.ingest.sentry.io/1", before_send=lambda evento, _pista: recibidos.append(evento))
    yield recibidos
    sentry_sdk.get_isolation_scope().clear()
    sentry_sdk.init()  # sin DSN: queda apagado para el resto de la suite


def texto(errores):
    return errores, json.dumps(errores, default=str)


def test_un_error_inesperado_llega_con_la_empresa_y_sin_datos_sensibles(monkeypatch, mundo, eventos):
    def explota(db, cliente_in, tenant_id):
        clave_en_memoria = cliente_in.pin_acceso  # noqa: F841  (las variables locales no deben viajar)
        raise RuntimeError("fallo inesperado")

    monkeypatch.setattr(cliente_service, "crear_cliente_con_acceso", explota)
    # Generados al vuelo: Sentry adjunta las líneas de código, y un literal aparecería ahí.
    pin, telefono = str(random.randint(10**7, 10**8 - 1)), str(random.randint(10**9, 10**10 - 1))
    negocio = f"Kiosco {random.randint(10**6, 10**7)}"
    res = mundo.client.post(
        "/api/v1/clientes",
        json={"nombre_negocio": negocio, "direccion": "Calle 1", "telefono": telefono, "pin_acceso": pin},
        headers={**mundo.h_admin_a, "X-Real-IP": "203.0.113.77"},
    )
    sentry_sdk.flush()
    assert res.status_code == 500
    errores, crudo = texto(eventos)
    assert errores and "fallo inesperado" in crudo
    assert errores[0]["tags"]["tenant_id"] == str(mundo.ta.id)
    for prohibido in (pin, telefono, negocio, ".".join(["203", "0", "113", "77"]), mundo.h_admin_a["Authorization"].split()[1]):
        assert prohibido not in crudo, prohibido


def test_un_error_registrado_en_el_log_tambien_llega(eventos):
    logging.getLogger("app.prueba").error("algo salió mal al borrar una imagen")
    sentry_sdk.flush()
    assert "algo salió mal" in json.loads(texto(eventos)[1])[0]["logentry"]["message"]


def test_sin_dsn_no_se_activa():
    assert monitoreo.iniciar("") is False
    assert not sentry_sdk.get_client().dsn


def test_los_errores_de_base_no_incluyen_los_valores_de_la_consulta():
    from app.db.session import engine

    assert engine.hide_parameters is True
