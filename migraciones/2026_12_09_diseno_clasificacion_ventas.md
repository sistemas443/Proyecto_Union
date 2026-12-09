# Diseño · Clasificación, inventario y ventas

Fecha: 2026-12-09
Base del análisis: app AppSheet **CONSOLIDADOCLASIFICACIÓN-4406838**
(ver `2026_12_09_levantamiento_clasificacion.md`).

## 1. Aclaración de la pregunta 3

Hay dos módulos con propósitos distintos:

- **Módulo semanal actual (Flask)**: una fila por lote y semana de producción
  (SV 18–110) con jumbo, extra, AA, A, B, C, pipo, sucio, totiado, yema,
  acumulados y porcentajes. Es un **resumen semanal** y hoy es editable.
- **Registro de clasificación (AppSheet)**: una **cabecera diaria** por fecha y
  lote, con producción de máquina, conteo físico y tablas hijas de pre, post y
  total.

Con la migración, hay que decidir qué pasa con la pantalla semanal:

| Opción | Qué implica |
|---|---|
| **A. Retirar** | Se quita del menú y deja de capturarse. El diario es la única fuente. Los reportes semanales se reconstruyen desde el diario. La tabla histórica existente se conserva sin borrarse. |
| **B. Dejar como reporte automático** | La pantalla sigue existiendo, pero **de solo lectura**: sus valores se calculan agrupando los registros diarios por lote y semana. No se captura dos veces. |
| **C. Convivir** | Se mantienen las dos capturas manuales. No recomendado: duplica trabajo y permite diferencias. |

**Recomendación:** B. Mantiene la vista que el equipo ya conoce, pero con una
sola fuente de verdad (el diario). Si prefieres simplificar, A también es
válida.

Para calcular la semana de cada registro diario se usa la misma referencia de
`bd_vargas` (`sem_prod` y rango de fechas) que ya usan los módulos de
producción.

### Decisiones tomadas

1. El inventario se alimenta con el **total físico contado**.
2. El inventario es **global por categoría**. Las consultas por lote se hacen
   desde los registros de clasificación (entradas), no desde el stock global.
3. `revoltura`, `totiado`, `sucio` y `yema` son **merma**: no entran al
   inventario ni se venden; solo se reportan por lote.
4. Las cantidades de venta son **huevos por tipo** (C, B, A, AA, EXTRA, JUMBO).
5. **Sin precios** por ahora; se evaluará en una fase posterior.
6. Quien **confirma y anula** pedidos será el rol **Líder Clasificación**
   (por crear).
7. Pendiente: definir si el módulo semanal se retira (A) o queda como reporte
   automático (B).

**Categorías de inventario (vendibles):** C, B, A, AA, EXTRA, JUMBO.

**Merma (solo reporte):** revoltura, totiado, sucio, yema.

## 2. Cómo funciona hoy ventas en AppSheet

| Tabla | Papel real |
|---|---|
| `VENDEDOR` | Cabecera de la venta: vendedor, placa, fecha, cliente, dirección, observación. El nombre confunde: no es el maestro de vendedores. |
| `AGG_VENTA` | Línea/agregado de venta por inventario: cantidades de C, B, A, AA, EXTRA, JUMBO, revoltura, totiado, sucio, yema. |
| `INVENTARIO_H` | Totales, descuentos y existencias por categoría. |
| `CLIENTE` | Nombre y contacto. |
| `PLACA_VEHICULOS` | Placas. |
| `MENU_VENDEDOR` | Galería/menú de rutas de vendedores. |

La acción **`Disparador de Actualización`** (INVENTARIO_H) recalcula así:

```text
total_c      = SUM(HUEVO_REAL_FISICO[c])     -- todas las filas históricas
descuento_c  = SUM(AGG_VENTA[c])            -- todas las filas históricas
existencia_c = total_c - descuento_c
```

### Problemas detectados

1. Los totales se suman **sobre todo el histórico**, no por inventario, fecha o
   lote.
2. **Jumbo** tiene un error: `existencia_jumbo = total_jumbo - existencia_jumbo`
   (debería restar `descuento_jumbo`).
3. No hay **estado de pedido** (borrador/confirmado/anulado); cada registro de
   `AGG_VENTA` descuenta de inmediato.
4. No se valida que haya existencia suficiente antes de vender.
5. No hay movimientos ni trazabilidad (kardex); solo un saldo recalculado.
6. No hay control de concurrencia: dos ventas simultáneas pueden sobregirar.
7. `VENDEDOR` mezcla cabecera de pedido con vendedor; no hay maestro real.
8. No se registra precio ni valor de la venta.

