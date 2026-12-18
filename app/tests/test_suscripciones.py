"""Planes, suscripciones, pagos y datos fiscales (solo superadmin)."""
from datetime import date

from app.models.suscripcion import Pago, Plan, Suscripcion
from app.tests.conftest import crear_tenant


def test_modelos_se_crean(mundo):
    db = mundo.db
    plan = Plan(nombre="Básico", precio=24900, max_repartidores=1)
    db.add(plan)
    db.commit()
    db.add(Suscripcion(tenant_id=mundo.ta.id, plan_id=plan.id, estado="activa", vence=date(2027, 1, 15)))
    db.add(Pago(tenant_id=mundo.ta.id, fecha=date(2026, 12, 14), monto=24900, medio="efectivo",
                vence_hasta=date(2027, 1, 15), creado_por=mundo.super.id))
    db.commit()
    assert db.query(Plan).one().activo is True
    assert db.query(Suscripcion).one().estado == "activa"
    assert db.query(Pago).one().monto == 24900


PLANES = "/api/v1/planes"
SUS = "/api/v1/suscripciones"


def _plan(m, nombre="Básico", precio=24900, max_rep=1, **extra):
    res = m.client.post(PLANES, json={"nombre": nombre, "precio": precio, "max_repartidores": max_rep, **extra}, headers=m.h_super)
    assert res.status_code == 201, res.text
    return res.json()


def _asignar(m, plan_id, tenant_id=None, estado="activa", vence="2027-01-15"):
    return m.client.put(f"{SUS}/{tenant_id or m.ta.id}", json={"plan_id": plan_id, "estado": estado, "vence": vence}, headers=m.h_super)


# ─── Planes ──────────────────────────────────────────────────────────────────
def test_planes_crear_y_listar(mundo):
    _plan(mundo, "Básico", 24900, 1)
    _plan(mundo, "Completo", 69900, None)
    res = mundo.client.get(PLANES, headers=mundo.h_super)
    assert res.status_code == 200
    assert [(p["nombre"], p["precio"], p["max_repartidores"]) for p in res.json()] == [("Básico", 24900, 1), ("Completo", 69900, None)]


def test_planes_nombre_repetido_sin_distinguir_mayusculas_400(mundo):
    _plan(mundo, "Básico")
    res = mundo.client.post(PLANES, json={"nombre": " básico ", "precio": 1}, headers=mundo.h_super)
    assert res.status_code == 400


def test_planes_datos_invalidos_422(mundo):
    for cuerpo in ({"nombre": "X", "precio": -1}, {"nombre": "X", "precio": 1, "max_repartidores": 0}, {"nombre": "  ", "precio": 1}):
        assert mundo.client.post(PLANES, json=cuerpo, headers=mundo.h_super).status_code == 422


def test_planes_editar_y_desactivar(mundo):
    p = _plan(mundo)
    res = mundo.client.put(f"{PLANES}/{p['id']}", json={"nombre": "Básico", "precio": 27000, "max_repartidores": 2, "activo": False}, headers=mundo.h_super)
    assert res.status_code == 200 and res.json()["precio"] == 27000 and res.json()["activo"] is False
    assert mundo.client.put(f"{PLANES}/9999", json={"nombre": "X", "precio": 1, "activo": True}, headers=mundo.h_super).status_code == 404


def test_planes_solo_superadmin(mundo):
    for h in (mundo.h_admin_a, mundo.h_rep_a):
        assert mundo.client.get(PLANES, headers=h).status_code == 403
        assert mundo.client.post(PLANES, json={"nombre": "X", "precio": 1}, headers=h).status_code == 403
    assert mundo.client.get(PLANES).status_code == 401


