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

        # El 50% se toma en la primera lectura sostenida (50%-90%); el 90%
        # solo se marca si aparece en un dia posterior al 50%.
        usados = set()
        hitos = []

        idx_50 = None
        for i, valor in enumerate(valores):
            if 50 <= valor < 90:
                idx_50 = i
                break

        if idx_50 is not None:
            usados.add(idx_50)
            hitos.append({
                'dia': dias[idx_50],
                'valor': valores[idx_50],
                'objetivo': 50,
            })

            # 90% real: posterior al 50% y sin picos de acumulación (>110%).
            idx_90 = None
            for i, valor in enumerate(valores):
                if i > idx_50 and i not in usados and 90 <= valor <= 110:
                    idx_90 = i
                    break
            if idx_90 is not None:
                usados.add(idx_90)
                hitos.append({
                    'dia': dias[idx_90],
                    'valor': valores[idx_90],
                    'objetivo': 90,
                })

            for objetivo in (20, 5, 1):
                idx = None
                for i, valor in enumerate(valores):
                    if i < idx_50 and i not in usados and valor >= objetivo:
                        idx = i
                        break
                if idx is not None:
                    usados.add(idx)
                    hitos.append({
                        'dia': dias[idx],
                        'valor': valores[idx],
                        'objetivo': objetivo,
                    })
        else:
            # Sin un 50% sostenido no se marca el 90%.
            for objetivo in (20, 5, 1):
                idx = None
                for i, valor in enumerate(valores):
                    if i not in usados and valor >= objetivo:
                        idx = i
                        break
                if idx is not None:
                    usados.add(idx)
                    hitos.append({
                        'dia': dias[idx],
                        'valor': valores[idx],
                        'objetivo': objetivo,
                    })

        hitos.sort(key=lambda h: (h['dia'], h['objetivo']))

        series.append({
            'lote': lote,
            'dias': dias,
            'valores': valores,
            'media': media,
            'hitos': hitos,
        })

    return series
