# Pedidos

Fecha: 2026-12-10. Estado: aprobado el 2026-12-10.

## Para qué

Las distribuidoras de bebidas toman pedidos antes de salir. Hoy el portal solo abre un WhatsApp y el pedido no queda en el sistema, así que el repartidor no lo ve. Las rutas son fijas por día y zona.

## Objetivos

- Cargar un pedido, confirmarlo o rechazarlo.
- Que el repartidor lo vea precargado cuando llega a ese cliente.
- Saber qué cargar en el camión.
- Entregarlo sin cambiar cómo se registran saldo, envases e historial.

## Fuera de alcance

- Pedidos hechos por el cliente desde el portal (segunda etapa).
- Pedidos cargados por el repartidor.
- Stock, listas de precios por cliente, entregas pendientes de lo que faltó.
- Armar recorridos a partir de los pedidos.

## Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| **A. Pedido con cliente y fecha; la ruta se resuelve al repartir** (elegida) | Cambiar las rutas no deja pedidos colgados | Hay que avisar si ninguna ruta pasa ese día |
| B. El pedido guarda la ruta | Consulta más directa | Queda mal si el cliente cambia de ruta |
| C. El pedido cuelga del turno del calendario | Todo en un lugar | Obliga a usar el calendario |

## Datos

**pedidos**: empresa, cliente, fecha de entrega, estado (`pendiente`, `confirmado`, `rechazado`, `cancelado`, `entregado`), ítems (producto y cantidad), nota, quién lo cargó, movimiento con el que se entregó.

**empresa**: `pedidos_activos`, apagado por defecto.

Requiere migración. En producción: backup y `alembic upgrade head`.

## Reglas

- El administrador activa el módulo en Configuración. Apagado, no aparece nada nuevo.
- Solo el administrador crea, edita, confirma, rechaza y cancela. El repartidor ve los confirmados.
- Se puede "Guardar" (pendiente) o "Guardar y confirmar".
- La fecha propuesta es el próximo día en que una ruta pasa por el cliente. Se puede cambiar; si ninguna ruta pasa ese día, se avisa y se permite igual.
- Un pedido pendiente o confirmado se puede editar. Entregado, rechazado o cancelado, no.
- En el reparto aparecen los confirmados con fecha de hoy **o anterior** (atrasados) de los clientes de la ruta, también en una visita excepcional.
- Las cantidades llegan precargadas y el repartidor las ajusta.
- Al registrar la entrega el pedido pasa a `entregado`, en la misma operación. Si entregó menos, queda lo que registró y el pedido se cierra.
- Si se omite al cliente o solo se cobra, el pedido sigue confirmado.
- Se cobra el precio vigente al entregar. El total del pedido es estimado.
- No se puede eliminar un cliente con pedidos.

## Pantallas

**Rutas y Repartos** (con el módulo activo): pestañas "Rutas" y "Pedidos". Entra igual en escritorio y celular.

```
[Rutas] [Pedidos]

Pendientes (2) · Confirmados · Historial

Autoservicio El Trébol          vie 11/12
4 Cajón soda · 2 Agua 12L        $18.400 aprox.
[Confirmar]  [Rechazar]

Carga del camión: elegir día y ruta → total por producto
```

El botón de arriba crea un pedido ("Nuevo pedido"). La ficha del cliente tiene "Nuevo pedido".

**Reparto**: aviso "Pedido" en la parada, con la nota, y un filtro "Solo con pedido" para saltear a quien no pidió nada.

## Pruebas

Primero las pruebas: estados y transiciones, entrega que cierra el pedido (y reintento que no la duplica), pedido de otro cliente o empresa rechazado, atrasados, carga del camión, permisos, módulo apagado, borrado de cliente.

## Queda a criterio de quien lo programe

Rutas de la API, componentes y textos menores.
