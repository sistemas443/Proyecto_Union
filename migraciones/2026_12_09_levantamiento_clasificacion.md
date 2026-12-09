# Levantamiento · Registro de clasificación (AppSheet)

Fecha: 2026-12-09
App: **CONSOLIDADOCLASIFICACIÓN-4406838**
appId: `c8a9a223-020f-49e8-8942-7b9b672674c1`
Origen: definición de la app (`/api/template/...`), no de la base (ver estado de conexión).

## 1. Estado de conexión

La app **no carga datos**: las 16 tablas responden con el mismo error de AppSheet:

> Data table '…' is not accessible due to: One more entries were not retrieved from the token store.

Tablas afectadas: `AGG_VENTA`, `INVENTARIO_H`, `MENU_TOTAL_FISICO`, `VENDEDOR`,
`PLACA_VEHICULOS`, `MENU_VENDEDOR`, `CLIENTE`, `CLASIFIACION_HUEVO`, `LOTES`,
`HUEVO_REAL_FISICO`, `MENU_POS_PRODUCCION`, `MENU_PRE_PRODUCCION`,
`POST_PRODUCCION`, `MENU_TOTAL_PRODUCIDO`, `TOTAL_PRODUCCION`, `PRE_PRODUCCION`.

Como fallan **todas** por igual, el problema es de la fuente de datos
(`database-2`), no de una tabla puntual:

1. Entrar a **Data → database-2** y reautenticar/editar la conexión.
2. Verificar que la base raíz tenga las tablas `public.*` y que el usuario
   tenga permisos de lectura/escritura.
3. Regenerar el esquema de las tablas.
4. Si persiste, quitar y volver a agregar la fuente conservando el mapeo.

Ninguna de estas tablas existe hoy en `data_vargas` del portal; la app apunta a
otra base.

## 2. Inventario

| Elemento | Cantidad |
|---|---|
| Tablas de datos | 16 (+ `_Per User Settings`) |
| Vistas/controles | 51 |
| Acciones | 65 |
| Slices | 0 |
| Formulario principal | `CLASIFIACION_HUEVO_Form` (pestañas) |

### Vistas de menú

- POS PRODUCCION
- TOTAL PRODUCIDO
- CLASIFICACIONES TOTALES (`CLASIFIACION_HUEVO`)
- PRE PRODUCCIÓN
- HUEVO REAL FISICO
- MENU VENDEDORES

### Tablas y origen

Todas en `database-2`, esquema `public`:

| Tabla AppSheet | Tabla física |
|---|---|
| CLASIFIACION_HUEVO | `public.clasificacion_huevo__clasificacion_huevo` |
| LOTES | `public.lotes__lotes` |
| HUEVO_REAL_FISICO | `public.huevo_real_fisico__huevo_real_fisico` |
| AGG_VENTA | `public.agg_venta__agg_venta` |
| VENDEDOR | `public.vendedor__vendedor` |
| MENU_VENDEDOR | `public.menu_vendedor__menu_vendedor` |
| INVENTARIO_H | `public.inventario_h__inventario_h` |
| PLACA_VEHICULOS | `public.placa_vehiculos__placa_vehiculos` |
| CLIENTE | `public.cliente__cliente` |
| MENU_POS_PRODUCCION | `public.menu_pos_produccion__menu_pos_produccion` |
| MENU_PRE_PRODUCCION | `public.menu_pre_produccion__menu_pre_produccion` |
| MENU_TOTAL_FISICO | `public.menu_total_fisico__menu_total_fisico` |
| MENU_TOTAL_PRODUCIDO | `public.menu_total_producido__menu_total_producido` |
| POST_PRODUCCION | `public.post_produccion__post_produccion` |
| PRE_PRODUCCION | `public.pre_produccion__pre_produccion` |
| TOTAL_PRODUCCION | `public.total_produccion__total_produccion` |

## 3. Módulo "Registro de clasificación"

Formulario: `CLASIFIACION_HUEVO_Form`, tabla `CLASIFIACION_HUEVO`, estilo
**pestañas**, hasta 5 filas anidadas por tabla hija, sin autoguardado.

### Cabecera (`CLASIFIACION_HUEVO`)

