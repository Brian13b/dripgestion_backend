"""Clientes: alta con acceso al portal, edición, baja, paginación y validaciones."""
import pytest

from app.models.cliente import Cliente
from app.models.user import User
from app.tests.conftest import crear_cliente_db, crear_envase, login

API = "/api/v1"
BASE = {"nombre_negocio": "Almacén Don Juan", "direccion": "San Martín 100", "telefono": "2615551234", "pin_acceso": "4821"}


def test_crear_cliente_crea_usuario_de_portal_con_pin_hasheado(db, mundo):
    res = mundo.client.post(f"{API}/clientes", json={**BASE, "pin_acceso": "4321"}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saldo_dinero"] == 0 and body["envases_detalle"] == []
    assert body["has_pin"] is True
    assert "pin_acceso" not in body  # el PIN nunca se devuelve
    # El cliente puede entrar al portal con ese PIN
    login(mundo.client, "2615551234", mundo.ta.id, password="4321")
    user = db.query(User).filter(User.username == "2615551234").one()
    assert user.hashed_password != "4321"


def test_crear_cliente_sin_telefono_400(mundo):
    body = {"nombre_negocio": "Sin tel", "direccion": "X 1", "pin_acceso": "4821"}
    assert mundo.client.post(f"{API}/clientes", json=body, headers=mundo.h_admin_a).status_code == 400


def test_crear_cliente_con_telefono_repetido_en_la_empresa_400(mundo):
    body = {**BASE, "telefono": mundo.cli_a.telefono}
    assert mundo.client.post(f"{API}/clientes", json=body, headers=mundo.h_admin_a).status_code == 400


def test_crear_cliente_valida_campos_obligatorios_422(mundo):
    assert mundo.client.post(f"{API}/clientes", json={"telefono": "1"}, headers=mundo.h_admin_a).status_code == 422


def test_crear_cliente_con_condicion_iva_invalida_422(mundo):
    res = mundo.client.post(f"{API}/clientes", json={**BASE, "condicion_iva": "Inventada"}, headers=mundo.h_admin_a)
    assert res.status_code == 422


def test_repartidor_puede_dar_de_alta_clientes_en_la_calle(mundo):
    assert mundo.client.post(f"{API}/clientes", json=BASE, headers=mundo.h_rep_a).status_code == 200


def test_listar_clientes_con_paginacion(db, mundo):
    for i in range(5):
        crear_cliente_db(db, mundo.ta.id, f"Cliente {i}", f"26155600{i}")
    res = mundo.client.get(f"{API}/clientes?skip=0&limit=3", headers=mundo.h_admin_a).json()
    assert res["total"] == 6 and len(res["items"]) == 3
    res2 = mundo.client.get(f"{API}/clientes?skip=3&limit=3", headers=mundo.h_admin_a).json()
    assert len(res2["items"]) == 3
    assert not ({c["id"] for c in res["items"]} & {c["id"] for c in res2["items"]})


def test_ficha_de_cliente_incluye_detalle_de_envases_con_valor(db, mundo):
    cli = crear_cliente_db(db, mundo.ta.id, "Con envases", "2615550099", stock={str(mundo.envase_a.id): 3})
    body = mundo.client.get(f"{API}/clientes/{cli.id}", headers=mundo.h_admin_a).json()
    assert body["envases_detalle"] == [
        {"tipo_envase_id": mundo.envase_a.id, "nombre": "Bidón 20L", "codigo": "BID20", "cantidad": 3,
         "valor_reposicion": 1500.0, "subtotal_reposicion": 4500.0}
    ]


def test_cliente_inexistente_404(mundo):
    assert mundo.client.get(f"{API}/clientes/99999", headers=mundo.h_admin_a).status_code == 404
    assert mundo.client.put(f"{API}/clientes/99999", json={"direccion": "x"}, headers=mundo.h_admin_a).status_code == 404
    assert mundo.client.delete(f"{API}/clientes/99999", headers=mundo.h_admin_a).status_code == 404


def test_editar_cliente_actualiza_datos(mundo):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"direccion": "Nueva 456", "observaciones": "Timbre roto"}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert res.json()["direccion"] == "Nueva 456" and res.json()["observaciones"] == "Timbre roto"


def test_cambiar_telefono_cambia_el_usuario_de_portal(mundo):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"telefono": "2615557777"}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    login(mundo.client, "2615557777", mundo.ta.id, password="1234")


def test_cambiar_telefono_a_uno_existente_400(db, mundo):
    crear_cliente_db(db, mundo.ta.id, "Otro", "2615558888")
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"telefono": "2615558888"}, headers=mundo.h_admin_a)
    assert res.status_code == 400


