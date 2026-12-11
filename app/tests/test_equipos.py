"""Dispensers: alta, asignación a clientes y retiro."""
from app.tests.conftest import crear_cliente_db

API = "/api/v1/equipos"


def _crear(m, codigo="D-001", headers=None, **extra):
    return m.client.post(API, json={"codigo": codigo, **extra}, headers=headers or m.h_admin_a)


def _asignar(m, equipo_id, cliente_id=None, cuota=4000, headers=None):
    return m.client.post(
        f"{API}/{equipo_id}/asignar",
        json={"cliente_id": cliente_id or m.cli_a.id, "cuota": cuota},
        headers=headers or m.h_admin_a,
    )


def _estado(m, equipo_id, estado, headers=None):
    return m.client.post(f"{API}/{equipo_id}/estado", json={"estado": estado}, headers=headers or m.h_admin_a)


def _listar(m, headers=None, **params):
    return m.client.get(API, params=params, headers=headers or m.h_admin_a)


def test_alta_queda_en_deposito_y_se_lista(mundo):
    res = _crear(mundo, "D-001", descripcion="Frío/calor", cuota=4000)

    assert res.status_code == 200, res.text
    equipo = _listar(mundo).json()[0]
    assert equipo["codigo"] == "D-001" and equipo["estado"] == "deposito"
    assert equipo["cuota"] == 4000 and equipo["cliente_id"] is None


def test_codigo_repetido_se_rechaza_sin_importar_mayusculas(mundo):
    _crear(mundo, "D-001")

    assert _crear(mundo, " d-001 ").status_code == 400
    assert len(_listar(mundo).json()) == 1


def test_editar_cambia_datos_y_no_permite_codigo_ajeno(mundo):
    uno = _crear(mundo, "D-001").json()
    _crear(mundo, "D-002")

    ok = mundo.client.put(f"{API}/{uno['id']}", json={"codigo": "D-001", "cuota": 500}, headers=mundo.h_admin_a)
    repetido = mundo.client.put(f"{API}/{uno['id']}", json={"codigo": "d-002"}, headers=mundo.h_admin_a)

    assert ok.status_code == 200 and ok.json()["cuota"] == 500
    assert repetido.status_code == 400


def test_asignar_y_retirar(mundo):
    equipo = _crear(mundo).json()

    asignado = _asignar(mundo, equipo["id"], cuota=0).json()
    assert asignado["estado"] == "cliente" and asignado["cliente_nombre"] == "Kiosco A"
    assert asignado["cuota"] == 0 and asignado["asignado_desde"]
    assert [e["id"] for e in _listar(mundo, cliente_id=mundo.cli_a.id).json()] == [equipo["id"]]

    retirado = _estado(mundo, equipo["id"], "reparacion").json()
    assert retirado["estado"] == "reparacion"
    assert retirado["cliente_id"] is None and retirado["asignado_desde"] is None


def test_solo_se_asigna_desde_deposito(mundo):
    equipo = _crear(mundo).json()
    _asignar(mundo, equipo["id"])
    otro = crear_cliente_db(mundo.db, mundo.ta.id, "Bar", "2615550009")

    assert _asignar(mundo, equipo["id"], otro.id).status_code == 400


def test_no_se_da_de_baja_un_equipo_que_esta_en_un_cliente(mundo):
    equipo = _crear(mundo).json()
    _asignar(mundo, equipo["id"])

    assert _estado(mundo, equipo["id"], "baja").status_code == 400
    _estado(mundo, equipo["id"], "deposito")
    assert _estado(mundo, equipo["id"], "baja").json()["estado"] == "baja"


def test_el_repartidor_lee_pero_no_escribe(mundo):
    equipo = _crear(mundo).json()

    assert _listar(mundo, headers=mundo.h_rep_a).status_code == 200
    assert _crear(mundo, "D-009", headers=mundo.h_rep_a).status_code == 403
    assert _asignar(mundo, equipo["id"], headers=mundo.h_rep_a).status_code == 403
    assert _estado(mundo, equipo["id"], "baja", headers=mundo.h_rep_a).status_code == 403


def test_otra_empresa_no_ve_ni_toca(mundo):
    equipo = _crear(mundo).json()

    assert _listar(mundo, headers=mundo.h_admin_b).json() == []
    assert _estado(mundo, equipo["id"], "baja", headers=mundo.h_admin_b).status_code == 404
    assert _asignar(mundo, equipo["id"], mundo.cli_b.id).status_code == 404
    assert _listar(mundo).json()[0]["estado"] == "deposito"


def test_cuota_negativa_se_rechaza(mundo):
    assert _crear(mundo, cuota=-1).status_code == 422