# ─── Suscripción ─────────────────────────────────────────────────────────────
def test_estado_calculado():
    from app.services.suscripcion_service import estado_calculado

    hoy = date(2026, 12, 14)
    mk = lambda estado, vence: Suscripcion(estado=estado, vence=vence)  # noqa: E731
    assert estado_calculado(None, hoy) == "sin_suscripcion"
    assert estado_calculado(mk("cancelada", date(2020, 1, 1)), hoy) == "cancelada"
    assert estado_calculado(mk("activa", date(2026, 12, 13)), hoy) == "vencida"
    assert estado_calculado(mk("prueba", date(2026, 12, 13)), hoy) == "vencida"
    assert estado_calculado(mk("activa", date(2026, 12, 14)), hoy) == "activa"  # vence hoy: sigue vigente
    assert estado_calculado(mk("prueba", None), hoy) == "prueba"


def test_suscripcion_crear_y_cambiar(mundo):
    p = _plan(mundo)
    res = _asignar(mundo, p["id"])
    assert res.status_code == 200
    body = res.json()
    assert body["plan"]["nombre"] == "Básico" and body["estado_guardado"] == "activa" and body["vence"] == "2027-01-15"
    otro = _plan(mundo, "Avanzado", 39900, 3)
    assert _asignar(mundo, otro["id"], estado="prueba", vence="2027-02-01").json()["plan"]["nombre"] == "Avanzado"
    assert mundo.db.query(Suscripcion).count() == 1  # una por empresa


def test_suscripcion_datos_invalidos(mundo):
    p = _plan(mundo)
    assert _asignar(mundo, 9999).status_code == 400
    assert _asignar(mundo, p["id"], estado="vencida").status_code == 422
    assert _asignar(mundo, p["id"], tenant_id=9999).status_code == 404
    mundo.client.put(f"{PLANES}/{p['id']}", json={"nombre": "Básico", "precio": 1, "activo": False}, headers=mundo.h_super)
    assert _asignar(mundo, p["id"]).status_code == 400  # plan inactivo


def test_suscripcion_obtener_sin_suscripcion(mundo):
    res = mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=mundo.h_super)
    assert res.status_code == 200
    assert res.json()["estado"] == "sin_suscripcion" and res.json()["plan"] is None
    assert mundo.client.get(f"{SUS}/9999", headers=mundo.h_super).status_code == 404


def test_listado_incluye_empresas_sin_suscripcion_ordenado_por_vencimiento(mundo):
    p = _plan(mundo)
    _asignar(mundo, p["id"], tenant_id=mundo.tb.id, vence="2026-12-20")
    _asignar(mundo, p["id"], tenant_id=mundo.ta.id, vence="2026-12-10")
    tc = crear_tenant(mundo.db, "Sin plan", "sin-plan")
    filas = mundo.client.get(SUS, headers=mundo.h_super).json()
    assert [f["tenant_id"] for f in filas] == [mundo.ta.id, mundo.tb.id, tc.id]
    assert filas[0]["estado"] in ("vencida", "activa") and filas[2]["estado"] == "sin_suscripcion"
    assert {"nombre", "subdominio", "is_active", "plan", "vence", "dias_restantes", "ultimo_pago"} <= filas[0].keys()


def test_suscripciones_solo_superadmin(mundo):
    for h in (mundo.h_admin_a, mundo.h_rep_a):
        assert mundo.client.get(SUS, headers=h).status_code == 403
        assert mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=h).status_code == 403
        assert mundo.client.put(f"{SUS}/{mundo.ta.id}", json={"plan_id": 1, "estado": "activa"}, headers=h).status_code == 403


# ─── Pagos ───────────────────────────────────────────────────────────────────
def test_sumar_un_mes():
    from app.services.suscripcion_service import sumar_un_mes

    assert sumar_un_mes(date(2027, 1, 31)) == date(2027, 2, 28)
    assert sumar_un_mes(date(2028, 1, 31)) == date(2028, 2, 29)  # bisiesto
    assert sumar_un_mes(date(2026, 12, 15)) == date(2027, 1, 15)
    assert sumar_un_mes(date(2026, 3, 30)) == date(2026, 4, 30)


