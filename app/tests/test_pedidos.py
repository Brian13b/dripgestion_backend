"""Pedidos: carga, estados, entrega desde el reparto y carga del camión."""
from datetime import date

import pytest

from app.models.pedido import Pedido
from app.services import pedido_service
from app.tests.conftest import crear_cliente_db, crear_producto, crear_recorrido_db

API = "/api/v1"
HOY = date(2026, 12, 10)


@pytest.fixture(autouse=True)
def _hoy(monkeypatch):
    monkeypatch.setattr(pedido_service, "hoy_local", lambda: HOY)


@pytest.fixture
def m(mundo):
    for tenant in (mundo.ta, mundo.tb):
        tenant.pedidos_activos = True
    mundo.db.commit()
    return mundo


def _crear(m, items=None, cliente=None, fecha="2026-12-10", confirmar=True, headers=None, **extra):
    return m.client.post(
        f"{API}/pedidos",
        json={
            "cliente_id": (cliente or m.cli_a).id,
            "fecha_entrega": fecha,
            "items": items or [{"producto_id": m.agua_a.id, "cantidad": 3}],
            "confirmar": confirmar,
            **extra,
        },
        headers=headers or m.h_admin_a,
    )


def _listar(m, headers=None, **params):
    return m.client.get(f"{API}/pedidos", params=params, headers=headers or m.h_admin_a)


def _estado(m, pedido_id, estado, headers=None):
    return m.client.post(f"{API}/pedidos/{pedido_id}/estado", json={"estado": estado}, headers=headers or m.h_admin_a)


def _entregar(m, pedido_ids, entregado=3, cobrado=0, clave=None, cliente=None):
    detalles = {str(m.agua_a.id): {"entregado": entregado, "devuelto": 0}} if entregado else {}
    headers = {**m.h_admin_a, **({"Idempotency-Key": clave} if clave else {})}
    return m.client.post(
        f"{API}/logistica/movimientos",
        json={
            "cliente_id": (cliente or m.cli_a).id,
            "detalles": detalles,
            "monto_total": 3500 * entregado,
            "monto_cobrado": cobrado,
            "metodo_pago": "efectivo",
            "pedido_ids": pedido_ids,
        },
        headers=headers,
    )


def _pedido(m, pedido_id):
    m.db.expire_all()
    return m.db.get(Pedido, pedido_id)


def test_crear_muestra_nombres_total_y_estado(m):
    res = _crear(m, confirmar=False, nota="Tocar timbre")

    assert res.status_code == 200, res.text
    pedido = res.json()
    assert pedido["estado"] == "pendiente" and pedido["cliente_nombre"] == "Kiosco A"
    assert pedido["items"] == [{"producto_id": m.agua_a.id, "nombre": "Agua 20L", "cantidad": 3, "precio": 3500, "activo": True, "imagen_miniatura": None}]
    assert pedido["total_estimado"] == 10500 and pedido["nota"] == "Tocar timbre" and pedido["atrasado"] is False


def test_renglones_repetidos_se_suman(m):
    item = {"producto_id": m.agua_a.id, "cantidad": 2}

    assert _crear(m, items=[item, item]).json()["items"][0]["cantidad"] == 4


def test_producto_ajeno_o_cantidad_invalida_se_rechazan(m):
    assert _crear(m, items=[{"producto_id": m.soda_b.id, "cantidad": 1}]).status_code == 400
    assert _crear(m, items=[{"producto_id": m.agua_a.id, "cantidad": 0}]).status_code == 422
    vacio = {"cliente_id": m.cli_a.id, "fecha_entrega": "2026-12-10", "items": []}
    assert m.client.post(f"{API}/pedidos", json=vacio, headers=m.h_admin_a).status_code == 422
    assert m.db.query(Pedido).count() == 0


def test_transiciones(m):
    pendiente = _crear(m, confirmar=False).json()["id"]
    otro = _crear(m, confirmar=False).json()["id"]

    assert _estado(m, pendiente, "confirmado").json()["estado"] == "confirmado"
    assert _estado(m, pendiente, "rechazado").status_code == 400
    assert _estado(m, pendiente, "cancelado").json()["estado"] == "cancelado"
    assert _estado(m, otro, "rechazado").json()["estado"] == "rechazado"
    assert _estado(m, otro, "confirmado").status_code == 400
    assert _estado(m, otro, "entregado").status_code == 422


def test_editar_solo_si_esta_abierto(m):
    pedido = _crear(m).json()["id"]
    cuerpo = {"fecha_entrega": "2026-12-12", "items": [{"producto_id": m.soda_a.id, "cantidad": 5}], "nota": "x"}

    editado = m.client.put(f"{API}/pedidos/{pedido}", json=cuerpo, headers=m.h_admin_a).json()
    assert editado["fecha_entrega"] == "2026-12-12" and editado["items"][0]["cantidad"] == 5
    _estado(m, pedido, "cancelado")
    assert m.client.put(f"{API}/pedidos/{pedido}", json=cuerpo, headers=m.h_admin_a).status_code == 400


