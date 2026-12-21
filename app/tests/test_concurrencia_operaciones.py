"""
Operaciones simultáneas e índices.

Las pruebas con hilos solo corren con PostgreSQL (`TEST_DATABASE_URL`): SQLite no tiene bloqueo de fila.
"""
import asyncio
import threading
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.core import concurrencia, security
from app.core.timezone import hoy_local
from app.db.session import SessionLocal, engine
from app.main import app
from app.models.logistica import Turno
from app.models.user import User, UserRole
from app.services import turno_service
from app.tests.conftest import ES_POSTGRES, crear_recorrido_db, crear_usuario

solo_postgres = pytest.mark.skipif(not ES_POSTGRES, reason="requiere bloqueos de fila de PostgreSQL")
API = "/api/v1"


def en_paralelo(pedidos):
    """Lanza cada pedido (metodo, url, kwargs) en su propio hilo, todos a la vez."""
    salida = [None] * len(pedidos)
    largada = threading.Barrier(len(pedidos))

    def correr(i, metodo, url, kwargs):
        largada.wait()
        salida[i] = cliente.request(metodo, url, **kwargs).status_code

    # Un solo cliente con `with`: todos comparten un bucle de eventos, como en uvicorn.
    with TestClient(app, raise_server_exceptions=False) as cliente:
        hilos = [threading.Thread(target=correr, args=(i, *p)) for i, p in enumerate(pedidos)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(60)
    return salida


# ─── Límite de solicitudes en curso ───────────────────────────────────────────
def _app_lenta(registro, demora):
    async def aplicacion(scope, receive, send):
        registro["en_curso"] += 1
        registro["maximo"] = max(registro["maximo"], registro["en_curso"])
        await asyncio.sleep(demora)
        registro["en_curso"] -= 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    return aplicacion


async def _pedir(aplicacion, path="/api/v1/x"):
    enviado = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(mensaje):
        enviado.append(mensaje)

    await aplicacion({"type": "http", "method": "GET", "path": path, "headers": []}, receive, send)
    return enviado[0]["status"]


def test_no_hay_mas_solicitudes_en_curso_que_el_limite():
    registro = {"en_curso": 0, "maximo": 0}
    limitada = concurrencia.LimiteConcurrencia(_app_lenta(registro, 0.02), limite=3, espera=5)

    async def correr():
        return await asyncio.gather(*[_pedir(limitada) for _ in range(12)])

    assert asyncio.run(correr()) == [200] * 12
    assert registro["maximo"] == 3


def test_si_no_se_libera_lugar_a_tiempo_responde_503_y_health_no_espera():
    registro = {"en_curso": 0, "maximo": 0}
    limitada = concurrencia.LimiteConcurrencia(_app_lenta(registro, 0.3), limite=1, espera=0.05)

    async def correr():
        ocupante = asyncio.create_task(_pedir(limitada))
        await asyncio.sleep(0.01)
        rechazada, salud = await asyncio.gather(_pedir(limitada), _pedir(limitada, "/health"))
        despues = await ocupante
        return rechazada, salud, despues, await _pedir(limitada)

    assert asyncio.run(correr()) == (503, 200, 200, 200)


def test_la_app_limita_a_menos_solicitudes_que_conexiones_tiene_el_pool():
    limites = [m.kwargs["limite"] for m in app.user_middleware if m.cls is concurrencia.LimiteConcurrencia]
    assert limites == [engine.pool.size()]
    assert engine.pool._max_overflow > 0  # reserva para /health y los avisos en segundo plano


# ─── Índices ──────────────────────────────────────────────────────────────────
def test_movimientos_tiene_indices_para_sus_consultas():
    columnas = [i["column_names"] for i in inspect(engine).get_indexes("movimientos")]
    for esperado in (["tenant_id", "cliente_id", "fecha"], ["tenant_id", "fecha"], ["recorrido_id"], ["repartidor_id"]):
        assert esperado in columnas


# ─── Stock ────────────────────────────────────────────────────────────────────
@solo_postgres
def test_cargar_y_descargar_el_mismo_camion_a_la_vez_no_da_500(mundo):
    h = mundo.h_admin_a
    assert mundo.client.put(f"{API}/productos/{mundo.soda_a.id}", json={"controla_stock": True}, headers=h).status_code == 200
    base = {"producto_id": mundo.soda_a.id, "repartidor_id": mundo.rep_a.id}
    assert mundo.client.post(f"{API}/stock/ingreso", json={"producto_id": mundo.soda_a.id, "cantidad": 1000}, headers=h).status_code == 204
    assert mundo.client.post(f"{API}/stock/traspaso", json={**base, "cantidad": 500, "sentido": "carga"}, headers=h).status_code == 204

    pedidos = [
        ("POST", f"{API}/stock/traspaso", {"json": {**base, "cantidad": 1, "sentido": s}, "headers": h})
        for s in ["carga", "descarga"] * 15
    ]
    assert en_paralelo(pedidos) == [204] * 30


# ─── Turnos ───────────────────────────────────────────────────────────────────
def _turno(ruta, fecha, rep_id):
    return {
        "recorrido_id": ruta.id, "fecha": str(fecha), "hora_desde": "08:00", "hora_hasta": "12:00",
        "repartidores": [{"user_id": rep_id, "rol": "conductor"}],
    }


def _demorar_control(monkeypatch):
    """Ensancha la ventana entre el control de choques y el guardado."""
    original = turno_service._conflicto_de_horario

    def lento(*args, **kwargs):
        choque = original(*args, **kwargs)
        time.sleep(0.2)
        return choque

    monkeypatch.setattr(turno_service, "_conflicto_de_horario", lento)


@solo_postgres
def test_un_repartidor_no_queda_en_dos_turnos_creados_a_la_vez(db, mundo, monkeypatch):
    rutas = [crear_recorrido_db(db, mundo.ta.id, f"R{i}") for i in range(5)]
    _demorar_control(monkeypatch)
    pedidos = [
        ("POST", f"{API}/logistica/turnos", {"json": _turno(r, hoy_local(), mundo.rep_a.id), "headers": mundo.h_admin_a})
        for r in rutas
    ]
    assert sorted(en_paralelo(pedidos)) == [200, 409, 409, 409, 409]
    assert db.query(Turno).count() == 1


@solo_postgres
def test_dos_turnos_a_la_vez_para_la_misma_ruta_y_dia_dan_conflicto_no_500(db, mundo, monkeypatch):
    ruta = crear_recorrido_db(db, mundo.ta.id, "Norte")
    otro = crear_usuario(db, mundo.ta.id, "rep_2", UserRole.REPARTIDOR)
    _demorar_control(monkeypatch)
    pedidos = [
        ("POST", f"{API}/logistica/turnos", {"json": _turno(ruta, hoy_local() + timedelta(days=1), rep), "headers": mundo.h_admin_a})
        for rep in (mundo.rep_a.id, otro.id)
    ]
    assert sorted(en_paralelo(pedidos)) == [200, 409]


# ─── Alta de cliente ──────────────────────────────────────────────────────────
def test_alta_de_cliente_enviada_dos_veces_a_la_vez_no_da_500(db, mundo, monkeypatch):
    original = security.get_password_hash

    def se_adelanta_otra_solicitud(clave):
        # Entre el control de "teléfono libre" y el guardado, otra solicitud crea el mismo usuario.
        monkeypatch.setattr(security, "get_password_hash", original)
        otra = SessionLocal()
        otra.add(User(tenant_id=mundo.ta.id, username="2619998888", hashed_password="x", role=UserRole.CLIENTE))
        otra.commit()
        otra.close()
        return original(clave)

    monkeypatch.setattr(security, "get_password_hash", se_adelanta_otra_solicitud)
    res = mundo.client.post(
        f"{API}/clientes",
        json={"nombre_negocio": "Nuevo", "direccion": "Calle 1", "telefono": "2619998888", "pin_acceso": "1234"},
        headers=mundo.h_admin_a,
    )
    assert res.status_code == 400 and "teléfono" in res.json()["detail"], res.text
