"""Gestión de equipo (/users)."""
import pytest

from app.models.user import User, UserRole
from app.tests.conftest import PASSWORD, crear_usuario, login

API = "/api/v1"
NUEVO = {"username": "chofer_nuevo", "full_name": "Chofer Nuevo", "password": "Clave-Chofer-1", "role": "repartidor", "tenant_id": 1}


def test_listar_equipo_excluye_clientes(db, mundo):
    from app.tests.conftest import crear_cliente_db

    crear_cliente_db(db, mundo.ta.id, "Portal", "2615559999")
    nombres = {u["username"] for u in mundo.client.get(f"{API}/users", headers=mundo.h_admin_a).json()}
    assert "2615559999" not in nombres


def test_obtener_usuario_del_equipo(mundo):
    res = mundo.client.get(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert res.json()["username"] == "rep_a"


def test_obtener_usuario_inexistente_404(mundo):
    assert mundo.client.get(f"{API}/users/99999", headers=mundo.h_admin_a).status_code == 404


def test_crear_usuario_del_equipo_ok(mundo):
    res = mundo.client.post(f"{API}/users", json={**NUEVO, "tenant_id": mundo.ta.id}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    assert res.json()["tenant_id"] == mundo.ta.id


def test_usuario_creado_puede_iniciar_sesion(mundo):
    mundo.client.post(f"{API}/users", json={**NUEVO, "tenant_id": mundo.ta.id}, headers=mundo.h_admin_a)
    login(mundo.client, "chofer_nuevo", mundo.ta.id, password="Clave-Chofer-1")


def test_crear_usuario_como_lo_manda_el_front_sin_tenant_id_y_con_la_empresa_del_admin(db, mundo):
    """El front no envía tenant_id: la empresa sale siempre del admin autenticado."""
    body = {"username": "chofer_front", "full_name": "Chofer", "password": "Clave-Chofer-1", "role": "repartidor"}
    res = mundo.client.post(f"{API}/users", json=body, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    assert res.json()["tenant_id"] == mundo.ta.id and res.json()["role"] == "repartidor"
    assert db.query(User).filter(User.username == "chofer_front").one().hashed_password != "Clave-Chofer-1"


def test_el_tenant_id_del_body_se_ignora_y_no_permite_crear_en_otra_empresa(mundo):
    body = {"username": "intruso", "password": "Clave-Chofer-1", "role": "repartidor", "tenant_id": mundo.tb.id}
    res = mundo.client.post(f"{API}/users", json=body, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["tenant_id"] == mundo.ta.id


def test_crear_usuario_con_username_repetido_en_la_empresa_400(mundo):
    body = {**NUEVO, "username": "rep_a", "tenant_id": mundo.ta.id}
    res = mundo.client.post(f"{API}/users", json=body, headers=mundo.h_admin_a)
    assert res.status_code == 400


def test_crear_usuario_con_datos_incompletos_422(mundo):
    assert mundo.client.post(f"{API}/users", json={"username": "x"}, headers=mundo.h_admin_a).status_code == 422


def test_editar_nombre_de_usuario(mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"full_name": "Juan Pérez"}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert res.json()["full_name"] == "Juan Pérez"


def test_editar_usuario_con_username_ya_usado_400(mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"username": "admin_a"}, headers=mundo.h_admin_a)
    assert res.status_code == 400


def test_desactivar_usuario_le_quita_el_acceso(db, mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"is_active": False}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert mundo.client.get(f"{API}/auth/me", headers=mundo.h_rep_a).status_code == 400


def test_admin_puede_resetear_password_de_un_repartidor(mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"password": "Reset-Clave-9"}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    login(mundo.client, "rep_a", mundo.ta.id, password="Reset-Clave-9")


def test_reseteo_de_password_cierra_las_sesiones_abiertas(mundo):
    mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"password": "Reset-Clave-9"}, headers=mundo.h_admin_a)
    assert mundo.client.get(f"{API}/auth/me", headers=mundo.h_rep_a).status_code == 401


def test_editar_usuario_con_username_nulo_se_rechaza(mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"username": None}, headers=mundo.h_admin_a)
    assert res.status_code in (400, 422)


