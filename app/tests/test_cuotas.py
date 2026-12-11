"""Cuotas de alquiler: generación, anulación, historial, portal y borrado de clientes."""
from datetime import date, datetime, timezone

import pytest

from app.models.equipo import Cargo
from app.models.logistica import MetodoPago, Movimiento
from app.services import equipo_service
from app.tests.conftest import crear_cliente_db, login

API = "/api/v1"
HOY = date(2026, 12, 10)


@pytest.fixture(autouse=True)
def _hoy(monkeypatch):
    monkeypatch.setattr(equipo_service, "hoy_local", lambda: HOY)


def _equipo(m, codigo="D-001", cuota=4000, cliente=None):
    equipo = m.client.post(f"{API}/equipos", json={"codigo": codigo}, headers=m.h_admin_a).json()
    if cliente:
        m.client.post(
            f"{API}/equipos/{equipo['id']}/asignar",
            json={"cliente_id": cliente.id, "cuota": cuota},
            headers=m.h_admin_a,
        )
    return equipo["id"]


def _previa(m, headers=None):
    return m.client.get(f"{API}/equipos/cuotas/vista-previa", headers=headers or m.h_admin_a)


def _generar(m, ids, periodo="2026-12", headers=None):
    return m.client.post(
        f"{API}/equipos/cuotas", json={"periodo": periodo, "equipo_ids": ids}, headers=headers or m.h_admin_a
    )


def _anular(m, cargo_id, headers=None):
    return m.client.post(f"{API}/equipos/cargos/{cargo_id}/anular", headers=headers or m.h_admin_a)


def _saldo(m, cliente=None):
    cliente = cliente or m.cli_a
    m.db.refresh(cliente)
    return cliente.saldo_dinero


def _historial(m, **params):
    return m.client.get(f"{API}/clientes/{m.cli_a.id}/movimientos", params=params, headers=m.h_admin_a).json()


def _mov(m, fecha, total=0.0, cobrado=0.0):
    m.db.add(Movimiento(
        tenant_id=m.ta.id, cliente_id=m.cli_a.id, repartidor_id=m.rep_a.id,
        fecha=datetime(*fecha, tzinfo=timezone.utc), monto_total=total, monto_cobrado=cobrado,
        metodo_pago=MetodoPago.EFECTIVO, detalles={},
    ))
    m.db.commit()


def test_vista_previa_excluye_comodato_y_deposito(mundo):
    pago = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    _equipo(mundo, "D-002", 0, mundo.cli_a)
    _equipo(mundo, "D-003")

    previa = _previa(mundo).json()

    assert previa["periodo"] == "2026-12" and previa["total"] == 4000
    assert [(i["equipo_id"], i["cliente_nombre"], i["monto"]) for i in previa["items"]] == [(pago, "Kiosco A", 4000)]