def _pagar(m, monto=24900, tenant_id=None, headers=None, **extra):
    return m.client.post(f"{SUS}/{tenant_id or m.ta.id}/pagos", json={"monto": monto, "medio": "transferencia", **extra}, headers=headers or m.h_super)


def _hoy():
    from app.core.timezone import hoy_local
    return hoy_local()


def test_pago_con_suscripcion_vencida_cuenta_desde_hoy(mundo):
    from app.services.suscripcion_service import sumar_un_mes

    p = _plan(mundo)
    _asignar(mundo, p["id"], vence="2025-01-10")  # vencida hace casi dos años
    res = _pagar(mundo)
    assert res.status_code == 201
    esperado = sumar_un_mes(_hoy())
    assert res.json()["vence_hasta"] == esperado.isoformat()
    assert mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=mundo.h_super).json()["estado"] == "activa"


def test_pago_adelantado_suma_al_vencimiento_actual(mundo):
    from datetime import timedelta
    from app.services.suscripcion_service import sumar_un_mes

    p = _plan(mundo)
    vence = _hoy() + timedelta(days=10)
    _asignar(mundo, p["id"], vence=vence.isoformat())
    assert _pagar(mundo).json()["vence_hasta"] == sumar_un_mes(vence).isoformat()


def test_dos_pagos_suman_dos_meses_y_prueba_pasa_a_activa(mundo):
    from datetime import timedelta
    from app.services.suscripcion_service import sumar_un_mes

    p = _plan(mundo)
    vence = _hoy() + timedelta(days=5)
    _asignar(mundo, p["id"], estado="prueba", vence=vence.isoformat())
    _pagar(mundo)
    r2 = _pagar(mundo, medio="efectivo", nota="mostrador")
    assert r2.json()["vence_hasta"] == sumar_un_mes(sumar_un_mes(vence)).isoformat()
    det = mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=mundo.h_super).json()
    assert det["estado_guardado"] == "activa"
    pagos = mundo.client.get(f"{SUS}/{mundo.ta.id}/pagos", headers=mundo.h_super).json()
    assert [x["medio"] for x in pagos] == ["efectivo", "transferencia"]  # el más reciente primero


def test_pago_sin_suscripcion_400(mundo):
    assert _pagar(mundo).status_code == 400


def test_pago_datos_invalidos(mundo):
    p = _plan(mundo)
    _asignar(mundo, p["id"])
    assert _pagar(mundo, monto=0).status_code == 422
    assert _pagar(mundo, monto=-5).status_code == 422
    assert _pagar(mundo, monto=10**12).status_code == 422
    assert _pagar(mundo, medio="bitcoin").status_code == 422
    assert _pagar(mundo, tenant_id=9999).status_code == 404


def test_pagos_de_una_empresa_no_aparecen_en_otra(mundo):
    p = _plan(mundo)
    _asignar(mundo, p["id"])
    _asignar(mundo, p["id"], tenant_id=mundo.tb.id)
    _pagar(mundo)
    assert mundo.client.get(f"{SUS}/{mundo.tb.id}/pagos", headers=mundo.h_super).json() == []
    assert len(mundo.client.get(f"{SUS}/{mundo.ta.id}/pagos", headers=mundo.h_super).json()) == 1


def test_pagos_solo_superadmin_y_listado_muestra_ultimo_pago(mundo):
    p = _plan(mundo)
    _asignar(mundo, p["id"])
    assert _pagar(mundo, headers=mundo.h_admin_a).status_code == 403
    assert mundo.client.get(f"{SUS}/{mundo.ta.id}/pagos", headers=mundo.h_rep_a).status_code == 403
    _pagar(mundo, monto=24900)
    fila = next(f for f in mundo.client.get(SUS, headers=mundo.h_super).json() if f["tenant_id"] == mundo.ta.id)
    assert fila["ultimo_pago"]["monto"] == 24900


# ─── Datos fiscales ──────────────────────────────────────────────────────────
FISCAL = lambda tid: f"{SUS}/{tid}/fiscal"  # noqa: E731


