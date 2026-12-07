# AppSheet · Gestión Ambiental Vargas

- App: `GestionAmbientalVargas-1001996095`
- App ID: `625143f1-3c36-483f-8406-075f2cb1209c` · versión `1.000730` · estado `Development`
- Fuente de datos: Google Sheets (DocId en AppSheet). `master_ga` es la copia de consulta.
- Generado: 2026-12-07T19:14:18.081Z

## Mapa de captura

| Opción del menú | Tabla AppSheet | Columnas | Formulario | Campos del formulario |
|---|---|---:|---|---:|
| Consumo de agua Vargas | `consumo_agua` | 20 | `CONSUMO DE AGUA VARGAS` | 19 |
| Análisis de laboratorio agua | `analisis_agua_laboratorio` | 167 | `ANÁLISIS DE  LABORATORIO AGUA` | 60 |
| Mediciones in situ de agua Vargas | `mediciones_in_situ_agua` | 38 | `Medicion In Situ de agua` | 23 |
| Análisis agua residual | `analisis_agua_residual` | 38 | `analisis_agua_residual` | 26 |
| Análisis de abono Vargas · laboratorio | `analisis_laboratorio_abono` | 53 | `ANÁLISIS DE  LABORATORIO ABONO` | 43 |
| Residuos sólidos Vargas | `Residuos_solidos` | 26 | — | 26 |
| Consumo de combustible | `Consumo_combustible` | 14 | `Consumo combustible` | 13 |
| Parámetros gallinaza | `Parametros_gallinaza` | 24 | `Parametros_gallinaza` | 19 |

## Tablas y campos

### `Inicio_vargas`

6 columnas · 1 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Vargas_ID | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Nombre Hoja | Text |  |  |  |  |
| Nombre_categoria | Text |  |  |  |  |
| Descripcion | Text |  |  |  |  |
| Img | Image |  |  |  |  |

### `consumo_agua`

20 columnas · 5 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number | Sí |  |  |  |
| Vargas_ID | Text | Sí |  |  |  |
| Fecha registro | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Lectura_contador_aves | Decimal |  |  |  |  |
| Consu_m3_aves | Decimal |  |  |  |  |
| Consu_litro_aves | Decimal |  |  |  |  |
| Contador_agua_domestico oficinas | Decimal | Sí |  |  |  |
| Consu_m3_domestico | Decimal |  |  |  |  |
| Consu_litro_domestico | Decimal |  |  |  |  |
| Contador_Mortalidad | Decimal |  |  |  |  |
| Consumo_Mortalidad_m3 | Decimal |  |  |  |  |
| Consumo_Mortalidad_litros | Decimal |  |  |  |  |
| Lectura_contador_lavanderia | Decimal |  |  |  |  |
| Consu_m3_lavanderia | Decimal |  |  |  |  |
| Consu_litro_lavanderia | Decimal |  |  |  |  |
| Num_aves_final | Number |  |  |  |  |
| Ind_consu_agua_gremio | Decimal |  |  |  |  |
| Ind_consu_agua | Decimal |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `analisis_laboratorio_abono`

53 columnas · 3 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| analisis_abono_lab_id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha registro | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Fecha Informe | Date |  |  |  |  |
| calcio_total | Decimal |  |  |  |  |
| magnesio_total | Decimal |  |  |  |  |
| potasio_total | Decimal |  |  |  |  |
| sodio_total | Decimal |  |  |  |  |
| zic_total | Decimal |  |  |  |  |
| cenizas | Decimal |  |  |  |  |
| cic | Decimal |  |  |  |  |
| cic/co | Decimal |  |  |  |  |
| Carbono orgánico oxidable total | Decimal |  |  |  |  |
| cra | Decimal |  |  |  |  |
| Conductividad electrica | Decimal |  |  |  |  |
| Densidad | Decimal |  |  |  |  |
| Fósforo | Decimal |  |  |  |  |
| Humedad | Decimal |  |  |  |  |
| Nitrogeno orgánico total | Decimal |  |  |  |  |
| pH | Decimal |  |  |  |  |
| Relación C/N | Decimal |  |  |  |  |
| Mésofilos | Decimal |  |  |  |  |
| Termófilos | Decimal |  |  |  |  |
| Mohos | Decimal |  |  |  |  |
| Levaduras | Decimal |  |  |  |  |
| Enterobacterias | Decimal |  |  |  |  |
| Salmonella | Enum |  |  |  |  |
| Silicio | Decimal |  |  |  |  |
| Boro | Decimal |  |  |  |  |
| Hierro | Decimal |  |  |  |  |
| Cobre | Decimal |  |  |  |  |
| Cromo | Decimal |  |  |  |  |
| Cadmio | Decimal |  |  |  |  |
| Plomo | Decimal |  |  |  |  |
| Niquel | Decimal |  |  |  |  |
| Mercurio | Decimal |  |  |  |  |
| Arsénico | Decimal |  |  |  |  |
| Manganeso | Decimal |  |  |  |  |
| Coliformes valor numerico | Text |  |  |  |  |
| Coliformes totales | Decimal |  |  |  |  |
| Coliformes simbolo | Enum |  |  |  |  |
| Coliformes fecales valor numerico | Text |  |  |  |  |
| Coliformes fecales | Decimal |  |  |  |  |
| Coliformes fecales simbolo | Enum |  |  |  |  |
| E.coli valor numerico | Text |  |  |  |  |
| E. Coli | Decimal |  |  |  |  |
| E. Coli simbolo | Enum |  |  |  |  |
| Nematodos | Enum |  |  |  |  |
| Hongo fitopatogeno valor numerico | Text |  |  |  |  |
| Hongo fitopatogeno | Decimal |  |  |  |  |
| Hongo fitopatogeno simbolo | Enum |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `analisis_agua_laboratorio`

