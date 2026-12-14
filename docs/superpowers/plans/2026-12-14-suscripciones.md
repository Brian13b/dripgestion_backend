# Planes, suscripciones y pagos: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Que el superadmin vea y cargue plan, vencimiento, datos fiscales y pagos de cada empresa, sin suspender nada automáticamente.

**Architecture:** Tres tablas nuevas (`planes`, `suscripciones`, `pagos`) y tres columnas fiscales en `tenants`. El estado "vencida" se calcula al leer. Endpoints nuevos en `/planes` y `/suscripciones`, solo superadmin. En el frontend, un panel "Cobros" y un modal dentro de SuperAdmin.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, pytest, React 19, Tailwind v4.

**Spec:** `docs/superpowers/specs/2026-12-14-suscripciones-design.md`

## Global Constraints

- Todos los endpoints con `Depends(deps.get_current_superadmin)`.
- Dinero: columna `Dinero`; monto `> 0` y `<= DINERO_MAXIMO`.
- CUIT: `validadores.normalizar_cuit` (guardar solo los 11 dígitos).
- Fechas con `hoy_local()` (`app/core/timezone.py`). No hay `dateutil`: sumar un mes a mano con `calendar.monthrange`.
- Nada se suspende solo: no tocar `Tenant.is_active` ni `token_version` fuera del botón existente.
- Los datos fiscales no entran en `TenantBase`, `TenantUpdate` ni `TenantResponse` (el endpoint `/tenants/info` es público).
- Código nuevo con sangría de 2 espacios en servicios y de 4 en modelos, como cada archivo vecino.
- Sin commits hasta que el usuario los pida (reemplaza el paso "Commit"). Rama desde `origin/main`.

## Review Focus

- Pago hecho con la suscripción ya vencida hace meses: el vencimiento nuevo cuenta desde hoy, no desde la fecha vieja.
- Pago el 31 de enero: vence el 28 de febrero (29 en bisiesto).
- Pago adelantado (faltan 10 días): suma un mes al vencimiento actual, no a hoy.
- Empresa sin suscripción: el listado la muestra como "sin suscripción" y no falla.
- Administrador de empresa llamando a estos endpoints: 403; y `/tenants/info/{sub}` no devuelve CUIT.

---

### Task 1: Modelos y migración

**Files:** crear `app/models/suscripcion.py`, `alembic/versions/c7e1a5d93f42_suscripciones.py` (down_revision `b2e4d8a6c1f3`); modificar `app/models/tenant.py`, `app/models/__init__.py` y `alembic/env.py` (importar los modelos nuevos, como se hizo con `equipo`); test: `app/tests/test_suscripciones.py`.

**Produces:**
- `Plan(id, nombre, precio: Dinero, max_repartidores: int|None, activo)`.
- `Suscripcion(id, tenant_id único, plan_id FK, estado: 'prueba'|'activa'|'cancelada', vence: Date|None)`.
- `Pago(id, tenant_id, fecha: Date, monto: Dinero, medio: 'efectivo'|'transferencia'|'otro', nota, vence_hasta: Date, creado_por FK users)`.
- `Tenant.razon_social: str|None`, `Tenant.cuit: str|None (11)`, `Tenant.condicion_iva: str|None`.
- La migración inserta los tres planes (Básico 24900/1, Avanzado 39900/3, Completo 69900/None).

- [ ] **Step 1:** Test `test_modelos_se_crean`: crea un plan, una suscripción y un pago y los lee (falla: no existen los modelos).
- [ ] **Step 2:** Correr `pytest app/tests/test_suscripciones.py -v`; esperado: ImportError.
- [ ] **Step 3:** Escribir los modelos y la migración (`upgrade` crea tablas, columnas y planes; `downgrade` las quita).
- [ ] **Step 4:** Correr el test (pasa) y probar la migración sobre una SQLite descartable: `alembic upgrade head` y `alembic downgrade -1` sin errores.

### Task 2: Planes

**Files:** crear `app/schemas/suscripcion.py`, `app/services/suscripcion_service.py`, `app/api/controllers/suscripciones.py`; modificar `app/api/api.py` (`/planes` y `/suscripciones`).

**Interfaces — Produces:**
- `GET /planes` → `[{id,nombre,precio,max_repartidores,activo}]` (todos, activos primero).
- `POST /planes {nombre, precio>=0, max_repartidores?>=1}` → 201 con el plan; nombre repetido (sin distinguir mayúsculas) → 400.
- `PUT /planes/{id}` mismos campos más `activo`; 404 si no existe.

- [ ] **Step 1:** Tests: listar trae los 3 planes; crear; nombre repetido 400; precio negativo 422; editar y desactivar; admin de empresa 403.
- [ ] **Step 2:** Correrlos; esperado: 404 en las rutas.
- [ ] **Step 3:** Implementar `listar_planes(db)`, `crear_plan(db, datos)`, `editar_plan(db, plan_id, datos)` en el servicio y el router.
- [ ] **Step 4:** Correrlos; esperado: pasan.

### Task 3: Suscripción y listado con estado calculado