def test_para_hoy_incluye_atrasados_y_no_futuros(m):
    atrasado = _crear(m, fecha="2026-12-08").json()["id"]
    de_hoy = _crear(m).json()["id"]
    _crear(m, fecha="2026-12-11")
    _crear(m, confirmar=False)

    items = _listar(m, estado="confirmado", para_hoy=True).json()

    assert [(p["id"], p["atrasado"]) for p in items] == [(atrasado, True), (de_hoy, False)]


def test_el_repartidor_solo_ve_confirmados_y_no_escribe(m):
    confirmado = _crear(m).json()["id"]
    _crear(m, confirmar=False)

    assert [p["id"] for p in _listar(m, headers=m.h_rep_a).json()] == [confirmado]
    assert [p["id"] for p in _listar(m, headers=m.h_rep_a, estado="pendiente").json()] == [confirmado]
    assert _crear(m, headers=m.h_rep_a).status_code == 403
    assert _estado(m, confirmado, "cancelado", headers=m.h_rep_a).status_code == 403


def test_aislamiento_entre_empresas(m):
    pedido = _crear(m).json()["id"]

    assert _listar(m, headers=m.h_admin_b).json() == []
    assert _estado(m, pedido, "cancelado", headers=m.h_admin_b).status_code == 404
    assert _crear(m, cliente=m.cli_b).status_code == 404


def test_modulo_apagado(mundo):
    assert _listar(mundo).status_code == 403
    assert _crear(mundo).status_code == 403


def test_el_admin_activa_el_modulo(mundo):
    res = mundo.client.put(f"{API}/tenants/config", json={"pedidos_activos": True}, headers=mundo.h_admin_a)

    assert res.status_code == 200 and res.json()["pedidos_activos"] is True
    assert _listar(mundo).status_code == 200


def test_entregar_cierra_los_pedidos(m):
    uno = _crear(m).json()["id"]
    dos = _crear(m, fecha="2026-12-08").json()["id"]

    mov = _entregar(m, [uno, dos]).json()

    for pedido_id in (uno, dos):
        pedido = _pedido(m, pedido_id)
        assert pedido.estado == "entregado" and pedido.movimiento_id == mov["id"]


def test_solo_cobrar_deja_el_pedido_confirmado(m):
    pedido = _crear(m).json()["id"]

    assert _entregar(m, [pedido], entregado=0, cobrado=100).status_code == 200
    assert _pedido(m, pedido).estado == "confirmado"


def test_pedido_cancelado_no_bloquea_la_entrega(m):
    pedido = _crear(m).json()["id"]
    _estado(m, pedido, "cancelado")

    assert _entregar(m, [pedido]).status_code == 200
    assert _pedido(m, pedido).estado == "cancelado"


def test_reintento_no_cambia_nada(m):
    pedido = _crear(m).json()["id"]
    primero = _entregar(m, [pedido], clave="clave-pedido-1").json()
    segundo = _entregar(m, [pedido], clave="clave-pedido-1").json()

    assert primero["id"] == segundo["id"] and _pedido(m, pedido).movimiento_id == primero["id"]


def test_pedido_de_otro_cliente_no_registra_nada(m):
    otro = crear_cliente_db(m.db, m.ta.id, "Bar", "2615550009")
    pedido = _crear(m, cliente=otro).json()["id"]

    assert _entregar(m, [pedido]).status_code == 404
    assert _pedido(m, pedido).estado == "confirmado"
    m.db.refresh(m.cli_a)
    assert m.cli_a.saldo_dinero == 0


def test_carga_del_camion_por_dia_y_ruta(m):
    otro = crear_cliente_db(m.db, m.ta.id, "Bar", "2615550009")
    ruta = crear_recorrido_db(m.db, m.ta.id, clientes=[m.cli_a.id])
    cola = crear_producto(m.db, m.ta.id, "COLA", "Cola", 100)
    _crear(m, items=[{"producto_id": m.agua_a.id, "cantidad": 3}, {"producto_id": cola.id, "cantidad": 2}])
    _crear(m, fecha="2026-12-08")
    _crear(m, cliente=otro)
    _crear(m, confirmar=False)

    def carga(**params):
        res = m.client.get(f"{API}/pedidos/carga", params={"fecha": "2026-12-10", **params}, headers=m.h_admin_a)
        return [(i["nombre"], i["cantidad"]) for i in res.json()]

    assert carga() == [("Agua 20L", 9), ("Cola", 2)]
    assert carga(recorrido_id=ruta.id) == [("Agua 20L", 6), ("Cola", 2)]


def test_no_se_elimina_un_cliente_con_pedidos(m):
    otro = crear_cliente_db(m.db, m.ta.id, "Bar", "2615550009")
    _crear(m, cliente=otro)

    assert m.client.delete(f"{API}/clientes/{otro.id}", headers=m.h_admin_a).status_code == 409


