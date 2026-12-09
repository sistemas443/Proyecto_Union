# -*- coding: utf-8 -*-
"""Series para el grafico de % de produccion vs dia (Primer Huevo)."""


def get_series_primer_huevo(matriz, objetivos=(0.01, 0.05, 0.20, 0.50, 0.90)):
    """
    Devuelve una serie por lote con:
      - dias / valores (% de produccion)
      - media movil de 2 periodos
      - hitos: el primer dia en que alcanza cada objetivo (1%, 5%, 20%, 50%, 90%)

    El objetivo se evalua sobre el % real (0-100). Se prioriza el 90% para que
    quede en el primer dia que lo alcanzo; cada punto se usa una sola vez, igual
    que el coloreado de la matriz.
    """
    lotes = matriz.get('lotes') or []
    filas = matriz.get('filas') or []

    series = []

    for lote in lotes:
        dias = []
        valores = []

        for fila in filas:
            celda = (fila.get('celdas') or {}).get(lote)
            valor = celda.get('valor') if celda else None
            if valor is None:
                continue
            dias.append(fila.get('dia'))
            valores.append(round(float(valor) * 100, 2))

        if not dias:
            continue

        # Media movil de 2 periodos (valor actual y anterior)
        media = []
        for i, v in enumerate(valores):
            base = valores[max(0, i - 1): i + 1]
            media.append(round(sum(base) / len(base), 2))

        # Un hito por objetivo: el primer dia que alcanza la meta. Se procesa
        # de mayor a menor para asegurar que el 90% quede en su primer dia.
        usados = set()
        hitos = []
        for objetivo in sorted(objetivos, reverse=True):
            meta = objetivo * 100
            indice = None
            for i, v in enumerate(valores):
                if i in usados:
                    continue
                if v >= meta:
                    indice = i
                    break
            if indice is not None:
                usados.add(indice)
                hitos.append({
                    'dia': dias[indice],
                    'valor': valores[indice],
                    'objetivo': round(meta),
                })
        hitos.sort(key=lambda h: h['objetivo'])

        series.append({
            'lote': lote,
            'dias': dias,
            'valores': valores,
            'media': media,
            'hitos': hitos,
        })

    return series
