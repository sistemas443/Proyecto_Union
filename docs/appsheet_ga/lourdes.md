# AppSheet · Gestión Ambiental Lourdes

- App: `GestiónAmbientalLourdes-1001996095`
- App ID: `e4094b06-8a2b-4974-90ed-3098bd23649d` · versión `1.000869` · estado `Development`
- Fuente: Google Sheets. `master_ga` es la copia de consulta.
- Generado: 2026-12-07T19:48:32.895Z

## Mapa de captura

| Opción | Tabla | Columnas | Formulario | Campos |
|---|---|---:|---|---:|
| Consumo de agua Lourdes | `Consumo_agua_lourdes` | 30 | `Consumo_agua_lourdes_Form2` | 30 |
| Análisis de agua Lourdes · laboratorio | `Analisis_agua_laboratorio_lourdes` | 80 | `Analisis_agua_laboratorio_lourdes_Form` | 81 |
| Mediciones in situ de agua Lourdes | `mediciones_in_situ_agua` | 24 | `mediciones_in_situ_agua_Form` | 24 |
| Análisis aguas residuales | `analisis_agua_residual_lourdes` | 38 | `analisis_agua_residual_lourdes_Form` | 34 |
| Análisis de laboratorio en pollinaza | `Analisis_pollinaza_laboratorio` | 52 | `Analisis_pollinaza_laboratorio_Form` | 52 |
| Residuos sólidos Lourdes | `Residuos_solidos` | 23 | `Residuos_solidos_Form` | 23 |
| Consumo de combustible | `Consu_combustible` | 21 | `Consu_combustible_Form` | 21 |
| Trazabilidad de pollinaza | `Parametros_Pollinaza` | 22 | `Parametros_Pollinaza_Form` | 22 |

## Tablas y campos

### `Inicio_lourdes`

6 columnas · 1 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Lourdes ID | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'UNIQUEID', 'IsPure': False, 'MayBeExpensive': False, 'Eage… |
| Nombre Hoja | Text |  |  |  |  |
| Nombre Categoria | Text |  |  |  |  |
| Descripcion | Text |  |  |  |  |
| Img | Image |  |  |  |  |

### `Consumo_agua_lourdes`

30 columnas · 11 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| ID_Consumos_Agua | Text | Sí |  |  |  |
| Fecha | Date | Sí |  |  |  |
| Mes | Text |  |  |  |  |
| Lectura contador agua salida ptap | Decimal | Sí |  |  |  |
| Consumo m3 salida ptap | Decimal |  |  |  |  |
| Consumo litro salida ptap | Decimal |  |  |  |  |
| Consumo_Total_ganado | Number | Sí |  |  |  |
| Consumo real | Number |  |  |  |  |
| Lectura galpon 1 | Decimal | Sí |  |  |  |
| Consumo m3 galpon 1 | Decimal |  |  |  |  |
| Consumo litro galpon 1 | Decimal |  |  |  |  |
| Lectura Galpon 2 | Decimal | Sí |  |  |  |
| Consumo m3 galpon 2 | Decimal |  |  |  |  |
| Consumo litro galpon 2 | Decimal | Sí |  |  |  |
| Consumo m3 lavanderia | Decimal |  |  |  |  |
| Lectura lavanderia lourdes | Decimal | Sí |  |  |  |
| Consumo litro lavanderia | Decimal |  |  |  |  |
| Cantidad_Ganado | Number |  |  |  |  |
| Numero aves final | Number | Sí |  |  |  |
| Numero de personas | Number |  |  |  |  |
| Ind consumo agua | Decimal |  |  |  |  |
| Ind consumo agua gremio | Decimal |  |  |  |  |
| CONSUMO_Galpones | Number | Sí |  |  |  |
| consumo_Ave_Dia | Text |  |  |  |  |
| Promedio_consu_Ave_Mes | Text |  |  |  |  |
| Consumo_Domestico_Diario | Text |  |  |  |  |
| Promedio_Domestico_Mensual | Text |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `Analisis_agua_laboratorio_lourdes`

