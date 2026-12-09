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
6. El **vendedor** crea y edita sus pedidos con su propio usuario (rol Vendedor,
   por crear), y puede **consultar el stock** antes de pedir. El **Líder
   Clasificación** los confirma y anula.
7. La clasificación diaria requiere **aprobación del Líder Clasificación**
   antes de generar la entrada al inventario. El Líder **solo aprueba o
   rechaza**; no crea ni edita clasificaciones.
8. Los **ajustes de inventario** son exclusivos de **Superadmin**.
9. Los pedidos se pueden **editar**; solo **Superadmin** puede eliminarlos,
   incluso en borrador, para evitar descuadres de inventario.
10. Los reportes por lote incluyen solo **clasificación y merma** por ahora.
11. **Módulo semanal: opción C** (convivencia). Se mantiene la captura actual y
    la integración con los módulos existentes se parametriza después.
    Ver sección 1.2.
12. Toda anulación (clasificación o pedido) y todo ajuste de inventario debe
    llevar **motivo obligatorio** y quedar en auditoría.
13. La **semana de producción** se muestra en el registro diario y en los
    listados, además de la fecha.
14. La anulación de una clasificación con stock insuficiente se **bloquea**; el
    Superadmin ajusta y luego anula (opción A + D de la sección 1.3).

**Categorías de inventario (vendibles):** C, B, A, AA, EXTRA, JUMBO.

**Merma (solo reporte):** revoltura, totiado, sucio, yema.

### 1.2 Integración con los módulos existentes (opción C)

Los módulos actuales leen de `clasificacion_produccion` (semanal):

- pantalla **Clasificación producción**;
- **Consolidados**: acumulados clasificadora, rotura de huevo, gráficos;
- reportes de **lotes**.

Para que la convivencia no rompa nada, el módulo diario se construye aparte y
se define desde ahora el **contrato de datos** para la futura integración:

| Pieza | Uso |
|---|---|
| `clasificacion_registro` + hijas | Captura diaria y aprobación |
| `sem_prod` calculado | Misma semana de producción de `bd_vargas` |
| Categorías homologadas | C, B, A, AA, EXTRA, JUMBO (+ merma) |
| `configuracion_clasificacion.fuente_semanal` | `manual` (hoy) / `diaria` / `hibrida` por lote o global |
| `vw_clasificacion_semanal` | Vista que, según el parámetro, lee del semanal manual o agrega el diario |

**Cómo viajaría la información después:**

1. Se aprueba una clasificación diaria.
2. Un proceso de integración agrupa los días por **lote + semana**.
3. Escribe/actualiza `clasificacion_produccion` o la vista semanal, según el
   parámetro.
4. Los módulos existentes siguen leyendo la misma tabla/vista: no se toca su
   código.
5. Mientras esté en `manual`, el diario **no** escribe el semanal.
6. Se agrega una **pantalla de conciliación** que compara diario vs semanal por
   lote y semana y muestra diferencias; así se detecta la divergencia mientras
   conviven.

**Importante:** como ambos se capturan a mano, el mismo período puede existir
dos veces con valores distintos. La conciliación y el parámetro de fuente son
obligatorios antes de activar la integración automática.

#### ¿Qué es la conciliación?

Es una pantalla de control que compara, para un mismo **lote y semana de
producción**, lo que dice el módulo semanal contra la suma de los registros
diarios aprobados. No modifica datos: solo muestra diferencias para detectar
errores mientras los dos módulos conviven.

Ejemplo, lote 72-11, semana 45:

| Categoría | Semanal (manual) | Diario (suma aprobada) | Diferencia |
|---|---|---|---|
| Jumbo | 5.000 | 4.800 | −200 |
| Extra | 8.000 | 8.000 | 0 |
| AA | 12.000 | 12.000 | 0 |
| A | 20.000 | 20.000 | 0 |
| B | 15.000 | 14.900 | −100 |
| C | 10.000 | 10.000 | 0 |
| Merma | 1.200 | 1.200 | 0 |

