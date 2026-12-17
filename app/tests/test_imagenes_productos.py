"""Fotos de productos y envases (Cloudinary): validación, reemplazo seguro y miniaturas."""
import io

import pytest

from app.models.producto import Producto, TipoEnvase
from app.services import cloudinary_service
from app.services.imagenes import miniatura

API = "/api/v1/productos"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
JPG = b"\xff\xd8\xff" + b"0" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 100


@pytest.fixture
def nube(monkeypatch):
    """Cloudinary falso: registra qué se subió y qué se borró."""
    estado = {"subidas": [], "borradas": [], "n": 0}

    def subir(archivo, carpeta):
        estado["n"] += 1
        estado["subidas"].append(carpeta)
        pid = f"{carpeta}/img{estado['n']}"
        return {"url": f"https://res.cloudinary.test/demo/image/upload/v1/{pid}.jpg", "public_id": pid}

    monkeypatch.setattr(cloudinary_service, "subir_imagen", subir)
    monkeypatch.setattr(cloudinary_service, "borrar_imagen", lambda pid: estado["borradas"].append(pid))
    return estado


def _subir(mundo, ruta, contenido=PNG, nombre="foto.png", tipo="image/png", headers=None):
    return mundo.client.post(f"{API}/{ruta}/imagen", files={"file": (nombre, io.BytesIO(contenido), tipo)}, headers=headers or mundo.h_admin_a)


def test_subir_foto_de_producto_la_guarda_en_la_carpeta_de_la_empresa(db, mundo, nube):
    res = _subir(mundo, mundo.agua_a.id)
    assert res.status_code == 200, res.text
    assert res.json()["imagen_url"].endswith(".jpg")
    assert nube["subidas"] == [f"drip_gestion/tenants/tenant_{mundo.ta.id}/productos"]
    db.expire_all()
    assert db.get(Producto, mundo.agua_a.id).imagen_public_id


def test_la_respuesta_trae_la_miniatura_recortada(mundo, nube):
    _subir(mundo, mundo.agua_a.id)
    prod = [p for p in mundo.client.get(API, headers=mundo.h_admin_a).json() if p["id"] == mundo.agua_a.id][0]
    assert "/upload/c_fill,w_160,h_160,q_auto,f_auto/" in prod["imagen_miniatura"]


def test_producto_sin_foto_no_tiene_miniatura(mundo):
    prod = mundo.client.get(API, headers=mundo.h_admin_a).json()[0]
    assert prod["imagen_url"] is None and prod["imagen_miniatura"] is None


def test_reemplazar_sube_la_nueva_y_borra_la_anterior_despues(db, mundo, nube):
    _subir(mundo, mundo.agua_a.id)
    db.expire_all()
    primera = db.get(Producto, mundo.agua_a.id).imagen_public_id
    _subir(mundo, mundo.agua_a.id, JPG, "otra.jpg", "image/jpeg")
    db.expire_all()
    assert db.get(Producto, mundo.agua_a.id).imagen_public_id != primera
    assert nube["borradas"] == [primera]


def test_si_falla_la_subida_se_conserva_la_foto_anterior(db, mundo, nube, monkeypatch):
    _subir(mundo, mundo.agua_a.id)
    db.expire_all()
    anterior = db.get(Producto, mundo.agua_a.id).imagen_public_id

    def explota(*a, **k):
        raise RuntimeError("cloudinary caído")

    monkeypatch.setattr(cloudinary_service, "subir_imagen", explota)
    res = _subir(mundo, mundo.agua_a.id)
    assert res.status_code == 500 and "cloudinary" not in res.json()["detail"].lower()
    db.expire_all()
    assert db.get(Producto, mundo.agua_a.id).imagen_public_id == anterior
    assert nube["borradas"] == []


def test_quitar_la_foto_la_borra_de_la_nube(db, mundo, nube):
    _subir(mundo, mundo.agua_a.id)
    db.expire_all()
    pid = db.get(Producto, mundo.agua_a.id).imagen_public_id
    res = mundo.client.delete(f"{API}/{mundo.agua_a.id}/imagen", headers=mundo.h_admin_a)
    assert res.status_code == 200 and res.json()["imagen_url"] is None
    assert nube["borradas"] == [pid]


@pytest.mark.parametrize("contenido,tipo", [(PNG, "image/png"), (JPG, "image/jpeg"), (WEBP, "image/webp")])
def test_acepta_png_jpg_y_webp(mundo, nube, contenido, tipo):
    assert _subir(mundo, mundo.agua_a.id, contenido, "f", tipo).status_code == 200


def test_rechaza_archivos_que_no_son_imagen(mundo, nube):
    assert _subir(mundo, mundo.agua_a.id, b"MZ-ejecutable-disfrazado").status_code == 400
    assert _subir(mundo, mundo.agua_a.id, PNG, "f", "text/plain").status_code == 400
    assert nube["subidas"] == []


def test_rechaza_imagenes_de_mas_de_5mb(mundo, nube):
    assert _subir(mundo, mundo.agua_a.id, PNG + b"0" * (5 * 1024 * 1024)).status_code == 413


def test_solo_el_admin_puede_subir(mundo, nube):
    assert _subir(mundo, mundo.agua_a.id, headers=mundo.h_rep_a).status_code == 403


def test_no_se_puede_tocar_el_producto_de_otra_empresa(mundo, nube):
    assert _subir(mundo, mundo.agua_a.id, headers=mundo.h_admin_b).status_code == 404
    assert mundo.client.delete(f"{API}/{mundo.agua_a.id}/imagen", headers=mundo.h_admin_b).status_code == 404


def test_foto_de_tipo_de_envase(db, mundo, nube):
    res = _subir(mundo, f"tipos-envase/{mundo.envase_a.id}")
    assert res.status_code == 200 and res.json()["imagen_miniatura"]
    assert nube["subidas"] == [f"drip_gestion/tenants/tenant_{mundo.ta.id}/envases"]
    assert mundo.client.delete(f"{API}/tipos-envase/{mundo.envase_a.id}/imagen", headers=mundo.h_admin_a).json()["imagen_url"] is None
    db.expire_all()
    assert db.get(TipoEnvase, mundo.envase_a.id).imagen_public_id is None


def test_miniatura_de_url_que_no_es_de_cloudinary_se_deja_igual():
    assert miniatura("https://otro.sitio/foto.jpg") == "https://otro.sitio/foto.jpg"
    assert miniatura(None) is None
