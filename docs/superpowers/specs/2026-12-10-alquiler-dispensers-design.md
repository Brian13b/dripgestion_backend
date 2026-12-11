# Alquiler y comodato de dispensers

Fecha: 2026-12-10. Estado: aprobado e implementado el 2026-12-10.

## Para qué

Las distribuidoras de agua y soda dejan dispensers en casa del cliente, a veces alquilados y a veces en comodato. Hoy DripGestión no sabe qué equipo tiene cada cliente ni puede cobrar una cuota. Primero va esto; después, el módulo de Pedidos.

## Objetivos

- Saber qué dispenser tiene cada cliente y cuáles quedan en depósito.
- Cobrar la cuota mensual sumándola al saldo, sin duplicar.
- Que el saldo del cliente se explique desde su historial.

## Fuera de alcance

- Generación automática de cuotas (no hay tareas programadas).
- Prorrateo por días, depósitos en garantía, contratos.
- Historial de por dónde pasó cada equipo.
- Que el repartidor entregue o retire dispensers desde el reparto.
- Reporte de ingresos por alquiler en el dashboard.
- Pedidos.

## Qué no debe pasar

- Que una cuota cuente como entrega, visita o cobro de caja.
- Que un cliente pague dos veces el mismo mes por el mismo equipo.
- Que una empresa vea o toque datos de otra.

## Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| **A. Cargo en tabla propia** (elegida) | No cambia entregas, caja ni "última visita" | Hay que unir dos listas en la ficha y el portal |
| B. Movimiento con tipo "cuota" | Historial ya unido | Excluir cuotas en cada conteo; un olvido falsea números en silencio |
| C. Producto "alquiler" cobrado en el reparto | Sin migración | No dice qué equipo tiene cada uno y depende del repartidor |

## Datos

**equipos**: empresa, código (obligatorio, único por empresa), descripción libre (ej. "frío/calor"), estado (`deposito`, `cliente`, `reparacion`, `baja`), cliente (solo si el estado es `cliente`), cuota mensual (0 = comodato), fecha de asignación, notas.

**cargos**: empresa, cliente, equipo, período (`AAAA-MM`), monto, fecha de creación, quién lo generó, anulado. Único por (empresa, equipo, período).

Requiere migración de Alembic. En producción: backup y `alembic upgrade head`.

## Reglas

- Solo el administrador crea, edita, asigna, retira, genera y anula. El repartidor ve los equipos del cliente, sin editar.
- Se asigna solo desde `deposito`, indicando la cuota. Al retirar, va a `deposito` o `reparacion`. Un equipo no se borra: pasa a `baja`.
- Cambiar la cuota afecta solo a las cuotas que se generen después.
- **Generar cuotas** toma el mes actual (hora local del negocio). Primero muestra una vista previa con cliente, equipo y monto: entran los equipos asignados, con cuota mayor a 0 y sin cargo en ese período. El administrador puede destildar filas antes de confirmar.
- Se cobra el mes completo aunque se haya asignado a mitad de mes (para eso está destildar).
- Si un equipo cambia de cliente en el mes y ya se cobró, no se vuelve a cobrar ese mes.
- Generar suma cada monto al saldo del cliente, con el cliente bloqueado como en una entrega.
- **Anular** resta el monto del saldo (puede quedar a favor). El cargo queda marcado y no se vuelve a generar ese mes.
- La cuota se paga con el botón Cobrar de siempre.
- No se puede eliminar un cliente que tenga equipos asignados o cargos.

## Pantallas

**Productos y Envases**: nueva pestaña "Dispensers" (sirve en escritorio y celular sin tocar la barra de abajo).

```
[Productos] [Envases] [Dispensers]

12 en clientes · 3 en depósito · 1 en reparación     [Generar cuotas de diciembre]

D-001  Frío/calor   Café Plaza          $4.000/mes
D-002  Frío/calor   Autoservicio        Comodato
D-003  Natural      En depósito
```

El botón de arriba de la pantalla crea un dispenser ("Nuevo dispenser").

**Ficha del cliente**: sección "Dispensers" con los asignados y los botones "Asignar" y "Retirar".

**Historial** (ficha y portal): las cuotas aparecen mezcladas por fecha como "Alquiler diciembre · D-001". Las anuladas se muestran tachadas en la ficha, con su botón de anular reemplazado por "Anulada", y no aparecen en el portal. El filtro "Solo pagos" no las incluye. No cambian "última visita", "último pago" ni la frecuencia de compra.

## Pruebas

Primero las pruebas, después el código: duplicados al generar dos veces, saldo al generar y anular, aislamiento entre empresas, permisos del repartidor, que entregas y "última visita" no cambien, orden y paginación del historial mezclado, bloqueo al eliminar cliente.

## Queda a criterio de quien lo programe

Rutas y nombres de los endpoints, componentes del frontend y textos menores.
