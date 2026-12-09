# Diseño · Clasificación, inventario y ventas

Fecha: 2026-12-09
Base del análisis: app AppSheet **CONSOLIDADOCLASIFICACIÓN-4406838**
(ver `2026_12_09_levantamiento_clasificacion.md`).

## 1. Aclaración de la pregunta 3

Hay dos módulos con propósitos distintos:

- **Módulo semanal actual (Flask)**: una fila por lote y semana de producción
  (SV 18–110) con jumbo, extra, AA, A, B, C, pipo, sucio, totiado, yema,
  acumulados y porcentajes. Es un **resumen semanal**.
- **Registro de clasificación (AppSheet)**: una **cabecera diaria** por fecha y
  lote, con producción de máquina, conteo físico y tablas hijas de pre, post y
  total.

Las opciones son:

| Opción | Qué significa |
|---|---|
| **A. Reemplazar** | El registro diario pasa a ser la única captura. El semanal se calcula como reporte/agregación de los días. |
| **B. Alimentar** | Se sigue capturando el diario y el sistema actualiza automáticamente la tabla semanal. |
| **C. Convivir** | Se mantienen ambos con captura manual. |

**Recomendación:** A (una sola fuente de verdad) y, si se necesita la vista
semanal, generarla por consulta. La opción C duplica trabajo y abre la puerta a
diferencias entre módulos.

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
| categoria | C, B, A, AA, EXTRA, JUMBO, revoltura, totiado, sucio, yema |
| cantidad | positiva (entrada) o negativa (salida) |
| tipo | `entrada_clasificacion`, `salida_venta`, `devolucion`, `ajuste` |
| origen_tipo / origen_id | pedido, clasificación o ajuste |
| lote_id | opcional, para trazabilidad |
| observacion | motivo |
| usuario_id, creado_en | auditoría |

- `inventario_stock`: una fila por categoría con la cantidad actual.
  Se mantiene en la misma transacción del movimiento (o se calcula por suma).

### Ventas

- `vendedores` (nombre, teléfono, activo).
- `clientes` (nombre, contacto, dirección).
- `vehiculos` (placa, vendedor asignado, activo).
- `pedidos` (cabecera): número, fecha, vendedor, cliente, vehículo, estado,
  observaciones, usuario.
- `pedido_detalle`: pedido, categoría, cantidad, precio unitario (opcional).

### Flujo de descuento de inventario

1. El vendedor crea el pedido en **borrador** con sus líneas.
2. Al **confirmar**, en una sola transacción:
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

1. ¿El inventario se alimenta con el **total físico** o con el total producido
   por máquina?
2. ¿El inventario es **global por categoría** o se lleva por lote/fecha?
3. ¿Las categorías revoltura, totiado, sucio y yema son vendibles o merma?
4. ¿Las cantidades de venta son **huevos** o carros/cubetas?
5. ¿Se manejarán precios y totales de venta?
6. ¿Quién confirma y anula pedidos (rol)?
7. ¿El vendedor puede vender de varios lotes o siempre del inventario global?