80 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Analisis id agua | Text |  |  |  |  |
| Fecha toma | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEv… |
| Tipo agua | Enum | Sí |  |  |  |
| Ph | Decimal |  |  |  |  |
| Temperatura | Decimal |  |  |  |  |
| Color Simbolo<> | Enum |  |  |  |  |
| Color-Valor Numerico | Decimal | Sí |  |  |  |
| Color | Decimal |  |  |  |  |
| Turbiedad Simbolo<> | Enum |  |  |  |  |
| Turbiedad-Valor Numerico | Decimal |  |  |  |  |
| Turbiedad | Decimal |  |  |  |  |
| Cloro residual Simbolo<> | Enum |  |  |  |  |
| Cloro residual-Valor Numerico | Decimal |  |  |  |  |
| Cloro residual | Decimal |  |  |  |  |
| Alcalinidad Simbolo<> | Enum |  |  |  |  |
| Alcalinidad-Valor Numerico | Decimal |  |  |  |  |
| Alcalinidad | Decimal |  |  |  |  |
| Dureza Simbolo<> | Enum |  |  |  |  |
| Dureza-Valor Numerico | Decimal |  |  |  |  |
| Dureza | Decimal |  |  |  |  |
| Sulfatos Simbolo<> | Enum |  |  |  |  |
| Sulfatos-Valor Numerico | Decimal |  |  |  |  |
| Sulfatos | Text |  |  |  |  |
| Simbolo<> Cloruros | Enum |  |  |  |  |
| Cloruros-Valor Numerico | Decimal |  |  |  |  |
| Cloruros | Decimal |  |  |  |  |
| Arsenico total<> Cloruros | Enum |  |  |  |  |
| Arsenico total-Valor Numerico | Decimal |  |  |  |  |
| Arsenico total | Number |  |  |  |  |
| Hierro total Simbolo<> | Enum |  |  |  |  |
| Hierro total-Valor Numerico | Decimal |  |  |  |  |
| Hierro total | Number |  |  |  |  |
| Selenio total Simbolo<> | Enum |  |  |  |  |
| Selenio total-Valor Numerico | Decimal |  |  |  |  |
| Selenio total | Number |  |  |  |  |
| Magneso total Simbolo<> | Enum |  |  |  |  |
| Magneso total-Valor Numerico | Decimal |  |  |  |  |
| Magneso total | Decimal |  |  |  |  |
| Nitritos Simbolo<> | Enum |  |  |  |  |
| Nitritos-Valor Numerico | Decimal |  |  |  |  |
| Nitritos | Decimal |  |  |  |  |
| Nitratos Simbolo<> | Enum |  |  |  |  |
| Nitratos-Valor Numerico | Decimal |  |  |  |  |
| Nitratos | Text |  |  |  |  |
| Conductividad Simbolo<> | Enum |  |  |  |  |
| Conductividad-Valor Numerico | Decimal |  |  |  |  |
| Conductividad | Text |  |  |  |  |
| Heterotrofos Simbolo<> | Enum |  |  |  |  |
| Heterotrofos-Valor Numerico | Decimal |  |  |  |  |
| Heterotrofos | Text |  |  |  |  |
| Mesofilos Simbolo<> | Enum |  |  |  |  |
| Mesofilos-Valor Numerico | Decimal |  |  |  |  |
| Mesofilos | Text |  |  |  |  |
| Coliformes totales Simbolo<> | Enum |  |  |  |  |
| Coliformes totales-Valor Numerico | Decimal |  |  |  |  |
| Coliformes totales | Text |  |  |  |  |
| E coli Simbolo<> | Enum |  |  |  |  |
| E coli-Valor Numerico | Decimal |  |  |  |  |
| E coli | Text |  |  |  |  |
| Pseudomona Simbolo<> | Enum |  |  |  |  |
| Pseudomona-Valor Numerico | Decimal |  |  |  |  |
| Pseudomona | Text |  |  |  |  |
| Aluminio_Simbolo<> | Enum |  |  |  |  |
| Aluminio_Valor Numerico | Decimal |  |  |  |  |
| Aluminio | Text |  |  |  |  |
| Ortofosfato_Simbolo<> | Enum |  |  |  |  |
| Ortofosfato_Numerico | Decimal |  |  |  |  |
| Ortofosfato | Text |  |  |  |  |
| Mercurio_Simbolo<> | Text |  |  |  |  |
| Mercurio_Numerico | Decimal |  |  |  |  |
| Mercurio | Text |  |  |  |  |
| Sodio_Simbolo<> | Enum |  |  |  |  |
| Sodio_Numerico | Decimal |  |  |  |  |
| Sodio | Text |  |  |  |  |
| Coliformes_Fecales_Simbolo<> | Enum |  |  |  |  |
| Coliformes_Fecales_Numerico | Decimal |  |  |  |  |
| Coliformes_Fecales | Text |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |
| _ComputedKey | Text (virtual) | Sí |  |  | CONCATENATE([Fecha toma],": ",[Tipo agua]) |

