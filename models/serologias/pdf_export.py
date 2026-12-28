# -*- coding: utf-8 -*-
"""Generador PDF nativo del listado de Serologías (sin dependencias externas).

Produce un PDF 1.4 en orientación horizontal (A4 landscape) con tabla compacta
tipo Excel, encabezado de generación/filtros, colores por kit y resaltados
manuales PG/MIN/MAX. Usa las fuentes base Helvetica con codificación WinAnsi.
"""
from __future__ import annotations

import zlib
from datetime import datetime
from typing import Any, Iterable, Mapping

from models.serologias.schemas import G_FIELDS, KIT_TONOS_PALETA

PAGE_W = 842.0
PAGE_H = 595.0
MARGIN_X = 18.0
TABLE_TOP_MIN = 44.0
TABLE_BOTTOM = 556.0
ROW_H = 12.0
HEADER_H = 16.0

COLOR_GRID = (0.75, 0.75, 0.75)
COLOR_BLACK = (0.05, 0.05, 0.05)
COLOR_WHITE = (1.0, 1.0, 1.0)
COLOR_VERDE_BG = (0.776, 0.937, 0.808)  # #C6EFCE
COLOR_VERDE_TX = (0.0, 0.380, 0.0)      # #006100
COLOR_ROJO_BG = (1.0, 0.780, 0.808)     # #FFC7CE
COLOR_ROJO_TX = (0.612, 0.0, 0.024)     # #9C0006

COLUMNAS: tuple[dict[str, Any], ...] = (
    {'key': 'fecha', 'label': 'FECHA', 'width': 56.0, 'align': 'center', 'size': 5.7},
    {'key': 'lote', 'label': 'LOTE', 'width': 44.0, 'align': 'center', 'size': 5.7},
    {'key': 'codigo', 'label': 'CÓDIGO', 'width': 54.0, 'align': 'center', 'size': 5.7},
    {'key': 'edad', 'label': 'EDAD', 'width': 28.0, 'align': 'center', 'size': 5.7},
    {'key': 'enf', 'label': 'ENF', 'width': 30.0, 'align': 'center', 'size': 5.7},
    {'key': 'kit', 'label': 'KIT ELISA', 'width': 66.0, 'align': 'left', 'size': 5.5},
    {'key': 'lab', 'label': 'LABORATORIO', 'width': 64.0, 'align': 'left', 'size': 5.5},
    *(
        {'key': f'g{i}', 'label': str(i), 'width': 14.5, 'align': 'center', 'size': 5.5}
        for i in range(19)
    ),
    {'key': 'pg', 'label': 'PG', 'width': 44.0, 'align': 'right', 'size': 5.7},
    {'key': 'cv', 'label': 'CV', 'width': 34.0, 'align': 'right', 'size': 5.7},
    {'key': 'min', 'label': 'MIN', 'width': 46.0, 'align': 'right', 'size': 5.7},
    {'key': 'max', 'label': 'MAX', 'width': 46.0, 'align': 'right', 'size': 5.7},
)


def _hex_rgb(valor: str) -> tuple[float, float, float]:
    texto = str(valor or '').strip().lstrip('#')
    if len(texto) != 6:
        return (0.0, 0.0, 0.0)
    return (
        int(texto[0:2], 16) / 255.0,
        int(texto[2:4], 16) / 255.0,
        int(texto[4:6], 16) / 255.0,
    )


def _pdf_texto(texto: Any) -> str:
    limpio = str('' if texto is None else texto)
    limpio = limpio.replace('\r', ' ').replace('\n', ' ')
    limpio = limpio.encode('cp1252', 'replace').decode('cp1252')
    return limpio.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def _recortar_texto(texto: str, ancho: float, tam: float) -> str:
    if not texto:
        return ''
    limite = max(1, int(ancho / max(2.0, tam * 0.54)))
    if len(texto) <= limite:
        return texto
    if limite <= 1:
        return texto[:1]
    return texto[:limite - 1] + '…'


def _envolver_texto(texto: str, max_caracteres: int = 175) -> list[str]:
    palabras = str(texto or '').split()
    if not palabras:
        return ['']
    lineas: list[str] = []
    actual = ''
    for palabra in palabras:
        candidato = f'{actual} {palabra}'.strip()
        if len(candidato) <= max_caracteres:
            actual = candidato
        else:
            if actual:
                lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas[:4]