| Campo | Tipo | Regla |
|---|---|---|
| `id_huevo` | Texto | Llave |
| `fecha` | DateTime | Obligatoria, etiqueta |
| `id_lote` | Ref → `LOTES` | Obligatoria |
| `total_producido` | Number | `SUM(PRE_PRODUCCION.TOTAL) + SUM(TOTAL_PRODUCCION.TOTAL_PRODUCIDO)` |
| `total_huevo_fisico` | Number | `SUM(HUEVO_REAL_FISICO.Total_Real)` |
| `diferenciavsreal` | Number | `total_producido − total_huevo_fisico` |
| `observaciones` | Texto | — |
| `responsable` | Firma | — |
| `reviso` | Firma | — |

Hijas: `PRE_PRODUCCION`, `POST_PRODUCCION`, `TOTAL_PRODUCCION`,
`HUEVO_REAL_FISICO`.

### PRE / POST (`pre_produccion`, `post_produccion`)

Campos: `sucio`, `totiado`, `yema`, `cascara`, `total`.
Fórmula: `total = sucio + totiado + cascara + yema`.

### TOTAL (`total_produccion`)

Campos: `jumbo`, `extra`, `aa`, `a`, `b`, `c`, `total_producido`, foto, observaciones.
Fórmula: `total_producido = jumbo + extra + aa + a + b + c`.

### HUEVO REAL FÍSICO (`huevo_real_fisico`)

Captura por carros, pilas y cubetas, y calcula la cantidad real por categoría.
Constantes observadas: carro jumbo 3.360; carro 6.720; pila 7 × 30; cubeta 30;
sobrante jumbo 15. Fórmulas clave:

- `jumbo = n_c_j + n_c_jumbo + c_s_jumb + c_h_s_j`
- `extra = n_c_extra + n_p_extra + c_s_extra + c_h_s_extra`
- `aa = n_c_aa + n_p_aa + c_s_aa + c_h_s_aa`
- `a = n_c_a + n_p_a + c_s_a + c_h_s_a`
- `b = n_c_b + n_p_b + c_s_b + c_h_s_b`
- `c = n_c_c + n_p_c + c_s_c + c_h_s_c`
- `total_real = jumbo + extra + aa + b + c`  ← nota: la suma no incluye `a`

### Ventas (posible módulo aparte)

`AGG_VENTA`, `VENDEDOR`, `MENU_VENDEDOR`, `INVENTARIO_H`, `CLIENTE`,
`PLACA_VEHICULOS` parecen pertenecer a un módulo de **ventas/inventario**, no
al registro de clasificación. Confirmar si entra en el alcance.

`AGG_VENTA` calcula existencias desde `INVENTARIO_H` y deriva mes/año con
fórmulas de hoja de cálculo (`RC[-1]`, `RC[-2]`), frágiles fuera de AppSheet.

## 4. Relación con el módulo actual en Flask

La tabla existente `clasificacion_produccion` es semanal (18–110), con
`clas_jum`, `clas_extra`, `clas_aa`, `clas_a`, `clas_b`, `clas_c`,
`clas_pipo`, `clas_sucio`, `clas_totiao`, `clas_yema`, acumulados y
porcentajes. **No es el mismo modelo**: AppSheet registra una cabecera diaria
con pre/post/total/físico por lote.

Decisión pendiente: ¿el nuevo "Registro de clasificación" reemplaza al módulo
semanal, convive con él, o alimenta el semanal?

## 5. Propuesta de migración (borrador)

1. **Modelo**: crear tablas `clasificacion_registro` (cabecera), `clasificacion_pre`,
   `clasificacion_post`, `clasificacion_total`, `clasificacion_fisico`.
2. **Formulario**: replicar pestañas y filas anidadas, con cálculo automático de
   totales y diferencia.
3. **Reglas**: trasladar fórmulas a PostgreSQL (columnas generadas o triggers),
   incluida la validación de totales.
4. **Vistas**: listado por fecha/lote, detalle y edición.
5. **Datos**: migrar histórico desde la base raíz (cuando la conexión funcione).
6. **Permisos**: sólo Superadmin elimina; editores capturan.
7. **Offline** (si aplica): evaluar igual que necropsias.

## 6. Preguntas abiertas

1. ¿El alcance incluye ventas/inventario o sólo clasificación?
2. ¿Qué hacer con el módulo semanal actual?
3. ¿Qué base es la "raíz" y quién tiene las credenciales para reconectar AppSheet?
4. ¿Se requiere conservar firmas (responsable/reviso) y observaciones?
5. ¿La migración debe conservar el histórico completo o sólo el año en curso?