Con eso se ve de inmediato que faltan 200 jumbo y 100 B en el diario (o que el
semanal está inflado).

La pantalla tendría:

- Filtros por lote, semana, rango de fechas y estado.
- Columnas: semanal, diario, diferencia y % de diferencia por categoría.
- Estado: **Cuadra** (diferencia 0) o **Revisar**.
- Detalle expandible con los registros diarios de esa semana.
- Botón para marcar “revisado” con observación (queda auditado).

Se usa desde el inicio de la convivencia y es la herramienta para decidir cuándo
cambiar la fuente semanal de `manual` a `diaria`.

### 1.3 Anulación de una clasificación ya aprobada

Si una clasificación aprobada ya generó una entrada de inventario y luego se
anula, no se borra el movimiento: se registra una **reversión**.

Ejemplo: entran 10.000 huevos C, se venden 8.000 y quedan 2.000. Anular la
entrada de 10.000 dejaría el stock en −8.000, lo cual no es válido.

Opciones:

| Opción | Comportamiento |
|---|---|
| **A. Bloquear** | Solo se anula si el stock actual alcanza para revertir la entrada completa. |
| **B. Permitir negativo** | Se revierte y el stock queda negativo (no recomendado). |
| **C. Reversión parcial** | Se revierte lo disponible y queda un pendiente por ajustar. |
| **D. Superadmin** | Se bloquea al Líder; Superadmin ajusta primero y luego anula. |

**Decidido:** A + D. El Líder solo puede anular si hay stock suficiente; si no,
Superadmin hace el ajuste y después la anulación. Siempre con movimiento de
reversión, motivo obligatorio y auditoría.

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

### Flujo de clasificación y aprobación

1. Se captura la clasificación diaria (cabecera + pre/post/total/físico).
2. Queda en estado **borrador**.
3. El **Líder Clasificación** revisa y **aprueba**.
4. Al aprobar, en una transacción se crean las entradas de inventario con el
   **total físico** de C, B, A, AA, EXTRA y JUMBO, guardando `lote_id` y fecha.
5. La merma no genera movimientos; solo queda para los reportes del lote.
6. Si se rechaza, vuelve a borrador con la observación del Líder.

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

1. **Registro de clasificación**: cabecera + pestañas pre/post/total/físico,
   guardado en borrador y envío a aprobación.
2. **Bandeja de aprobación**: el Líder Clasificación revisa, aprueba o rechaza.
3. **Inventario**: stock global por categoría, kardex y ajustes (Superadmin).
4. **Catálogos**: vendedores, clientes y vehículos.
5. **Pedidos**: el vendedor crea/edita y consulta el stock; el Líder
   confirma/anula; Superadmin elimina.
6. **Reportes**: clasificación y merma por lote, ventas por vendedor/cliente y
   conciliación diario vs semanal.
7. **Conciliación semanal** (opción C): compara el diario con
   `clasificacion_produccion` por lote y semana.

## 5. Interconexión

```text
Clasificación diaria (borrador)
        │  (aprueba Líder Clasificación)
        ▼
Entradas de inventario ──► Stock global por categoría
                                 ▲
                                 │ (confirma pedido: salida)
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

1. **Tolerancia de la conciliación:** ¿debe cuadrar exacto (diferencia 0) o se
   acepta un margen (por ejemplo, menos del 1 %)?
2. ¿Quién puede ver y marcar como “revisada” la conciliación: Líder, Superadmin
   o ambos?
3. ¿En qué momento se cambia `fuente_semanal` de `manual` a `diaria`/`híbrida`?
4. ¿El vendedor ve **cantidades exactas** de stock o solo si hay disponibilidad
   por categoría?
5. Si Superadmin **elimina** un pedido confirmado, ¿se revierte el inventario
   automáticamente o se exige anular primero?
6. ¿La **semana de producción** se calcula automáticamente desde la fecha y
   `bd_vargas`, o se selecciona a mano?
7. ¿El rechazo del Líder exige observación obligatoria?