### `Analisis_pollinaza_laboratorio`

52 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number | Sí |  |  |  |
| Analisis pollinaza lab id | Text | Sí |  |  |  |
| Fecha | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEv… |
| Fecha Informe | Date |  |  |  |  |
| Calcio total | Decimal |  |  |  |  |
| Magnesio total | Decimal |  |  |  |  |
| Potasio total | Decimal |  |  |  |  |
| Sodio total | Decimal |  |  |  |  |
| Zinc total | Decimal |  |  |  |  |
| Cenizas | Decimal |  |  |  |  |
| Cic | Decimal |  |  |  |  |
| Cic/co | Decimal |  |  |  |  |
| Carbono organico oxidable total | Decimal |  |  |  |  |
| Conductividad | Decimal |  |  |  |  |
| Cra | Decimal |  |  |  |  |
| Densidad | Decimal |  |  |  |  |
| Fosforo total | Decimal |  |  |  |  |
| Humedad | Decimal |  |  |  |  |
| Nitrogeno organico total | Decimal |  |  |  |  |
| Ph | Decimal |  |  |  |  |
| Relacion c/n | Decimal |  |  |  |  |
| Mesofilos | Text |  |  |  |  |
| Termofilos | Text |  |  |  |  |
| Mohos | Text |  |  |  |  |
| Levaduras | Text |  |  |  |  |
| Enterobacterias | Text |  |  |  |  |
| Salmonella | Enum |  |  |  |  |
| Silicio | Text |  |  |  |  |
| Boro | Text |  |  |  |  |
| Hierro | Text |  |  |  |  |
| Cobre | Text |  |  |  |  |
| Cadmio | Text |  |  |  |  |
| Plomo | Text |  |  |  |  |
| Niquel | Text |  |  |  |  |
| Mercurio | Text |  |  |  |  |
| Arsenico | Text |  |  |  |  |
| Manganeso | Text |  |  |  |  |
| Coliformes totales valor numerico | Text |  |  |  |  |
| Coliformes totales | Text |  |  |  |  |
| Coliformes totales simbolo | Enum |  |  |  |  |
| Coliformes fecales valor numerico | Text |  |  |  |  |
| Coliformes fecales | Text |  |  |  |  |
| Coliformes fecales simbolo | Enum |  |  |  |  |
| E.coli valor numerico | Text |  |  |  |  |
| E.coli | Text |  |  |  |  |
| E.coli simbolo | Enum |  |  |  |  |
| Nematodos | Enum |  |  |  |  |
| Hongo fitopatogeno valor numerico | Text |  |  |  |  |
| Hongo fitopatogeno | Text |  |  |  |  |
| Hongo fitopatogeno simbolo | Enum |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `mediciones_in_situ_agua`

