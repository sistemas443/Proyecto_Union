# Formularios de captura vs master_ga

Formularios reales de AppSheet (vistas con FormStyle). Si el formulario no define orden, se listan todas las columnas. Se comparan nombres normalizados y sus variantes (`Color-Valor Numerico` ↔ `color_numerico`, `Simbolo<> Cloruros` ↔ `cloruros_simbolo`, `DQO (mg02/L)` ↔ `dqo_simbolo`).

## Lourdes

### Consumo de agua Lourdes

Tabla `Consumo_agua_lourdes` · formulario `Consumo_agua_lourdes_Form2` · todas las columnas · master_ga `lourdes_consumo_agua` (2136 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | ID_Consumos_Agua | Text | Sí | Solo lectura | — | — |
| 3 | Fecha | Date | Sí | Solo lectura | fecha | date |
| 4 | Mes | Text |  | Solo lectura | mes | character varying |
| 5 | Lectura contador agua salida ptap | Decimal | Sí | Entrada | lectura_contador_agua_salida_ptap | numeric |
| 6 | Consumo m3 salida ptap | Decimal |  | Solo lectura | — | — |
| 7 | Consumo litro salida ptap | Decimal |  | Solo lectura | consumo_litro_salida_ptap | numeric |
| 8 | Consumo_Total_ganado | Number | Sí | Solo lectura | — | — |
| 9 | Consumo real | Number |  | Solo lectura | consumo_real | numeric |
| 10 | Lectura galpon 1 | Decimal | Sí | Entrada | lectura_galpon_1 | numeric |
| 11 | Consumo m3 galpon 1 | Decimal |  | Solo lectura | — | — |
| 12 | Consumo litro galpon 1 | Decimal |  | Solo lectura | — | — |
| 13 | Lectura Galpon 2 | Decimal | Sí | Entrada | lectura_galpon_2 | numeric |
| 14 | Consumo m3 galpon 2 | Decimal |  | Solo lectura | — | — |
| 15 | Consumo litro galpon 2 | Decimal | Sí | Solo lectura | — | — |
| 16 | Consumo m3 lavanderia | Decimal |  | Solo lectura | — | — |
| 17 | Lectura lavanderia lourdes | Decimal | Sí | Entrada | lectura_lavanderia_lourdes | numeric |
| 18 | Consumo litro lavanderia | Decimal |  | Solo lectura | — | — |
| 19 | Cantidad_Ganado | Number |  | Entrada | cantidad_ganado | integer |
| 20 | Numero aves final | Number | Sí | Entrada | numero_aves_final | integer |
| 21 | Numero de personas | Number |  | Entrada | numero_de_personas | integer |
| 22 | Ind consumo agua | Decimal |  | Solo lectura | — | — |
| 23 | Ind consumo agua gremio | Decimal |  | Solo lectura | — | — |
| 24 | CONSUMO_Galpones | Number | Sí | Solo lectura | — | — |
| 25 | consumo_Ave_Dia | Text |  | Solo lectura | — | — |
| 26 | Promedio_consu_Ave_Mes | Text |  | Entrada | promedio_consu_ave_mes | numeric |
| 27 | Consumo_Domestico_Diario | Text |  | Entrada | consumo_domestico_diario | numeric |
| 28 | Promedio_Domestico_Mensual | Text |  | Entrada | promedio_domestico_mensual | numeric |
| 29 | Firma | Signature | Sí | Firma | firma | text |
| 30 | Observacion | LongText |  | Entrada | observacion | text |

30 campos · 11 de entrada · 0 calculados.

### Análisis de agua Lourdes · laboratorio

Tabla `Analisis_agua_laboratorio_lourdes` · formulario `Analisis_agua_laboratorio_lourdes_Form` · todas las columnas · master_ga `lourdes_analisis_agua_laboratorio` (74 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Analisis id agua | Text |  | Solo lectura | analisis_id_agua | character varying |
| 3 | Fecha toma | Date | Sí | Calculado | fecha_toma | date |
| 4 | Tipo agua | Enum | Sí | Entrada | tipo_agua | character varying |
| 5 | Ph | Decimal |  | Entrada | ph | numeric |
| 6 | Temperatura | Decimal |  | Entrada | temperatura | numeric |
| 7 | Color Simbolo<> | Enum |  | Entrada | color_simbolo | character varying |
| 8 | Color-Valor Numerico | Decimal | Sí | Entrada | color_numerico | numeric |
| 9 | Color | Decimal |  | Solo lectura | color_simbolo | character varying |
| 10 | Turbiedad Simbolo<> | Enum |  | Entrada | turbiedad_simbolo | character varying |
| 11 | Turbiedad-Valor Numerico | Decimal |  | Entrada | turbiedad_numerico | numeric |
| 12 | Turbiedad | Decimal |  | Solo lectura | turbiedad_numerico | numeric |
| 13 | Cloro residual Simbolo<> | Enum |  | Entrada | cloro_residual_simbolo | character varying |
| 14 | Cloro residual-Valor Numerico | Decimal |  | Entrada | cloro_residual_numerico | numeric |
| 15 | Cloro residual | Decimal |  | Solo lectura | cloro_residual_numerico | numeric |
| 16 | Alcalinidad Simbolo<> | Enum |  | Entrada | alcalinidad_simbolo | character varying |
| 17 | Alcalinidad-Valor Numerico | Decimal |  | Entrada | alcalinidad_numerico | numeric |
| 18 | Alcalinidad | Decimal |  | Solo lectura | alcalinidad_numerico | numeric |
| 19 | Dureza Simbolo<> | Enum |  | Entrada | dureza_simbolo | character varying |
| 20 | Dureza-Valor Numerico | Decimal |  | Entrada | dureza_numerico | numeric |
| 21 | Dureza | Decimal |  | Solo lectura | dureza_simbolo | character varying |
| 22 | Sulfatos Simbolo<> | Enum |  | Entrada | sulfatos_simbolo | character varying |
| 23 | Sulfatos-Valor Numerico | Decimal |  | Entrada | sulfatos_numerico | numeric |
| 24 | Sulfatos | Text |  | Solo lectura | sulfatos_simbolo | character varying |
| 25 | Simbolo<> Cloruros | Enum |  | Entrada | cloruros_simbolo | character varying |
| 26 | Cloruros-Valor Numerico | Decimal |  | Entrada | cloruros_numerico | numeric |
| 27 | Cloruros | Decimal |  | Solo lectura | cloruros_numerico | numeric |
| 28 | Arsenico total<> Cloruros | Enum |  | Entrada | arsenico_total_simbolo | character varying |
| 29 | Arsenico total-Valor Numerico | Decimal |  | Entrada | arsenico_total_numerico | numeric |
| 30 | Arsenico total | Number |  | Solo lectura | arsenico_total_simbolo | character varying |
| 31 | Hierro total Simbolo<> | Enum |  | Entrada | hierro_total_simbolo | character varying |
| 32 | Hierro total-Valor Numerico | Decimal |  | Entrada | hierro_total_numerico | numeric |
| 33 | Hierro total | Number |  | Solo lectura | hierro_total_simbolo | character varying |
| 34 | Selenio total Simbolo<> | Enum |  | Entrada | selenio_total_simbolo | character varying |
| 35 | Selenio total-Valor Numerico | Decimal |  | Entrada | selenio_total_numerico | numeric |
| 36 | Selenio total | Number |  | Solo lectura | selenio_total_numerico | numeric |
| 37 | Magneso total Simbolo<> | Enum |  | Entrada | magneso_total_simbolo | character varying |
| 38 | Magneso total-Valor Numerico | Decimal |  | Entrada | magneso_total_numerico | numeric |
| 39 | Magneso total | Decimal |  | Solo lectura | magneso_total_numerico | numeric |
| 40 | Nitritos Simbolo<> | Enum |  | Entrada | nitritos_simbolo | character varying |
| 41 | Nitritos-Valor Numerico | Decimal |  | Entrada | nitritos_numerico | numeric |
| 42 | Nitritos | Decimal |  | Solo lectura | nitritos_numerico | numeric |
| 43 | Nitratos Simbolo<> | Enum |  | Entrada | nitratos_simbolo | character varying |
| 44 | Nitratos-Valor Numerico | Decimal |  | Entrada | nitratos_numerico | numeric |
| 45 | Nitratos | Text |  | Solo lectura | nitratos_simbolo | character varying |
| 46 | Conductividad Simbolo<> | Enum |  | Entrada | conductividad_simbolo | character varying |
| 47 | Conductividad-Valor Numerico | Decimal |  | Entrada | conductividad_numerico | numeric |
| 48 | Conductividad | Text |  | Solo lectura | conductividad_simbolo | character varying |
| 49 | Heterotrofos Simbolo<> | Enum |  | Entrada | heterotrofos_simbolo | character varying |
| 50 | Heterotrofos-Valor Numerico | Decimal |  | Entrada | heterotrofos_numerico | numeric |
| 51 | Heterotrofos | Text |  | Solo lectura | heterotrofos_simbolo | character varying |
| 52 | Mesofilos Simbolo<> | Enum |  | Entrada | mesofilos_simbolo | character varying |
| 53 | Mesofilos-Valor Numerico | Decimal |  | Entrada | mesofilos_numerico | numeric |
| 54 | Mesofilos | Text |  | Solo lectura | mesofilos_simbolo | character varying |
| 55 | Coliformes totales Simbolo<> | Enum |  | Entrada | coliformes_totales_simbolo | character varying |
| 56 | Coliformes totales-Valor Numerico | Decimal |  | Entrada | coliformes_totales_numerico | numeric |
| 57 | Coliformes totales | Text |  | Solo lectura | coliformes_totales_numerico | numeric |
| 58 | E coli Simbolo<> | Enum |  | Entrada | e_coli_simbolo | character varying |
| 59 | E coli-Valor Numerico | Decimal |  | Entrada | e_coli_numerico | numeric |
| 60 | E coli | Text |  | Solo lectura | e_coli_numerico | numeric |
| 61 | Pseudomona Simbolo<> | Enum |  | Entrada | pseudomona_simbolo | character varying |
| 62 | Pseudomona-Valor Numerico | Decimal |  | Entrada | pseudomona_numerico | numeric |
| 63 | Pseudomona | Text |  | Solo lectura | pseudomona_numerico | numeric |
| 64 | Aluminio_Simbolo<> | Enum |  | Entrada | aluminio_simbolo | character varying |
| 65 | Aluminio_Valor Numerico | Decimal |  | Entrada | aluminio_numerico | numeric |
| 66 | Aluminio | Text |  | Solo lectura | aluminio_numerico | numeric |
| 67 | Ortofosfato_Simbolo<> | Enum |  | Entrada | ortofosfato_simbolo | character varying |
| 68 | Ortofosfato_Numerico | Decimal |  | Entrada | ortofosfato_numerico | numeric |
| 69 | Ortofosfato | Text |  | Solo lectura | ortofosfato_simbolo | character varying |
| 70 | Mercurio_Simbolo<> | Text |  | Entrada | mercurio_simbolo | character varying |
| 71 | Mercurio_Numerico | Decimal |  | Entrada | mercurio_numerico | numeric |
| 72 | Mercurio | Text |  | Solo lectura | mercurio_numerico | numeric |
| 73 | Sodio_Simbolo<> | Enum |  | Entrada | sodio_simbolo | character varying |
| 74 | Sodio_Numerico | Decimal |  | Entrada | sodio_numerico | numeric |
| 75 | Sodio | Text |  | Solo lectura | sodio_numerico | numeric |
| 76 | Coliformes_Fecales_Simbolo<> | Enum |  | Entrada | coliformes_fecales_simbolo | character varying |
| 77 | Coliformes_Fecales_Numerico | Decimal |  | Entrada | coliformes_fecales_numerico | numeric |
| 78 | Coliformes_Fecales | Text |  | Solo lectura | coliformes_fecales_simbolo | character varying |
| 79 | Firma | Signature | Sí | Firma | firma | character varying |
| 80 | Observacion | LongText |  | Entrada | observacion | text |
| 81 | _ComputedKey | Text | Sí | Calculado (virtual) | — | — |

81 campos · 52 de entrada · 2 calculados.

### Mediciones in situ de agua Lourdes

Tabla `mediciones_in_situ_agua` · formulario `mediciones_in_situ_agua_Form` · todas las columnas · master_ga `lourdes_mediciones_in_situ_agua` (3574 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Mediciones in situ agua id | Text | Sí | Calculado | — | — |
| 3 | Fecha registro | Date | Sí | Solo lectura | fecha_registro | date |
| 4 | Ph Ptap Am | Decimal |  | Entrada | ph_ptap_am | numeric |
| 5 | Cloro ptap inicial | Decimal | Sí | Entrada | cloro_ptap_inicial | numeric |
| 6 | Hora de la Toma | DateTime |  | Entrada | hora_de_la_toma | time without time zone |
| 7 | Toma 1- PH galpon inicial | Decimal |  | Entrada | toma_1_ph_galpon_inicial | numeric |
| 8 | Toma 1- Cloro galpon inicial | Decimal |  | Entrada | toma_1_cloro_galpon_inicial | numeric |
| 9 | Toma 1- PH galpon final | Decimal |  | Entrada | toma_1_ph_galpon_final | numeric |
| 10 | Toma 1- Cloro galpon final | Decimal |  | Entrada | toma_1_cloro_galpon_final | numeric |
| 11 | Toma 2-Ph galpon inicial | Decimal |  | Entrada | toma_2_ph_galpon_inicial | numeric |
| 12 | Toma 2-Cloro galpon inicial | Decimal |  | Entrada | toma_2_cloro_galpon_inicial | numeric |
| 13 | Toma 2-Ph galpon final | Decimal |  | Entrada | toma_2_ph_galpon_final | numeric |
| 14 | Toma 2- Cloro galpon final | Decimal |  | Entrada | toma_2_cloro_galpon_final | numeric |
| 15 | Cloro (Gr) | Decimal |  | Entrada | — | — |
| 16 | Cal hidratada (gr) | Decimal |  | Entrada | cal_hidratada_gr * | numeric |
| 17 | Sulfato de Aluminio (gr) | Decimal |  | Entrada | sulfato_de_aluminio_gr * | numeric |
| 18 | Peróxido (gr) | Decimal |  | Entrada | — | — |
| 19 | Firma | Signature | Sí | Firma | firma | text |
| 20 | Promedio Toma final PH | Decimal |  | Solo lectura | promedio_toma_final_ph | numeric |
| 21 | Promedio Cloro Inicial | Decimal |  | Solo lectura | promedio_cloro_inicial | numeric |
| 22 | Promedio Cloro Total | Decimal |  | Solo lectura | promedio_cloro_total | numeric |
| 23 | Observacion | LongText |  | Entrada | observacion | text |
| 24 | Promedio Cloro Final | Decimal |  | Solo lectura | promedio_cloro_final | numeric |

24 campos · 16 de entrada · 1 calculados.

**Entradas sin columna en la BD (2):** `Cloro (Gr)`, `Peróxido (gr)`

### Análisis aguas residuales

Tabla `analisis_agua_residual_lourdes` · formulario `analisis_agua_residual_lourdes_Form` · orden del formulario · master_ga `lourdes_analisis_agua_residual` (1 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | Fecha_Informe | Date | Sí | Calculado | fecha_informe | date |
| 2 | Fecha_toma | Date |  | Entrada | fecha_toma | date |
| 3 | Fecha_resultado_lab | Date |  | Entrada | fecha_resultado_lab | date |
| 4 | Tipo_agua | Text |  | Entrada | tipo_agua | text |
| 5 | Caudal | Decimal |  | Entrada | caudal | numeric |
| 6 | Ph | Decimal |  | Entrada | ph | numeric |
| 7 | Temperatura | Decimal |  | Entrada | temperatura | numeric |
| 8 | Obos | Text |  | Solo lectura | obos_numerico | numeric |
| 9 | Oqo_numerico | Decimal |  | Entrada | oqo_numerico | numeric |
| 10 | Oqo_simbolo | Enum |  | Entrada | oqo_simbolo | character varying |
| 11 | Oqo | Text |  | Solo lectura | oqo_numerico | numeric |
| 12 | Fluoruros_numerico | Decimal |  | Entrada | fluoruros_numerico | numeric |
| 13 | Fluoruros_simbolo | Enum |  | Entrada | fluoruros_simbolo | character varying |
| 14 | Fluoruros | Text |  | Solo lectura | fluoruros_simbolo | character varying |
| 15 | Grasas_y_aceites_numerico | Decimal |  | Entrada | grasas_y_aceites_numerico | numeric |
| 16 | Grasas_y_aceites_simbolo | Enum |  | Entrada | grasas_y_aceites_simbolo | character varying |
| 17 | Grasas_y_aceites | Text |  | Solo lectura | grasas_y_aceites_simbolo | character varying |
| 18 | hidrocarburos_numerico | Decimal |  | Entrada | hidrocarburos_numerico | numeric |
| 19 | Hidrocarburos_simbolo | Enum |  | Entrada | hidrocarburos_simbolo | character varying |
| 20 | Hidrocarburos | Text |  | Solo lectura | hidrocarburos_numerico | numeric |
| 21 | Hierro_total_numerico | Decimal |  | Entrada | hierro_total_numerico | numeric |
| 22 | Hierro_total_simbolo | Enum |  | Entrada | hierro_total_simbolo | character varying |
| 23 | Hierro_total | Text |  | Solo lectura | hierro_total_simbolo | character varying |
| 24 | Plomo_total_numerico | Decimal |  | Entrada | plomo_total_numerico | numeric |
| 25 | Plomo_total_simbolo | Enum |  | Entrada | plomo_total_simbolo | character varying |
| 26 | Plomo_total | Text |  | Solo lectura | plomo_total_numerico | numeric |
| 27 | Sólidos_suspendidos_numerico | Decimal |  | Entrada | solidos_suspendidos_numerico | numeric |
| 28 | Sólidos suspendidos totales | Text |  | Solo lectura | — | — |
| 29 | Sólidos_suspendidos_simbolo | Enum |  | Entrada | solidos_suspendidos_simbolo | character varying |
| 30 | sulfuros_numerico | Decimal |  | Entrada | sulfuros_numerico | numeric |
| 31 | sulfuros_simbolo | Enum |  | Entrada | sulfuros_simbolo | character varying |
| 32 | Sulfuros | Text |  | Solo lectura | sulfuros_simbolo | character varying |
| 33 | Firma | Signature |  | Firma | firma | text |
| 34 | Observacion | LongText |  | Entrada | observacion | text |

34 campos · 23 de entrada · 1 calculados.

### Análisis de laboratorio en pollinaza

Tabla `Analisis_pollinaza_laboratorio` · formulario `Analisis_pollinaza_laboratorio_Form` · todas las columnas · master_ga `lourdes_analisis_pollinaza_laboratorio` (11 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number | Sí | Solo lectura | — | — |
| 2 | Analisis pollinaza lab id | Text | Sí | Solo lectura | analisis_pollinaza_lab_id | character varying |
| 3 | Fecha | Date | Sí | Calculado | fecha | date |
| 4 | Fecha Informe | Date |  | Entrada | fecha_informe | date |
| 5 | Calcio total | Decimal |  | Entrada | calcio_total | numeric |
| 6 | Magnesio total | Decimal |  | Entrada | magnesio_total | numeric |
| 7 | Potasio total | Decimal |  | Entrada | potasio_total | numeric |
| 8 | Sodio total | Decimal |  | Entrada | sodio_total | numeric |
| 9 | Zinc total | Decimal |  | Entrada | zinc_total | numeric |
| 10 | Cenizas | Decimal |  | Entrada | cenizas | numeric |
| 11 | Cic | Decimal |  | Entrada | cic | numeric |
| 12 | Cic/co | Decimal |  | Entrada | cic_co | numeric |
| 13 | Carbono organico oxidable total | Decimal |  | Entrada | carbono_organico_oxidable_total | numeric |
| 14 | Conductividad | Decimal |  | Entrada | conductividad | numeric |
| 15 | Cra | Decimal |  | Entrada | cra | numeric |
| 16 | Densidad | Decimal |  | Entrada | densidad | numeric |
| 17 | Fosforo total | Decimal |  | Entrada | fosforo_total | numeric |
| 18 | Humedad | Decimal |  | Entrada | humedad | numeric |
| 19 | Nitrogeno organico total | Decimal |  | Entrada | nitrogeno_organico_total | numeric |
| 20 | Ph | Decimal |  | Entrada | ph | numeric |
| 21 | Relacion c/n | Decimal |  | Entrada | relacion_c_n | numeric |
| 22 | Mesofilos | Text |  | Entrada | mesofilos | text |
| 23 | Termofilos | Text |  | Entrada | termofilos | text |
| 24 | Mohos | Text |  | Entrada | mohos | text |
| 25 | Levaduras | Text |  | Entrada | levaduras | text |
| 26 | Enterobacterias | Text |  | Entrada | enterobacterias | text |
| 27 | Salmonella | Enum |  | Entrada | salmonella | text |
| 28 | Silicio | Text |  | Entrada | silicio | text |
| 29 | Boro | Text |  | Entrada | boro | text |
| 30 | Hierro | Text |  | Entrada | hierro | text |
| 31 | Cobre | Text |  | Entrada | cobre | text |
| 32 | Cadmio | Text |  | Entrada | cadmio | text |
| 33 | Plomo | Text |  | Entrada | plomo | text |
| 34 | Niquel | Text |  | Entrada | niquel | text |
| 35 | Mercurio | Text |  | Entrada | mercurio | text |
| 36 | Arsenico | Text |  | Entrada | arsenico | text |
| 37 | Manganeso | Text |  | Entrada | manganeso | text |
| 38 | Coliformes totales valor numerico | Text |  | Solo lectura | coliformes_totales_valor_numerico | numeric |
| 39 | Coliformes totales | Text |  | Entrada | coliformes_totales_simbolo | character varying |
| 40 | Coliformes totales simbolo | Enum |  | Entrada | coliformes_totales_simbolo | character varying |
| 41 | Coliformes fecales valor numerico | Text |  | Solo lectura | coliformes_fecales_valor_numerico | numeric |
| 42 | Coliformes fecales | Text |  | Entrada | coliformes_fecales_simbolo | character varying |
| 43 | Coliformes fecales simbolo | Enum |  | Entrada | coliformes_fecales_simbolo | character varying |
| 44 | E.coli valor numerico | Text |  | Solo lectura | e_coli_valor_numerico | numeric |
| 45 | E.coli | Text |  | Entrada | e_coli_simbolo | character varying |
| 46 | E.coli simbolo | Enum |  | Entrada | e_coli_simbolo | character varying |
| 47 | Nematodos | Enum |  | Entrada | nematodos | text |
| 48 | Hongo fitopatogeno valor numerico | Text |  | Solo lectura | hongo_fitopatogeno_valor_numerico | numeric |
| 49 | Hongo fitopatogeno | Text |  | Entrada | hongo_fitopatogeno_simbolo | character varying |
| 50 | Hongo fitopatogeno simbolo | Enum |  | Entrada | hongo_fitopatogeno_simbolo | character varying |
| 51 | Firma | Signature | Sí | Firma | firma | text |
| 52 | Observacion | LongText |  | Entrada | observacion | text |

52 campos · 44 de entrada · 1 calculados.

### Residuos sólidos Lourdes

Tabla `Residuos_solidos` · formulario `Residuos_solidos_Form` · todas las columnas · master_ga `lourdes_residuos_solidos` (1795 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Residuos solidos id | Text | Sí | Calculado | — | — |
| 3 | Fecha | Date | Sí | Calculado | fecha | date |
| 4 | Num aves inicial | Number |  | Entrada | num_aves_inicial | integer |
| 5 | Num aves final | Number |  | Entrada | num_aves_final | integer |
| 6 | Num empleados | Number |  | Entrada | num_empleados | integer |
| 7 | Cant residuos ordinarios | Decimal |  | Entrada | cant_residuos_ordinarios | numeric |
| 8 | Cant residuos peligrosos | Decimal |  | Entrada | cant_residuos_peligrosos | numeric |
| 9 | Cant residuos reciclables | Decimal |  | Entrada | cant_residuos_reciclables | numeric |
| 10 | Cant residuos organicos comedor | Decimal |  | Entrada | cant_residuos_organicos_comedor | numeric |
| 11 | Aves muertas | Decimal |  | Entrada | aves_muertas | numeric |
| 12 | Total residuos generados | Decimal |  | Calculado | total_residuos_generados | numeric |
| 13 | Porcentaje aprovechamiento residuos | Decimal |  | Calculado | porcentaje_aprovechamiento_residuos | numeric |
| 14 | Total residuos aprovechados | Decimal |  | Calculado | total_residuos_aprovechados | numeric |
| 15 | Ind residuos ordinarios | Decimal |  | Calculado | ind_residuos_ordinarios | numeric |
| 16 | Ind residuos peligrosos | Decimal |  | Calculado | ind_residuos_peligrosos | numeric |
| 17 | Ind residuos reciclables | Decimal |  | Calculado | ind_residuos_reciclables | numeric |
| 18 | Ind mortalidad | Decimal |  | Calculado | ind_mortalidad | numeric |
| 19 | Kg mortalidad | Decimal |  | Calculado | kg_mortalidad | numeric |
| 20 | Cantidad residuos compostados | Decimal |  | Entrada | cantidad_residuos_compostados | numeric |
| 21 | Certificado Emitido | File |  | Archivo | certificado_emitido | character varying |
| 22 | Firma | Signature | Sí | Firma | firma | text |
| 23 | Observacion | LongText |  | Entrada | observacion | text |

23 campos · 10 de entrada · 10 calculados.

### Consumo de combustible

Tabla `Consu_combustible` · formulario `Consu_combustible_Form` · todas las columnas · master_ga `lourdes_consu_combustible` (3573 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Consu combustible id | Text | Sí | Solo lectura | — | — |
| 3 | Fecha | Date | Sí | Solo lectura | fecha | date |
| 4 | AGREGAR RECARGO TANQUE 1 | Number |  | Entrada | agregar_recargo_tanque_1 | numeric |
| 5 | Lectura contador GLP Tanque 1 | Number |  | Entrada | lectura_contador_glp_tanque_1 | numeric |
| 6 | Lectura contador+Recargo GLP Tanque 1 | Number |  | Solo lectura | — | — |
| 7 | Consu GLP Tanque 1 | Text |  | Solo lectura | — | — |
| 8 | AGREGAR RECARGO TANQUE 2 | Number |  | Entrada | agregar_recargo_tanque_2 | numeric |
| 9 | Lectura contador GLP Tanque 2 | Number |  | Entrada | lectura_contador_glp_tanque_2 | numeric |
| 10 | Lectura contador+Recargo GLP Tanque 2 | Number | Sí | Solo lectura | — | — |
| 11 | Consu GLP Tanque 2 | Text |  | Solo lectura | — | — |
| 12 | Consumo GLP TOTAL | Number | Sí | Solo lectura | — | — |
| 13 | Consu energia epm kw | Decimal |  | Entrada | consu_energia_epm_kw | numeric |
| 14 | Consu glp kw | Decimal |  | Calculado | consu_glp_kw | numeric |
| 15 | CAMBIO DE VALVULAS | Enum |  | Entrada | cambio_de_valvulas | character varying |
| 16 | PRUEBA QUINQUENAL | Enum |  | Entrada | prueba_quinquenal | character varying |
| 17 | RETIRO DE SEDIMENTO | Enum |  | Entrada | retiro_de_sedimento | character varying |
| 18 | LIMPIEZA | Enum |  | Entrada | limpieza | character varying |
| 19 | TIPO MANTENIMIENTO | Enum |  | Entrada | tipo_mantenimiento | character varying |
| 20 | OBSERVACION | LongText |  | Entrada | observacion | text |
| 21 | Firma | Signature |  | Firma | firma | text |

21 campos · 11 de entrada · 1 calculados.

### Trazabilidad de pollinaza

Tabla `Parametros_Pollinaza` · formulario `Parametros_Pollinaza_Form` · todas las columnas · master_ga `lourdes_parametros_pollinaza` (489 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | id_para_pollinaza | Text | Sí | Calculado | — | — |
| 3 | Fecha | Date | Sí | Calculado | fecha | date |
| 4 | Hora inicial Am | Time |  | Entrada | hora_inicial_am | time without time zone |
| 5 | Toma 1 Temperatura C° Am Galpon 1 | Decimal |  | Entrada | toma_1_temp_am_galpon_1 | numeric |
| 6 | Toma 2 Temperatura C° Am Galpon 1 | Decimal | Sí | Entrada | toma_2_temp_am_galpon_1 | numeric |
| 7 | Promedio Temperatura C° Am Galpon 1 | Decimal |  | Solo lectura | — | — |
| 8 | Toma 1 Temperatura C° Am Galpon 2 | Decimal |  | Entrada | toma_1_temp_am_galpon_2 | numeric |
| 9 | Toma 2 Temperatura C° Am Galpon 2 | Decimal | Sí | Entrada | toma_2_temp_am_galpon_2 | numeric |
| 10 | Promedio Temperatura C° Am Galpon 2 | Decimal |  | Solo lectura | — | — |
| 11 | % De Humedad Estacion Inicial | Decimal |  | Calculado | — | — |
| 12 | Hora Final | Time |  | Entrada | hora_final | time without time zone |
| 13 | Toma 1 Temperatura C° Pm Galpon 1 | Decimal | Sí | Entrada | toma_1_temp_pm_galpon_1 | numeric |
| 14 | Toma 2 Temperatura C° Pm Galpon 1 | Decimal |  | Entrada | toma_2_temp_pm_galpon_1 | numeric |
| 15 | Promedio Temperatura C° Pm Galpon 1 | Decimal | Sí | Solo lectura | — | — |
| 16 | Toma 1 Temperatura C° Pm Galpon 2 | Decimal | Sí | Entrada | toma_1_temp_pm_galpon_2 | numeric |
| 17 | Toma 2 Temperatura C° Pm  Galpon 2 | Decimal |  | Entrada | toma_2_temp_pm_galpon_2 | numeric |
| 18 | Promedio Temperatura C° Pm Galpon 2 | Decimal |  | Solo lectura | — | — |
| 19 | % de Humedad Estacion final | Decimal |  | Calculado | — | — |
| 20 | SALIDA (bultos) | Decimal |  | Entrada | — | — |
| 21 | Observacion | Text |  | Entrada | observacion | text |
| 22 | Firma | Signature | Sí | Firma | firma | text |

22 campos · 12 de entrada · 4 calculados.

**Entradas sin columna en la BD (1):** `SALIDA (bultos)`


## Vargas

### Consumo de agua Vargas

Tabla `consumo_agua` · formulario `Consumo_agua_vargas_Form` · todas las columnas · master_ga `vargas_consumo_agua` (2190 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number | Sí | Solo lectura | — | — |
| 2 | Vargas_ID | Text | Sí | Solo lectura | vargas_id | character varying |
| 3 | Fecha registro | Date | Sí | Calculado | fecha_registro | date |
| 4 | Lectura_contador_aves | Decimal |  | Entrada | lectura_contador_aves | numeric |
| 5 | Consu_m3_aves | Decimal |  | Solo lectura | — | — |
| 6 | Consu_litro_aves | Decimal |  | Solo lectura | — | — |
| 7 | Contador_agua_domestico oficinas | Decimal | Sí | Entrada | contador_agua_domestico_oficinas | numeric |
| 8 | Consu_m3_domestico | Decimal |  | Solo lectura | — | — |
| 9 | Consu_litro_domestico | Decimal |  | Solo lectura | — | — |
| 10 | Contador_Mortalidad | Decimal |  | Entrada | contador_mortalidad | numeric |
| 11 | Consumo_Mortalidad_m3 | Decimal |  | Solo lectura | — | — |
| 12 | Consumo_Mortalidad_litros | Decimal |  | Solo lectura | — | — |
| 13 | Lectura_contador_lavanderia | Decimal |  | Entrada | lectura_contador_lavanderia | numeric |
| 14 | Consu_m3_lavanderia | Decimal |  | Solo lectura | — | — |
| 15 | Consu_litro_lavanderia | Decimal |  | Solo lectura | — | — |
| 16 | Num_aves_final | Number |  | Entrada | num_aves_final | integer |
| 17 | Ind_consu_agua_gremio | Decimal |  | Solo lectura | ind_consu_agua_gremio | numeric |
| 18 | Ind_consu_agua | Decimal |  | Solo lectura | ind_consu_agua | numeric |
| 19 | Firma | Signature | Sí | Firma | firma | text |
| 20 | Observacion | LongText |  | Entrada | observacion | text |

20 campos · 6 de entrada · 1 calculados.

### Análisis de laboratorio agua

Tabla `analisis_agua_laboratorio` · formulario `analisis_agua_laboratorio_Form` · todas las columnas · master_ga `vargas_analisis_agua_laboratorio` (127 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number | Sí | Solo lectura | — | — |
| 2 | Analisis agua id | Text | Sí | Calculado | analisis_agua_id | character varying |
| 3 | Fecha toma | Date | Sí | Calculado | fecha_toma | date |
| 4 | Fecha Informe | Date |  | Entrada | fecha_informe | date |
| 5 | Tipo agua | Enum | Sí | Entrada | tipo_agua | character varying |
| 6 | Ph | Decimal |  | Entrada | ph | character varying |
| 7 | Temperatura | Decimal |  | Entrada | temperatura | character varying |
| 8 | Color Simbolo<> | Enum |  | Entrada | color_simbolo | character varying |
| 9 | Color-Valor Numerico | Decimal |  | Entrada | color_valor_numerico | numeric |
| 10 | Color | Text |  | Solo lectura | color_simbolo | character varying |
| 11 | Turbiedad Simbolo<> | Enum |  | Entrada | turbiedad_simbolo | character varying |
| 12 | Turbiedad-Valor Numerico | Decimal |  | Entrada | turbiedad_valor_numerico | numeric |
| 13 | Turbiedad | Decimal |  | Solo lectura | turbiedad_simbolo | character varying |
| 14 | Cloro residual Simbolo<> | Enum |  | Entrada | cloro_residual_simbolo | character varying |
| 15 | Cloro residual-Valor Numerico | Decimal |  | Entrada | cloro_residual_valor_numerico | numeric |
| 16 | Cloro residual | Decimal |  | Solo lectura | cloro_residual_simbolo | character varying |
| 17 | Alcalinidad  Simbolo<> | Enum |  | Entrada | alcalinidad_simbolo | character varying |
| 18 | Alcalinidad-Valor Numerico | Decimal |  | Entrada | alcalinidad_valor_numerico | numeric |
| 19 | Alcalinidad | Decimal |  | Solo lectura | alcalinidad_simbolo | character varying |
| 20 | Dureza Simbolo<> | Enum |  | Entrada | dureza_simbolo | character varying |
| 21 | Dureza-Valor Numerico | Decimal |  | Entrada | dureza_valor_numerico | numeric |
| 22 | Dureza | Decimal |  | Solo lectura | dureza_simbolo | character varying |
| 23 | fosfatos Simbolo<> | Enum |  | Entrada | fosfatos_simbolo | character varying |
| 24 | fosfatos-Valor Numerico | Decimal |  | Entrada | fosfatos_valor_numerico | numeric |
| 25 | fosfatos | Decimal |  | Solo lectura | fosfatos_simbolo | character varying |
| 26 | Sulfatos Simbolo<> | Enum |  | Entrada | sulfatos_simbolo | character varying |
| 27 | Sulfatos-Valor Numerico | Decimal |  | Entrada | sulfatos_valor_numerico | numeric |
| 28 | Sulfatos | Decimal |  | Solo lectura | sulfatos_simbolo | character varying |
| 29 | Simbolo<> Cloruros | Enum |  | Entrada | simbolo_cloruros | character varying |
| 30 | Cloruros-Valor Numerico | Decimal |  | Entrada | cloruros_valor_numerico | numeric |
| 31 | Cloruros | Decimal |  | Solo lectura | — | — |
| 32 | fosforo Simbolo<> | Enum |  | Entrada | fosforo_simbolo | character varying |
| 33 | fosforo-Valor Numerico | Decimal |  | Entrada | fosforo_valor_numerico | numeric |
| 34 | fosforo reactivo soluble | Decimal |  | Solo lectura | — | — |
| 35 | arsenico Simbolo<> | Enum |  | Entrada | arsenico_simbolo | character varying |
| 36 | arsenico-Valor Numerico | Decimal |  | Entrada | arsenico_valor_numerico | numeric |
| 37 | arsernico | Decimal |  | Solo lectura | — | — |
| 38 | Hierro total-Valor Numerico | Decimal |  | Entrada | hierro_total_valor_numerico | numeric |
| 39 | Hierro total | Decimal |  | Solo lectura | — | — |
| 40 | Selenio Simbolo<> | Enum |  | Entrada | selenio_simbolo | character varying |
| 41 | Selenio  total-Valor Numerico | Decimal |  | Entrada | selenio_total_valor_numerico | numeric |
| 42 | Selenio total | Decimal |  | Solo lectura | — | — |
| 43 | Magnesio total Simbolo<> | Text |  | Entrada | magnesio_total_simbolo | character varying |
| 44 | Magnesio total-Valor Numerico | Decimal |  | Entrada | magnesio_total_valor_numerico | numeric |
| 45 | Magnesio total | Number |  | Solo lectura | magnesio_total_simbolo | character varying |
| 46 | Nitritos Simbolo<> | Enum |  | Entrada | nitritos_simbolo | character varying |
| 47 | Nitritos-Valor Numerico | Decimal |  | Entrada | nitritos_valor_numerico | numeric |
| 48 | Nitritos | Decimal |  | Solo lectura | nitritos_simbolo | character varying |
| 49 | Nitratos Simbolo<> | Enum |  | Entrada | nitratos_simbolo | character varying |
| 50 | Nitratos-Valor Numerico | Decimal |  | Entrada | nitratos_valor_numerico | numeric |
| 51 | Nitratos | Decimal |  | Solo lectura | nitratos_simbolo | character varying |
| 52 | Conductividad Simbolo<> | Enum |  | Entrada | conductividad_simbolo | character varying |
| 53 | Conductividad-Valor Numerico | Decimal |  | Entrada | conductividad_valor_numerico | numeric |
| 54 | Conductividad | Decimal |  | Solo lectura | conductividad_simbolo | character varying |
| 55 | Heterotrofos Simbolo<> | Enum |  | Entrada | heterotrofos_simbolo | character varying |
| 56 | Heterotrofos-Valor Numerico | Decimal |  | Entrada | heterotrofos_valor_numerico | numeric |
| 57 | Heterotrofos | Decimal |  | Solo lectura | heterotrofos_simbolo | character varying |
| 58 | Mesofilos Simbolo<> | Enum |  | Entrada | mesofilos_simbolo | character varying |
| 59 | Mesofilos-Valor Numerico | Decimal |  | Entrada | mesofilos_valor_numerico | numeric |
| 60 | Mesofilos | Decimal |  | Solo lectura | mesofilos_simbolo | character varying |
| 61 | Coliformes totales Simbolo<> | Enum |  | Entrada | coliformes_totales_simbolo | character varying |
| 62 | Coliformes totales-Valor Numerico | Decimal |  | Entrada | coliformes_totales_valor_numerico | numeric |
| 63 | Coliformes totales | Decimal |  | Solo lectura | coliformes_totales_simbolo | character varying |
| 64 | E coli Simbolo<> | Enum |  | Entrada | e_coli_simbolo | character varying |
| 65 | E coli-Valor Numerico | Decimal |  | Entrada | e_coli_valor_numerico | numeric |
| 66 | E coli | Decimal |  | Solo lectura | e_coli_simbolo | character varying |
| 67 | Pseudomona Simbolo<> | Enum |  | Entrada | pseudomona_simbolo | character varying |
| 68 | Pseudomona-Valor Numerico | Decimal |  | Entrada | pseudomona_valor_numerico | numeric |
| 69 | Pseudomona | Decimal |  | Solo lectura | pseudomona_simbolo | character varying |
| 70 | Olor y Sabor Simbolo<> | Enum |  | Entrada | olor_y_sabor_simbolo | character varying |
| 71 | Olor y Sabor-Valor Numerico | Decimal |  | Entrada | olor_y_sabor_valor_numerico | numeric |
| 72 | Olor y Sabor | Decimal |  | Solo lectura | olor_y_sabor_simbolo | character varying |
| 73 | Antimonio Simbolo<> | Enum |  | Entrada | antimonio_simbolo | character varying |
| 74 | Antimonio-Valor Numerico | Decimal |  | Entrada | antimonio_valor_numerico | numeric |
| 75 | Antimonio | Decimal |  | Solo lectura | antimonio_simbolo | character varying |
| 76 | Bario Simbolo<> | Enum |  | Entrada | bario_simbolo | character varying |
| 77 | Bario-Valor Numerico | Decimal |  | Entrada | bario_valor_numerico | numeric |
| 78 | Bario | Decimal |  | Solo lectura | bario_simbolo | character varying |
| 79 | Cadmio Simbolo<> | Enum |  | Entrada | cadmio_simbolo | character varying |
| 80 | Cadmio Valor Numerico | Decimal |  | Entrada | cadmio_valor_numerico | numeric |
| 81 | Cadmio | Decimal |  | Solo lectura | cadmio_simbolo | character varying |
| 82 | Cianuro libre y disociable Simbolo<> | Enum |  | Entrada | cianuro_libre_y_disociable_simbolo | character varying |
| 83 | Cianuro libre y disociable Valor Numerico | Decimal |  | Entrada | cianuro_libre_y_disociable_valor_numerico | numeric |
| 84 | Cianuro libre y disociable | Decimal |  | Solo lectura | cianuro_libre_y_disociable_simbolo | character varying |
| 85 | Cobre Simbolo<> | Enum |  | Entrada | cobre_simbolo | character varying |
| 86 | Cobre Valor Numerico | Decimal |  | Entrada | cobre_valor_numerico | numeric |
| 87 | Cobre | Decimal |  | Solo lectura | cobre_simbolo | character varying |
| 88 | Cromo total Simbolo<> | Enum |  | Entrada | cromo_total_simbolo | character varying |
| 89 | Cromo total Valor Numerico | Decimal |  | Entrada | cromo_total_valor_numerico | numeric |
| 90 | Cromo total | Decimal |  | Solo lectura | cromo_total_simbolo | character varying |
| 91 | Mercurio Simbolo<> | Enum |  | Entrada | mercurio_simbolo | character varying |
| 92 | Mercurio Valor Numerico | Decimal |  | Entrada | mercurio_valor_numerico | numeric |
| 93 | Mercurio | Decimal |  | Solo lectura | mercurio_simbolo | character varying |
| 94 | Niquel Simbolo<> | Enum |  | Entrada | niquel_simbolo | character varying |
| 95 | Niquel Valor Numerico | Decimal |  | Entrada | niquel_valor_numerico | numeric |
| 96 | Niquel | Decimal |  | Solo lectura | niquel_simbolo | character varying |
| 97 | Plomo Simbolo<> | Enum |  | Entrada | plomo_simbolo | character varying |
| 98 | Plomo Valor Numerico | Decimal |  | Entrada | plomo_valor_numerico | numeric |
| 99 | Plomo | Decimal |  | Solo lectura | plomo_simbolo | character varying |
| 100 | Trihalometanos Totales  Simbolo<> | Enum |  | Entrada | trihalometanos_totales_simbolo | character varying |
| 101 | Trihalometanos Totales  Valor Numerico | Decimal |  | Entrada | trihalometanos_totales_valor_numerico | numeric |
| 102 | Trihalometanos Totales | Decimal |  | Solo lectura | trihalometanos_totales_simbolo | character varying |
| 103 | Hidrocarburos Aromaticos Polici­clicos Simbolo<> | Enum |  | Entrada | hidrocarburos_aromaticos_policiclicos_simbolo | character varying |
| 104 | Hidrocarburos Aromaticos Polici­clicos Valor Numerico | Decimal |  | Entrada | hidrocarburos_aromaticos_policiclicos_valor_numerico | numeric |
| 105 | Hidrocarburos Aromaticos Polici­clicos | Decimal |  | Solo lectura | hidrocarburos_aromaticos_policiclicos_simbolo | character varying |
| 106 | Carbono Organico Total Simbolo <> | Enum |  | Entrada | carbono_organico_total_simbolo | character varying |
| 107 | Carbono Organico Total Valor NUmerico | Decimal |  | Entrada | carbono_organico_total_valor_numerico | numeric |
| 108 | Carbono Organico Total | Decimal |  | Solo lectura | carbono_organico_total_simbolo | character varying |
| 109 | Fluoruros Simbolo <> | Enum |  | Entrada | fluoruros_simbolo | character varying |
| 110 | Fluoruros Valor NUmerico | Decimal |  | Entrada | fluoruros_valor_numerico | numeric |
| 111 | Fluoruros Total | Decimal |  | Solo lectura | — | — |
| 112 | Calcio Simbolo <> | Enum |  | Entrada | calcio_simbolo | character varying |
| 113 | Calcio NUmerico | Decimal |  | Entrada | calcio_numerico | character varying |
| 114 | Calcio Total | Decimal |  | Solo lectura | — | — |
| 115 | Aluminio Simbolo <> | Enum |  | Entrada | aluminio_simbolo | character varying |
| 116 | Aluminio NUmerico | Decimal |  | Entrada | aluminio_numerico | character varying |
| 117 | Aluminio Total | Decimal |  | Solo lectura | — | — |
| 118 | Manganeso Simbolo <> | Enum |  | Entrada | manganeso_simbolo | character varying |
| 119 | Manganeso NUmerico | Decimal |  | Entrada | manganeso_numerico | character varying |
| 120 | Manganeso Total | Decimal |  | Solo lectura | — | — |
| 121 | Molibdeno Simbolo <> | Enum |  | Entrada | molibdeno_simbolo | character varying |
| 122 | Molibdeno NUmerico | Decimal |  | Entrada | molibdeno_numerico | character varying |
| 123 | Molibdeno Total | Decimal |  | Solo lectura | — | — |
| 124 | Zinc Simbolo <> | Enum |  | Entrada | zinc_simbolo | character varying |
| 125 | Zinc NUmerico | Decimal |  | Entrada | zinc_numerico | character varying |
| 126 | Zinc Total | Decimal |  | Solo lectura | — | — |
| 127 | Escherichia coli Simbolo <> | Enum |  | Entrada | escherichia_coli_simbolo | character varying |
| 128 | Escherichia coli Valor NUmerico | Decimal |  | Entrada | escherichia_coli_valor_numerico | numeric |
| 129 | Escherichia coli Total | Decimal |  | Solo lectura | — | — |
| 130 | Giardia Simbolo <> | Enum |  | Entrada | giardia_simbolo | character varying |
| 131 | Giardia NUmerico | Decimal |  | Entrada | giardia_numerico | character varying |
| 132 | Giardia Total | Decimal |  | Solo lectura | — | — |
| 133 | Cryptosporidium Simbolo <> | Enum |  | Entrada | cryptosporidium_simbolo | character varying |
| 134 | Cryptosporidium Valor NUmerico | Decimal |  | Entrada | cryptosporidium_valor_numerico | numeric |
| 135 | Cryptosporidium Total | Decimal |  | Solo lectura | — | — |
| 136 | Salmonela Simbolo <> | Enum |  | Entrada | salmonela_simbolo | character varying |
| 137 | Salmonela Valor NUmerico | Decimal |  | Entrada | salmonela_valor_numerico | numeric |
| 138 | Salmonela Total | Number |  | Solo lectura | — | — |
| 139 | Sodio_Simbolo <> | Enum |  | Entrada | sodio_simbolo | character varying |
| 140 | Sodio_Valor NUmerico | Decimal |  | Entrada | sodio_valor_numerico | numeric |
| 141 | Sodio_Total | Number |  | Solo lectura | — | — |
| 142 | Ortofosfatos_Simbolo <> | Enum |  | Entrada | ortofosfatos_simbolo | character varying |
| 143 | Ortofosfatos_Valor NUmerico | Decimal |  | Entrada | ortofosfatos_valor_numerico | numeric |
| 144 | Ortofosfatos_Total | Text |  | Solo lectura | — | — |
| 145 | Coliformes_Fecales_Simbolo <> | Enum |  | Entrada | coliformes_fecales_simbolo | character varying |
| 146 | Coliformes_Fecales_Valor NUmerico | Decimal |  | Entrada | coliformes_fecales_valor_numerico | numeric |
| 147 | Coliformes_Fecales_Total | Text |  | Solo lectura | — | — |
| 148 | DQO (mg02/L) | Text |  | Entrada | dqo_simbolo | character varying |
| 149 | DQO (mg02/L) simbolo | Enum |  | Entrada | dqo_simbolo | character varying |
| 150 | DQO (mg02/L) valor númerico | Decimal |  | Entrada | dqo_valor_n_merico * | character varying |
| 151 | DBO (mg02/L) | Text |  | Entrada | dbo_simbolo | character varying |
| 152 | DBO (mg02/L) simbolo | Enum |  | Entrada | dbo_simbolo | character varying |
| 153 | DBO (mg02/L) valor númerico | Decimal |  | Entrada | dbo_valor_n_merico * | character varying |
| 154 | Grasas y aceites (mg/L) | Text |  | Entrada | grasas_y_aceites_simbolo | character varying |
| 155 | Grasas y aceites (mg/L) simbolo | Enum |  | Entrada | grasas_y_aceites_simbolo | character varying |
| 156 | Grasas y aceites (mg/L) valor númerico | Decimal |  | Entrada | grasas_y_aceites_valor_n_merico * | character varying |
| 157 | INDICADOR_PH_VARGAS Simbolo <> | Enum |  | Entrada | indicador_ph_vargas_simbolo | character varying |
| 158 | INDICADOR_PH_VARGAS Valor NUmerico | Decimal |  | Entrada | indicador_ph_vargas_valor_numerico | numeric |
| 159 | INDICADOR_PH_VARGAS Total | Decimal |  | Solo lectura | — | — |
| 160 | INDICADOR_CLORO_VARGAS Simbolo <> | Enum |  | Entrada | indicador_cloro_vargas_simbolo | character varying |
| 161 | INDICADOR_CLORO_VARGAS Valor NUmerico | Decimal |  | Entrada | indicador_cloro_vargas_valor_numerico | numeric |
| 162 | INDICADOR_CLORO_VARGAS Total | Decimal |  | Solo lectura | — | — |
| 163 | INDICADOR_HIERRO_VARGAS Simbolo <> | Enum |  | Entrada | indicador_hierro_vargas_simbolo | character varying |
| 164 | INDICADOR_HIERRO_VARGAS Valor NUmerico | Decimal |  | Entrada | indicador_hierro_vargas_valor_numerico | numeric |
| 165 | INDICADOR_HIERRO_VARGAS Total | Decimal |  | Solo lectura | — | — |
| 166 | Firma | Signature | Sí | Firma | firma | text |
| 167 | Observacion | LongText |  | Entrada | observacion | text |

167 campos · 113 de entrada · 2 calculados.

### Mediciones in situ de agua Vargas

Tabla `mediciones_in_situ_agua` · formulario `mediciones_in_situ_agua_Form` · orden del formulario · master_ga `vargas_mediciones_in_situ_agua` (1826 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | Fecha registro | Date | Sí | Calculado | fecha_registro | date |
| 2 | Ph Ptap Am | Decimal |  | Entrada | ph_ptap_am | numeric |
| 3 | Cloro PTAP Inicial | Decimal | Sí | Entrada | cloro_ptap_inicial | numeric |
| 4 | Cloro_Intermedio | Decimal |  | Entrada | cloro_intermedio | numeric |
| 5 | Cloro galpon final | Decimal |  | Entrada | cloro_galpon_final | numeric |
| 6 | Galpon_Inicial | Ref | Sí | Entrada | galpon_inicial | character varying |
| 7 | Hora-Inicial Am | Time |  | Entrada | hora_inicial_am | character varying |
| 8 | Toma 1-Ph galpon inicial Am | Decimal |  | Entrada | toma_1_ph_galpon_inicial_am | numeric |
| 9 | Toma 2-Ph galpon inicial Am | Decimal |  | Entrada | toma_2_ph_galpon_inicial_am | numeric |
| 10 | Promedio Inicial Am | Decimal | Sí | Solo lectura | promedio_inicial_am | numeric |
| 11 | Hora-Inicial Pm | Time |  | Entrada | hora_inicial_pm | character varying |
| 12 | Toma 1-Ph galpon inicial Pm | Decimal |  | Entrada | toma_1_ph_galpon_inicial_pm | numeric |
| 13 | Toma 2-Ph galpon inicial Pm | Decimal |  | Entrada | toma_2_ph_galpon_inicial_pm | numeric |
| 14 | Promedio Inicial Pm | Decimal | Sí | Solo lectura | promedio_inicial_pm | numeric |
| 15 | Galpon_Intermedio | Ref | Sí | Entrada | galpon_intermedio | character varying |
| 16 | Hora-Medio Am | Time |  | Entrada | hora_medio_am | character varying |
| 17 | Toma 1-Ph galpon medio Am | Decimal |  | Entrada | toma_1_ph_galpon_medio_am | numeric |
| 18 | Toma 2-Ph galpon Medio  Am | Decimal |  | Entrada | toma_2_ph_galpon_medio_am | numeric |
| 19 | Promedio Medio Am | Decimal |  | Solo lectura | promedio_medio_am | numeric |
| 20 | Hora-Medio Pm | Time |  | Entrada | hora_medio_pm | character varying |
| 21 | Toma 1-Ph galpon Medio  Pm | Decimal |  | Entrada | toma_1_ph_galpon_medio_pm | numeric |
| 22 | Toma 2-Ph galpon inicial Pm_19 | Decimal |  | Entrada | toma_2_ph_galpon_inicial_pm_1 * | numeric |
| 23 | Promedio Medio Pm | Decimal |  | Solo lectura | promedio_medio_pm | numeric |
| 24 | Galpon_Final | Ref | Sí | Entrada | galpon_final | character varying |
| 25 | Hora-Final-Am | Time |  | Entrada | hora_final_am | character varying |
| 26 | Toma 1-Ph galpon final Am | Decimal |  | Entrada | toma_1_ph_galpon_final_am | numeric |
| 27 | Toma 2-Ph galpon final Am | Decimal |  | Entrada | toma_2_ph_galpon_final_am | numeric |
| 28 | Promedio Final Am | Decimal | Sí | Solo lectura | promedio_final_am | numeric |
| 29 | Hora-Final-Pm | Time |  | Entrada | hora_final_pm | character varying |
| 30 | Toma 1-Ph galpon final Pm | Decimal |  | Entrada | toma_1_ph_galpon_final_pm | numeric |
| 31 | Toma 2-Ph galpon final Pm | Decimal |  | Entrada | toma_2_ph_galpon_final_pm | numeric |
| 32 | Promedio Final Pm | Decimal | Sí | Solo lectura | promedio_final_pm | numeric |
| 33 | Hierro Ptap | Decimal |  | Entrada | hierro_ptap | numeric |
| 34 | Firma | Signature | Sí | Firma | firma | text |
| 35 | Observacion | LongText |  | Entrada | observacion | text |

35 campos · 27 de entrada · 1 calculados.

### Análisis agua residual

Tabla `analisis_agua_residual` · formulario `analisis_agua_residual_Form` · orden del formulario · master_ga `vargas_analisis_agua_residual` (2 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | Fecha_toma | Date |  | Entrada | fecha_toma | date |
| 2 | Fecha_Informe | Date |  | Calculado | fecha_informe | date |
| 3 | Resultado_fecha_laboratorio | Date |  | Entrada | resultado_fecha_laboratorio | date |
| 4 | Tipo_agua | Text |  | Entrada | tipo_agua | character varying |
| 5 | Caudal | Decimal |  | Entrada | caudal | character varying |
| 6 | Ph | Decimal |  | Entrada | ph | character varying |
| 7 | Temperatura | Decimal |  | Entrada | temperatura | character varying |
| 8 | Oqo_numerico | Decimal |  | Entrada | oqo_numerico | numeric |
| 9 | Oqo_simbolo | Enum |  | Entrada | oqo_simbolo | character varying |
| 10 | Fluoruros_numerico | Decimal |  | Entrada | fluoruros_numerico | numeric |
| 11 | Fluoruros_simbolo | Enum |  | Entrada | fluoruros_simbolo | character varying |
| 12 | Grasas_y_aceites_numerico | Decimal |  | Entrada | grasas_y_aceites_numerico | numeric |
| 13 | Grasas_y_aceites_simbolo | Enum |  | Entrada | grasas_y_aceites_simbolo | character varying |
| 14 | hidrocarburos_numerico | Decimal |  | Entrada | hidrocarburos_numerico | numeric |
| 15 | Hidrocarburos_simbolo | Enum |  | Entrada | hidrocarburos_simbolo | character varying |
| 16 | Hierro_total_numerico | Decimal |  | Entrada | hierro_total_numerico | numeric |
| 17 | Hierro_total_simbolo | Enum |  | Entrada | hierro_total_simbolo | character varying |
| 18 | Plomo_total_numerico | Decimal |  | Entrada | plomo_total_numerico | numeric |
| 19 | Plomo_total_simbolo | Enum |  | Entrada | plomo_total_simbolo | character varying |
| 20 | Sólidos_suspendidos_numerico | Decimal |  | Entrada | s_lidos_suspendidos_numerico * | numeric |
| 21 | Sólidos_suspendidos_simbolo | Enum |  | Entrada | s_lidos_suspendidos_simbolo * | character varying |
| 22 | sulfuros_numerico | Decimal |  | Entrada | sulfuros_numerico | numeric |
| 23 | sulfuros_simbolo | Enum |  | Entrada | sulfuros_simbolo | character varying |
| 24 | Firma | Signature |  | Firma | firma | text |
| 25 | Observacion | LongText |  | Entrada | observacion | text |

25 campos · 23 de entrada · 1 calculados.

### Análisis de abono Vargas · laboratorio

Tabla `analisis_laboratorio_abono` · formulario `analisis_laboratorio_abono_Form` · orden del formulario · master_ga `vargas_analisis_laboratorio_abono` (18 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | Fecha registro | Date | Sí | Calculado | fecha_registro | date |
| 2 | Fecha Informe | Date |  | Entrada | fecha_informe | date |
| 3 | calcio_total | Decimal |  | Entrada | calcio_total | numeric |
| 4 | magnesio_total | Decimal |  | Entrada | magnesio_total | numeric |
| 5 | potasio_total | Decimal |  | Entrada | potasio_total | numeric |
| 6 | sodio_total | Decimal |  | Entrada | sodio_total | numeric |
| 7 | zic_total | Decimal |  | Entrada | zic_total | numeric |
| 8 | cenizas | Decimal |  | Entrada | cenizas | numeric |
| 9 | cic | Decimal |  | Entrada | cic | numeric |
| 10 | cic/co | Decimal |  | Entrada | cic_co | numeric |
| 11 | Carbono orgánico oxidable total | Decimal |  | Entrada | carbono_org_nico_oxidable_total * | numeric |
| 12 | cra | Decimal |  | Entrada | cra | numeric |
| 13 | Conductividad electrica | Decimal |  | Entrada | conductividad_electrica | numeric |
| 14 | Densidad | Decimal |  | Entrada | densidad | numeric |
| 15 | Fósforo | Decimal |  | Entrada | f_sforo * | numeric |
| 16 | Humedad | Decimal |  | Entrada | humedad | numeric |
| 17 | Nitrogeno orgánico total | Decimal |  | Entrada | nitrogeno_org_nico_total * | numeric |
| 18 | pH | Decimal |  | Entrada | ph | numeric |
| 19 | Relación C/N | Decimal |  | Entrada | relaci_n_c_n * | numeric |
| 20 | Mésofilos | Decimal |  | Entrada | m_sofilos * | numeric |
| 21 | Termófilos | Decimal |  | Entrada | term_filos * | numeric |
| 22 | Mohos | Decimal |  | Entrada | mohos | numeric |
| 23 | Levaduras | Decimal |  | Entrada | levaduras | numeric |
| 24 | Enterobacterias | Decimal |  | Entrada | enterobacterias | numeric |
| 25 | Salmonella | Enum |  | Entrada | salmonella | text |
| 26 | Silicio | Decimal |  | Entrada | silicio | numeric |
| 27 | Boro | Decimal |  | Entrada | boro | numeric |
| 28 | Hierro | Decimal |  | Entrada | hierro | numeric |
| 29 | Cobre | Decimal |  | Entrada | cobre | numeric |
| 30 | Cromo | Decimal |  | Entrada | cromo | numeric |
| 31 | Cadmio | Decimal |  | Entrada | cadmio | numeric |
| 32 | Plomo | Decimal |  | Entrada | plomo | numeric |
| 33 | Niquel | Decimal |  | Entrada | niquel | numeric |
| 34 | Mercurio | Decimal |  | Entrada | mercurio | numeric |
| 35 | Arsénico | Decimal |  | Entrada | ars_nico * | numeric |
| 36 | Manganeso | Decimal |  | Entrada | manganeso | numeric |
| 37 | Coliformes totales | Decimal |  | Entrada | coliformes_totales | numeric |
| 38 | Coliformes simbolo | Enum |  | Entrada | coliformes_simbolo | text |
| 39 | Coliformes fecales | Decimal |  | Entrada | coliformes_fecales_simbolo | text |
| 40 | Coliformes fecales simbolo | Enum |  | Entrada | coliformes_fecales_simbolo | text |
| 41 | E. Coli | Decimal |  | Entrada | e_coli | numeric |
| 42 | E. Coli simbolo | Enum |  | Entrada | e_coli_simbolo | text |
| 43 | Nematodos | Enum |  | Entrada | nematodos | text |
| 44 | Hongo fitopatogeno | Decimal |  | Entrada | hongo_fitopatogeno_simbolo | text |
| 45 | Hongo fitopatogeno simbolo | Enum |  | Entrada | hongo_fitopatogeno_simbolo | text |
| 46 | Firma | Signature | Sí | Firma | firma | text |
| 47 | Observacion | LongText |  | Entrada | observacion | text |

47 campos · 45 de entrada · 1 calculados.

### Residuos sólidos Vargas

Tabla `Residuos_solidos` · formulario `Residuos_solidos_Form` · todas las columnas · master_ga `vargas_residuos_solidos` (1711 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Residuos_solidos_id | Text | Sí | Calculado | residuos_solidos_id | character varying |
| 3 | Fecha | Date | Sí | Calculado | fecha | date |
| 4 | Num_aves_inicial | Number |  | Entrada | num_aves_inicial | numeric |
| 5 | Num_aves_final | Number |  | Entrada | num_aves_final | numeric |
| 6 | Num_empleados | Number |  | Entrada | num_empleados | numeric |
| 7 | Cant_residuos_ordinarios | Decimal |  | Entrada | cant_residuos_ordinarios | numeric |
| 8 | Cant_residuos_peligrosos | Decimal |  | Entrada | cant_residuos_peligrosos | numeric |
| 9 | Cant_residuos_reciclables | Decimal |  | Entrada | cant_residuos_reciclables | numeric |
| 10 | Cant_residuos_organicos_comedor | Decimal |  | Entrada | cant_residuos_organicos_comedor | numeric |
| 11 | Cant_residuos_organicos_clasificadora | Decimal |  | Entrada | cant_residuos_organicos_clasificadora | numeric |
| 12 | Venta_abono (Kg) | Number | Sí | Entrada | venta_abono_kg * | numeric |
| 13 | Aves_muertas | Number |  | Entrada | aves_muertas | numeric |
| 14 | Total_residuos_generados | Decimal |  | Calculado | total_residuos_generados | numeric |
| 15 | Total_residuos_aprovechados | Decimal |  | Calculado | total_residuos_aprovechados | numeric |
| 16 | Porcentaje_aprovechamiento_residuos | Decimal |  | Calculado | porcentaje_aprovechamiento_residuos | numeric |
| 17 | Ind_residuos_ordinarios | Decimal |  | Calculado | ind_residuos_ordinarios | numeric |
| 18 | Ind_residuos_peligrosos | Decimal |  | Calculado | ind_residuos_peligrosos | numeric |
| 19 | Ind_residuos_reciclables | Decimal |  | Calculado | ind_residuos_reciclables | numeric |
| 20 | Ind_residuos_organicos_comedor | Decimal |  | Calculado | ind_residuos_organicos_comedor | numeric |
| 21 | Ind_abono_generado | Decimal |  | Calculado | ind_abono_generado | numeric |
| 22 | Ind_mortalidad | Decimal |  | Calculado | ind_mortalidad | numeric |
| 23 | Kg_mortalidad | Decimal |  | Calculado | kg_mortalidad | numeric |
| 24 | Cantidad_residuos_compostados | Decimal |  | Calculado | cantidad_residuos_compostados | numeric |
| 25 | Firma | Signature | Sí | Firma | firma | text |
| 26 | Observacion | LongText |  | Entrada | observacion | text |

26 campos · 11 de entrada · 13 calculados.

### Consumo de combustible

Tabla `Consumo_combustible` · formulario `Consumo_combustible_Form` · todas las columnas · master_ga `vargas_consumo_combustible` (73 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Consu_combustible_id | Text | Sí | Calculado | consu_combustible_id | character varying |
| 3 | Fecha registro | Date | Sí | Calculado | fecha_registro | date |
| 4 | Consu energia epm kw | Number | Sí | Entrada | consu_energia_epm_kw | numeric |
| 5 | Valor actual del acpm | Decimal |  | Entrada | valor_actual_del_acpm | numeric |
| 6 | valor actual de la gasolina | Decimal |  | Entrada | valor_actual_de_la_gasolina | numeric |
| 7 | Consumo en $ galon gasolina | Decimal |  | Entrada | consumo_en_galon_gasolina | numeric |
| 8 | Consumo en $ galon ACPM | Decimal |  | Entrada | consumo_en_galon_acpm | numeric |
| 9 | Galones consumidos en (Gasolina) | Decimal |  | Calculado | — | — |
| 10 | Galones consumidos (ACPM) | Decimal |  | Calculado | — | — |
| 11 | Consu_acpm_kw | Decimal |  | Calculado | consu_acpm_kw | numeric |
| 12 | Consu_gasolina_kw | Decimal |  | Calculado | consu_gasolina_kw | numeric |
| 13 | Firma | Signature | Sí | Firma | firma | text |
| 14 | Observacion | LongText |  | Entrada | observacion | text |

14 campos · 6 de entrada · 6 calculados.

### Parámetros gallinaza

Tabla `Parametros_gallinaza` · formulario `Parametros_gallinaza_Form` · todas las columnas · master_ga `vargas_parametros_gallinaza` (1655 filas).

| # | Campo | Tipo | Oblig. | Clase | Columna en BD | Tipo BD |
|---:|---|---|:---:|---|---|---|
| 1 | _RowNumber | Number |  | Solo lectura | — | — |
| 2 | Parametros_gallinaza_id | Text | Sí | Calculado | parametros_gallinaza_id | character varying |
| 3 | Fecha registro | Date | Sí | Calculado | fecha_registro | date |
| 4 | Fecha Informe | Date |  | Entrada | fecha_informe | date |
| 5 | Temperatura estacion inicial | Decimal |  | Entrada | temperatura_estacion_inicial | numeric |
| 6 | Peso inicial estacion inicial | Decimal |  | Calculado | peso_inicial_estacion_inicial | numeric |
| 7 | Peso final estacion inicial | Decimal |  | Entrada | peso_final_estacion_inicial | numeric |
| 8 | Humedad gallinaza estacion inicial | Decimal | Sí | Calculado | humedad_gallinaza_estacion_inicial | numeric |
| 9 | Foto-estacion inicial | Image |  | Archivo | foto_estacion_inicial | text |
| 10 | Temperatura estacion final | Decimal |  | Entrada | temperatura_estacion_final | numeric |
| 11 | Peso inicial estacion final | Decimal |  | Calculado | peso_inicial_estacion_final | numeric |
| 12 | Peso final estacion final | Decimal |  | Entrada | peso_final_estacion_final | numeric |
| 13 | Humedad gallinaza estacion final | Decimal | Sí | Calculado | humedad_gallinaza_estacion_final | numeric |
| 14 | Foto-estacion final | Image |  | Archivo | foto_estacion_final | text |
| 15 | Firma | Signature | Sí | Firma | firma | text |
| 16 | Observacion | LongText |  | Entrada | observacion | text |
| 17 | Mes | Enum |  | Entrada | mes | character varying |
| 18 | NH3 PPM | Text |  | Entrada | nh3_ppm | numeric |
| 19 | Temperatura c | Text |  | Entrada | temperatura_c | numeric |
| 20 | Humedad% | Percent |  | Calculado | humedad | numeric |
| 21 | PPM Permisible | Text |  | Entrada | ppm_permisible | numeric |
| 22 | Valor cualitativo | Text |  | Solo lectura | valor_cualitativo | character varying |
| 23 | Promedio exp mensual | Text |  | Entrada | promedio_exp_mensual | numeric |
| 24 | Promedio exp semanal | Text |  | Entrada | promedio_exp_semanal | numeric |

24 campos · 12 de entrada · 7 calculados.

