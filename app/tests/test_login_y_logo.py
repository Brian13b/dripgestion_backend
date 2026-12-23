"""Límite de login (IP real y por cuenta) y subida del logo sin frenar al servidor."""
import io
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.core.limiter import limiter
from app.main import app
from app.models.user import UserRole
from app.tests.conftest import PASSWORD, crear_usuario

LOGIN = "/api/v1/auth/login/access-token"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture
def con_limite():
    limiter.enabled = True
    limiter.reset()
    yield
    limiter.reset()
    limiter.enabled = False


def entrar(mundo, usuario, clave, tenant_id=None, ip="200.0.0.1"):
    headers = {"X-Real-IP": ip}
    if tenant_id is not None:
        headers["X-Tenant-ID"] = str(tenant_id)
    return mundo.client.post(LOGIN, data={"username": usuario, "password": clave}, headers=headers)


# ─── Por IP ───────────────────────────────────────────────────────────────────
def test_cada_ip_real_tiene_su_propio_cupo(mundo, con_limite):
    """Detrás del proxy de Railway todos llegan con la misma IP de conexión: vale la de X-Real-IP."""
    for i in range(5):
        assert entrar(mundo, f"nadie{i}", "x", mundo.ta.id, ip="200.0.0.1").status_code == 401
    assert entrar(mundo, "admin_a", PASSWORD, mundo.ta.id, ip="200.0.0.1").status_code == 429
    assert entrar(mundo, "admin_a", PASSWORD, mundo.ta.id, ip="200.0.0.2").status_code == 200


# ─── Por cuenta ───────────────────────────────────────────────────────────────
def fallar(mundo, veces, usuario="admin_a", tenant_id=None, desde=1):
    """Intentos errados, cada uno desde una IP distinta."""
    tenant_id = mundo.ta.id if tenant_id is None else tenant_id
    return [entrar(mundo, usuario, "mala", tenant_id, ip=f"10.0.{desde}.{i}").status_code for i in range(veces)]


def test_cambiar_de_ip_no_permite_seguir_adivinando_una_cuenta(mundo, con_limite):
    assert fallar(mundo, 10) == [401] * 10
    res = entrar(mundo, "admin_a", PASSWORD, mundo.ta.id, ip="10.9.9.9")
    assert res.status_code == 429 and "intentos" in res.json()["detail"]
    # Otra cuenta, y el mismo usuario de otra empresa, no quedan afectados.
    assert entrar(mundo, "rep_a", PASSWORD, mundo.ta.id, ip="10.9.9.8").status_code == 200
    assert entrar(mundo, "admin_b", PASSWORD, mundo.tb.id, ip="10.9.9.7").status_code == 200


def test_una_cuenta_que_no_existe_responde_igual_que_una_que_si(mundo, con_limite):
    assert fallar(mundo, 11, usuario="fantasma") == [401] * 10 + [429]


def test_entrar_bien_borra_los_intentos_fallidos(mundo, con_limite):
    fallar(mundo, 9)
    assert entrar(mundo, "admin_a", PASSWORD, mundo.ta.id, ip="10.9.9.9").status_code == 200
    assert fallar(mundo, 10, desde=2) == [401] * 10


def test_cambiar_la_empresa_enviada_no_da_intentos_extra_contra_el_superadmin(mundo, con_limite):
    codigos = [entrar(mundo, "super", "mala", tenant_id=1000 + i, ip=f"10.1.0.{i}").status_code for i in range(12)]
    assert codigos == [401] * 10 + [429] * 2


def test_resetear_el_pin_de_un_cliente_lo_desbloquea(mundo, con_limite):
    telefono = mundo.cli_a.telefono
    fallar(mundo, 11, usuario=telefono)
    res = mundo.client.put(f"/api/v1/clientes/{mundo.cli_a.id}", json={"pin_acceso": "5678"}, headers=mundo.h_rep_a)
    assert res.status_code == 200, res.text
    assert entrar(mundo, telefono, "5678", mundo.ta.id, ip="10.9.9.9").status_code == 200


def test_cambiar_la_clave_de_un_empleado_lo_desbloquea(db, mundo, con_limite):
    empleado = crear_usuario(db, mundo.ta.id, "olvidadizo", UserRole.REPARTIDOR)
    fallar(mundo, 11, usuario="olvidadizo")
    res = mundo.client.put(
        f"/api/v1/users/{empleado.id}",
        json={"username": "olvidadizo", "full_name": "Olvidadizo", "role": "repartidor", "password": "Nueva-Clave-9"},
        headers=mundo.h_admin_a,
    )
    assert res.status_code == 200, res.text
    assert entrar(mundo, "olvidadizo", "Nueva-Clave-9", mundo.ta.id, ip="10.9.9.9").status_code == 200


# ─── Logo ─────────────────────────────────────────────────────────────────────
def test_mientras_se_sube_un_logo_el_servidor_sigue_respondiendo(monkeypatch, mundo):
    from app.services import cloudinary_service

    subiendo = threading.Event()

    def lenta(file, tenant_id, anterior):
        subiendo.set()
        time.sleep(2)
        return {"logo_url": "https://cdn.test/l.png", "logo_public_id": "l"}

    monkeypatch.setattr(cloudinary_service, "subir_logo", lenta)
    resultado = {}
    with TestClient(app) as cliente:  # un solo bucle de eventos, como en uvicorn
        hilo = threading.Thread(target=lambda: resultado.update(logo=cliente.post(
            "/api/v1/tenants/config/logo", files={"file": ("l.png", io.BytesIO(PNG), "image/png")}, headers=mundo.h_admin_a,
        ).status_code))
        hilo.start()
        assert subiendo.wait(5)
        inicio = time.perf_counter()
        assert cliente.get("/").status_code == 200
        demora = time.perf_counter() - inicio
        hilo.join(10)
    assert resultado["logo"] == 200
    assert demora < 1, f"el servidor tardó {demora:.1f}s en responder"


def _cloudinary_falso(monkeypatch, falla=False):
    import cloudinary.uploader

    pasos = []

    def subir(*args, **kwargs):
        if falla:
            raise RuntimeError("sin conexión")
        pasos.append("subir")
        return {"secure_url": "https://cdn.test/n.png", "public_id": "nuevo"}

    monkeypatch.setattr(cloudinary.uploader, "upload", subir)
    monkeypatch.setattr(cloudinary.uploader, "destroy", lambda pid: pasos.append(f"borrar {pid}"))
    return pasos


class _Archivo:
    file = io.BytesIO(PNG)


def test_el_logo_viejo_se_borra_recien_despues_de_subir_el_nuevo(monkeypatch):
    from app.services import cloudinary_service

    pasos = _cloudinary_falso(monkeypatch)
    cloudinary_service.subir_logo(_Archivo(), 1, "viejo")
    assert pasos == ["subir", "borrar viejo"]


def test_si_falla_la_subida_el_logo_viejo_se_conserva(monkeypatch):
    from app.services import cloudinary_service

    pasos = _cloudinary_falso(monkeypatch, falla=True)
    with pytest.raises(RuntimeError):
        cloudinary_service.subir_logo(_Archivo(), 1, "viejo")
    assert pasos == []
