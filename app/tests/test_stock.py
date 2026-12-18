"""Stock en depósito y camión: ingresos, traspasos, ajustes, descuento automático al entregar y alertas."""
from app.core.timezone import hoy_local
from app.models.user import UserRole
from app.tests.conftest import crear_recorrido_db, crear_usuario

API = "/api/v1"


def activar(mundo, producto, minimo=0):
    res = mundo.client.put(f"{API}/productos/{producto.id}", json={"controla_stock": True, "stock_minimo": minimo}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text


def post(mundo, ruta, cuerpo, headers=None):
    return mundo.client.post(f"{API}/stock/{ruta}", json=cuerpo, headers=headers or mundo.h_admin_a)


def ingreso(mundo, producto, cantidad):
    assert post(mundo, "ingreso", {"producto_id": producto.id, "cantidad": cantidad}).status_code == 204


def fila(mundo, producto):
    return [f for f in mundo.client.get(f"{API}/stock", headers=mundo.h_admin_a).json() if f["producto_id"] == producto.id][0]


def entregar(mundo, producto, cantidad, headers=None, recorrido=None):
    cuerpo = {
        "cliente_id": mundo.cli_a.id, "detalles": {str(producto.id): {"entregado": cantidad}},
        "monto_total": 0, "monto_cobrado": 0, "metodo_pago": "cta_corriente",
    }
    if recorrido:
        cuerpo["recorrido_id"] = recorrido.id
    return mundo.client.post(f"{API}/logistica/movimientos", json=cuerpo, headers=headers or mundo.h_admin_a)


# ─── Control por producto ─────────────────────────────────────────────────────
def test_un_producto_sin_control_de_stock_no_admite_ingresos(mundo):
    res = post(mundo, "ingreso", {"producto_id": mundo.soda_a.id, "cantidad": 10})
    assert res.status_code == 400 and "control de stock" in res.json()["detail"]


def test_el_resumen_solo_incluye_los_productos_con_control(mundo):
    activar(mundo, mundo.soda_a)
    ids = [f["producto_id"] for f in mundo.client.get(f"{API}/stock", headers=mundo.h_admin_a).json()]
    assert ids == [mundo.soda_a.id]


def test_ingreso_suma_al_deposito(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 120)
    ingreso(mundo, mundo.soda_a, 30)
    assert fila(mundo, mundo.soda_a)["deposito"] == 150


def test_cantidades_invalidas_se_rechazan(mundo):
    activar(mundo, mundo.soda_a)
    for cant in (0, -5):
        assert post(mundo, "ingreso", {"producto_id": mundo.soda_a.id, "cantidad": cant}).status_code == 422


# ─── Traspasos ────────────────────────────────────────────────────────────────
def test_cargar_el_camion_mueve_del_deposito_al_camion(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 100)
    res = post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 40, "sentido": "carga"})
    assert res.status_code == 204
    f = fila(mundo, mundo.soda_a)
    assert f["deposito"] == 60 and f["camiones"] == [{"user_id": mundo.rep_a.id, "nombre": "rep_a", "cantidad": 40}] and f["total"] == 100


def test_no_se_puede_cargar_mas_de_lo_que_hay_en_el_deposito(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 10)
    res = post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 11, "sentido": "carga"})
    assert res.status_code == 400 and "hay 10" in res.json()["detail"]
    assert fila(mundo, mundo.soda_a)["deposito"] == 10


def test_descargar_devuelve_lo_que_sobro_al_deposito(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 50)
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 50, "sentido": "carga"})
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 8, "sentido": "descarga"})
    f = fila(mundo, mundo.soda_a)
    assert f["deposito"] == 8 and f["camiones"][0]["cantidad"] == 42
    assert post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 43, "sentido": "descarga"}).status_code == 400


def test_el_traspaso_solo_va_a_repartidores_de_la_empresa(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 10)
    res = post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_b.id, "cantidad": 1, "sentido": "carga"})
    assert res.status_code == 404


# ─── Descuento automático ─────────────────────────────────────────────────────
def test_la_entrega_del_admin_descuenta_del_deposito(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 20)
    assert entregar(mundo, mundo.soda_a, 6).status_code == 200
    assert fila(mundo, mundo.soda_a)["deposito"] == 14


