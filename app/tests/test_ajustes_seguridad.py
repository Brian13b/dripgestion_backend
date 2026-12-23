"""Huecos de la auditoría: métricas fuera del plan, subdominio, destinos de avisos, /docs y cabeceras."""
import os
import subprocess
import sys

import pytest

from app.models.tenant import Tenant
from app.services import suscripcion_service

API = "/api/v1"
CLAVES = {"p256dh": "clave-p256dh-de-prueba", "auth": "auth-de-prueba"}
GRAFICOS = ["grafico_comparativo", "grafico_metodos", "grafico_anual", "grafico_recorridos"]


def test_sin_metricas_en_el_plan_el_resumen_no_trae_graficos(mundo, monkeypatch):
    monkeypatch.setattr(suscripcion_service, "tiene_funcion", lambda db, tenant_id, funcion: funcion != "metricas")
    res = mundo.client.get(f"{API}/dashboard/resumen?mes_a=1&anio_a=2025", headers=mundo.h_admin_a)
    assert res.status_code == 200
    assert [res.json()[g] for g in GRAFICOS] == [[], [], [], []]
    assert "clientes_activos" in res.json()["kpis"]
    assert not res.json()["labels"]["mes_a"].endswith("2025"), "sin el plan no se consultan otros meses"


def test_con_metricas_en_el_plan_el_resumen_trae_graficos(mundo, monkeypatch):
    monkeypatch.setattr(suscripcion_service, "tiene_funcion", lambda db, tenant_id, funcion: True)
    res = mundo.client.get(f"{API}/dashboard/resumen", headers=mundo.h_admin_a)
    assert res.json()["grafico_anual"] and res.json()["grafico_comparativo"]


def test_el_admin_no_puede_cambiar_su_subdominio(db, mundo):
    antes = db.get(Tenant, mundo.ta.id).subdominio
    res = mundo.client.put(f"{API}/tenants/config", json={"subdominio": "otro-nombre"}, headers=mundo.h_admin_a)
    assert res.status_code == 403
    db.expire_all()
    assert db.get(Tenant, mundo.ta.id).subdominio == antes


def test_mandar_el_mismo_subdominio_no_es_un_cambio(db, mundo):
    actual = db.get(Tenant, mundo.ta.id).subdominio
    res = mundo.client.put(f"{API}/tenants/config", json={"subdominio": actual, "nombre": "Aguas Nuevas"}, headers=mundo.h_admin_a)
    assert res.status_code == 200, res.text


def test_el_superadmin_si_puede_cambiar_el_subdominio(mundo):
    res = mundo.client.put(f"{API}/tenants/{mundo.ta.id}", json={"subdominio": "otro-nombre"}, headers=mundo.h_super)
    assert res.status_code == 200, res.text


@pytest.mark.parametrize("endpoint", [
    "https://fcm.googleapis.com/fcm/send/abc123",
    "https://updates.push.services.mozilla.com/wpush/v2/abc123",
    "https://web.push.apple.com/abc123",
    "https://wns2-bl2p.notify.windows.com/w/?token=abc123",
])
def test_se_aceptan_los_servicios_de_avisos_de_los_navegadores(mundo, endpoint):
    res = mundo.client.post(f"{API}/push/suscripcion", json={"endpoint": endpoint, **CLAVES}, headers=mundo.h_rep_a)
    assert res.status_code == 204, res.text


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/fcm/send/abc123",
    "https://169.254.169.254/latest/meta-data",
    "https://postgres.railway.internal:5432/x",
    "https://fcm.googleapis.com.atacante.test/abc",
    "https://atacante.test/fcm.googleapis.com",
    "https://fcm.googleapis.com@atacante.test/abc",
    "https://atacante.test\\@fcm.googleapis.com/abc",
])
def test_no_se_aceptan_destinos_de_avisos_arbitrarios(mundo, endpoint):
    res = mundo.client.post(f"{API}/push/suscripcion", json={"endpoint": endpoint, **CLAVES}, headers=mundo.h_rep_a)
    assert res.status_code == 422, res.text


@pytest.mark.parametrize("entorno,esperado", [("production", "None None None"), ("", "/docs /redoc /openapi.json")])
def test_la_documentacion_de_la_api_no_se_publica_en_railway(entorno, esperado):
    codigo = "from app.main import app; print(app.docs_url, app.redoc_url, app.openapi_url)"
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "RAILWAY_ENVIRONMENT_NAME": entorno})
    assert salida.stdout.strip().splitlines()[-1] == esperado, salida.stderr


def test_las_respuestas_llevan_cabeceras_de_seguridad(client):
    h = client.get("/").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert h["strict-transport-security"].startswith("max-age=")