167 columnas · 5 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number | Sí |  |  |  |
| Analisis agua id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha toma | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Fecha Informe | Date |  |  |  |  |
| Tipo agua | Enum | Sí |  |  |  |
| Ph | Decimal |  |  |  |  |
| Temperatura | Decimal |  |  |  |  |
| Color Simbolo<> | Enum |  |  |  |  |
| Color-Valor Numerico | Decimal |  |  |  |  |
| Color | Text |  |  |  |  |
| Turbiedad Simbolo<> | Enum |  |  |  |  |
| Turbiedad-Valor Numerico | Decimal |  |  |  |  |
| Turbiedad | Decimal |  |  |  |  |
| Cloro residual Simbolo<> | Enum |  |  |  |  |
| Cloro residual-Valor Numerico | Decimal |  |  |  |  |
| Cloro residual | Decimal |  |  |  |  |
| Alcalinidad  Simbolo<> | Enum |  |  |  |  |
| Alcalinidad-Valor Numerico | Decimal |  |  |  |  |
| Alcalinidad | Decimal |  |  |  |  |
| Dureza Simbolo<> | Enum |  |  |  |  |
| Dureza-Valor Numerico | Decimal |  |  |  |  |
| Dureza | Decimal |  |  |  |  |
| fosfatos Simbolo<> | Enum |  |  |  |  |
| fosfatos-Valor Numerico | Decimal |  |  |  |  |
| fosfatos | Decimal |  |  |  |  |
| Sulfatos Simbolo<> | Enum |  |  |  |  |
| Sulfatos-Valor Numerico | Decimal |  |  |  |  |
| Sulfatos | Decimal |  |  |  |  |
| Simbolo<> Cloruros | Enum |  |  |  |  |
| Cloruros-Valor Numerico | Decimal |  |  |  |  |
| Cloruros | Decimal |  |  |  |  |
| fosforo Simbolo<> | Enum |  |  |  |  |
| fosforo-Valor Numerico | Decimal |  |  |  |  |
| fosforo reactivo soluble | Decimal |  |  |  |  |
| arsenico Simbolo<> | Enum |  |  |  |  |
| arsenico-Valor Numerico | Decimal |  |  |  |  |
| arsernico | Decimal |  |  |  |  |
| Hierro total-Valor Numerico | Decimal |  |  |  |  |
| Hierro total | Decimal |  |  |  |  |
| Selenio Simbolo<> | Enum |  |  |  |  |
| Selenio  total-Valor Numerico | Decimal |  |  |  |  |
| Selenio total | Decimal |  |  |  |  |
| Magnesio total Simbolo<> | Text |  |  |  |  |
| Magnesio total-Valor Numerico | Decimal |  |  |  |  |
| Magnesio total | Number |  |  |  |  |
| Nitritos Simbolo<> | Enum |  |  |  |  |
| Nitritos-Valor Numerico | Decimal |  |  |  |  |
| Nitritos | Decimal |  |  |  |  |
| Nitratos Simbolo<> | Enum |  |  |  |  |
| Nitratos-Valor Numerico | Decimal |  |  |  |  |
| Nitratos | Decimal |  |  |  |  |
| Conductividad Simbolo<> | Enum |  |  |  |  |
| Conductividad-Valor Numerico | Decimal |  |  |  |  |
| Conductividad | Decimal |  |  |  |  |
| Heterotrofos Simbolo<> | Enum |  |  |  |  |
| Heterotrofos-Valor Numerico | Decimal |  |  |  |  |
| Heterotrofos | Decimal |  |  |  |  |
| Mesofilos Simbolo<> | Enum |  |  |  |  |
| Mesofilos-Valor Numerico | Decimal |  |  |  |  |
| Mesofilos | Decimal |  |  |  |  |
| Coliformes totales Simbolo<> | Enum |  |  |  |  |
| Coliformes totales-Valor Numerico | Decimal |  |  |  |  |
| Coliformes totales | Decimal |  |  |  |  |
| E coli Simbolo<> | Enum |  |  |  |  |
| E coli-Valor Numerico | Decimal |  |  |  |  |
| E coli | Decimal |  |  |  |  |
| Pseudomona Simbolo<> | Enum |  |  |  |  |
| Pseudomona-Valor Numerico | Decimal |  |  |  |  |
| Pseudomona | Decimal |  |  |  |  |
| Olor y Sabor Simbolo<> | Enum |  |  |  |  |
| Olor y Sabor-Valor Numerico | Decimal |  |  |  |  |
| Olor y Sabor | Decimal |  |  |  |  |
| Antimonio Simbolo<> | Enum |  |  |  |  |
| Antimonio-Valor Numerico | Decimal |  |  |  |  |
| Antimonio | Decimal |  |  |  |  |
| Bario Simbolo<> | Enum |  |  |  |  |
| Bario-Valor Numerico | Decimal |  |  |  |  |
| Bario | Decimal |  |  |  |  |
| Cadmio Simbolo<> | Enum |  |  |  |  |
| Cadmio Valor Numerico | Decimal |  |  |  |  |
| Cadmio | Decimal |  |  |  |  |
| Cianuro libre y disociable Simbolo<> | Enum |  |  |  |  |
| Cianuro libre y disociable Valor Numerico | Decimal |  |  |  |  |
| Cianuro libre y disociable | Decimal |  |  |  |  |
| Cobre Simbolo<> | Enum |  |  |  |  |
| Cobre Valor Numerico | Decimal |  |  |  |  |
| Cobre | Decimal |  |  |  |  |
| Cromo total Simbolo<> | Enum |  |  |  |  |
| Cromo total Valor Numerico | Decimal |  |  |  |  |
| Cromo total | Decimal |  |  |  |  |
| Mercurio Simbolo<> | Enum |  |  |  |  |
| Mercurio Valor Numerico | Decimal |  |  |  |  |
| Mercurio | Decimal |  |  |  |  |
| Niquel Simbolo<> | Enum |  |  |  |  |
| Niquel Valor Numerico | Decimal |  |  |  |  |
| Niquel | Decimal |  |  |  |  |
| Plomo Simbolo<> | Enum |  |  |  |  |
| Plomo Valor Numerico | Decimal |  |  |  |  |
| Plomo | Decimal |  |  |  |  |
| Trihalometanos Totales  Simbolo<> | Enum |  |  |  |  |
| Trihalometanos Totales  Valor Numerico | Decimal |  |  |  |  |
| Trihalometanos Totales | Decimal |  |  |  |  |
| Hidrocarburos Aromaticos Polici­clicos Simbolo<> | Enum |  |  |  |  |
| Hidrocarburos Aromaticos Polici­clicos Valor Numerico | Decimal |  |  |  |  |
| Hidrocarburos Aromaticos Polici­clicos | Decimal |  |  |  |  |
| Carbono Organico Total Simbolo <> | Enum |  |  |  |  |
| Carbono Organico Total Valor NUmerico | Decimal |  |  |  |  |
| Carbono Organico Total | Decimal |  |  |  |  |
| Fluoruros Simbolo <> | Enum |  |  |  |  |
| Fluoruros Valor NUmerico | Decimal |  |  |  |  |
| Fluoruros Total | Decimal |  |  |  |  |
| Calcio Simbolo <> | Enum |  |  |  |  |
| Calcio NUmerico | Decimal |  |  |  |  |
| Calcio Total | Decimal |  |  |  |  |
| Aluminio Simbolo <> | Enum |  |  |  |  |
| Aluminio NUmerico | Decimal |  |  |  |  |
| Aluminio Total | Decimal |  |  |  |  |
| Manganeso Simbolo <> | Enum |  |  |  |  |
| Manganeso NUmerico | Decimal |  |  |  |  |
| Manganeso Total | Decimal |  |  |  |  |
| Molibdeno Simbolo <> | Enum |  |  |  |  |
| Molibdeno NUmerico | Decimal |  |  |  |  |
| Molibdeno Total | Decimal |  |  |  |  |
| Zinc Simbolo <> | Enum |  |  |  |  |
| Zinc NUmerico | Decimal |  |  |  |  |
| Zinc Total | Decimal |  |  |  |  |
| Escherichia coli Simbolo <> | Enum |  |  |  |  |
| Escherichia coli Valor NUmerico | Decimal |  |  |  |  |
| Escherichia coli Total | Decimal |  |  |  |  |
| Giardia Simbolo <> | Enum |  |  |  |  |
| Giardia NUmerico | Decimal |  |  |  |  |
| Giardia Total | Decimal |  |  |  |  |
| Cryptosporidium Simbolo <> | Enum |  |  |  |  |
| Cryptosporidium Valor NUmerico | Decimal |  |  |  |  |
| Cryptosporidium Total | Decimal |  |  |  |  |
| Salmonela Simbolo <> | Enum |  |  |  |  |
| Salmonela Valor NUmerico | Decimal |  |  |  |  |
| Salmonela Total | Number |  |  |  |  |
| Sodio_Simbolo <> | Enum |  |  |  |  |
| Sodio_Valor NUmerico | Decimal |  |  |  |  |
| Sodio_Total | Number |  |  |  |  |
| Ortofosfatos_Simbolo <> | Enum |  |  |  |  |
| Ortofosfatos_Valor NUmerico | Decimal |  |  |  |  |
| Ortofosfatos_Total | Text |  |  |  |  |
| Coliformes_Fecales_Simbolo <> | Enum |  |  |  |  |
| Coliformes_Fecales_Valor NUmerico | Decimal |  |  |  |  |
| Coliformes_Fecales_Total | Text |  |  |  |  |
| DQO (mg02/L) | Text |  |  |  |  |
| DQO (mg02/L) simbolo | Enum |  |  |  |  |
| DQO (mg02/L) valor númerico | Decimal |  |  |  |  |
| DBO (mg02/L) | Text |  |  |  |  |
| DBO (mg02/L) simbolo | Enum |  |  |  |  |
| DBO (mg02/L) valor númerico | Decimal |  |  |  |  |
| Grasas y aceites (mg/L) | Text |  |  |  |  |
| Grasas y aceites (mg/L) simbolo | Enum |  |  |  |  |
| Grasas y aceites (mg/L) valor númerico | Decimal |  |  |  |  |
| INDICADOR_PH_VARGAS Simbolo <> | Enum |  |  |  |  |
| INDICADOR_PH_VARGAS Valor NUmerico | Decimal |  |  |  |  |
| INDICADOR_PH_VARGAS Total | Decimal |  |  |  |  |
| INDICADOR_CLORO_VARGAS Simbolo <> | Enum |  |  |  |  |
| INDICADOR_CLORO_VARGAS Valor NUmerico | Decimal |  |  |  |  |
| INDICADOR_CLORO_VARGAS Total | Decimal |  |  |  |  |
| INDICADOR_HIERRO_VARGAS Simbolo <> | Enum |  |  |  |  |
| INDICADOR_HIERRO_VARGAS Valor NUmerico | Decimal |  |  |  |  |
| INDICADOR_HIERRO_VARGAS Total | Decimal |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `mediciones_in_situ_agua`

