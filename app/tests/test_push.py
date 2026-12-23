"""Avisos push: suscripción de dispositivos y aviso a los repartidores cuando cambian sus turnos."""
import json

import pytest

from app.core.config import settings
from app.core.timezone import hoy_local
from app.models.push import SuscripcionPush
from app.services import push_service
from app.models.user import UserRole
from app.tests.conftest import crear_recorrido_db, crear_usuario

API = "/api/v1"
SUS = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123456", "p256dh": "clave-p256dh-de-prueba", "auth": "auth-de-prueba"}


@pytest.fixture
def enviados(monkeypatch):
    """Activa el servicio con claves falsas y captura lo que se mandaria a los dispositivos."""
    monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", "publica-de-prueba")
    monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", "privada-de-prueba")
    capturados = []
    monkeypatch.setattr(push_service._pool, "submit", lambda fn, destinos, payload: capturados.append((destinos, json.loads(payload))))
    return capturados


def turno(mundo, ruta, reps, fecha=None):
    cuerpo = {"recorrido_id": ruta.id, "fecha": str(fecha or hoy_local()), "hora_desde": "08:00", "hora_hasta": "12:00", "repartidores": reps}
    return mundo.client.post(f"{API}/logistica/turnos", json=cuerpo, headers=mundo.h_admin_a)


def suscribir(mundo, headers, sus=SUS):
    return mundo.client.post(f"{API}/push/suscripcion", json=sus, headers=headers)


def test_sin_claves_la_clave_publica_da_503(mundo):
    assert mundo.client.get(f"{API}/push/clave", headers=mundo.h_rep_a).status_code == 503


def test_con_claves_devuelve_la_clave_publica(mundo, enviados):
    assert mundo.client.get(f"{API}/push/clave", headers=mundo.h_rep_a).json() == {"clave": "publica-de-prueba"}


def test_suscribir_es_idempotente_y_se_puede_quitar(db, mundo):
    assert suscribir(mundo, mundo.h_rep_a).status_code == 204
    assert suscribir(mundo, mundo.h_rep_a).status_code == 204
    assert db.query(SuscripcionPush).count() == 1
    assert mundo.client.request("DELETE", f"{API}/push/suscripcion", json={"endpoint": SUS["endpoint"]}, headers=mundo.h_rep_a).status_code == 204
    assert db.query(SuscripcionPush).count() == 0


def test_el_dispositivo_pasa_a_la_cuenta_que_inicio_sesion_despues(db, mundo):
    suscribir(mundo, mundo.h_rep_a)
    suscribir(mundo, mundo.h_admin_a)
    db.expire_all()
    assert [s.user_id for s in db.query(SuscripcionPush).all()] == [mundo.admin_a.id]


def test_un_cliente_no_puede_suscribirse(mundo):
    assert mundo.client.post(f"{API}/push/suscripcion", json=SUS).status_code in (401, 403)


def test_asignar_un_turno_avisa_al_repartidor(db, mundo, enviados):
    suscribir(mundo, mundo.h_rep_a)
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    assert turno(mundo, ruta, [{"user_id": mundo.rep_a.id, "rol": "conductor"}]).status_code == 200
    assert len(enviados) == 1
    destinos, payload = enviados[0]
    assert destinos[0]["endpoint"] == SUS["endpoint"]
    assert payload["title"] == "Nuevo turno asignado" and "Norte" in payload["body"] and "conductor" in payload["body"]


def test_no_avisa_a_quien_no_activo_los_avisos(db, mundo, enviados):
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    turno(mundo, ruta, [{"user_id": mundo.rep_a.id, "rol": "conductor"}])
    assert enviados == []


def test_cambiar_el_horario_y_quitar_a_alguien_avisa_solo_a_los_afectados(db, mundo, enviados):
    suscribir(mundo, mundo.h_rep_a)
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    t = turno(mundo, ruta, [{"user_id": mundo.rep_a.id, "rol": "conductor"}]).json()
    enviados.clear()
    res = mundo.client.put(f"{API}/logistica/turnos/{t['id']}", json={"hora_desde": "09:00"}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    assert [p["title"] for _, p in enviados] == ["Cambió tu turno"]
    enviados.clear()
    otro = crear_usuario(db, mundo.ta.id, "rep_extra", UserRole.REPARTIDOR)
    res = mundo.client.put(f"{API}/logistica/turnos/{t['id']}", json={"repartidores": [{"user_id": otro.id, "rol": "conductor"}]}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text
    assert [p["title"] for _, p in enviados] == ["Te sacaron de un turno"]


def test_cancelar_el_turno_avisa(db, mundo, enviados):
    suscribir(mundo, mundo.h_rep_a)
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    t = turno(mundo, ruta, [{"user_id": mundo.rep_a.id, "rol": "conductor"}]).json()
    enviados.clear()
    assert mundo.client.delete(f"{API}/logistica/turnos/{t['id']}", headers=mundo.h_admin_a).status_code == 200
    assert [p["title"] for _, p in enviados] == ["Se canceló un turno"]


def test_un_fallo_al_encolar_no_rompe_la_operacion(db, mundo, enviados, monkeypatch):
    suscribir(mundo, mundo.h_rep_a)
    def falla(*a, **k):
        raise RuntimeError("push caido")
    monkeypatch.setattr(push_service._pool, "submit", falla)
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    assert turno(mundo, ruta, [{"user_id": mundo.rep_a.id, "rol": "conductor"}]).status_code == 200
