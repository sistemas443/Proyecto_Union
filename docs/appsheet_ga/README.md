# AppSheet · Gestión Ambiental (ingeniería inversa)

Especificación extraída del **editor de AppSheet** el 7 de diciembre de 2026, desde la
cuenta `gestionambiental@avicolasanmartin.com`. Se obtuvo del propio editor
(`/api/template/{appId}/`), que entrega la definición completa de la app: tablas,
columnas, tipos, obligatorios, expresiones y vistas de formulario.

- `lourdes.md` — app `GestiónAmbientalLourdes-1001996095`
  (`e4094b06-8a2b-4974-90ed-3098bd23649d`), versión 1.000869.
- `vargas.md` — app `GestionAmbientalVargas-1001996095`
  (`625143f1-3c36-483f-8406-075f2cb1209c`), versión 1.000730.

Los JSON crudos (201 KB y 303 KB) quedaron en `respaldos/appsheet_ga/{sede}/esquema.json`,
que está fuera de git. Ambas apps están en estado **Development** y su fuente de datos
son **Google Sheets**; `master_ga` es la copia que consultan los indicadores.

## Mapa de captura

| Opción | Lourdes (tabla / columnas / campos del form) | Vargas (tabla / columnas / campos del form) |
|---|---|---|
| Consumo de agua | `Consumo_agua_lourdes` · 30 · 17 | `consumo_agua` · 20 · 19 |
| Análisis de laboratorio agua | `Analisis_agua_laboratorio_lourdes` · 80 · 23 | `analisis_agua_laboratorio` · 167 · 61 |
| Mediciones in situ | `mediciones_in_situ_agua` · 24 · 22 | `mediciones_in_situ_agua` · 38 · 35 |
| Análisis aguas residuales | `analisis_agua_residual_lourdes` · 38 · 35 | `analisis_agua_residual` · 38 · 25 |
| Análisis de laboratorio de abono | `Analisis_pollinaza_laboratorio` · 52 · 42 | `analisis_laboratorio_abono` · 53 · 46 |
| Residuos sólidos | `Residuos_solidos` · 23 · 23 | `Residuos_solidos` · 26 · 26 |
| Consumo de combustible | `Consu_combustible` · 21 · 15 | `Consumo_combustible` · 14 · 13 |
| Trazabilidad / parámetros de pollinaza | `Parametros_Pollinaza` · 22 · 22 | `Parametros_gallinaza` · 24 · 24 |

Total: **719 columnas** definidas entre las dos apps (incluye columnas de sistema y virtuales).

## Observaciones

- Todas las tablas de captura comparten campos de control: `Fecha`, `Firma` y
  `Observacion`; las de laboratorio agregan `Fecha Informe` y un bloque amplio de
  parámetros fisicoquímicos y microbiológicos.
- Hay columnas **virtuales** (fórmulas, promedios, indicadores) que no se guardan y
  deben recalcularse en la implementación web.
- Hay columnas calculadas a partir de lecturas de contadores (consumos por diferencia);
  en AppSheet son fórmulas, no entradas del usuario.
- La tabla de laboratorio de agua de Vargas tiene **167 columnas**; conviene dividirla
  por grupos (fisicoquímico, metales, microbiológico) en el formulario web.
- Las claves son texto con `UNIQUEID()` en varias tablas; en PostgreSQL conviene
  mantener el ID de AppSheet para trazabilidad durante la migración.

## Comparación con master_ga

Con el túnel activo se comparó el esquema real (`docs/appsheet_ga/comparacion.md` y
`formularios_vs_bd.md`):

- Las **18 tablas de captura** existen en `master_ga` con datos, con correspondencia 1:1:
  - Lourdes: `lourdes_consumo_agua`, `lourdes_analisis_agua_laboratorio`,
    `lourdes_mediciones_in_situ_agua`, `lourdes_analisis_agua_residual`,
    `lourdes_analisis_pollinaza_laboratorio`, `lourdes_residuos_solidos`,
    `lourdes_consu_combustible`, `lourdes_parametros_pollinaza`.
  - Vargas: `vargas_consumo_agua`, `vargas_analisis_agua_laboratorio`,
    `vargas_mediciones_in_situ_agua`, `vargas_analisis_agua_residual`,
    `vargas_analisis_laboratorio_abono`, `vargas_residuos_solidos`,
    `vargas_consumo_combustible`, `vargas_parametros_gallinaza`, `vargas_galpones`,
    `vargas_inicio`.