**Interfaces — Consumes:** Task 1 y 2. **Produces:**
- `estado_calculado(sus: Suscripcion|None, hoy: date) -> str` en `suscripcion_service`: `'sin_suscripcion'`, `'cancelada'`, `'vencida'` (estado `prueba`/`activa` con `vence < hoy`), o el estado guardado.
- `PUT /suscripciones/{tenant_id} {plan_id, estado, vence?}` crea o actualiza; plan inexistente o inactivo → 400; empresa inexistente → 404; `estado` fuera de `prueba|activa|cancelada` → 422.
- `GET /suscripciones/{tenant_id}` → `{tenant_id, plan, estado, estado_guardado, vence, dias_restantes, fiscal:{razon_social,cuit,condicion_iva}}`.
- `GET /suscripciones` → una fila por empresa: `{tenant_id, nombre, subdominio, is_active, plan, estado, vence, dias_restantes, ultimo_pago}`, ordenada por `vence` (las sin suscripción al final).

- [ ] **Step 1:** Tests de `estado_calculado` (cuatro casos y borde: vence hoy = vigente) y de los tres endpoints, incluido el listado con una empresa sin suscripción y el 403 para admin de empresa.
- [ ] **Step 2:** Correrlos; esperado: fallan.
- [ ] **Step 3:** Implementar las funciones del servicio y las rutas.
- [ ] **Step 4:** Correrlos; esperado: pasan.

### Task 4: Pagos

**Interfaces — Produces:**
- `sumar_un_mes(d: date) -> date` en `suscripcion_service` (recorta al último día del mes destino).
- `POST /suscripciones/{tenant_id}/pagos {monto, medio, fecha?, nota?}` → 201 con el pago y `vence_hasta`; calcula `max(hoy, vence_actual) + 1 mes`, guarda ese `vence` en la suscripción y pone el estado en `activa`. Sin suscripción → 400 ("Asigná un plan primero"). Monto fuera de rango → 422.
- `GET /suscripciones/{tenant_id}/pagos` → pagos de esa empresa, el más reciente primero.

- [ ] **Step 1:** Tests: `sumar_un_mes` (31/01→28/02, 31/01 bisiesto→29/02, 15/12→15/01 del año siguiente); pago con suscripción vencida hace meses; pago adelantado; dos pagos suman dos meses; `prueba` pasa a `activa`; sin suscripción 400; monto 0 y negativo 422; pagos de una empresa no aparecen en otra.
- [ ] **Step 2:** Correrlos; esperado: fallan.
- [ ] **Step 3:** Implementar `registrar_pago(db, tenant_id, datos, usuario_id)` (una sola transacción) y `listar_pagos(db, tenant_id)`.
- [ ] **Step 4:** Correr la suite completa (`pytest`); esperado: todo en verde.

### Task 5: Datos fiscales

**Interfaces — Produces:** `PUT /suscripciones/{tenant_id}/fiscal {razon_social?, cuit?, condicion_iva?}` → los mismos tres campos. Vacío o `null` borra el campo. CUIT con guiones o espacios se guarda sin ellos; CUIT inválido → 400 con el mensaje de `normalizar_cuit`; `condicion_iva` fuera de la lista → 422.

- [ ] **Step 1:** Tests: CUIT válido con guiones se guarda normalizado; dígito verificador malo 400; condición inválida 422; borrar con `null`; `/tenants/info/{sub}` y `/tenants/config` no devuelven razón social ni CUIT; admin de empresa 403.
- [ ] **Step 2:** Correrlos; esperado: fallan.
- [ ] **Step 3:** Implementar `actualizar_fiscal(db, tenant_id, datos)` usando `validadores.normalizar_cuit`.
- [ ] **Step 4:** `pytest` completo en verde.

### Task 6: Frontend, panel "Cobros"

**Files:** crear `src/api/suscripcionService.js`, `src/features/superadmin/CobrosPanel.jsx`, `src/features/superadmin/EmpresaCobroModal.jsx`; modificar `src/features/superadmin/SuperAdminDashboard.jsx` (montar `<CobrosPanel />` sobre la lista y abrir el modal desde cada fila de empresa).

**Interfaces — Consumes:** los endpoints de las Tareas 2 a 5. **Produces:**
- `suscripcionService`: `planes()`, `crearPlan(d)`, `editarPlan(id,d)`, `listar()`, `obtener(tenantId)`, `guardar(tenantId,d)`, `fiscal(tenantId,d)`, `pagos(tenantId)`, `registrarPago(tenantId,d)`.
- `CobrosPanel`: contadores (vencidas, vencen en 7 días, sin suscripción) y tabla por vencimiento; tocar una fila abre `EmpresaCobroModal`.
- `EmpresaCobroModal({ tenantId, onClose, onCambio })`: suscripción (plan, estado, vence), datos fiscales y pagos con "Registrar pago".

- [ ] **Step 1:** Escribir el servicio y los dos componentes con los primitivos existentes (`Modal`, `Button`, `notify`, `pesos()` de `src/lib`), sin tablas hechas a mano.
- [ ] **Step 2:** `npm run lint` (solo las 2 advertencias que ya existen) y `npm run build`.
- [ ] **Step 3:** Probar en la demo local con el superadmin: asignar un plan, registrar dos pagos, cargar un CUIT inválido y uno válido, ver los contadores; en celular y en escritorio. Dejar la demo como estaba.
- [ ] **Step 4:** Actualizar la tarea del tablero y `DESIGN_SYSTEM.md` solo si se agregó un patrón nuevo.