38 columnas · 11 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Mediciones in situ agua id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha registro | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Ph Ptap Am | Decimal |  |  |  |  |
| Cloro PTAP Inicial | Decimal | Sí |  |  |  |
| Hora-Inicial Am | Time |  |  |  |  |
| Toma 1-Ph galpon inicial Am | Decimal |  |  |  |  |
| Toma 2-Ph galpon inicial Am | Decimal |  |  |  |  |
| Promedio Inicial Am | Decimal | Sí |  |  |  |
| Hora-Inicial Pm | Time |  |  |  |  |
| Toma 1-Ph galpon inicial Pm | Decimal |  |  |  |  |
| Toma 2-Ph galpon inicial Pm | Decimal |  |  |  |  |
| Promedio Inicial Pm | Decimal | Sí |  |  |  |
| Hora-Medio Am | Time |  |  |  |  |
| Toma 1-Ph galpon medio Am | Decimal |  |  |  |  |
| Toma 2-Ph galpon Medio  Am | Decimal |  |  |  |  |
| Promedio Medio Am | Decimal |  |  |  |  |
| Hora-Medio Pm | Time |  |  |  |  |
| Toma 1-Ph galpon Medio  Pm | Decimal |  |  |  |  |
| Toma 2-Ph galpon inicial Pm_19 | Decimal |  |  |  |  |
| Promedio Medio Pm | Decimal |  |  |  |  |
| Hora-Final-Am | Time |  |  |  |  |
| Toma 1-Ph galpon final Am | Decimal |  |  |  |  |
| Toma 2-Ph galpon final Am | Decimal |  |  |  |  |
| Promedio Final Am | Decimal | Sí |  |  |  |
| Hora-Final-Pm | Time |  |  |  |  |
| Toma 1-Ph galpon final Pm | Decimal |  |  |  |  |
| Toma 2-Ph galpon final Pm | Decimal |  |  |  |  |
| Promedio Final Pm | Decimal | Sí |  |  |  |
| Cloro galpon final | Decimal |  |  |  |  |
| Cloro planta | Decimal |  |  |  |  |
| Hierro Ptap | Decimal |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |
| Cloro_Intermedio | Decimal |  |  |  |  |
| Galpon_Inicial | Ref | Sí |  |  |  |
| Galpon_Intermedio | Ref | Sí |  |  |  |
| Galpon_Final | Ref | Sí |  |  |  |