- Filas: consumo de agua 2.136 (Lourdes) y 2.190 (Vargas); in situ 3.574; residuos
  1.795; combustible 3.573; laboratorio de agua 74 (Lourdes) y 113 columnas con datos
  en Vargas.
- De **679 columnas reales** de AppSheet, 83 no tienen equivalente exacto (casi todas
  calculadas o con otro nombre) y hay 20 columnas propias de la base (IDs y derivadas).
- A nivel de **formulario**, los campos de entrada están mapeados; solo quedan 3
  nombres/unidades por conciliar: `Cloro (Gr)`, `Peróxido (gr)` y `SALIDA (bultos)`.
- Las tablas anchas de laboratorio guardan `_simbolo` y `_valor_numerico`; AppSheet
  usa `Simbolo<>` y `-Valor Numerico`.

Conclusión: **las tablas y los campos ya existen** en `master_ga`; no hay que crearlos.

## Fórmulas de consumo del histórico

Al comparar la tabla histórica con AppSheet se encontró que **no todas las columnas
de consumo usan la misma diferencia**:

| Contador | Fórmula observada | Comprobación (Vargas, 3/11/2026) |
|---|---|---|
| Aves | lectura del día siguiente − lectura actual (`LEAD`) | 103.093,9372 − 103.021,5688 = **72,3684** ✓ |
| Mortalidad | lectura actual − lectura anterior (`LAG`) | 43.696,5470 − 43.691,7730 = **4,7740** ✓ |
| Doméstico / oficinas | lectura actual − lectura anterior (`LAG`) | 6.745,9692 − 6.738,2599 = **7,7093** ✓ |
| Lavandería | lectura actual − lectura anterior (`LAG`) | 5.095,4806 − 5.092,5679 = **2,9127** (4/11) ✓ |
| Lourdes (PTAP, galpones, lavandería) | lectura actual − lectura anterior (`LAG`) | el `consumo_litro_salida_ptap` guardado coincide con `(lectura − anterior) × 1000` ✓ |

En `models/gestion_ambiental/captura.py` esto se representa con `'dir': 'siguiente'`
solo en las columnas de aves; el resto usa la lectura anterior por defecto.

Consecuencia: el consumo de aves del último día capturado queda vacío hasta que
exista la lectura del día siguiente. En `master_ga` las lecturas de Vargas llegan
hasta el 9/11/2026, por eso ese día aún no muestra consumo de aves.

## Firmas históricas

`master_ga` guarda en `firma` solo la ruta del archivo (por ejemplo
`consumo_agua_Images/Consumo_agua_vargas-872.Firma.175647.png`), no la imagen.
Para mostrarlas en el histórico se extrajeron las URLs firmadas desde la caché
local de cada app de AppSheet y se descargaron las imágenes a:

```
static/uploads/ga/firmas/appsheet/lourdes/<archivo>.png
static/uploads/ga/firmas/appsheet/vargas/<archivo>.png
```

Son 1.011 firmas distintas de Lourdes y 644 de Vargas (1.704 archivos, ~7 MB).
El histórico resuelve cada ruta contra esa carpeta y muestra la miniatura; si
alguna firma no está descargada, deja la etiqueta "AppSheet". Las firmas nuevas
capturadas desde la web siguen guardándose en `static/uploads/ga/firmas/*.png`
y no se versionan (ver `.gitignore`).

## Siguiente paso

1. Confirmar si la captura escribe directamente en `master_ga` (permisos de escritura)
   o en un esquema `ga_captura` en `data_vargas`.
2. Implementar los formularios por fases, empezando por Consumo de agua (el más simple)
   y continuando con mediciones in situ y residuos.
3. Conciliar los 3 nombres/unidades pendientes antes de habilitar esos campos.