def test_cambiar_pin_invalida_sesiones_y_cambia_el_acceso(mundo):
    h_old = login(mundo.client, "2615550001", mundo.ta.id, password="1234")
    assert mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"pin_acceso": "9999"}, headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.get(f"{API}/auth/me", headers=h_old).status_code == 401
    login(mundo.client, "2615550001", mundo.ta.id, password="9999")


def test_eliminar_cliente_borra_tambien_su_usuario(db, mundo):
    uid = mundo.cli_a.user_id
    assert mundo.client.delete(f"{API}/clientes/{mundo.cli_a.id}", headers=mundo.h_admin_a).status_code == 200
    db.expire_all()
    assert db.query(User).filter(User.id == uid).first() is None


# ─── Bugs ─────────────────────────────────────────────────────────────────────
def test_eliminar_cliente_con_historial_se_rechaza_con_409_y_conserva_todo(db, mundo):
    mov = {"cliente_id": mundo.cli_a.id, "detalles": {str(mundo.soda_a.id): {"entregado": 1}}, "monto_total": 100, "monto_cobrado": 0, "metodo_pago": "cta_corriente"}
    assert mundo.client.post(f"{API}/logistica/movimientos", json=mov, headers=mundo.h_admin_a).status_code == 200
    res = mundo.client.delete(f"{API}/clientes/{mundo.cli_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 409 and "historial" in res.json()["detail"]
    db.expire_all()
    assert db.get(Cliente, mundo.cli_a.id) is not None and db.get(User, mundo.cli_a.user_id) is not None
    assert mundo.client.get("/api/v1/logistica/historial", headers=mundo.h_admin_a).json()[0]["cliente"] == "Kiosco A"


def test_mismo_telefono_puede_ser_cliente_de_dos_empresas(mundo):
    body = {**BASE, "telefono": mundo.cli_a.telefono}  # ya existe en la empresa A
    assert mundo.client.post(f"{API}/clientes", json=body, headers=mundo.h_admin_b).status_code == 200


def test_cuit_invalido_se_rechaza_con_422(mundo):
    res = mundo.client.post(f"{API}/clientes", json={**BASE, "cuit": "20-33444555-6-EXTRA"}, headers=mundo.h_admin_a)
    assert res.status_code in (400, 422)


def test_cuit_con_letras_se_rechaza(mundo):
    res = mundo.client.post(f"{API}/clientes", json={**BASE, "cuit": "abcdefghijk"}, headers=mundo.h_admin_a)
    assert res.status_code in (400, 422)


def test_paginacion_rechaza_limite_negativo(mundo):
    assert mundo.client.get(f"{API}/clientes?limit=-1", headers=mundo.h_admin_a).status_code == 422


def test_pin_no_se_guarda_en_texto_plano(db, mundo):
    mundo.client.post(f"{API}/clientes", json={**BASE, "pin_acceso": "4321"}, headers=mundo.h_admin_a)
    cli = db.query(Cliente).filter(Cliente.telefono == "2615551234").one()
    assert "4321" not in [str(getattr(cli, col.name)) for col in Cliente.__table__.columns]


def test_editar_cliente_con_direccion_nula_se_rechaza(mundo):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"direccion": None}, headers=mundo.h_admin_a)
    assert res.status_code in (400, 422)



@pytest.mark.parametrize("pin", [None, "", "12", "abcd", "123456789"])
def test_alta_exige_un_pin_numerico_de_4_a_8_digitos(mundo, pin):
    body = {k: v for k, v in BASE.items() if k != "pin_acceso"}
    if pin is not None:
        body["pin_acceso"] = pin
    assert mundo.client.post(f"{API}/clientes", json=body, headers=mundo.h_admin_a).status_code == 422


@pytest.mark.parametrize("pin", [None, ""])
def test_editar_sin_pin_no_toca_el_acceso(mundo, pin):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"pin_acceso": pin, "direccion": "Otra 1"}, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["has_pin"] is True
    login(mundo.client, "2615550001", mundo.ta.id, password="1234")


def test_editar_con_pin_invalido_422(mundo):
    assert mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"pin_acceso": "ab"}, headers=mundo.h_admin_a).status_code == 422


@pytest.mark.parametrize("enviado,guardado", [("20-12345678-6", "20123456786"), ("20123456786", "20123456786"), ("", None), ("   ", None)])
def test_cuit_valido_se_normaliza(mundo, enviado, guardado):
    res = mundo.client.post(f"{API}/clientes", json={**BASE, "cuit": enviado}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    assert res.json()["cuit"] == guardado


def test_cuit_con_digito_verificador_incorrecto_se_rechaza(mundo):
    assert mundo.client.post(f"{API}/clientes", json={**BASE, "cuit": "20123456780"}, headers=mundo.h_admin_a).status_code == 422
    assert mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"cuit": "20123456780"}, headers=mundo.h_admin_a).status_code == 400