def test_la_entrega_del_repartidor_descuenta_de_su_camion(db, mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 30)
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 30, "sentido": "carga"})
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte", clientes=[mundo.cli_a.id], repartidor_id=mundo.rep_a.id)
    assert entregar(mundo, mundo.soda_a, 4, mundo.h_rep_a, ruta).status_code == 200
    f = fila(mundo, mundo.soda_a)
    assert f["deposito"] == 0 and f["camiones"][0]["cantidad"] == 26


def test_un_ayudante_descuenta_del_camion_del_conductor_del_turno(db, mundo):
    from app.tests.conftest import login
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 30)
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 30, "sentido": "carga"})
    ayudante = crear_usuario(db, mundo.ta.id, "ayudante1", UserRole.REPARTIDOR)
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte", clientes=[mundo.cli_a.id])
    turno = {
        "recorrido_id": ruta.id, "fecha": str(hoy_local()), "hora_desde": "08:00", "hora_hasta": "12:00",
        "repartidores": [{"user_id": mundo.rep_a.id, "rol": "conductor"}, {"user_id": ayudante.id, "rol": "ayudante"}],
    }
    assert mundo.client.post(f"{API}/logistica/turnos", json=turno, headers=mundo.h_admin_a).status_code == 200
    h_ayudante = login(mundo.client, "ayudante1", mundo.ta.id)
    assert entregar(mundo, mundo.soda_a, 5, h_ayudante, ruta).status_code == 200
    f = fila(mundo, mundo.soda_a)
    assert f["camiones"][0]["user_id"] == mundo.rep_a.id and f["camiones"][0]["cantidad"] == 25


def test_los_productos_sin_control_no_se_descuentan_ni_dejan_rastro(mundo):
    assert entregar(mundo, mundo.soda_a, 3).status_code == 200
    assert mundo.client.get(f"{API}/stock/movimientos", headers=mundo.h_admin_a).json() == []


def test_entregar_sin_stock_no_se_bloquea_y_queda_en_negativo(mundo):
    activar(mundo, mundo.soda_a)
    assert entregar(mundo, mundo.soda_a, 5).status_code == 200
    f = fila(mundo, mundo.soda_a)
    assert f["deposito"] == -5 and f["alerta"] == "negativo"


def test_un_reintento_con_la_misma_clave_no_descuenta_dos_veces(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 20)
    cuerpo = {"cliente_id": mundo.cli_a.id, "detalles": {str(mundo.soda_a.id): {"entregado": 2}}, "monto_total": 0, "monto_cobrado": 0, "metodo_pago": "cta_corriente"}
    h = {**mundo.h_admin_a, "Idempotency-Key": "clave-de-prueba-1"}
    assert mundo.client.post(f"{API}/logistica/movimientos", json=cuerpo, headers=h).status_code == 200
    assert mundo.client.post(f"{API}/logistica/movimientos", json=cuerpo, headers=h).status_code == 200
    assert fila(mundo, mundo.soda_a)["deposito"] == 18


# ─── Alertas ──────────────────────────────────────────────────────────────────
def test_alerta_de_faltante_cuando_el_deposito_baja_del_minimo(mundo):
    activar(mundo, mundo.soda_a, minimo=20)
    ingreso(mundo, mundo.soda_a, 25)
    assert fila(mundo, mundo.soda_a)["alerta"] is None
    entregar(mundo, mundo.soda_a, 10)
    assert fila(mundo, mundo.soda_a)["alerta"] == "bajo"


def test_sin_minimo_no_hay_alerta_de_faltante(mundo):
    activar(mundo, mundo.soda_a, minimo=0)
    ingreso(mundo, mundo.soda_a, 1)
    assert fila(mundo, mundo.soda_a)["alerta"] is None


# ─── Ajustes ──────────────────────────────────────────────────────────────────
def test_ajuste_fija_la_cantidad_real_y_queda_en_el_historial(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 50)
    assert post(mundo, "ajuste", {"producto_id": mundo.soda_a.id, "ubicacion": "deposito", "cantidad_real": 47, "motivo": "Rotura de 3"}).status_code == 204
    assert fila(mundo, mundo.soda_a)["deposito"] == 47
    ultimo = mundo.client.get(f"{API}/stock/movimientos", headers=mundo.h_admin_a).json()[0]
    assert ultimo["tipo"] == "ajuste" and ultimo["cantidad"] == -3 and ultimo["nota"] == "Rotura de 3" and ultimo["usuario"] == "admin_a"