# ─── Pedidos desde el portal del cliente ──────────────────────────────────────
@pytest.fixture
def portal(m):
    from app.tests.conftest import login
    return login(m.client, m.cli_a.telefono, m.ta.id, password="1234")


def test_el_cliente_ve_el_catalogo_activo_con_precio(m, portal):
    crear_producto(m.db, m.ta.id, codigo="VIEJO", nombre="Viejo", activo=False)
    res = m.client.get(f"{API}/portal/catalogo", headers=portal)
    assert res.status_code == 200
    nombres = {p["nombre"] for p in res.json()}
    assert "Viejo" not in nombres and m.agua_a.nombre in nombres
    assert all({"id", "precio", "imagen_miniatura"} <= set(p) for p in res.json())


def test_el_cliente_crea_un_pedido_que_queda_pendiente(m, portal):
    res = m.client.post(f"{API}/portal/pedidos", json={"fecha_entrega": "2026-12-12", "items": [{"producto_id": m.agua_a.id, "cantidad": 2}], "nota": "Portón verde"}, headers=portal)
    assert res.status_code == 200, res.text
    pedido = res.json()
    assert pedido["estado"] == "pendiente" and pedido["cliente_id"] == m.cli_a.id and pedido["total_estimado"] == 7000
    # el admin lo ve en su lista
    admin = m.client.get(f"{API}/pedidos", params={"estado": "pendiente"}, headers=m.h_admin_a).json()
    assert [p["id"] for p in admin] == [pedido["id"]]


def test_no_se_pide_para_una_fecha_pasada_ni_un_producto_ajeno(m, portal):
    item = [{"producto_id": m.agua_a.id, "cantidad": 1}]
    assert m.client.post(f"{API}/portal/pedidos", json={"fecha_entrega": "2026-12-09", "items": item}, headers=portal).status_code == 400
    ajeno = crear_producto(m.db, m.tb.id, codigo="X1", nombre="De otra empresa")
    assert m.client.post(f"{API}/portal/pedidos", json={"fecha_entrega": "2026-12-12", "items": [{"producto_id": ajeno.id, "cantidad": 1}]}, headers=portal).status_code == 400


def test_el_cliente_solo_ve_y_cancela_sus_pedidos(m, portal):
    from app.tests.conftest import login
    mio = m.client.post(f"{API}/portal/pedidos", json={"fecha_entrega": "2026-12-12", "items": [{"producto_id": m.agua_a.id, "cantidad": 1}]}, headers=portal).json()
    otro_cliente = crear_cliente_db(m.db, m.ta.id, nombre="Otro", telefono="2615559999")
    ajeno = _crear(m, cliente=otro_cliente, confirmar=False).json()
    assert [p["id"] for p in m.client.get(f"{API}/portal/pedidos", headers=portal).json()] == [mio["id"]]
    assert m.client.post(f"{API}/portal/pedidos/{ajeno['id']}/cancelar", headers=portal).status_code == 404
    res = m.client.post(f"{API}/portal/pedidos/{mio['id']}/cancelar", headers=portal)
    assert res.status_code == 200 and res.json()["estado"] == "cancelado"


def test_un_pedido_confirmado_no_se_cancela_desde_el_portal(m, portal):
    mio = m.client.post(f"{API}/portal/pedidos", json={"fecha_entrega": "2026-12-12", "items": [{"producto_id": m.agua_a.id, "cantidad": 1}]}, headers=portal).json()
    assert m.client.post(f"{API}/pedidos/{mio['id']}/estado", json={"estado": "confirmado"}, headers=m.h_admin_a).status_code == 200
    res = m.client.post(f"{API}/portal/pedidos/{mio['id']}/cancelar", headers=portal)
    assert res.status_code == 400 and "confirmado" in res.json()["detail"]


def test_hay_un_tope_de_pedidos_abiertos(m, portal):
    cuerpo = {"fecha_entrega": "2026-12-12", "items": [{"producto_id": m.agua_a.id, "cantidad": 1}]}
    for _ in range(pedido_service.MAX_ABIERTOS_PORTAL):
        assert m.client.post(f"{API}/portal/pedidos", json=cuerpo, headers=portal).status_code == 200
    assert m.client.post(f"{API}/portal/pedidos", json=cuerpo, headers=portal).status_code == 400


def test_sin_el_modulo_activo_el_portal_no_recibe_pedidos(m, portal):
    m.ta.pedidos_activos = False
    m.db.commit()
    assert m.client.get(f"{API}/portal/catalogo", headers=portal).status_code == 403
    assert m.client.get(f"{API}/portal/mi-cuenta", headers=portal).json()["pedidos_activos"] is False


def test_el_personal_no_usa_los_pedidos_del_portal(m):
    assert m.client.get(f"{API}/portal/catalogo", headers=m.h_admin_a).status_code == 403
    assert m.client.get(f"{API}/portal/mi-cuenta", headers=m.h_admin_a).status_code in (200, 404)