def test_cliente_con_cuit_viejo_invalido_se_lista_y_se_edita(db, mundo):
    mundo.cli_a.cuit = "123"
    db.commit()
    assert mundo.client.get(f"{API}/clientes", headers=mundo.h_admin_a).status_code == 200
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"cuit": "123", "direccion": "Otra 2"}, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["cuit"] == "123"


@pytest.mark.parametrize("query", ["limit=0", "limit=501", "limit=1000000", "skip=-1"])
def test_paginacion_fuera_de_rango_422(mundo, query):
    assert mundo.client.get(f"{API}/clientes?{query}", headers=mundo.h_admin_a).status_code == 422


@pytest.mark.parametrize("campo", ["nombre_negocio", "orden_visita_default"])
def test_editar_cliente_con_otros_campos_obligatorios_nulos_422(mundo, campo):
    assert mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={campo: None}, headers=mundo.h_admin_a).status_code == 422


# ─── Zona (filtro de la lista de clientes) ────────────────────────────────────
def test_cliente_se_crea_con_zona_normalizada(mundo):
    body = {"nombre_negocio": "Con zona", "direccion": "Calle 1", "telefono": "2615557001", "pin_acceso": "4821", "zona": "  Godoy   Cruz "}
    res = mundo.client.post(f"{API}/clientes", json=body, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["zona"] == "Godoy Cruz"


def test_zona_vacia_es_sin_zona_y_se_puede_editar_y_borrar(mundo):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"zona": "Centro"}, headers=mundo.h_admin_a)
    assert res.json()["zona"] == "Centro"
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"zona": "   "}, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["zona"] is None


def test_zona_demasiado_larga_se_rechaza(mundo):
    res = mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"zona": "x" * 61}, headers=mundo.h_admin_a)
    assert res.status_code == 422


def test_la_lista_de_clientes_devuelve_la_zona(mundo):
    mundo.client.put(f"{API}/clientes/{mundo.cli_a.id}", json={"zona": "Norte"}, headers=mundo.h_admin_a)
    items = mundo.client.get(f"{API}/clientes", headers=mundo.h_admin_a).json()["items"]
    assert [c["zona"] for c in items] == ["Norte"]


def test_el_repartidor_no_puede_eliminar_clientes(mundo):
    res = mundo.client.delete(f"{API}/clientes/{mundo.cli_a.id}", headers=mundo.h_rep_a)
    assert res.status_code == 403


# ─── Baja lógica ──────────────────────────────────────────────────────────────
def _con_historial(mundo):
    mov = {"cliente_id": mundo.cli_a.id, "detalles": {str(mundo.soda_a.id): {"entregado": 1}}, "monto_total": 100, "monto_cobrado": 0, "metodo_pago": "cta_corriente"}
    assert mundo.client.post(f"{API}/logistica/movimientos", json=mov, headers=mundo.h_admin_a).status_code == 200


def test_baja_logica_conserva_historial_y_oculta_al_cliente(db, mundo):
    _con_historial(mundo)
    res = mundo.client.post(f"{API}/clientes/{mundo.cli_a.id}/baja", headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["activo"] is False
    ids = [c["id"] for c in mundo.client.get(f"{API}/clientes", headers=mundo.h_admin_a).json()["items"]]
    assert mundo.cli_a.id not in ids
    ids = [c["id"] for c in mundo.client.get(f"{API}/clientes?estado=inactivos", headers=mundo.h_admin_a).json()["items"]]
    assert ids == [mundo.cli_a.id]
    assert mundo.client.get("/api/v1/logistica/historial", headers=mundo.h_admin_a).json()[0]["cliente"] == "Kiosco A"


def test_baja_logica_corta_el_acceso_al_portal_y_reactivar_lo_devuelve(db, mundo):
    usuario = db.get(User, mundo.cli_a.user_id)
    assert mundo.client.post(f"{API}/clientes/{mundo.cli_a.id}/baja", headers=mundo.h_admin_a).status_code == 200
    db.expire_all()
    assert db.get(User, usuario.id).is_active is False
    res = mundo.client.post(f"{API}/clientes/{mundo.cli_a.id}/reactivar", headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["activo"] is True
    db.expire_all()
    assert db.get(User, usuario.id).is_active is True


def test_baja_y_reactivar_son_solo_del_admin_de_la_empresa(mundo):
    assert mundo.client.post(f"{API}/clientes/{mundo.cli_a.id}/baja", headers=mundo.h_admin_b).status_code == 404
    assert mundo.client.post(f"{API}/clientes/{mundo.cli_a.id}/baja", headers=mundo.h_rep_a).status_code == 403
