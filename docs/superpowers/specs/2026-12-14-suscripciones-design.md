# Planes, suscripciones y pagos (SuperAdmin)

Fecha: 2026-12-14. Estado: aprobado el 2026-12-14 (la suspensión por falta de pago queda siempre manual).

## Para qué

Cobrar a cada distribuidora mes a mes y saber de un vistazo quién está al día, quién vence pronto y quién ya venció, sin llevarlo en un cuaderno. Hoy la empresa solo tiene nombre, subdominio y un interruptor `is_active`.

## Objetivos

- Catálogo de planes editable desde SuperAdmin (los precios todavía no están confirmados).
- Una suscripción por empresa: plan, estado y vencimiento.
- Datos fiscales de la empresa: razón social, CUIT (validado) y condición de IVA.
- Registro manual de pagos; cada pago corre el vencimiento un mes.
- Pantalla en SuperAdmin con el estado de cada empresa y quién vence esta semana.
- Todo solo para el superadmin.

## Fuera de alcance

- Suspensión automática. El sistema **no** suspende ni bloquea a nadie: solo muestra el estado. Suspender sigue siendo el botón actual de SuperAdmin.
- Aviso o cartel al administrador de la empresa.
- Pasarela de pago (falta elegir proveedor), facturación electrónica, anular pagos.
- Hacer cumplir los límites del plan (cantidad de repartidores, funciones). Se guardan, nada más.

## Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| **A. Planes y suscripciones en tablas propias** (elegida) | Precios editables sin tocar código; historial de pagos | Una migración con tres tablas |
| B. Plan y vencimiento como columnas de `tenants` | Menos tablas | Precios fijos en el código; sin historial de pagos |
| C. Servicio externo de suscripciones | Cobro automático | Hay que elegir proveedor; fuera de lo pedido |

## Datos

- **planes**: nombre, precio, `max_repartidores` (vacío = sin límite), activo. La migración carga Básico (24.900, 1), Avanzado (39.900, 3) y Completo (69.900, sin límite): son los de la landing, sin confirmar.
- **suscripciones**: una por empresa (única por `tenant_id`), plan, estado guardado (`prueba`, `activa`, `cancelada`), `vence` (fecha).
- **pagos**: empresa, fecha, monto, medio (`efectivo`, `transferencia`, `otro`), nota, `vence_hasta` (vencimiento resultante), quién lo cargó.
- **tenants**: `razon_social`, `cuit` (solo 11 dígitos, validado con `normalizar_cuit`), `condicion_iva` (`responsable_inscripto`, `monotributo`, `exento`, `consumidor_final`). Todos opcionales.

"Vencida" no se guarda: se calcula (`vence` anterior a hoy y estado `prueba` o `activa`). Así no hay un proceso que deba correr para que el estado sea cierto.

## Reglas

- Pago: nuevo vencimiento = (el mayor entre hoy y el vencimiento actual) + 1 mes calendario, y el día se recorta al fin de mes (31/01 → 28/02). Si la suscripción estaba `prueba` o sin vencer, queda `activa`.
- Monto del pago: mayor que 0 y no mayor que `DINERO_MAXIMO`.
- Las empresas que ya existen quedan "Sin suscripción" hasta que se les asigne una; crear una empresa nueva tampoco crea suscripción (decisión mía, se puede cambiar).
- Los datos fiscales **no** se exponen en el endpoint público `/tenants/info/{subdominio}` ni los puede editar el administrador de la empresa: viven en endpoints de superadmin.

## Endpoints (todos `get_current_superadmin`)

- `GET/POST /planes`, `PUT /planes/{id}`
- `GET /suscripciones`: una fila por empresa (plan, estado calculado, vence, días restantes, último pago, `is_active`)
- `GET /suscripciones/{tenant_id}`: suscripción + datos fiscales; `PUT` la crea o la cambia (plan, estado, vence)
- `PUT /suscripciones/{tenant_id}/fiscal`
- `GET/POST /suscripciones/{tenant_id}/pagos`

## Pantalla

En SuperAdmin, sobre la lista de empresas, un panel "Cobros": tres contadores (vencidas, vencen en 7 días, sin suscripción) y una tabla ordenada por vencimiento. Al tocar una empresa se abre un modal con suscripción, datos fiscales y pagos (con "Registrar pago").

## Pruebas

Primero las pruebas: permisos (admin y repartidor reciben 403), empresa inexistente, estado calculado (vigente, por vencer, vencida), pago que corre el vencimiento (incluida la fecha 31 y el pago adelantado), monto inválido, CUIT inválido o con guiones, plan inactivo, dos pagos seguidos que suman dos meses, y que `/tenants/info` no devuelva datos fiscales.

## Queda a criterio de quien lo programe

Nombres de componentes, textos menores y orden de columnas.