### `Consumo_combustible`

14 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Consu_combustible_id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha registro | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Consu energia epm kw | Number | Sí |  |  |  |
| Valor actual del acpm | Decimal |  |  |  |  |
| valor actual de la gasolina | Decimal |  |  |  |  |
| Consumo en $ galon gasolina | Decimal |  |  |  |  |
| Consumo en $ galon ACPM | Decimal |  |  |  |  |
| Galones consumidos en (Gasolina) | Decimal |  |  |  | =[Consumo en $ galon gasolina]/[valor actual de la gasolina] |
| Galones consumidos (ACPM) | Decimal |  |  |  | =[Consumo en $ galon ACPM]/[Valor actual del acpm] |
| Consu_acpm_kw | Decimal |  |  |  | =[Galones consumidos (ACPM)]* 40.7 |
| Consu_gasolina_kw | Decimal |  |  |  | =([Galones consumidos en (Gasolina)]* 33.6) |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `Residuos_solidos`

26 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Residuos_solidos_id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Num_aves_inicial | Number |  |  |  |  |
| Num_aves_final | Number |  |  |  |  |
| Num_empleados | Number |  |  |  |  |
| Cant_residuos_ordinarios | Decimal |  |  |  |  |
| Cant_residuos_peligrosos | Decimal |  |  |  |  |
| Cant_residuos_reciclables | Decimal |  |  |  |  |
| Cant_residuos_organicos_comedor | Decimal |  |  |  |  |
| Cant_residuos_organicos_clasificadora | Decimal |  |  |  |  |
| Venta_abono (Kg) | Number | Sí |  |  |  |
| Aves_muertas | Number |  |  |  |  |
| Total_residuos_generados | Decimal |  |  |  | =[Cant_residuos_ordinarios]+[Cant_residuos_peligrosos]+[Cant_residuos_reciclables]+[Cant_residuos_organicos_comedor]+[Ca… |
| Total_residuos_aprovechados | Decimal |  |  |  | =[Cant_residuos_reciclables]+[Cant_residuos_organicos_comedor]+[Cant_residuos_organicos_clasificadora] |
| Porcentaje_aprovechamiento_residuos | Decimal |  |  |  | =([Total_residuos_generados]*100)/[Total_residuos_aprovechados] |
| Ind_residuos_ordinarios | Decimal |  |  |  | =([Cant_residuos_ordinarios]/[Num_aves_final]) |
| Ind_residuos_peligrosos | Decimal |  |  |  | =([Cant_residuos_peligrosos]/[Num_aves_final]) |
| Ind_residuos_reciclables | Decimal |  |  |  | =([Cant_residuos_reciclables]/[Num_aves_final]) |
| Ind_residuos_organicos_comedor | Decimal |  |  |  | =([Cant_residuos_organicos_comedor]/[Num_empleados]) |
| Ind_abono_generado | Decimal |  |  |  | =([Venta_abono (Kg)])/([Num_aves_inicial]) |
| Ind_mortalidad | Decimal |  |  |  | =([Aves_muertas]/[Num_aves_inicial])*(100) |
| Kg_mortalidad | Decimal |  |  |  | =[Aves_muertas] * 1.8 |
| Cantidad_residuos_compostados | Decimal |  |  |  | =([Kg_mortalidad]+[Cant_residuos_organicos_comedor]+[Cant_residuos_organicos_clasificadora]) |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `Parametros_gallinaza`

24 columnas · 5 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Parametros_gallinaza_id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'EagerEvalChildren': Tr… |
| Fecha registro | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Fecha Informe | Date |  |  |  |  |
| Temperatura estacion inicial | Decimal |  |  |  |  |
| Peso inicial estacion inicial | Decimal |  |  |  | {'EvalType': 'CONSTANT', 'ConstantValue': '3', 'SourceExpr': '3', 'Children': [], 'ColumnsReferenced': [], 'AncColumnsRe… |
| Peso final estacion inicial | Decimal |  |  |  |  |
| Humedad gallinaza estacion inicial | Decimal | Sí |  |  | =([Peso inicial estacion inicial]-[Peso final estacion inicial])/([Peso inicial estacion inicial])*(100) |
| Foto-estacion inicial | Image |  |  |  |  |
| Temperatura estacion final | Decimal |  |  |  |  |
| Peso inicial estacion final | Decimal |  |  |  | {'EvalType': 'CONSTANT', 'ConstantValue': '3', 'SourceExpr': '3', 'Children': [], 'ColumnsReferenced': [], 'AncColumnsRe… |
| Peso final estacion final | Decimal |  |  |  |  |
| Humedad gallinaza estacion final | Decimal | Sí |  |  | =([Peso inicial estacion final]-[Peso final estacion final])/([Peso inicial estacion final])*(100) |
| Foto-estacion final | Image |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |
| Mes | Enum |  |  |  |  |
| NH3 PPM | Text |  |  |  |  |
| Temperatura c | Text |  |  |  |  |
| Humedad% | Percent |  |  |  | {'EvalType': 'CONSTANT', 'ConstantValue': '0', 'SourceExpr': '0', 'Children': [], 'ColumnsReferenced': [], 'AncColumnsRe… |
| PPM Permisible | Text |  |  |  |  |
| Valor cualitativo | Text |  |  |  |  |
| Promedio exp mensual | Text |  |  |  |  |
| Promedio exp semanal | Text |  |  |  |  |

### `Galpones`

3 columnas · 2 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Id_galpon | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'UNIQUEID', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True… |
| Nombre | Text | Sí |  |  |  |
| Related mediciones_in_situ_aguas | List (virtual) |  |  |  | REF_ROWS("mediciones_in_situ_agua", "Galpon_Inicial") |
| Related mediciones_in_situ_aguas By Galpon_Intermedio | List (virtual) |  |  |  | REF_ROWS("mediciones_in_situ_agua", "Galpon_Intermedio") |
| Related mediciones_in_situ_aguas By Galpon_Final | List (virtual) |  |  |  | REF_ROWS("mediciones_in_situ_agua", "Galpon_Final") |

### `analisis_agua_residual`

38 columnas · 1 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Analisis_agua_id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'UNIQUEID', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True… |
| Fecha_toma | Date |  |  |  |  |
| Fecha_Informe | Date |  | =CONTEXT("ViewType") <> "Form" |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEvalChildren': True, '… |
| Resultado_fecha_laboratorio | Date |  |  |  |  |
| Tipo_agua | Text |  |  |  |  |
| Caudal | Decimal |  |  |  |  |
| Ph | Decimal |  |  |  |  |
| Temperatura | Decimal |  |  |  |  |
| Obos_simbolo | Enum |  |  |  |  |
| Obos_numerico | Number |  |  |  |  |
| Obos | Text |  |  |  |  |
| Oqo_simbolo | Enum |  |  |  |  |
| Oqo_numerico | Decimal |  |  |  |  |
| Oqo | Text |  |  |  |  |
| Fluoruros_simbolo | Enum |  |  |  |  |
| Fluoruros_numerico | Decimal |  |  |  |  |
| Fluoruros | Text |  |  |  |  |
| Grasas_y_aceites_simbolo | Enum |  |  |  |  |
| Grasas_y_aceites_numerico | Decimal |  |  |  |  |
| Grasas_y_aceites | Text |  |  |  |  |
| Hidrocarburos_simbolo | Enum |  |  |  |  |
| hidrocarburos_numerico | Decimal |  |  |  |  |
| Hidrocarburos | Text |  |  |  |  |
| Hierro_total_simbolo | Enum |  |  |  |  |
| Hierro_total_numerico | Decimal |  |  |  |  |
| Hierro_total | Text |  |  |  |  |
| Plomo_total_simbolo | Enum |  |  |  |  |
| Plomo_total_numerico | Decimal |  |  |  |  |
| Plomo_total | Text |  |  |  |  |
| Sólidos_suspendidos_simbolo | Enum |  |  |  |  |
| Sólidos_suspendidos_numerico | Decimal |  |  |  |  |
| Sólidos suspendidos totales | Text |  |  |  |  |
| sulfuros_simbolo | Enum |  |  |  |  |
| sulfuros_numerico | Decimal |  |  |  |  |
| Sulfuros | Text |  |  |  |  |
| Firma | Signature |  |  |  |  |
| Observacion | LongText |  |  |  |  |

## Formularios

### ANÁLISIS DE  LABORATORIO ABONO

Tabla: `analisis_laboratorio_abono` · autoguardado: no

1. cenizas
2. Fecha registro
3. Fecha Informe
4. calcio_total
5. magnesio_total
6. potasio_total
7. sodio_total
8. zic_total
9. cic
10. cic/co
11. Carbono orgánico oxidable total
12. cra
13. Conductividad electrica
14. Densidad
15. Fósforo
16. Humedad
17. Nitrogeno orgánico total
18. pH
19. Relación C/N
20. Mésofilos
21. Termófilos
22. Mohos
23. Levaduras
24. Enterobacterias
25. Salmonella
26. Silicio
27. Boro
28. Hierro
29. Cobre
30. Cromo
31. Cadmio
32. Plomo
33. Niquel
34. Mercurio
35. Arsénico
36. Manganeso
37. Coliformes valor numerico
38. Coliformes fecales valor numerico
39. E.coli valor numerico
40. Hongo fitopatogeno valor numerico
41. Nematodos
42. Firma
43. Observacion

### ANÁLISIS DE  LABORATORIO AGUA

Tabla: `analisis_agua_laboratorio` · autoguardado: no

1. Fecha toma
2. INDICADOR_HIERRO_VARGAS Total
3. Fecha Informe
4. Tipo agua
5. Ph
6. Temperatura
7. Color
8. Turbiedad
9. Cloro residual
10. Alcalinidad
11. Dureza
12. fosfatos
13. Sulfatos
14. Cloruros
15. fosforo reactivo soluble
16. arsernico
17. Hierro total
18. Selenio total
19. Magnesio total
20. Nitritos
21. Nitratos
22. Conductividad
23. Heterotrofos
24. Mesofilos
25. Coliformes totales
26. E coli
27. Pseudomona
28. Olor y Sabor
29. Antimonio
30. Bario
31. Cadmio
32. Cianuro libre y disociable
33. Cobre
34. Cromo total
35. Mercurio
36. Niquel
37. Plomo
38. Trihalometanos Totales
39. Hidrocarburos Aromaticos Polici­clicos
40. Carbono Organico Total
41. Fluoruros Total
42. Calcio Total
43. Aluminio Total
44. Manganeso Total
45. Molibdeno Total
46. Zinc Total
47. Escherichia coli Total
48. Giardia Total
49. Cryptosporidium Total
50. Salmonela Total
51. Sodio_Total
52. Ortofosfatos_Total
53. Coliformes_Fecales_Total
54. DQO (mg02/L)
55. DBO (mg02/L)
56. Grasas y aceites (mg/L)
57. INDICADOR_PH_VARGAS Total
58. INDICADOR_CLORO_VARGAS Total
59. Firma
60. Observacion

### analisis_agua_residual

Tabla: `analisis_agua_residual` · autoguardado: no

1. Fecha_toma
2. Resultado_fecha_laboratorio
3. Tipo_agua
4. Caudal
5. Ph
6. Temperatura
7. Obos_simbolo
8. Obos_numerico
9. Oqo_simbolo
10. Oqo_numerico
11. Fluoruros_simbolo
12. Fluoruros_numerico
13. Grasas_y_aceites_simbolo
14. Grasas_y_aceites_numerico
15. Hidrocarburos_simbolo
16. hidrocarburos_numerico
17. Hierro_total_simbolo
18. Hierro_total_numerico
19. Plomo_total_simbolo
20. Plomo_total_numerico
21. Sólidos_suspendidos_simbolo
22. Sólidos_suspendidos_numerico
23. sulfuros_simbolo
24. sulfuros_numerico
25. Firma
26. Observacion

### analisis_agua_residual_Form

Tabla: `analisis_agua_residual` · autoguardado: no

1. Fecha_toma
2. Fecha_Informe
3. Resultado_fecha_laboratorio
4. Tipo_agua
5. Caudal
6. Ph
7. Temperatura
8. Oqo_numerico
9. Oqo_simbolo
10. Fluoruros_numerico
11. Fluoruros_simbolo
12. Grasas_y_aceites_numerico
13. Grasas_y_aceites_simbolo
14. hidrocarburos_numerico
15. Hidrocarburos_simbolo
16. Hierro_total_numerico
17. Hierro_total_simbolo
18. Plomo_total_numerico
19. Plomo_total_simbolo
20. Sólidos_suspendidos_numerico
21. Sólidos_suspendidos_simbolo
22. sulfuros_numerico
23. sulfuros_simbolo
24. Firma
25. Observacion

### analisis_laboratorio_abono_Detail

Tabla: `analisis_laboratorio_abono` · autoguardado: no

1. cenizas
2. Fecha registro
3. Fecha Informe
4. calcio_total
5. magnesio_total
6. potasio_total
7. sodio_total
8. zic_total
9. cic
10. cic/co
11. Carbono orgánico oxidable total
12. cra
13. Conductividad electrica
14. Densidad
15. Fósforo
16. Humedad
17. Nitrogeno orgánico total
18. pH
19. Relación C/N
20. Mésofilos
21. Termófilos
22. Mohos
23. Levaduras
24. Enterobacterias
25. Salmonella
26. Silicio
27. Boro
28. Hierro
29. Cobre
30. Cromo
31. Cadmio
32. Plomo
33. Niquel
34. Mercurio
35. Arsénico
36. Coliformes simbolo
37. Coliformes fecales valor numerico
38. Coliformes fecales simbolo
39. E. Coli simbolo
40. Nematodos
41. Firma
42. Observacion
43. Manganeso

### analisis_laboratorio_abono_Form

Tabla: `analisis_laboratorio_abono` · autoguardado: no

1. Fecha registro
2. Fecha Informe
3. calcio_total
4. magnesio_total
5. potasio_total
6. sodio_total
7. zic_total
8. cenizas
9. cic
10. cic/co
11. Carbono orgánico oxidable total
12. cra
13. Conductividad electrica
14. Densidad
15. Fósforo
16. Humedad
17. Nitrogeno orgánico total
18. pH
19. Relación C/N
20. Mésofilos
21. Termófilos
22. Mohos
23. Levaduras
24. Enterobacterias
25. Salmonella
26. Silicio
27. Boro
28. Hierro
29. Cobre
30. Cromo
31. Cadmio
32. Plomo
33. Niquel
34. Mercurio
35. Arsénico
36. Manganeso
37. Coliformes totales
38. Coliformes simbolo
39. Coliformes fecales
40. Coliformes fecales simbolo
41. E. Coli
42. E. Coli simbolo
43. Nematodos
44. Hongo fitopatogeno
45. Hongo fitopatogeno simbolo
46. Firma
47. Observacion

### Consumo combustible

Tabla: `Consumo_combustible` · autoguardado: no

1. Consu_combustible_id
2. Fecha registro
3. Valor actual del acpm
4. valor actual de la gasolina
5. Consumo en $ galon ACPM
6. Consumo en $ galon gasolina
7. Galones consumidos en (Gasolina)
8. Galones consumidos (ACPM)
9. Consu_acpm_kw
10. Consu_gasolina_kw
11. Observacion
12. Firma
13. **all other columns**

### CONSUMO DE AGUA VARGAS

Tabla: `consumo_agua` · autoguardado: no

1. Fecha registro
2. Lectura_contador_aves
3. Consu_m3_aves
4. Consu_litro_aves
5. Contador_Mortalidad
6. Consumo_Mortalidad_m3
7. Consumo_Mortalidad_litros
8. Contador_agua_domestico oficinas
9. Consu_m3_domestico
10. Consu_litro_domestico
11. Lectura_contador_lavanderia
12. Consu_m3_lavanderia
13. Consu_litro_lavanderia
14. Num_aves_final
15. Ind_consu_agua_gremio
16. Ind_consu_agua
17. **all other columns**
18. Firma
19. Observacion

### Medicion In Situ de agua

Tabla: `mediciones_in_situ_agua` · autoguardado: no

1. Fecha registro
2. Ph Ptap Am
3. Cloro PTAP Inicial
4. Hora-Inicial Am
5. Toma 1-Ph galpon inicial Am
6. Promedio Inicial Am
7. Hora-Final-Am
8. Toma 1-Ph galpon final Am
9. Toma 2-Ph galpon final Am
10. Promedio Final Am
11. Hora-Inicial Pm
12. Toma 1-Ph galpon inicial Pm
13. Toma 2-Ph galpon inicial Pm
14. Promedio Inicial Pm
15. Hora-Final-Pm
16. Toma 1-Ph galpon final Pm
17. Toma 2-Ph galpon final Pm
18. Promedio Final Pm
19. Cloro galpon final
20. Hierro Ptap
21. Firma
22. Observacion
23. **all other columns**

### mediciones_in_situ_agua_Form

Tabla: `mediciones_in_situ_agua` · autoguardado: no

1. Fecha registro
2. Ph Ptap Am
3. Cloro PTAP Inicial
4. Cloro_Intermedio
5. Cloro galpon final
6. Galpon_Inicial
7. Hora-Inicial Am
8. Toma 1-Ph galpon inicial Am
9. Toma 2-Ph galpon inicial Am
10. Promedio Inicial Am
11. Hora-Inicial Pm
12. Toma 1-Ph galpon inicial Pm
13. Toma 2-Ph galpon inicial Pm
14. Promedio Inicial Pm
15. Galpon_Intermedio
16. Hora-Medio Am
17. Toma 1-Ph galpon medio Am
18. Toma 2-Ph galpon Medio  Am
19. Promedio Medio Am
20. Hora-Medio Pm
21. Toma 1-Ph galpon Medio  Pm
22. Toma 2-Ph galpon inicial Pm_19
23. Promedio Medio Pm
24. Galpon_Final
25. Hora-Final-Am
26. Toma 1-Ph galpon final Am
27. Toma 2-Ph galpon final Am
28. Promedio Final Am
29. Hora-Final-Pm
30. Toma 1-Ph galpon final Pm
31. Toma 2-Ph galpon final Pm
32. Promedio Final Pm
33. Hierro Ptap
34. Firma
35. Observacion

### Parametros_gallinaza

Tabla: `Parametros_gallinaza` · autoguardado: no

1. Fecha registro
2. Fecha Informe
3. Humedad gallinaza estacion inicial
4. Temperatura estacion inicial
5. Peso inicial estacion inicial
6. Peso inicial estacion final
7. Humedad gallinaza estacion final
8. Temperatura estacion final
9. Peso final estacion inicial
10. Foto-estacion inicial
11. Peso final estacion final
12. Foto-estacion final
13. Firma
14. Observacion
15. Mes
16. NH3 PPM
17. Temperatura c
18. Humedad%
19. Valor cualitativo

## Menú de la app

| Orden | Nombre | Vista | Icono | Posición |
|---:|---|---|---|---|
| 1 | Menu Produccón | `Inicio_vargas` | fas fa-home-lg | right most |
| 2 | ANÁLISIS ABONO | `ANÁLISIS DE  LABORATORIO ABONO` | far fa-hand-holding-seedling | ref |
| 3 | ANÁLISIS AGUA | `ANÁLISIS DE  LABORATORIO AGUA` | far fa-vials | ref |
| 4 |  | `analisis_agua_laboratorio_Detail` | fa-indent | ref |
| 5 | ANALISIS AGUA LABORATORIO | `analisis_agua_laboratorio_Form` | fa-edit | ref |
| 6 |  | `analisis_agua_residual` | fa-list-ul | ref |
| 7 |  | `analisis_agua_residual_Detail` | fa-indent | ref |
| 8 |  | `analisis_agua_residual_Form` | fa-edit | ref |
| 9 |  | `analisis_laboratorio_abono_Detail` | fa-indent | ref |
| 10 | ANALISIS LABORATORIO ABONO | `analisis_laboratorio_abono_Form` | fa-edit | ref |
| 11 | CONSUMO COMBUSTIBLE | `Consumo combustible` | fas fa-gas-pump | ref |
| 12 | CONSUMO AGUA | `CONSUMO DE AGUA VARGAS` | fas fa-hand-holding-water | ref |
| 13 |  | `Consumo_agua_vargas_Detail` | fa-indent | ref |
| 14 | CONSUMO AGUA VARGAS | `Consumo_agua_vargas_Form` | fa-edit | ref |
| 15 |  | `Consumo_combustible_Detail` | fa-indent | ref |
| 16 | CONSUMO COMBUSTIBE | `Consumo_combustible_Form` | fa-edit | ref |
| 17 |  | `Galpones_Detail` | fa-indent | ref |
| 18 |  | `Galpones_Form` | fa-edit | ref |
| 19 |  | `Inicio_vargas_Detail` | fa-indent | ref |
| 20 |  | `Inicio_vargas_Form` | fa-edit | ref |
| 21 | MEDICIÓN IN SITU AGUA | `Medicion In Situ de agua` | fas fa-ruler-combined | ref |
| 22 |  | `mediciones_in_situ_agua_Detail` | fa-indent | ref |
| 23 | MEDICIONES IN SITU AGUA | `mediciones_in_situ_agua_Form` | fa-edit | ref |
| 24 |  | `mediciones_in_situ_agua_Inline` | fa-table | ref |
| 25 | PARÁMETROS GALLINAZA | `Parametros_gallinaza` | fas fa-flask | ref |
| 26 |  | `Parametros_gallinaza_Detail` | fa-indent | ref |
| 27 | PARAMETROS GALLINAZA | `Parametros_gallinaza_Form` | fa-edit | ref |
| 28 | RESIDUOS SOLIDOS | `Residuos Solidos` | fas fa-recycle | ref |
| 29 |  | `Residuos_solidos_Detail` | fa-indent | ref |
| 30 | RESIDUOS SOLIDOS | `Residuos_solidos_Form` | fa-edit | ref |