class _EscritorPDF:
    def __init__(self) -> None:
        self.paginas: list[list[str]] = []
        self.actual: list[str] = []

    def nueva_pagina(self) -> None:
        if self.actual:
            self.paginas.append(self.actual)
        self.actual = []

    def _op(self, linea: str) -> None:
        self.actual.append(linea)

    def texto(
        self, x: float, baseline_top: float, texto: Any, *,
        fuente: str = 'F1', tam: float = 6.0,
        color: tuple[float, float, float] = COLOR_BLACK,
    ) -> None:
        contenido = _pdf_texto(texto)
        if not contenido:
            return
        r, g, b = color
        self._op(
            f'BT /{fuente} {tam:.2f} Tf {r:.4f} {g:.4f} {b:.4f} rg '
            f'1 0 0 1 {x:.2f} {PAGE_H - baseline_top:.2f} Tm ({contenido}) Tj ET'
        )

    def rect(
        self, x: float, y_top: float, ancho: float, alto: float, *,
        relleno: tuple[float, float, float] | None = None,
        borde: tuple[float, float, float] | None = None,
        grosor: float = 0.3,
    ) -> None:
        y = PAGE_H - y_top - alto
        if relleno is not None:
            r, g, b = relleno
            self._op(f'{r:.4f} {g:.4f} {b:.4f} rg {x:.2f} {y:.2f} {ancho:.2f} {alto:.2f} re f')
        if borde is not None:
            r, g, b = borde
            self._op(f'{r:.4f} {g:.4f} {b:.4f} RG {grosor:.2f} w {x:.2f} {y:.2f} {ancho:.2f} {alto:.2f} re S')

    def linea(
        self, x1: float, y1_top: float, x2: float, y2_top: float, *,
        color: tuple[float, float, float] = COLOR_BLACK, grosor: float = 0.5,
    ) -> None:
        r, g, b = color
        self._op(
            f'{r:.4f} {g:.4f} {b:.4f} RG {grosor:.2f} w '
            f'{x1:.2f} {PAGE_H - y1_top:.2f} m {x2:.2f} {PAGE_H - y2_top:.2f} l S'
        )

    def construir(self) -> bytes:
        if self.actual:
            self.paginas.append(self.actual)
            self.actual = []
        total_paginas = max(1, len(self.paginas))
        objetos: list[tuple[int, bytes]] = []
        page_ids: list[int] = []
        content_ids: list[int] = []
        siguiente = 5
        for _ in range(total_paginas):
            page_ids.append(siguiente)
            content_ids.append(siguiente + 1)
            siguiente += 2
        objetos.append((1, b'<< /Type /Catalog /Pages 2 0 R >>'))
        kids = ' '.join(f'{pid} 0 R' for pid in page_ids)
        objetos.append((
            2,
            f'<< /Type /Pages /Kids [{kids}] /Count {total_paginas} >>'.encode('ascii'),
        ))
        objetos.append((
            3,
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        ))
        objetos.append((
            4,
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
        ))
        for indice, operaciones in enumerate(self.paginas):
            pid = page_ids[indice]
            cid = content_ids[indice]
            page_dict = (
                f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.0f} {PAGE_H:.0f}] '
                f'/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> '
                f'/Contents {cid} 0 R >>'
            )
            crudo = '\n'.join(operaciones).encode('cp1252', 'replace')
            comprimido = zlib.compress(crudo)
            contenido = (
                f'<< /Length {len(comprimido)} /Filter /FlateDecode >>\nstream\n'.encode('ascii')
                + comprimido
                + b'\nendstream'
            )
            objetos.append((pid, page_dict.encode('ascii')))
            objetos.append((cid, contenido))

        salida = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
        offsets = [0] * siguiente
        for oid, cuerpo in objetos:
            offsets[oid] = len(salida)
            salida += f'{oid} 0 obj\n'.encode('ascii') + cuerpo + b'\nendobj\n'
        inicio_xref = len(salida)
        salida += f'xref\n0 {siguiente}\n'.encode('ascii')
        salida += b'0000000000 65535 f \n'
        for oid in range(1, siguiente):
            salida += f'{offsets[oid]:010d} 00000 n \n'.encode('ascii')
        salida += (
            f'trailer\n<< /Size {siguiente} /Root 1 0 R >>\n'
            f'startxref\n{inicio_xref}\n%%EOF\n'
        ).encode('ascii')
        return bytes(salida)