def test_ajuste_a_la_misma_cantidad_o_sin_motivo_se_rechaza(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 5)
    assert post(mundo, "ajuste", {"producto_id": mundo.soda_a.id, "ubicacion": "deposito", "cantidad_real": 5, "motivo": "Conteo"}).status_code == 400
    assert post(mundo, "ajuste", {"producto_id": mundo.soda_a.id, "ubicacion": "deposito", "cantidad_real": 4, "motivo": ""}).status_code == 422


def test_ajustar_un_camion_exige_el_repartidor(mundo):
    activar(mundo, mundo.soda_a)
    assert post(mundo, "ajuste", {"producto_id": mundo.soda_a.id, "ubicacion": "camion", "cantidad_real": 4, "motivo": "Conteo"}).status_code == 404
    res = post(mundo, "ajuste", {"producto_id": mundo.soda_a.id, "ubicacion": "camion", "repartidor_id": mundo.rep_a.id, "cantidad_real": 4, "motivo": "Conteo"})
    assert res.status_code == 204 and fila(mundo, mundo.soda_a)["camiones"][0]["cantidad"] == 4


# ─── Permisos y aislamiento ───────────────────────────────────────────────────
def test_el_repartidor_ve_su_camion_pero_no_opera_el_stock(mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 10)
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 7, "sentido": "carga"})
    assert mundo.client.get(f"{API}/stock/mi-camion", headers=mundo.h_rep_a).json() == [{"producto_id": mundo.soda_a.id, "cantidad": 7}]
    assert post(mundo, "ingreso", {"producto_id": mundo.soda_a.id, "cantidad": 1}, mundo.h_rep_a).status_code == 403
    assert mundo.client.get(f"{API}/stock", headers=mundo.h_rep_a).status_code == 403


def test_otra_empresa_no_toca_el_stock_ajeno(mundo):
    activar(mundo, mundo.soda_a)
    assert post(mundo, "ingreso", {"producto_id": mundo.soda_a.id, "cantidad": 5}, mundo.h_admin_b).status_code == 404
    assert mundo.client.get(f"{API}/stock", headers=mundo.h_admin_b).json() == []


# ─── Dashboard del repartidor ─────────────────────────────────────────────────
def test_mi_dia_resume_turno_cobros_y_camion(db, mundo):
    activar(mundo, mundo.soda_a)
    ingreso(mundo, mundo.soda_a, 20)
    post(mundo, "traspaso", {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id, "cantidad": 10, "sentido": "carga"})
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte", clientes=[mundo.cli_a.id], repartidor_id=mundo.rep_a.id)
    turno = {"recorrido_id": ruta.id, "fecha": str(hoy_local()), "hora_desde": "08:00", "hora_hasta": "12:00",
             "repartidores": [{"user_id": mundo.rep_a.id, "rol": "conductor"}]}
    assert mundo.client.post(f"{API}/logistica/turnos", json=turno, headers=mundo.h_admin_a).status_code == 200
    cuerpo = {"cliente_id": mundo.cli_a.id, "recorrido_id": ruta.id, "detalles": {str(mundo.soda_a.id): {"entregado": 3}},
              "monto_total": 2400, "monto_cobrado": 2400, "metodo_pago": "efectivo"}
    assert mundo.client.post(f"{API}/logistica/movimientos", json=cuerpo, headers=mundo.h_rep_a).status_code == 200

    res = mundo.client.get(f"{API}/dashboard/mi-dia", headers=mundo.h_rep_a)
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["entregas_hoy"] == 1 and d["cobrado_hoy"]["total"] == 2400 and d["cobrado_hoy"]["efectivo"] == 2400
    assert d["turnos_hoy"][0]["paradas_total"] == 1 and d["turnos_hoy"][0]["paradas_hechas"] == 1
    assert d["turnos_hoy"][0]["mi_rol"] == "conductor"
    assert d["camion"] == [{"producto_id": mundo.soda_a.id, "nombre": mundo.soda_a.nombre, "cantidad": 7}]


def test_mi_dia_sin_actividad_viene_vacio(mundo):
    d = mundo.client.get(f"{API}/dashboard/mi-dia", headers=mundo.h_rep_a).json()
    assert d == {"turnos_hoy": [], "entregas_hoy": 0, "cobrado_hoy": {"total": 0, "efectivo": 0, "transferencia": 0},
                 "envases_retirados_hoy": 0, "camion": [], "proximos_turnos": []}