24 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Mediciones in situ agua id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'UNIQUEID', 'IsPure': False, 'MayBeExpensive': False, 'Eage… |
| Fecha registro | Date | Sí |  |  |  |
| Ph Ptap Am | Decimal |  |  |  |  |
| Cloro ptap inicial | Decimal | Sí |  |  |  |
| Hora de la Toma | DateTime |  |  |  |  |
| Toma 1- PH galpon inicial | Decimal |  |  |  |  |
| Toma 1- Cloro galpon inicial | Decimal |  |  |  |  |
| Toma 1- PH galpon final | Decimal |  |  |  |  |
| Toma 1- Cloro galpon final | Decimal |  |  |  |  |
| Toma 2-Ph galpon inicial | Decimal |  |  |  |  |
| Toma 2-Cloro galpon inicial | Decimal |  |  |  |  |
| Toma 2-Ph galpon final | Decimal |  |  |  |  |
| Toma 2- Cloro galpon final | Decimal |  |  |  |  |
| Cloro (Gr) | Decimal |  |  |  |  |
| Cal hidratada (gr) | Decimal |  |  |  |  |
| Sulfato de Aluminio (gr) | Decimal |  |  |  |  |
| Peróxido (gr) | Decimal |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Promedio Toma final PH | Decimal |  |  |  |  |
| Promedio Cloro Inicial | Decimal |  |  |  |  |
| Promedio Cloro Total | Decimal |  |  |  |  |
| Observacion | LongText |  |  |  |  |
| Promedio Cloro Final | Decimal |  |  |  |  |

### `Consu_combustible`

21 columnas · 4 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Consu combustible id | Text | Sí |  |  |  |
| Fecha | Date | Sí |  |  |  |
| AGREGAR RECARGO TANQUE 1 | Number |  |  |  |  |
| Lectura contador GLP Tanque 1 | Number |  |  |  |  |
| Lectura contador+Recargo GLP Tanque 1 | Number |  |  |  |  |
| Consu GLP Tanque 1 | Text |  |  |  |  |
| AGREGAR RECARGO TANQUE 2 | Number |  |  |  |  |
| Lectura contador GLP Tanque 2 | Number |  |  |  |  |
| Lectura contador+Recargo GLP Tanque 2 | Number | Sí |  |  |  |
| Consu GLP Tanque 2 | Text |  |  |  |  |
| Consumo GLP TOTAL | Number | Sí |  |  |  |
| Consu energia epm kw | Decimal |  |  |  |  |
| Consu glp kw | Decimal |  |  |  | =[Consumo GLP TOTAL]*26.79 |
| CAMBIO DE VALVULAS | Enum |  |  |  |  |
| PRUEBA QUINQUENAL | Enum |  |  |  |  |
| RETIRO DE SEDIMENTO | Enum |  |  |  |  |
| LIMPIEZA | Enum |  |  |  |  |
| TIPO MANTENIMIENTO | Enum |  |  |  |  |
| OBSERVACION | LongText |  |  |  |  |
| Firma | Signature |  |  |  |  |

### `Residuos_solidos`