def _texto_celda(fila: Mapping[str, Any], columna: str) -> str:
    if columna == 'fecha':
        return str(fila.get('fecha_display') or '')
    if columna == 'lote':
        return str(fila.get('lote') or '')
    if columna == 'codigo':
        return str(fila.get('codigo_historia') or '')
    if columna == 'edad':
        return str(int(fila.get('semana') or 0))
    if columna == 'enf':
        return str(fila.get('enfermedad_codigo') or '')
    if columna == 'kit':
        return str(fila.get('kit_nombre') or '')
    if columna == 'lab':
        return str(fila.get('laboratorio_nombre') or '')
    if columna == 'pg':
        return str(fila.get('media_g_fmt') or '')
    if columna == 'cv':
        return str(fila.get('cv_pct_fmt') or '')
    if columna == 'min':
        return str(fila.get('minimo_fmt') or '')
    if columna == 'max':
        return str(fila.get('maximo_fmt') or '')
    if columna.startswith('g') and columna[1:].isdigit():
        indice = int(columna[1:])
        valores = fila.get('g_valores') or []
        valor = int(valores[indice]) if indice < len(valores) else 0
        return str(valor) if valor > 0 else ''
    return ''


def _estilo_celda(fila: Mapping[str, Any], columna: str) -> tuple[
    tuple[float, float, float], tuple[float, float, float], str
]:
    """Devuelve (relleno, color_texto, fuente) para una celda de datos."""
    if columna == 'kit':
        tono = int(fila.get('kit_tono') or 0) % len(KIT_TONOS_PALETA)
        paleta = KIT_TONOS_PALETA[tono]
        return _hex_rgb(paleta['bg']), _hex_rgb(paleta['text']), 'F2'
    resaltado = ''
    if columna == 'pg':
        resaltado = str(fila.get('pg_resaltado') or '')
    elif columna == 'min':
        resaltado = str(fila.get('min_resaltado') or '')
    elif columna == 'max':
        resaltado = str(fila.get('max_resaltado') or '')
    if resaltado == 'verde':
        return COLOR_VERDE_BG, COLOR_VERDE_TX, 'F2'
    if resaltado == 'rojo':
        return COLOR_ROJO_BG, COLOR_ROJO_TX, 'F2'
    return COLOR_WHITE, COLOR_BLACK, 'F1'


