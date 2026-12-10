"""Ficha del cliente: historial de movimientos, resumen y última visita en la lista."""
from datetime import datetime, timezone

from app.models.logistica import MetodoPago, Movimiento
from app.tests.conftest import crear_cliente_db

API = "/api/v1"


def _mov(m, fecha, cliente=None, total=0.0, cobrado=0.0, detalles=None, metodo=MetodoPago.EFECTIVO, **extra):
    cliente = cliente or m.cli_a
    mov = Movimiento(
        tenant_id=cliente.tenant_id,
        cliente_id=cliente.id,
        repartidor_id=m.rep_a.id if cliente.tenant_id == m.ta.id else m.rep_b.id,
        fecha=datetime(*fecha, tzinfo=timezone.utc),
        monto_total=total,
        monto_cobrado=cobrado,
        metodo_pago=metodo,
        detalles=detalles or {},
        **extra,
    )
    m.db.add(mov)
    m.db.commit()
    return mov


def _historial(m, cliente_id=None, headers=None, **params):
    return m.client.get(
        f"{API}/clientes/{cliente_id or m.cli_a.id}/movimientos",
        params=params,
        headers=headers or m.h_admin_a,
    )


def _entrega(m, cant=1):
    return {str(m.agua_a.id): {"entregado": cant}}


def test_historial_del_mas_nuevo_al_mas_viejo_con_detalle(mundo):
    _mov(mundo, (2026, 11, 1, 15), total=3500, cobrado=3500, detalles=_entrega(mundo))
    _mov(
        mundo, (2026, 11, 8, 15), total=7000, metodo=MetodoPago.CTA_CORRIENTE,
        detalles={**_entrega(mundo, 2), "_devoluciones_envases": {str(mundo.envase_a.id): 1}},
        observacion="Dejar en portería",
    )

    body = _historial(mundo).json()

    assert body["total"] == 2
    nuevo, viejo = body["items"]
    assert nuevo["resumen_productos"] == "2 Agua 20L + -1 Bidón 20L"
    assert nuevo["metodo_pago"] == "cta_corriente"
    assert nuevo["monto_total"] == 7000 and nuevo["monto_cobrado"] == 0
    assert nuevo["observacion"] == "Dejar en portería"
    assert nuevo["repartidor"] == "rep_a"
    assert nuevo["fecha"].startswith("2026-11-08T12:00")  # hora local (UTC-3)
    assert viejo["resumen_productos"] == "1 Agua 20L"


def test_historial_pagina_y_filtra_pagos(mundo):
    _mov(mundo, (2026, 11, 1, 15), cobrado=500)
    _mov(mundo, (2026, 11, 2, 15), total=3500, metodo=MetodoPago.CTA_CORRIENTE, detalles=_entrega(mundo))
    _mov(mundo, (2026, 11, 3, 15), cobrado=900)

    pagina = _historial(mundo, skip=1, limit=1).json()
    assert pagina["total"] == 3 and [i["resumen_productos"] for i in pagina["items"]] == ["1 Agua 20L"]

    pagos = _historial(mundo, solo_pagos=True).json()
    assert pagos["total"] == 2 and [i["monto_cobrado"] for i in pagos["items"]] == [900, 500]


def test_resumen_ultima_visita_ultimo_pago_y_frecuencia(mundo):
    _mov(mundo, (2026, 11, 1, 15), total=3500, cobrado=3500, detalles=_entrega(mundo))
    _mov(mundo, (2026, 11, 8, 15), total=3500, metodo=MetodoPago.CTA_CORRIENTE, detalles=_entrega(mundo))
    _mov(mundo, (2026, 11, 15, 15), total=3500, metodo=MetodoPago.CTA_CORRIENTE, detalles=_entrega(mundo))
    _mov(mundo, (2026, 11, 20, 15), cobrado=2000, metodo=MetodoPago.TRANSFERENCIA)

    # El resumen es de todo el historial aunque se pida una sola fila.
    resumen = _historial(mundo, limit=1).json()["resumen"]

    assert resumen["ultima_visita"].startswith("2026-11-20")
    assert resumen["ultimo_pago"]["monto"] == 2000
    assert resumen["ultimo_pago"]["metodo_pago"] == "transferencia"
    assert resumen["dias_entre_entregas"] == 7  # el cobro suelto no cuenta como entrega


def test_cliente_sin_movimientos(mundo):
    body = _historial(mundo).json()
    assert body == {
        "total": 0,
        "items": [],
        "resumen": {"ultima_visita": None, "ultimo_pago": None, "dias_entre_entregas": None},
    }


def test_historial_permisos_y_aislamiento_entre_empresas(mundo):
    _mov(mundo, (2026, 11, 1, 15), cliente=mundo.cli_b, cobrado=100)

    assert _historial(mundo, headers=mundo.h_rep_a).status_code == 200
    assert _historial(mundo, cliente_id=mundo.cli_b.id).status_code == 404
    assert _historial(mundo, cliente_id=999999).status_code == 404
    assert mundo.client.get(f"{API}/clientes/{mundo.cli_a.id}/movimientos").status_code == 401


def test_la_lista_trae_la_ultima_visita_de_cada_cliente(mundo):
    otro = crear_cliente_db(mundo.db, mundo.ta.id, "Sin visitas", "2615550009")
    _mov(mundo, (2026, 11, 1, 15), cobrado=100)
    _mov(mundo, (2026, 11, 9, 15), cobrado=100)

    items = mundo.client.get(f"{API}/clientes", headers=mundo.h_admin_a).json()["items"]
    por_id = {c["id"]: c["ultima_visita"] for c in items}

    assert por_id[mundo.cli_a.id].startswith("2026-11-09")
    assert por_id[otro.id] is None