23 columnas · 3 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| Residuos solidos id | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'CONCATENATE', 'IsPure': True, 'MayBeExpensive': False, 'Ea… |
| Fecha | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEv… |
| Num aves inicial | Number |  |  |  |  |
| Num aves final | Number |  |  |  |  |
| Num empleados | Number |  |  |  |  |
| Cant residuos ordinarios | Decimal |  |  |  |  |
| Cant residuos peligrosos | Decimal |  |  |  |  |
| Cant residuos reciclables | Decimal |  |  |  |  |
| Cant residuos organicos comedor | Decimal |  |  |  |  |
| Aves muertas | Decimal |  |  |  |  |
| Total residuos generados | Decimal |  |  |  | =([Cant residuos ordinarios])+([Cant residuos peligrosos])+([Cant residuos reciclables])+([Cant resi… |
| Porcentaje aprovechamiento residuos | Decimal |  |  |  | =([Total residuos generados]*100)/([Total residuos aprovechados]) |
| Total residuos aprovechados | Decimal |  |  |  | =[Cant residuos reciclables]+[Cant residuos organicos comedor] |
| Ind residuos ordinarios | Decimal |  |  |  | =([Cant residuos ordinarios])/([Num aves final]) |
| Ind residuos peligrosos | Decimal |  |  |  | =([Cant residuos peligrosos])/([Num aves final]) |
| Ind residuos reciclables | Decimal |  |  |  | =([Cant residuos reciclables])/([Num aves final]) |
| Ind mortalidad | Decimal |  |  |  | =([Aves muertas]/[Num aves inicial])*(100) |
| Kg mortalidad | Decimal |  |  |  | =([Aves muertas])* (0.8) |
| Cantidad residuos compostados | Decimal |  |  |  |  |
| Certificado Emitido | File |  |  |  |  |
| Firma | Signature | Sí |  |  |  |
| Observacion | LongText |  |  |  |  |

### `Parametros_Pollinaza`

22 columnas · 8 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number |  |  |  |  |
| id_para_pollinaza | Text | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'UNIQUEID', 'IsPure': False, 'MayBeExpensive': False, 'Eage… |
| Fecha | Date | Sí |  |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEv… |
| Hora inicial Am | Time |  |  |  |  |
| Toma 1 Temperatura C° Am Galpon 1 | Decimal |  |  |  |  |
| Toma 2 Temperatura C° Am Galpon 1 | Decimal | Sí |  |  |  |
| Promedio Temperatura C° Am Galpon 1 | Decimal |  |  |  |  |
| Toma 1 Temperatura C° Am Galpon 2 | Decimal |  |  |  |  |
| Toma 2 Temperatura C° Am Galpon 2 | Decimal | Sí |  |  |  |
| Promedio Temperatura C° Am Galpon 2 | Decimal |  |  |  |  |
| % De Humedad Estacion Inicial | Decimal |  |  |  | {'EvalType': 'CONSTANT', 'ConstantValue': '0', 'SourceExpr': '0', 'Children': [], 'ColumnsReferenced… |
| Hora Final | Time |  |  |  |  |
| Toma 1 Temperatura C° Pm Galpon 1 | Decimal | Sí |  |  |  |
| Toma 2 Temperatura C° Pm Galpon 1 | Decimal |  |  |  |  |
| Promedio Temperatura C° Pm Galpon 1 | Decimal | Sí |  |  |  |
| Toma 1 Temperatura C° Pm Galpon 2 | Decimal | Sí |  |  |  |
| Toma 2 Temperatura C° Pm  Galpon 2 | Decimal |  |  |  |  |
| Promedio Temperatura C° Pm Galpon 2 | Decimal |  |  |  |  |
| % de Humedad Estacion final | Decimal |  |  |  | {'EvalType': 'CONSTANT', 'ConstantValue': '0', 'SourceExpr': '0', 'Children': [], 'ColumnsReferenced… |
| SALIDA (bultos) | Decimal |  |  |  |  |
| Observacion | Text |  |  |  |  |
| Firma | Signature | Sí |  |  |  |

### `analisis_agua_residual_lourdes`

38 columnas · 3 obligatorias.

| Campo | Tipo | Oblig. | Mostrar si | Válido si / sugeridos | Fórmula |
|---|---|:---:|---|---|---|
| _RowNumber | Number | Sí |  |  |  |
| Analisis_agua_id | Text | Sí |  |  |  |
| Fecha_Informe | Date | Sí | =CONTEXT("ViewType") <> "Form" |  | {'EvalType': 'FUNCTION', 'FunctionName': 'TODAY', 'IsPure': False, 'MayBeExpensive': False, 'EagerEv… |
| Fecha_toma | Date |  |  |  |  |
| Fecha_resultado_lab | Date |  |  |  |  |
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

### Analisis_agua_laboratorio_lourdes_Form

Tabla: `Analisis_agua_laboratorio_lourdes` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### analisis_agua_residual_lourdes_Form

Tabla: `analisis_agua_residual_lourdes` · autoguardado: no

1. Fecha_Informe
2. Fecha_toma
3. Fecha_resultado_lab
4. Tipo_agua
5. Caudal
6. Ph
7. Temperatura
8. Obos
9. Oqo_numerico
10. Oqo_simbolo
11. Oqo
12. Fluoruros_numerico
13. Fluoruros_simbolo
14. Fluoruros
15. Grasas_y_aceites_numerico
16. Grasas_y_aceites_simbolo
17. Grasas_y_aceites
18. hidrocarburos_numerico
19. Hidrocarburos_simbolo
20. Hidrocarburos
21. Hierro_total_numerico
22. Hierro_total_simbolo
23. Hierro_total
24. Plomo_total_numerico
25. Plomo_total_simbolo
26. Plomo_total
27. Sólidos_suspendidos_numerico
28. Sólidos suspendidos totales
29. Sólidos_suspendidos_simbolo
30. sulfuros_numerico
31. sulfuros_simbolo
32. Sulfuros
33. Firma
34. Observacion

### Analisis_pollinaza_laboratorio_Form

Tabla: `Analisis_pollinaza_laboratorio` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### Consu_combustible_Form

Tabla: `Consu_combustible` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### Consumo_agua_lourdes_Form2

Tabla: `Consumo_agua_lourdes` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### Inicio_lourdes_Form

Tabla: `Inicio_lourdes` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### mediciones_in_situ_agua_Form

Tabla: `mediciones_in_situ_agua` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### Parametros_Pollinaza_Form

Tabla: `Parametros_Pollinaza` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

### Residuos_solidos_Form

Tabla: `Residuos_solidos` · autoguardado: no

Sin orden definido: usa todas las columnas de la tabla en su orden.

## Menú

| # | Nombre | Vista | Icono | Posición |
|---:|---|---|---|---|
| 1 | Menu LEVANTE | `Inicio` | fas fa-home | center |
| 2 | INTERFAZ DE GRÁFICOS. | `Dashboard` | fas fa-chart-bar | menu |
| 3 | ANÁLISIS POLLINAZA | `ANÁLISIS DE  LABORATORIO POLLINAZA` | fal fa-wave-square | ref |
| 4 | ANALISIS AGUA | `Análisis de agua en laboratorio` | far fa-wave-square | ref |
| 5 |  | `Analisis_agua_laboratorio_lourdes_Detail` | fa-indent | ref |
| 6 |  | `Analisis_agua_laboratorio_lourdes_Form` | fa-edit | ref |
| 7 |  | `analisis_agua_residual_lourdes` | fa-list-ul | ref |
| 8 |  | `analisis_agua_residual_lourdes_Detail` | fa-indent | ref |
| 9 |  | `analisis_agua_residual_lourdes_Form` | fa-edit | ref |
| 10 |  | `Analisis_pollinaza_laboratorio_Detail` | fa-indent | ref |
| 11 |  | `Analisis_pollinaza_laboratorio_Form` | fa-edit | ref |
| 12 |  | `Consu_combustible_Detail` | fa-indent | ref |
| 13 |  | `Consu_combustible_Form` | fa-edit | ref |
| 14 | CONSUMO AGUA | `Consumo agua` | far fa-tint | ref |
| 15 | CONSUMO COMBUSTIBLE | `Consumo combustible` | fas fa-truck-container | ref |
| 16 |  | `Consumo_agua_lourdes_Detail` | fa-indent | ref |
| 17 |  | `Consumo_agua_lourdes_Detail2` | fa-indent | ref |
| 18 |  | `Consumo_agua_lourdes_Form2` | fa-edit | ref |
| 19 |  | `Inicio_lourdes_Form` | fa-edit | ref |
| 20 | MEDICION IN SITU AGUA | `Medicion In Situ de agua` | fal fa-tachometer-alt-fast | ref |
| 21 |  | `mediciones_in_situ_agua_Detail` | fa-indent | ref |
| 22 |  | `mediciones_in_situ_agua_Form` | fa-edit | ref |
| 23 |  | `New Slice_Detail` | fa-indent | ref |
| 24 |  | `Parametros_Pollinaza` | fa-bar-chart | ref |
| 25 |  | `Parametros_Pollinaza_Detail` | fa-indent | ref |
| 26 |  | `Parametros_Pollinaza_Form` | fa-edit | ref |
| 27 | RESIDUOS SÓLIDOS  | `Residuos Solidos` | fas fa-prescription-bottle | ref |
| 28 |  | `Residuos_solidos_Detail` | fa-indent | ref |
| 29 |  | `Residuos_solidos_Form` | fa-edit | ref |