def test_generar_suma_al_saldo_una_sola_vez(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    dos = _equipo(mundo, "D-002", 1500.5, mundo.cli_a)

    primero = _generar(mundo, [uno, dos]).json()
    segundo = _generar(mundo, [uno, dos]).json()

    assert primero == {"periodo": "2026-12", "generados": 2, "total": 5500.5}
    assert segundo["generados"] == 0
    assert _saldo(mundo) == 5500.5 and mundo.db.query(Cargo).count() == 2
    assert _previa(mundo).json()["items"] == []


def test_generar_solo_lo_elegido(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    _equipo(mundo, "D-002", 1500, mundo.cli_a)

    assert _generar(mundo, [uno]).json()["generados"] == 1
    assert _saldo(mundo) == 4000
    assert [i["codigo"] for i in _previa(mundo).json()["items"]] == ["D-002"]


def test_periodo_que_no_es_el_actual_se_rechaza(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)

    assert _generar(mundo, [uno], periodo="2026-11").status_code == 400
    assert _saldo(mundo) == 0


def test_cambiar_de_cliente_no_vuelve_a_cobrar_el_mes(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    _generar(mundo, [uno])
    otro = crear_cliente_db(mundo.db, mundo.ta.id, "Bar", "2615550009")
    mundo.client.post(f"{API}/equipos/{uno}/estado", json={"estado": "deposito"}, headers=mundo.h_admin_a)
    mundo.client.post(f"{API}/equipos/{uno}/asignar", json={"cliente_id": otro.id, "cuota": 4000}, headers=mundo.h_admin_a)

    assert _generar(mundo, [uno]).json()["generados"] == 0
    assert _saldo(mundo, otro) == 0


def test_anular_resta_una_vez_y_no_se_regenera(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    _generar(mundo, [uno])
    cargo = mundo.db.query(Cargo).one()

    assert _anular(mundo, cargo.id).status_code == 200
    assert _anular(mundo, cargo.id).status_code == 400
    assert _saldo(mundo) == 0
    assert _generar(mundo, [uno]).json()["generados"] == 0


def test_historial_mezcla_cuotas_sin_cambiar_visitas_ni_pagos(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    _mov(mundo, (2026, 11, 1, 15), cobrado=500)
    _mov(mundo, (2026, 11, 8, 15), cobrado=900)
    antes = _historial(mundo)["resumen"]
    _generar(mundo, [uno])

    body = _historial(mundo)

    assert body["total"] == 3 and body["resumen"] == antes
    cuota = body["items"][0]
    assert cuota["tipo"] == "alquiler" and cuota["resumen_productos"] == "Alquiler diciembre · D-001"
    assert cuota["monto_total"] == 4000 and cuota["monto_cobrado"] == 0 and cuota["anulado"] is False
    assert [i["tipo"] for i in body["items"][1:]] == ["movimiento", "movimiento"]
    assert [i["tipo"] for i in _historial(mundo, skip=1, limit=5)["items"]] == ["movimiento", "movimiento"]
    assert _historial(mundo, solo_pagos=True)["total"] == 2
    lista = mundo.client.get(f"{API}/clientes/{mundo.cli_a.id}", headers=mundo.h_admin_a).json()
    assert lista["ultima_visita"].startswith("2026-11-08")


def test_las_cuotas_no_cambian_entregas_ni_recaudacion(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    antes = mundo.client.get(f"{API}/dashboard/resumen", headers=mundo.h_admin_a).json()["kpis"]
    _generar(mundo, [uno])

    despues = mundo.client.get(f"{API}/dashboard/resumen", headers=mundo.h_admin_a).json()["kpis"]

    assert despues["entregas_mes"] == antes["entregas_mes"]
    assert despues["recaudacion_mes"] == antes["recaudacion_mes"]
    assert despues["deuda_en_calle"] == antes["deuda_en_calle"] + 4000


def test_el_portal_muestra_la_cuota_y_no_las_anuladas(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)
    dos = _equipo(mundo, "D-002", 900, mundo.cli_a)
    _generar(mundo, [uno, dos])
    _anular(mundo, mundo.db.query(Cargo).filter(Cargo.equipo_id == dos).one().id)
    h = login(mundo.client, "2615550001", mundo.ta.id, password="1234")

    movs = mundo.client.get(f"{API}/portal/mi-cuenta", headers=h).json()["ultimos_movimientos"]

    assert [(m["resumen_productos"], m["monto"], m["tipo"]) for m in movs] == [
        ("Alquiler diciembre · D-001", 4000, "Alquiler")
    ]


def test_no_se_elimina_un_cliente_con_equipo_o_cuotas(mundo):
    cli = crear_cliente_db(mundo.db, mundo.ta.id, "Bar", "2615550009")
    uno = _equipo(mundo, "D-001", 4000, cli)
    borrar = lambda: mundo.client.delete(f"{API}/clientes/{cli.id}", headers=mundo.h_admin_a)

    assert borrar().status_code == 409
    _generar(mundo, [uno])
    mundo.client.post(f"{API}/equipos/{uno}/estado", json={"estado": "deposito"}, headers=mundo.h_admin_a)
    assert borrar().status_code == 409


def test_cuotas_permisos_y_aislamiento(mundo):
    uno = _equipo(mundo, "D-001", 4000, mundo.cli_a)

    assert _previa(mundo, headers=mundo.h_rep_a).status_code == 403
    assert _generar(mundo, [uno], headers=mundo.h_rep_a).status_code == 403
    assert _previa(mundo, headers=mundo.h_admin_b).json()["items"] == []
    assert _generar(mundo, [uno], headers=mundo.h_admin_b).json()["generados"] == 0
    _generar(mundo, [uno])
    cargo = mundo.db.query(Cargo).one()
    assert _anular(mundo, cargo.id, headers=mundo.h_rep_a).status_code == 403
    assert _anular(mundo, cargo.id, headers=mundo.h_admin_b).status_code == 404
    assert _saldo(mundo) == 4000


def test_la_cuota_dice_que_es_lo_alquilado(mundo):
    equipo = mundo.client.post(
        f"{API}/equipos", json={"codigo": "h-001", "descripcion": "Heladera"}, headers=mundo.h_admin_a
    ).json()
    mundo.client.post(
        f"{API}/equipos/{equipo['id']}/asignar",
        json={"cliente_id": mundo.cli_a.id, "cuota": 7000},
        headers=mundo.h_admin_a,
    )
    _generar(mundo, [equipo["id"]])

    assert _historial(mundo)["items"][0]["resumen_productos"] == "Alquiler diciembre · Heladera (H-001)"
