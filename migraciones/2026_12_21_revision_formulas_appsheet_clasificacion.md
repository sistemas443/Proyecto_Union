# Revisión de fórmulas en AppSheet · Clasificación de huevo (Etapa 1)

Fecha: 2026-12-21
App revisada: **CONSOLIDADO CLASIFICACIÓN** (`CONSOLIDADOCLASIFICACIÓN-4406838`)
appId: `c8a9a223-020f-49e8-8942-7b9b672674c1`
Fuente: `database-2`
Modo: solo lectura desde el editor de AppSheet (Data → tablas y columnas).

Tablas del módulo: `CLASIFIACION_HUEVO`, `PRE_PRODUCCION`, `POST_PRODUCCION`,
`TOTAL_PRODUCCION`, `HUEVO_REAL_FISICO`, `LOTES`, `INVENTARIO_H`, `AGG_VENTA`,
`VENDEDOR`, `CLIENTE`, `PLACA_VEHICULOS`, `MENU_*`. Además hay 8 bots/automatizaciones.

## 1. Relaciones entre tablas (como está hoy en AppSheet)

- **CLASIFIACION_HUEVO** = Registro principal. PK `id_huevo` (UNIQUEID()).
- Cada tabla hija guarda una referencia (Ref) al registro principal:
  - `PRE_PRODUCCION.rela_pre_p` → `CLASIFIACION_HUEVO.id_huevo` (part-of)
  - `POST_PRODUCCION.rela_post_p` → `CLASIFIACION_HUEVO.id_huevo` (part-of)
  - `TOTAL_PRODUCCION.rela_total_p` → `CLASIFIACION_HUEVO.id_huevo` (part-of)
  - `HUEVO_REAL_FISICO.rela_fisico` → `CLASIFIACION_HUEVO.id_huevo` (part-of)
- El registro principal tiene columnas inversas:
  - `rela_pre`, `rela_post`, `rela_h_total` = `[ID_HUEVO]`
  - `Related ...` = `REF_ROWS(...)`.
- En las hijas, el **Lote** se inicializa desde el padre:
  - `PRE_PRODUCCION.lote`: `INITIAL: [RELA_PRE_P].[lote]` (Ref a LOTES)
  - `POST_PRODUCCION.lote`: `INITIAL: [RELA_POST_P].[lote]` (Ref a LOTES)
  - `TOTAL_PRODUCCION.lote`: `INITIAL: [RELA_TOTAL_P].[lote]` (Texto, no Ref)
  - `HUEVO_REAL_FISICO.lote`: `INITIAL: [RELA_Fisico].[lote]` (Ref a LOTES)
- `fecha_hora` en las 4 hijas: `INITIAL: NOW()`.
- En el Registro principal:
  - `id_lote` es Ref a `LOTES.id_lotes`, requerido.
  - `lote` (texto) = `[ID_LOTE].[LOTES]`.
  - `fecha` = `INITIAL: NOW()`, requerido.
  - `LOTES` solo tiene `id_lotes` y `lotes` (texto).

### Bots actuales (resumen)

- Al crear/actualizar `CLASIFIACION_HUEVO`, 4 bots revisan si existe el hijo
  correspondiente (`COUNT(SELECT(...)) > 0`); si no existe, lo crean con la
  referencia al padre (`Add record to`) y si existe actualizan `lote` y
  `fecha_hora` desde la referencia.
- Al actualizar `PRE_PRODUCCION`, `POST_PRODUCCION` o `TOTAL_PRODUCCION`, un bot
  ejecuta `Forzar Recálculo` sobre el padre (actualiza `update_tick = NOW()`).
- Al registrar `HUEVO_REAL_FISICO`, un bot ejecuta `Disparador de Actualización`
  sobre `INVENTARIO_H` (totales, descuentos y existencias).

## 2. Fórmulas exactas

### 2.1 Registro principal · `CLASIFIACION_HUEVO`