def test_eliminar_usuario_sin_historial(mundo):
    res = mundo.client.delete(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert mundo.client.get(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a).status_code == 404


def test_eliminar_usuario_inexistente_404(mundo):
    assert mundo.client.delete(f"{API}/users/99999", headers=mundo.h_admin_a).status_code == 404


def test_eliminar_repartidor_con_historial_no_rompe(db, mundo):
    from app.tests.conftest import crear_recorrido_db

    crear_recorrido_db(db, mundo.ta.id, "Ruta", [mundo.cli_a.id], mundo.rep_a.id)
    res = mundo.client.delete(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 409 and "recorrido" in res.json()["detail"].lower()


@pytest.mark.parametrize("campo", ["username", "role", "is_active"])
def test_editar_usuario_con_campo_obligatorio_nulo_422(mundo, campo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={campo: None}, headers=mundo.h_admin_a)
    assert res.status_code == 422
    assert mundo.client.get(f"{API}/users", headers=mundo.h_admin_a).status_code == 200


def test_eliminar_repartidor_con_movimientos_409_y_se_conserva(db, mundo):
    mov = {"cliente_id": mundo.cli_a.id, "detalles": {str(mundo.soda_a.id): {"entregado": 1}}, "monto_total": 100, "monto_cobrado": 100, "metodo_pago": "efectivo"}
    from app.tests.conftest import crear_recorrido_db

    ruta = crear_recorrido_db(db, mundo.ta.id, "Ruta", [mundo.cli_a.id], mundo.rep_a.id)
    assert mundo.client.post(f"{API}/logistica/movimientos", json={**mov, "recorrido_id": ruta.id}, headers=mundo.h_rep_a).status_code == 200
    ruta.repartidor_id = None
    db.commit()
    res = mundo.client.delete(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 409 and "movimientos" in res.json()["detail"]
    assert db.get(User, mundo.rep_a.id) is not None


def test_eliminar_repartidor_con_turno_409(db, mundo):
    from datetime import date, time

    from app.models.logistica import RolTurno, Turno, TurnoRepartidor
    from app.tests.conftest import crear_recorrido_db

    ruta = crear_recorrido_db(db, mundo.ta.id, "Ruta", [])
    turno = Turno(tenant_id=mundo.ta.id, recorrido_id=ruta.id, fecha=date(2030, 1, 7), hora_desde=time(8), hora_hasta=time(12))
    turno.repartidores = [TurnoRepartidor(user_id=mundo.rep_a.id, rol=RolTurno.CONDUCTOR)]
    db.add(turno)
    db.commit()
    res = mundo.client.delete(f"{API}/users/{mundo.rep_a.id}", headers=mundo.h_admin_a)
    assert res.status_code == 409 and "turnos" in res.json()["detail"]


def test_admin_no_puede_eliminarse_a_si_mismo(mundo):
    res = mundo.client.delete(f"{API}/users/{mundo.admin_a.id}", headers=mundo.h_admin_a)
    assert res.status_code in (400, 403)


def test_cerrar_sesiones_de_un_empleado(mundo):
    res = mundo.client.post(f"{API}/users/{mundo.rep_a.id}/logout-all", headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert mundo.client.get(f"{API}/auth/me", headers=mundo.h_rep_a).status_code == 401


def test_no_se_puede_usar_logout_remoto_sobre_uno_mismo_400(mundo):
    res = mundo.client.post(f"{API}/users/{mundo.admin_a.id}/logout-all", headers=mundo.h_admin_a)
    assert res.status_code == 400


@pytest.mark.parametrize("cambio", [{"is_active": False}, {"role": "repartidor"}])
def test_admin_no_puede_desactivarse_ni_quitarse_el_rol(db, mundo, cambio):
    res = mundo.client.put(f"{API}/users/{mundo.admin_a.id}", json=cambio, headers=mundo.h_admin_a)
    assert res.status_code == 400
    db.expire_all()
    yo = db.get(User, mundo.admin_a.id)
    assert yo.is_active is True and yo.role == UserRole.ADMIN


def test_admin_puede_editar_sus_datos_reenviando_rol_y_estado(mundo):
    body = {"username": "admin_a", "full_name": "Nombre Nuevo", "role": "admin", "is_active": True}
    res = mundo.client.put(f"{API}/users/{mundo.admin_a.id}", json=body, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["full_name"] == "Nombre Nuevo"


def test_admin_puede_desactivar_a_otro_admin(db, mundo):
    otro = crear_usuario(db, mundo.ta.id, "admin_a2", UserRole.ADMIN)
    res = mundo.client.put(f"{API}/users/{otro.id}", json={"is_active": False}, headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["is_active"] is False


# ─── Política de contraseña (BUG-13) ──────────────────────────────────────────
def test_alta_y_reset_exigen_entre_8_y_72_caracteres(mundo):
    for clave in ("1234567", "        ", "a" * 73, "ñ" * 40):
        nuevo = {"username": "chofer_x", "password": clave, "role": "repartidor"}
        assert mundo.client.post(f"{API}/users", json=nuevo, headers=mundo.h_admin_a).status_code == 422, clave
        res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"password": clave}, headers=mundo.h_admin_a)
        assert res.status_code == 422, clave


def test_password_de_8_caracteres_es_valida(mundo):
    nuevo = {"username": "chofer_x", "password": "12345678", "role": "repartidor"}
    assert mundo.client.post(f"{API}/users", json=nuevo, headers=mundo.h_admin_a).status_code == 200


def test_editar_con_password_vacia_no_la_cambia(mundo):
    res = mundo.client.put(f"{API}/users/{mundo.rep_a.id}", json={"full_name": "Otro", "password": ""}, headers=mundo.h_admin_a)
    assert res.status_code == 200
    login(mundo.client, "rep_a", mundo.ta.id)