## 3. Modelo propuesto (PostgreSQL)

### Clasificación

- `clasificacion_registro` (cabecera diaria): fecha, lote, total máquina,
  total físico, diferencia, observaciones, firmas, estado, auditoría.
- `clasificacion_pre`, `clasificacion_post`, `clasificacion_total`,
  `clasificacion_fisico` (hijas, una a muchas).

Al confirmar un registro de clasificación se generan **entradas de inventario**
por categoría.

### Inventario

- `inventario_movimiento`:

| Campo | Uso |
|---|---|
| id | PK |
| fecha | fecha del movimiento |
| categoria | C, B, A, AA, EXTRA, JUMBO (solo vendibles) |
| cantidad | positiva (entrada) o negativa (salida) |
| tipo | `entrada_clasificacion`, `salida_venta`, `devolucion`, `ajuste` |
| origen_tipo / origen_id | pedido, clasificación o ajuste |
| lote_id | en entradas, para consultas y trazabilidad por lote |
| observacion | motivo |
| usuario_id, creado_en | auditoría |

> La **merma** (`revoltura`, `totiado`, `sucio`, `yema`) no genera movimientos de
> inventario; se guarda en las tablas de clasificación para los reportes por lote.

- `inventario_stock`: una fila por categoría vendible con la cantidad actual.
  Se mantiene en la misma transacción del movimiento (o se calcula por suma).

### Ventas

- `vendedores` (nombre, teléfono, activo).
- `clientes` (nombre, contacto, dirección).
- `vehiculos` (placa, vendedor asignado, activo).
- `pedidos` (cabecera): número, fecha, vendedor, cliente, vehículo, estado,
  observaciones, usuario.
- `pedido_detalle`: pedido, categoría, cantidad (sin precio por ahora).

### Flujo de descuento de inventario

1. El vendedor crea el pedido en **borrador** con sus líneas.
2. El **Líder Clasificación** confirma; en una sola transacción:
   - Bloquear las filas de stock (`SELECT … FOR UPDATE`).
   - Validar que exista cantidad suficiente por categoría.
   - Insertar movimientos de salida.
   - Actualizar `inventario_stock`.
   - Marcar el pedido como `confirmado` con usuario y fecha.
3. Si no hay existencia, se rechaza con el detalle de la categoría faltante.
4. **Anular** un pedido confirmado genera devoluciones y restaura el stock.
5. Los **ajustes** manuales solo los hace Superadmin y quedan auditados.

### Reglas

- El stock nunca puede quedar negativo.
- Toda salida debe tener un pedido confirmado como origen.
- Una entrada de clasificación no se elimina si ya generó movimientos.
- El pedido confirmado no se edita: se anula y se crea otro.

## 4. Pantallas funcionales (fase 1)

1. **Registro de clasificación**: cabecera + pestañas pre/post/total/físico.
2. **Inventario**: stock por categoría, kardex y ajustes.
3. **Catálogos**: vendedores, clientes y vehículos.
4. **Pedidos**: listado, formulario con líneas, confirmar/anular.
5. **Reportes**: ventas por vendedor/cliente/fecha y stock vs clasificación.

## 5. Interconexión

```text
Clasificación diaria
        │  (confirmar)
        ▼
Entradas de inventario ──► Stock por categoría
                                 ▲
                                 │ (confirmar pedido: salida)
                            Pedido / vendedor / cliente
```

- La clasificación **alimenta** el inventario.
- Los pedidos **descuentan** el inventario.
- Los reportes leen de movimientos y stock, no de sumas globales.

## 6. Fases

1. Funcional de clasificación (sin histórico).
2. Catálogos e inventario.
3. Pedidos y descuento transaccional.
4. Reportes y ajustes.
5. Migración del histórico (fase posterior).

## 7. Decisiones pendientes

1. **Módulo semanal:** ¿se retira (A) o queda como reporte automático de solo
   lectura (B)?
2. ¿Los pedidos los crea el vendedor con su propio usuario o los crea el
   **Líder Clasificación**?
3. ¿La entrada de inventario se genera automáticamente al confirmar la
   clasificación o requiere una aprobación?
4. ¿El rol **Líder Clasificación** también hace ajustes de inventario o solo
   confirma/anula pedidos?
5. ¿Los reportes por lote deben incluir ventas por lote o solo clasificación y
   merma?
6. ¿Se pueden editar o eliminar pedidos en borrador? (se asume que sí).
7. Si se anula una clasificación que ya generó entradas, ¿se revierte el
   inventario solo si el stock alcanza?
