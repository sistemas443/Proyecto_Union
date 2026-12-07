# Comparación AppSheet ↔ master_ga

Tablas de captura de AppSheet contra su tabla equivalente en `master_ga`, comparando columnas reales por nombre normalizado y variantes.

## Lourdes

| Tabla AppSheet | Tabla master_ga | Filas | Columnas app | En BD | Sin BD | Extras BD |
|---|---|---:|---:|---:|---:|---:|
| `Consumo_agua_lourdes` | `lourdes_consumo_agua` | 2136 | 30 | 16 | 14 | 1 |
| `Analisis_agua_laboratorio_lourdes` | `lourdes_analisis_agua_laboratorio` | 74 | 80 | 79 | 1 | 0 |
| `mediciones_in_situ_agua` | `lourdes_mediciones_in_situ_agua` | 3574 | 24 | 20 | 4 | 3 |
| `analisis_agua_residual_lourdes` | `lourdes_analisis_agua_residual` | 1 | 38 | 35 | 3 | 1 |
| `Analisis_pollinaza_laboratorio` | `lourdes_analisis_pollinaza_laboratorio` | 11 | 52 | 51 | 1 | 0 |
| `Residuos_solidos` | `lourdes_residuos_solidos` | 1795 | 23 | 21 | 2 | 1 |
| `Consu_combustible` | `lourdes_consu_combustible` | 3573 | 21 | 14 | 7 | 1 |
| `Parametros_Pollinaza` | `lourdes_parametros_pollinaza` | 489 | 22 | 13 | 9 | 4 |

### `Consumo_agua_lourdes` → `lourdes_consumo_agua`

- `_RowNumber` (Number)
- `ID_Consumos_Agua` (Text)
- `Consumo m3 salida ptap` (Decimal)
- `Consumo_Total_ganado` (Number)
- `Consumo m3 galpon 1` (Decimal)
- `Consumo litro galpon 1` (Decimal)
- `Consumo m3 galpon 2` (Decimal)
- `Consumo litro galpon 2` (Decimal)
- `Consumo m3 lavanderia` (Decimal)
- `Consumo litro lavanderia` (Decimal)
- `Ind consumo agua` (Decimal)
- `Ind consumo agua gremio` (Decimal)
- `CONSUMO_Galpones` (Number)
- `consumo_Ave_Dia` (Text)

### `Analisis_agua_laboratorio_lourdes` → `lourdes_analisis_agua_laboratorio`

- `_RowNumber` (Number)

### `mediciones_in_situ_agua` → `lourdes_mediciones_in_situ_agua`

- `_RowNumber` (Number)
- `Mediciones in situ agua id` (Text)
- `Cloro (Gr)` (Decimal)
- `Peróxido (gr)` (Decimal)

### `analisis_agua_residual_lourdes` → `lourdes_analisis_agua_residual`

- `_RowNumber` (Number)
- `Analisis_agua_id` (Text)
- `Sólidos suspendidos totales` (Text)

### `Analisis_pollinaza_laboratorio` → `lourdes_analisis_pollinaza_laboratorio`

- `_RowNumber` (Number)

### `Residuos_solidos` → `lourdes_residuos_solidos`

- `_RowNumber` (Number)
- `Residuos solidos id` (Text)

### `Consu_combustible` → `lourdes_consu_combustible`

- `_RowNumber` (Number)
- `Consu combustible id` (Text)
- `Lectura contador+Recargo GLP Tanque 1` (Number)
- `Consu GLP Tanque 1` (Text)
- `Lectura contador+Recargo GLP Tanque 2` (Number)
- `Consu GLP Tanque 2` (Text)
- `Consumo GLP TOTAL` (Number)

### `Parametros_Pollinaza` → `lourdes_parametros_pollinaza`

- `_RowNumber` (Number)
- `id_para_pollinaza` (Text)
- `Promedio Temperatura C° Am Galpon 1` (Decimal)
- `Promedio Temperatura C° Am Galpon 2` (Decimal)
- `% De Humedad Estacion Inicial` (Decimal)
- `Promedio Temperatura C° Pm Galpon 1` (Decimal)
- `Promedio Temperatura C° Pm Galpon 2` (Decimal)
- `% de Humedad Estacion final` (Decimal)
- `SALIDA (bultos)` (Decimal)

