# Alquiler de dispensers: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [x]`) syntax.

**Goal:** Registrar dispensers, asignarlos a clientes y cobrar su cuota mensual en el saldo.

**Architecture:** Dos tablas nuevas (`equipos`, `cargos`). Los cargos no son movimientos: solo se unen a ellos al armar el historial de la ficha y del portal.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, pytest, React 19, Tailwind v4.

**Spec:** `docs/superpowers/specs/2026-12-10-alquiler-dispensers-design.md`

## Global Constraints

- Todo se filtra por `tenant_id`. Escribir: `get_current_admin`. Leer equipos: `get_current_staff`.
- Un cargo no cuenta como entrega, visita ni cobro.
- Dinero: columna `Dinero`, `0 <= cuota <= DINERO_MAXIMO`, redondeo con `_centavos`.
- Período `AAAA-MM` según `hoy_local()`.
- Sin commits hasta que el usuario los pida (reemplaza el paso "Commit").

## Review Focus

- Dos pedidos de "generar" a la vez o repetidos: un solo cargo por equipo y mes.
- Vista previa abierta en un mes y confirmada en el siguiente: se rechaza.
- Anular dos veces el mismo cargo: el saldo se resta una sola vez.
- Código repetido con otra capitalización o espacios ("d-001 " y "D-001"): se rechaza.
- Cliente de otra empresa al asignar: 404, sin cambios.

---

### Task 1: Modelos, migración y equipos

**Files:** crear `app/models/equipo.py`, `app/schemas/equipo.py`, `app/services/equipo_service.py`, `app/api/controllers/equipos.py`, `alembic/versions/a1d9c3f5b720_alquiler_dispensers.py` (down_revision `b9d4f2a7c610`), `app/tests/test_equipos.py`; modificar `app/api/api.py`, `alembic/env.py`.

**Produces:**
- `Equipo(codigo, descripcion, estado, cliente_id, cuota, asignado_desde, notas)`; `Cargo(cliente_id, equipo_id, periodo, monto, fecha, creado_por, anulado)`, único `(tenant_id, equipo_id, periodo)`.
- `GET /equipos?cliente_id=` → `[{id,codigo,descripcion,estado,cliente_id,cliente_nombre,cuota,asignado_desde,notas}]`
- `POST /equipos {codigo,descripcion?,cuota=0,notas?}`, `PUT /equipos/{id}` (mismos campos)
- `POST /equipos/{id}/asignar {cliente_id,cuota}` (solo desde `deposito`)
- `POST /equipos/{id}/estado {estado: deposito|reparacion|baja}` (desde `cliente` solo `deposito` o `reparacion`; limpia cliente y fecha)

- [x] Tests: crear y listar; código duplicado 400; asignar y retirar; asignar un equipo no disponible 400; baja directa desde cliente 400; repartidor lee pero recibe 403 al escribir; otra empresa 404; cuota negativa 422.
- [x] Ver que fallan. Implementar. Ver que pasan.
- [x] Probar la migración `upgrade`/`downgrade` en una base SQLite descartable.

### Task 2: Cuotas, historial, portal y borrado

**Files:** modificar `equipo_service.py`, `equipos.py`, `historial_cliente_service.py`, `schemas/cliente.py`, `portal_service.py`, `cliente_service.py`, `crud/crud_user.py`; tests en `app/tests/test_cuotas.py`.

**Produces:**
- `GET /equipos/cuotas/vista-previa` → `{periodo, total, items:[{equipo_id,codigo,cliente_id,cliente_nombre,monto}]}`
- `POST /equipos/cuotas {periodo, equipo_ids}` → `{periodo, generados, total}`
- `POST /equipos/cargos/{id}/anular`
- Ítems del historial: `tipo: 'movimiento'|'alquiler'`, `anulado: bool`, `metodo_pago` opcional; en alquiler `id` es el del cargo y `resumen_productos` es `Alquiler diciembre · D-001`.

- [x] Tests: vista previa excluye comodato, depósito y ya cobrados; generar suma al saldo una vez aunque se repita; período viejo 400; anular resta una vez y no se regenera; historial mezclado y paginado; `solo_pagos`, `ultima_visita`, frecuencia y métricas del dashboard no cambian; portal muestra no anulados; cliente con equipo o cargo no se elimina; permisos y aislamiento.
- [x] Ver que fallan. Implementar (bloquear clientes en orden de id y recalcular pendientes ya bloqueados). Ver que pasan.
- [x] Suite completa.

### Task 3: Pestaña Dispensers

**Files:** crear `src/api/equipoService.js`, `src/features/equipos/{DispensersTab,EquipoModal,CuotasModal}.jsx`; modificar `src/features/precios/PreciosView.jsx`.

**Produces:** `equiposService.{getAll(params), create, update, asignar(id, data), cambiarEstado(id, estado), vistaPrevia(), generar(data), anular(cargoId)}`.

- [x] Resumen "N en clientes · N en depósito · N en reparación", lista, alta desde el encabezado ("Nuevo dispenser"), edición, retiro y baja con confirmación, vista previa de cuotas con filas destildables.
- [x] `npm run lint` sin errores y `npm run build`.

### Task 4: Ficha del cliente y portal

**Files:** crear `src/features/equipos/EquiposCliente.jsx`; modificar `src/features/clientes/ClienteDetalle.jsx`.

- [x] Sección "Dispensers" (asignar y retirar solo admin); cuotas en el historial con "Anular" (admin) o tachadas con "Anulada".
- [x] Revisar que el portal muestre la cuota. `npm run lint` y `npm run build`.

### Task 5: Verificación en el navegador

- [x] Con datos demo, escritorio y celular: alta, asignar, generar, volver a generar (nada pendiente), anular, ficha y portal.