| Columna interna | Etiqueta | Fórmula / configuración |
|---|---|---|
| `fecha` | FECHA | `INITIAL: NOW()` · requerido |
| `id_lote` | LOTE | Ref → `LOTES.id_lotes` · requerido |
| `lote` | — | `=[ID_LOTE].[LOTES]` (oculta) |
| `total_producido` | TOTAL PRODUCIDO MAQUINA | `=SUM([Related PRE_PRODUCCIONs][TOTAL]) + SUM([Related TOTAL_PRODUCCIONs][TOTAL_PRODUCIDO])` |
| `total_huevo_fisico` | TOTAL HUEVO EN FISICO | `=SUM([Related HUEVO_REAL_FISICOs][Total_Real])` |
| `diferenciavsreal` | DIFERENCIA VS REAL | `=IF(ISNOTBLANK([total_producido]), [total_producido], 0) - IF(ISNOTBLANK([total_huevo_fisico]), [total_huevo_fisico], 0)` |
| `observaciones` | OBSERVACIÓNES | Texto |
| `responsable` | RESPONSABLE | Signature |
| `reviso` | REVISO | Signature |

> **Hallazgo 1:** `total_producido` suma el total de **Pre producción** + el total
> de **Reporte máquina** (`TOTAL_PRODUCCION`), aunque la etiqueta diga
> "TOTAL PRODUCIDO MAQUINA".
>
> **Hallazgo 2:** `diferenciavsreal` = **total producido − total huevo físico**
> (no al revés).

### 2.2 Pre producción · `PRE_PRODUCCION`

| Columna interna | Etiqueta | Fórmula / configuración |
|---|---|---|
| `fecha_hora` | FECHA Y HORA | `INITIAL: NOW()` |
| `lote` | LOTE | Ref a LOTES · `INITIAL: [RELA_PRE_P].[lote]` |
| `sucio` | SUCIO | Número (manual) |
| `totiado` | TOTIADO | Número (manual) |
| `yema` | YEMA | Número (manual) |
| `cascara` | CASCARA | Número (manual) |
| `total` | TOTAL | `=[SUCIO]+[TOTIADO]+[CASCARA]+[YEMA]` |
| `observaciones` | OBSERVACIÓNES | Texto (label de la tabla) |

### 2.3 Post producción · `POST_PRODUCCION`

Idéntico a Pre producción:

- `lote` `INITIAL: [RELA_POST_P].[lote]`
- `total`: `=[SUCIO]+[TOTIADO]+[CASCARA]+[YEMA]`
- `fecha_hora`: `INITIAL: NOW()`

### 2.4 Reporte máquina · `TOTAL_PRODUCCION`

| Columna interna | Etiqueta | Fórmula / configuración |
|---|---|---|
| `fecha_hora` | FECHA Y HORA | `INITIAL: NOW()` |
| `lote` | LOTE | `INITIAL: [RELA_TOTAL_P].[lote]` (tipo Texto) |
| `jumbo` | JUMBO | Número (manual) |
| `extra` | EXTRA | Número (manual) |
| `aa` | AA | Número (manual) |
| `a` | A | Número (manual) |
| `b` | B | Número (manual) |
| `c` | C | Número (manual) |
| `total_producido` | TOTAL PRODUCIDO | `=[JUMBO]+[EXTRA]+[AA]+[A]+[B]+[C]` |
| `foto_panel` | EVIDENCIA DEL PANEL DE LA MAQUINA | Imagen |
| `observaciones` | OBSERVACIÓNES | Texto (label) |

### 2.5 Total huevo físico · `HUEVO_REAL_FISICO`

Campos que **digita** el operador por categoría: cantidad de carros, pilas
sobrantes, cubetas sobrantes de huevo y cantidad de huevo sobrante. Los demás
son fórmula.