def _cuit_valido(base="3071234567"):
    pesos = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    resto = 11 - sum(int(d) * p for d, p in zip(base, pesos)) % 11
    return base + str(0 if resto == 11 else resto)


def test_fiscal_guarda_y_devuelve(mundo):
    cuit = _cuit_valido()
    assert not cuit.endswith("10")
    res = mundo.client.put(FISCAL(mundo.ta.id), json={"razon_social": " Aguas A S.R.L. ", "cuit": f"{cuit[:2]}-{cuit[2:10]}-{cuit[10]}", "condicion_iva": "monotributo"}, headers=mundo.h_super)
    assert res.status_code == 200, res.text
    assert res.json() == {"razon_social": "Aguas A S.R.L.", "cuit": cuit, "condicion_iva": "monotributo"}
    assert mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=mundo.h_super).json()["fiscal"]["cuit"] == cuit


def test_fiscal_cuit_invalido_400_y_condicion_invalida_422(mundo):
    malo = _cuit_valido()[:-1] + str((int(_cuit_valido()[-1]) + 1) % 10)
    assert mundo.client.put(FISCAL(mundo.ta.id), json={"cuit": malo}, headers=mundo.h_super).status_code == 400
    assert mundo.client.put(FISCAL(mundo.ta.id), json={"cuit": "123"}, headers=mundo.h_super).status_code == 400
    assert mundo.client.put(FISCAL(mundo.ta.id), json={"condicion_iva": "otra"}, headers=mundo.h_super).status_code == 422
    assert mundo.client.put(FISCAL(9999), json={}, headers=mundo.h_super).status_code == 404


def test_fiscal_vacio_borra_el_campo(mundo):
    mundo.client.put(FISCAL(mundo.ta.id), json={"cuit": _cuit_valido(), "razon_social": "X"}, headers=mundo.h_super)
    res = mundo.client.put(FISCAL(mundo.ta.id), json={"cuit": None, "razon_social": "  "}, headers=mundo.h_super)
    assert res.json()["cuit"] is None and res.json()["razon_social"] is None


def test_fiscal_no_se_filtra_ni_lo_edita_el_admin_de_la_empresa(mundo):
    mundo.client.put(FISCAL(mundo.ta.id), json={"cuit": _cuit_valido(), "razon_social": "Secreta SA"}, headers=mundo.h_super)
    publico = mundo.client.get(f"/api/v1/tenants/info/{mundo.ta.subdominio}").text
    assert "Secreta" not in publico and "cuit" not in publico
    cfg = mundo.client.put("/api/v1/tenants/config", json={"cuit": "20111111112", "razon_social": "Hack"}, headers=mundo.h_admin_a)
    assert "cuit" not in cfg.text
    assert mundo.client.put(FISCAL(mundo.ta.id), json={}, headers=mundo.h_admin_a).status_code == 403
    assert mundo.client.get(f"{SUS}/{mundo.ta.id}", headers=mundo.h_super).json()["fiscal"]["razon_social"] == "Secreta SA"


# ─── Acceso según el plan ────────────────────────────────────────────────────
MI_PLAN = "/api/v1/auth/me/plan"


def _crear_rep(m, username, rol="repartidor"):
    return m.client.post("/api/v1/users", json={"username": username, "password": "Clave-Test-123", "full_name": username, "role": rol}, headers=m.h_admin_a)


def test_sin_plan_asignado_no_se_restringe_nada(mundo):
    res = mundo.client.get(MI_PLAN, headers=mundo.h_admin_a).json()
    assert res["plan"] is None and set(res["funciones"]) == {"auditoria", "metricas", "portal", "marca"}
    assert mundo.client.get("/api/v1/dashboard/metricas", headers=mundo.h_admin_a).status_code == 200