def construir_pdf_serologias(
    filas: Iterable[Mapping[str, Any]],
    *,
    resumen_filtros: str,
    generado_en: datetime | None = None,
) -> bytes:
    """Construye el PDF horizontal compacto del listado filtrado."""
    filas_lista = list(filas)
    momento = generado_en or datetime.now()
    total_mediciones = len(filas_lista)
    total_sueros = sum(int(f.get('total_sueros') or 0) for f in filas_lista)
    lineas_filtros = _envolver_texto(
        'Filtros activos: ' + (resumen_filtros or 'Sin filtros'),
        max_caracteres=175,
    )

    escritor = _EscritorPDF()
    ancho_tabla = sum(float(c['width']) for c in COLUMNAS)
    x_inicio = MARGIN_X + max(0.0, (PAGE_W - MARGIN_X * 2 - ancho_tabla) / 2.0)

    # Bloque de encabezado (se repite en todas las páginas).
    y_titulo = 20.0
    y_generado = 30.0
    y_filtros_base = 39.5
    table_top = y_filtros_base + (len(lineas_filtros) - 1) * 8.0 + 7.0

    def dibujar_encabezado(numero_pagina: int, total_paginas: int) -> None:
        escritor.texto(MARGIN_X, y_titulo, 'Serologías · Listado general', fuente='F2', tam=11.0)
        escritor.texto(
            MARGIN_X, y_generado,
            f'Generado: {momento:%d/%m/%Y %H:%M} · {total_mediciones} mediciones · '
            f'{total_sueros:,} sueros',
            fuente='F1', tam=6.8, color=(0.25, 0.25, 0.25),
        )
        for indice, linea in enumerate(lineas_filtros):
            escritor.texto(
                MARGIN_X, y_filtros_base + indice * 8.0, linea,
                fuente='F1', tam=6.2, color=(0.30, 0.30, 0.30),
            )
        ancho_linea = ancho_tabla
        escritor.linea(
            x_inicio, table_top - 3.0, x_inicio + ancho_linea, table_top - 3.0,
            color=COLOR_BLACK, grosor=0.8,
        )
        # Pie de página
        escritor.linea(
            x_inicio, PAGE_H - 18.0, x_inicio + ancho_linea, PAGE_H - 18.0,
            color=COLOR_GRID, grosor=0.4,
        )
        escritor.texto(
            MARGIN_X, PAGE_H - 8.0,
            'Sistema Avícola San Martín · Módulo Serologías · data_vargas',
            tam=5.8, color=(0.40, 0.40, 0.40),
        )
        escritor.texto(
            PAGE_W - MARGIN_X - 95.0, PAGE_H - 8.0,
            f'Página {numero_pagina} de {total_paginas}',
            tam=5.8, color=(0.40, 0.40, 0.40),
        )

    filas_por_pagina = max(
        1, int((TABLE_BOTTOM - (table_top + HEADER_H)) // ROW_H),
    )
    bloques_paginas = [
        filas_lista[i:i + filas_por_pagina]
        for i in range(0, len(filas_lista), filas_por_pagina)
    ] or [[]]
    total_paginas = len(bloques_paginas)

    for numero_pagina, filas_pagina in enumerate(bloques_paginas, start=1):
        escritor.nueva_pagina()
        dibujar_encabezado(numero_pagina, total_paginas)

        # Cabecera de tabla
        x = x_inicio
        for col in COLUMNAS:
            ancho = float(col['width'])
            escritor.rect(
                x, table_top, ancho, HEADER_H,
                relleno=(0.18, 0.18, 0.20), borde=(0.08, 0.08, 0.08), grosor=0.35,
            )
            texto = _recortar_texto(str(col['label']), ancho - 3.0, 5.2)
            escritor.texto(
                x + ancho / 2.0 - len(texto) * 5.2 * 0.27,
                table_top + HEADER_H / 2.0 + 1.8,
                texto, fuente='F2', tam=5.2, color=COLOR_WHITE,
            )
            x += ancho

        # Filas de datos
        y = table_top + HEADER_H
        lote_anterior = None
        for fila in filas_pagina:
            lote_actual = str(fila.get('lote') or '')
            nuevo_lote = lote_anterior is not None and lote_actual != lote_anterior
            if nuevo_lote:
                escritor.linea(
                    x_inicio, y, x_inicio + ancho_tabla, y,
                    color=COLOR_BLACK, grosor=0.9,
                )
            x = x_inicio
            for col in COLUMNAS:
                clave = str(col['key'])
                ancho = float(col['width'])
                tam = float(col.get('size') or 5.7)
                relleno, color_texto, fuente = _estilo_celda(fila, clave)
                texto_bruto = _texto_celda(fila, clave)
                alineacion = str(col.get('align') or 'center')
                if relleno != COLOR_WHITE:
                    escritor.rect(x, y, ancho, ROW_H, relleno=relleno)
                escritor.rect(
                    x, y, ancho, ROW_H,
                    borde=COLOR_GRID, grosor=0.22,
                )
                texto = _recortar_texto(texto_bruto, ancho - 2.4, tam)
                if texto:
                    ancho_texto = len(texto) * tam * 0.52
                    if alineacion == 'right':
                        tx = x + ancho - 1.4 - ancho_texto
                    elif alineacion == 'left':
                        tx = x + 1.4
                    else:
                        tx = x + max(0.8, (ancho - ancho_texto) / 2.0)
                    baseline = y + ROW_H / 2.0 + tam * 0.34
                    escritor.texto(tx, baseline, texto, fuente=fuente, tam=tam, color=color_texto)
                x += ancho
            y += ROW_H
            lote_anterior = lote_actual

        if not filas_pagina:
            escritor.texto(
                x_inicio, table_top + HEADER_H + 16.0,
                'Sin mediciones para los filtros seleccionados.',
                fuente='F2', tam=8.0, color=(0.35, 0.35, 0.35),
            )

        # Marco exterior de la tabla
        alto_tabla = HEADER_H + max(1, len(filas_pagina)) * ROW_H if filas_pagina else HEADER_H + 26.0
        escritor.rect(
            x_inicio, table_top, ancho_tabla, alto_tabla,
            borde=COLOR_BLACK, grosor=0.8,
        )
        escritor.texto(
            x_inicio, table_top + alto_tabla + 12.0,
            'PG / MIN / MAX: verde o rojo según resaltado manual. Los ceros g0–g18 se muestran vacíos.',
            tam=5.8, color=(0.42, 0.42, 0.42),
        )

    return escritor.construir()