## Vargas

| Tabla AppSheet | Tabla master_ga | Filas | Columnas app | En BD | Sin BD | Extras BD |
|---|---|---:|---:|---:|---:|---:|
| `consumo_agua` | `vargas_consumo_agua` | 2190 | 20 | 11 | 9 | 0 |
| `analisis_agua_laboratorio` | `vargas_analisis_agua_laboratorio` | 127 | 167 | 145 | 22 | 0 |
| `mediciones_in_situ_agua` | `vargas_mediciones_in_situ_agua` | 1826 | 38 | 37 | 1 | 0 |
| `analisis_agua_residual` | `vargas_analisis_agua_residual` | 2 | 38 | 36 | 2 | 0 |
| `analisis_laboratorio_abono` | `vargas_analisis_laboratorio_abono` | 18 | 53 | 52 | 1 | 2 |
| `Residuos_solidos` | `vargas_residuos_solidos` | 1711 | 26 | 25 | 1 | 5 |
| `Consumo_combustible` | `vargas_consumo_combustible` | 73 | 14 | 11 | 3 | 2 |
| `Parametros_gallinaza` | `vargas_parametros_gallinaza` | 1655 | 24 | 23 | 1 | 0 |
| `Galpones` | `vargas_galpones` | 14 | 3 | 2 | 1 | 0 |
| `Inicio_vargas` | `vargas_inicio` | 8 | 6 | 5 | 1 | 0 |

### `consumo_agua` → `vargas_consumo_agua`

- `_RowNumber` (Number)
- `Consu_m3_aves` (Decimal)
- `Consu_litro_aves` (Decimal)
- `Consu_m3_domestico` (Decimal)
- `Consu_litro_domestico` (Decimal)
- `Consumo_Mortalidad_m3` (Decimal)
- `Consumo_Mortalidad_litros` (Decimal)
- `Consu_m3_lavanderia` (Decimal)
- `Consu_litro_lavanderia` (Decimal)

### `analisis_agua_laboratorio` → `vargas_analisis_agua_laboratorio`

- `_RowNumber` (Number)
- `Cloruros` (Decimal)
- `fosforo reactivo soluble` (Decimal)
- `arsernico` (Decimal)
- `Hierro total` (Decimal)
- `Selenio total` (Decimal)
- `Fluoruros Total` (Decimal)
- `Calcio Total` (Decimal)
- `Aluminio Total` (Decimal)
- `Manganeso Total` (Decimal)
- `Molibdeno Total` (Decimal)
- `Zinc Total` (Decimal)
- `Escherichia coli Total` (Decimal)
- `Giardia Total` (Decimal)
- `Cryptosporidium Total` (Decimal)
- `Salmonela Total` (Number)
- `Sodio_Total` (Number)
- `Ortofosfatos_Total` (Text)
- `Coliformes_Fecales_Total` (Text)
- `INDICADOR_PH_VARGAS Total` (Decimal)
- `INDICADOR_CLORO_VARGAS Total` (Decimal)
- `INDICADOR_HIERRO_VARGAS Total` (Decimal)

### `mediciones_in_situ_agua` → `vargas_mediciones_in_situ_agua`

- `_RowNumber` (Number)

### `analisis_agua_residual` → `vargas_analisis_agua_residual`

- `_RowNumber` (Number)
- `Sólidos suspendidos totales` (Text)

### `analisis_laboratorio_abono` → `vargas_analisis_laboratorio_abono`

- `_RowNumber` (Number)

### `Residuos_solidos` → `vargas_residuos_solidos`

- `_RowNumber` (Number)

### `Consumo_combustible` → `vargas_consumo_combustible`

- `_RowNumber` (Number)
- `Galones consumidos en (Gasolina)` (Decimal)
- `Galones consumidos (ACPM)` (Decimal)

### `Parametros_gallinaza` → `vargas_parametros_gallinaza`

- `_RowNumber` (Number)

### `Galpones` → `vargas_galpones`

- `_RowNumber` (Number)

### `Inicio_vargas` → `vargas_inicio`

- `_RowNumber` (Number)

## Resumen

- Columnas reales comparadas: **679**.
- Sin equivalente en la BD: **83**.
- Columnas extra en la BD: **20**.