def test_plan_basico_bloquea_metricas_auditoria_y_marca(mundo):
    p = _plan(mundo, "Básico", 24900, 5, funciones=[])
    assert _asignar(mundo, p["id"]).status_code == 200
    assert mundo.client.get(MI_PLAN, headers=mundo.h_admin_a).json()["funciones"] == []
    for ruta in ("/dashboard/metricas", "/logistica/historial/mes-actual", "/logistica/historial?chofer_id=1", "/logistica/historial?recorrido_id=1"):
        assert mundo.client.get(f"/api/v1{ruta}", headers=mundo.h_admin_a).status_code == 403, ruta
    # El cierre del día completo es de todos los planes.
    assert mundo.client.get("/api/v1/logistica/historial", headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.put("/api/v1/tenants/config", json={"color_primario": "#112233"}, headers=mundo.h_admin_a).status_code == 403
    # Lo básico, los datos de la empresa y el historial propio del repartidor siguen funcionando.
    assert mundo.client.get("/api/v1/dashboard/resumen", headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.put("/api/v1/tenants/config", json={"nombre": "Otro"}, headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.get("/api/v1/clientes", headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.get("/api/v1/logistica/historial", headers=mundo.h_rep_a).status_code == 200


def test_plan_con_funciones_las_habilita(mundo):
    p = _plan(mundo, "Avanzado", 39900, 3, funciones=["auditoria", "metricas"])
    assert _asignar(mundo, p["id"]).status_code == 200
    assert mundo.client.get("/api/v1/dashboard/metricas", headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.get("/api/v1/logistica/historial?chofer_id=1", headers=mundo.h_admin_a).status_code == 200
    assert mundo.client.put("/api/v1/tenants/config", json={"font_sans": "'Poppins', sans-serif"}, headers=mundo.h_admin_a).status_code == 403


def test_el_plan_de_una_empresa_no_afecta_a_otra(mundo):
    p = _plan(mundo, "Básico", 24900, 5, funciones=[])
    assert _asignar(mundo, p["id"]).status_code == 200
    assert mundo.client.get("/api/v1/dashboard/metricas", headers=mundo.h_admin_b).status_code == 200


def test_portal_bloqueado_si_el_plan_no_lo_incluye(db, mundo):
    from app.tests.conftest import crear_cliente_db, login
    crear_cliente_db(db, mundo.ta.id, "Portal", "2615558888")
    h = login(mundo.client, "2615558888", mundo.ta.id, password="1234")
    assert mundo.client.get("/api/v1/portal/mi-cuenta", headers=h).status_code == 200
    p = _plan(mundo, "Básico", 24900, 5, funciones=[])
    _asignar(mundo, p["id"])
    assert mundo.client.get("/api/v1/portal/mi-cuenta", headers=h).status_code == 403
    assert mundo.client.get("/api/v1/portal/catalogo", headers=h).status_code == 403


def test_limite_de_repartidores_del_plan(mundo):
    # mundo ya trae un repartidor activo en la empresa A.
    p = _plan(mundo, "Básico", 24900, 2, funciones=[])
    _asignar(mundo, p["id"])
    assert _crear_rep(mundo, "rep_nuevo").status_code == 200
    res = _crear_rep(mundo, "rep_otro")
    assert res.status_code == 400 and "plan permite hasta 2" in res.json()["detail"]
    # Sumar administradores no cuenta como repartidor.
    assert _crear_rep(mundo, "otro_admin", rol="admin").status_code == 200


def test_planes_guardan_y_devuelven_funciones(mundo):
    p = _plan(mundo, "Completo", 69900, None, funciones=["portal", "portal", "marca"])
    assert p["funciones"] == ["portal", "marca"]
    res = mundo.client.put(f"{PLANES}/{p['id']}", json={"nombre": "Completo", "precio": 69900, "funciones": ["metricas"], "activo": True}, headers=mundo.h_super)
    assert res.json()["funciones"] == ["metricas"]
    assert mundo.client.post(PLANES, json={"nombre": "X", "precio": 1, "funciones": ["inventada"]}, headers=mundo.h_super).status_code == 422