#### Jumbo

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_jum` | CANTIDAD DE CARROS JUMBO | manual |
| `n_c_j` | CANTIDA DE HUEVOS POR CARRO (JUMBO) | `=[N_Carros_Jum]*3360` |
| `pila_sobrante_jum` | PILAS SOBRANTES (JUMBO) | manual |
| `n_c_jumbo` | CANTIDAD DE HUEVOS POR PILA (JUMBO) | `=([Pila_Sobrante_Jum]*7)*15` (×105) |
| `cubetas_sobrante_jum` | CUBETAS SOBRANTES DE HUEVO (JUMBO) | manual |
| `c_s_jumb` | CANTIDAD DE HUEVOS POR CUBETA (JUMBO) | `=[Cubetas_Sobrante_Jum]*15` |
| `c_h_s_j` | CANTIDAD DE HUEVO SOBRANTE JUMBO | manual |
| `jumbo` | TOTAL HUEVOS TIPO JUMBO | `=[N_C_J]+[N_C_JUMBO]+[C_S_JUMB]+[c_h_s_j]` |

#### Extra

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_ext` | CANTIDAD DE CARROS EXTRA | manual |
| `n_c_extra` | CANTIDAD DE HUEVOS POR CARRO (EXTRA) | `=[N_Carros_Ext]*6720` |
| `pila_sobrante_ext` | PILAS SOBRANTES (EXTRA) | manual |
| `n_p_extra` | CANTIDAD DE HUEVOS POR PILA (EXTRA) | `=([pila_sobrante_ext]*7)*30` (×210) |
| `cubetas_sobrante_extra` | CUBETAS SOBRANTES DE HUEVO (EXTRA) | manual |
| `c_s_extra` | CANTIDAD DE HUEVOS POR CUBETA (EXTRA) | `=[cubetas_sobrante_extra]*30` |
| `c_h_s_extra` | CANTIDAD DE HUEVO SOBRANTE EXTRA | manual |
| `extra` | TOTAL HUEVOS TIPO EXTRA | `=[n_c_extra]+[n_p_extra]+[c_s_extra]+[c_h_s_extra]` |

#### AA

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_aa` | CANTIDAD DE CARROS AA | manual |
| `n_c_aa` | CANTIDAD DE HUEVOS POR CARRO (AA) | `=[N_Carros_AA]*6720` |
| `pila_sobrante_aa` | PILAS SOBRANTES (AA) | manual |
| `n_p_aa` | CANTIDAD DE HUEVOS POR PILA (AA) | `=([Pila_Sobrante_AA]*7)*30` (×210) |
| `cubetas_sobrante_aa` | CUBETAS SOBRANTES DE HUEVO (AA) | manual |
| `c_s_aa` | CANTIDAD DE HUEVO POR CUBETA (AA) | `=[Cubetas_Sobrante_AA]*30` |
| `c_h_s_aa` | CANTIDAD DE HUEVO SOBRANTE AA | manual |
| `aa` | TOTAL HUEVOS TIPO AA | `=[N_C_AA]+[N_P_AA]+[C_S_AA]+[c_h_s_aa]` |

#### A

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_a` | CANTIDAD DE CARROS A | manual |
| `n_c_a` | CANTIDA DE HUEVOS POR CARRO (A) | `=[N_Carros_A]*6720` |
| `pila_sobrante_a` | PILAS SOBRANTES (A) | manual |
| `n_p_a` | CANTIDAD DE HUEVOS POR PILA (A) | `=([Pila_Sobrante_A]*7)*30` (×210) |
| `cubetas_sobrantes_a` | CUBETAS SOBRANTES DE HUEVO (A) | manual |
| `c_s_a` | CANTIDAD DE HUEVOS POR CUBETA (A) | `=[cubetas_sobrantes_a]*30` |
| `c_h_s_a` | CANTIDAD DE HUEVO SOBRANTE A | manual |
| `a` | TOTAL HUEVOS TIPO A | `=[N_C_A]+[N_P_A]+[C_S_A]+[c_h_s_a]` |

