# Levantamiento · Registro de clasificación (AppSheet)

Fecha: 2026-12-09
App: **CONSOLIDADOCLASIFICACIÓN-4406838**
appId: `c8a9a223-020f-49e8-8942-7b9b672674c1`
Origen: definición de la app (`/api/template/...`), no de la base (ver estado de conexión).

## 1. Estado de conexión

**Resuelto.** La app vuelve a cargar y leer datos. Fuente activa: `database-2`.
El preview funciona con la cuenta `clasificacion@avicolasanmartin.com`.

El error anterior (`One more entries were not retrieved from the token store`) era
del token de la fuente y afectaba a todas las tablas por igual.

> Aparte queda el error al **copiar una tabla a `database-3`**
> (`AuthTokenFramework.AuthTokenServiceException`): es del token de esa fuente
> nueva, no de la app. No bloquea la revisión ni la migración.

Ninguna de las tablas de la app existe hoy en `data_vargas` del portal; la app
apunta a otra base (la "raíz").

## 1.1 Revisión funcional (app en marcha)

La app abre en **CLASIFICACIONES TOTALES**: lista de tarjetas agrupada por lote,
con búsqueda, filtro, botón **Agregar** y por registro **IR A DETALLES** y
**ACTUALIZAR DATOS**.

Datos actuales: **4 registros** de clasificación, lotes `65-7` y `69-10`,
fechas de abril y mayo de 2026. Hay valores atípicos (`43.926.647`, `60.000`,
`50.000`), propios de datos de prueba o capturas incompletas.

El detalle muestra la cabecera y cuatro tablas hijas expandibles:

| Sección | Columnas visibles |
|---|---|
| Cabecera | FECHA · LOTE · TOTAL PRODUCIDO MAQUINA · TOTAL HUEVO EN FISICO · DIFERENCIA VS REAL |
| TOTAL HUEVO FISICO | lote, fecha y hora, carros/pilas/cubetas por categoría y totales por tipo |
| INGRESAR DATOS DE PRE-PRODUCCIÓN | lote, fecha y hora, SUCIO, TOTIADO, YEMA, CASCARA, TOTAL |
| INGRESAR DATOS DE POST-PRODUCCIÓN | lote, fecha y hora, OBSERVACIONES, SUCIO, TOTIADO, YEMA, CASCARA, TOTAL |
| INGRESAR TOTAL PRODUCIDO | lote, fecha y hora, JUMBO, EXTRA, AA, A, B, C, evidencia del panel, observaciones |

El formulario **Agregar** usa pestañas:
`REGISTRO PRINCIPAL · PRE PRODUCCIÓN · POST PRODUCCIÓN · TOTAL PRODUCIDO · TOTAL HUEVO FISICO`,
con navegación Anterior/Siguiente. Cada pestaña hija permite agregar filas
anidadas ("Nuevo") sin salir del formulario.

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

### Automatizaciones (acciones AppSheet)

La app mantiene los totales con acciones al guardar las tablas hijas:

- `Forzar Recálculo` (cabecera)
- `Actualizar Padre Action - 1` / `- 2`
- `Preproduccion_Update`, `Posproduccion_Update`,
  `Total_Produccion_Update`, `Huevo_Real_Update`
- `Preproduccion_true/false`, `Posproduccion_true/false`,
  `Total_Huevo_true`, `Huevo_real_Fisico_true`

En la migración esos cálculos deben vivir en el **servidor** (trigger o función
al guardar), no en acciones del cliente.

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
