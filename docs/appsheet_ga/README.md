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

## Siguiente paso

1. Confirmar el destino de escritura: `master_ga` (hoy tratada como solo lectura) o un
   esquema nuevo `ga_captura` en `data_vargas`.
2. Diseñar las tablas de captura a partir de `lourdes.md` y `vargas.md`, separando
   columnas reales de virtuales.
3. Implementar los formularios por fases, empezando por Consumo de agua (el más simple)
   y continuando con mediciones in situ y residuos.

`master_ga` no fue accesible durante la extracción (el túnel `127.0.0.1:5432` estaba
caído), así que aún no se comparó el esquema real de la base con estas tablas.