#### B

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_b` | CANTIDAD DE CARROS B | manual |
| `n_c_b` | CANTIDAD DE HUEVOS POR CARRO (B) | `=[N_Carros_B]*6720` |
| `pila_sobrante_b` | PILAS SOBRANTES (B) | manual |
| `n_p_b` | CANTIDAD DE HUEVOS POR PILA (B) | `=([Pila_Sobrante_B]*7)*30` (×210) |
| `cubetas_sobrante_b` | CUBETAS SOBRANTES DE HUEVO (B) | manual |
| `c_s_b` | CANTIDAD DE HUEVO POR CUBETA (B) | `=[cubetas_sobrante_b]*30` |
| `c_h_s_b` | CANTIDAD DE HUEVO SOBRANTE B | manual |
| `b` | TOTAL HUEVOS TIPO B | `=[N_C_B]+[N_P_B]+[C_S_B]+[c_h_s_b]` |

#### C

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `n_carros_c` | CANTIDAD DE CARROS C | manual |
| `n_c_c` | CANTIDAD DE HUEVOS POR CARRO (C) | `=[N_Carros_C]*6720` |
| `pila_sobrante_c` | PILAS SOBRANTES (C) | manual |
| `n_p_c` | CANTIDAD DE HUEVOS POR PILA (C) | `=([Pila_Sobrante_C]*7)*30` (×210) |
| `cubetas_sobrante_c` | CUBETAS SOBRANTES DE HUEVO (C) | manual |
| `c_s_c` | CANTIDAD DE HUEVO POR CUBETA (C) | `=[Cubetas_Sobrante_C]*30` |
| `c_h_s_c` | CANTIDAD DE HUEVO SOBRANTE C | manual |
| `c` | TOTAL HUEVOS TIPO C | `=[n_c_c]+[n_p_c]+[c_s_c]+[c_h_s_c]` |

#### Totales generales del físico

| Columna interna | Etiqueta | Fórmula |
|---|---|---|
| `total_real` | TOTAL HUEVO PRODUCIDO | `=[Jumbo]+[Extra]+[AA]+[B]+[C]` en AppSheet → **corregida a `+[A]`** (decisión 2026-12-21) |

> **Hallazgo 3:** `total_real` en AppSheet **no incluye `[A]`**. Por eso el
> "TOTAL HUEVO EN FISICO" del Registro principal tampoco sumaba la categoría A.
> **Decisión:** corregir la fórmula para sumar también el huevo tipo A:
> `=[Jumbo]+[Extra]+[AA]+[A]+[B]+[C]`.

#### Resumen de factores hallados

| Tipo | Huevos por carro | Huevos por pila | Huevos por cubeta |
|---|---|---|---|
| Jumbo | 3.360 | 105 (7×15) | 15 |
| Extra, AA, A, B, C | 6.720 | 210 (7×30) | 30 |

El operador solo digita carros, pilas sobrantes, cubetas sobrantes y huevo
sobrante; los "huevos por carro/pila/cubeta" son campos calculados (no
editables).

## 3. Inventario (etapa posterior)

El bot `Disparador de Actualización` sobre `INVENTARIO_H` asigna:

```text
total_c        = SUM(HUEVO_REAL_FISICO[c])
descuento_c    = SUM(AGG_VENTA[c])
existencia_c   = [total_c] - [descuento_c]
... (igual para b, a, aa, extra)
total_jumbo    = SUM(HUEVO_REAL_FISICO[jumbo])
descuento_jumbo= SUM(AGG_VENTA[jumbo])
existencia_jumbo = [total_jumbo] - [existencia_jumbo]   ← error detectado
```

- Suma sobre todo el histórico, sin filtrar por fecha/lote.
- Jumbo resta `existencia_jumbo` en vez de `descuento_jumbo`.

## 4. Decisiones tomadas (2026-12-21)

1. **`total_real`:** se corrige para incluir `[A]`:
   `=[Jumbo]+[Extra]+[AA]+[A]+[B]+[C]`.
2. **`total_producido`:** se mantiene igual que en AppSheet:
   `SUM(Pre producción[TOTAL]) + SUM(Total producido del Reporte máquina)`.
3. **Diferencia vs real:** se mantiene
   `total_producido − total_huevo_fisico`. Con los datos demo:
   `21.300 − 21.000 = +300` (corresponde al total de Pre producción).

## 5. Puntos por definir antes de implementar

1. **`TOTAL_PRODUCCION.lote`** es Texto mientras en las demás es Ref a LOTES;
   unificar en el nuevo modelo.
2. **Lote en Flask:** el desplegable debe alimentarse del mismo origen que el
   módulo de Producción (por confirmar tabla/consulta exacta en el código Flask).
3. **Fórmulas en el mockup:** actualizadas con las fórmulas exactas y con la
   corrección de `total_real` (incluye A).
