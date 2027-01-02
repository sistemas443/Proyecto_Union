# -*- coding: utf-8 -*-
"""Generador PDF nativo del Listado General de Serolog\u00edas.

Produce un PDF 1.4 horizontal (A4 landscape) con las columnas visibles del
listado, filas agrupadas por lote, filas consolidadas amarillas, sombra salm\u00f3n
en g0..g18, colores de kit, resaltados PG/MIN/MAX, FECHA en negrita y
mini-gr\u00e1ficos vectoriales de PG/HISTOGRAMAS. Usa siempre paleta clara.
"""
from __future__ import annotations

import base64
import binascii
import io
import zlib
from datetime import datetime
from typing import Any, Iterable, Mapping

from models.serologias.schemas import ErrorValidacion, G_FIELDS, KIT_TONOS_PALETA

PAGE_W = 842.0
PAGE_H = 595.0
MARGIN_X = 16.0
TABLE_BOTTOM = 566.0
ROW_H = 14.0
HEADER_H = 20.0
MAX_GRAFICOS_PDF = 24
MAX_IMAGEN_PDF_BYTES = 8 * 1024 * 1024
MAX_TOTAL_IMAGENES_PDF_BYTES = 64 * 1024 * 1024
MAX_IMAGEN_DIMENSION = 12000

COLOR_BLACK = (0.05, 0.05, 0.05)
COLOR_WHITE = (1.0, 1.0, 1.0)
COLOR_GRID = (0.72, 0.75, 0.78)
COLOR_MUTED = (0.38, 0.40, 0.43)
COLOR_BLUE = (37 / 255.0, 99 / 255.0, 235 / 255.0)      # #2563EB
COLOR_YELLOW = (1.0, 1.0, 0.0)                          # #FFFF00
COLOR_SALMON = (244 / 255.0, 182 / 255.0, 160 / 255.0)  # #F4B6A0
COLOR_VERDE_BG = (198 / 255.0, 239 / 255.0, 206 / 255.0)  # #C6EFCE
COLOR_VERDE_TX = (0.0, 97 / 255.0, 0.0)                # #006100
COLOR_ROJO_BG = (1.0, 199 / 255.0, 206 / 255.0)        # #FFC7CE
COLOR_ROJO_TX = (156 / 255.0, 0.0, 6 / 255.0)          # #9C0006
COLOR_PDF_RED = (176 / 255.0, 42 / 255.0, 55 / 255.0)  # #B02A37
BASE_TOTAL_KEYS = ('fecha', 'codigo', 'lote', 'enf', 'edad')

COLUMNAS_EXPORTACION_PDF = (
    {'key': 'fecha', 'label': 'FECHA', 'width': 58.0, 'align': 'center'},
    {'key': 'codigo', 'label': 'C\u00d3DIGO', 'width': 58.0, 'align': 'center'},
    {'key': 'lote', 'label': 'LOTE', 'width': 42.0, 'align': 'center'},
    {'key': 'enf', 'label': 'ENF', 'width': 26.0, 'align': 'center'},
    {'key': 'edad', 'label': 'EDAD', 'width': 28.0, 'align': 'center'},
    {'key': 'lab', 'label': 'LABORATORIO', 'width': 58.0, 'align': 'left'},
    {'key': 'kit', 'label': 'KIT ELISA', 'width': 62.0, 'align': 'left'},
    *(
        {'key': f'g{i}', 'label': str(i), 'width': 13.5, 'align': 'center'}
        for i in range(len(G_FIELDS))
    ),
    {'key': 'hist', 'label': 'HISTOGRAMAS', 'width': 60.0, 'align': 'center'},
    {'key': 'pg', 'label': 'PG', 'width': 38.0, 'align': 'right'},
    {'key': 'cv', 'label': 'CV', 'width': 28.0, 'align': 'right'},
    {'key': 'min', 'label': 'MIN', 'width': 36.0, 'align': 'right'},
    {'key': 'max', 'label': 'MAX', 'width': 36.0, 'align': 'right'},
    {'key': 'pdf', 'label': 'PDF', 'width': 28.0, 'align': 'center'},
    {'key': 'grafico', 'label': 'GR\u00c1FICO PG', 'width': 96.0, 'align': 'center'},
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


def _ancho_aprox(texto: str, tam: float) -> float:
    return len(str(texto or '')) * max(1.0, tam) * 0.52


def _recortar_texto(texto: str, ancho: float, tam: float) -> str:
    if not texto:
        return ''
    limite = max(1, int(ancho / max(1.8, tam * 0.54)))
    if len(texto) <= limite:
        return texto
    if limite <= 1:
        return texto[:1]
    return texto[:limite - 1] + '\u2026'


def _envolver_texto(texto: str, max_caracteres: int = 185) -> list[str]:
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
        self.imagenes: list[dict[str, Any]] = []

    def nueva_pagina(self) -> None:
        if self.actual:
            self.paginas.append(self.actual)
        self.actual = []

    def _op(self, linea: str) -> None:
        self.actual.append(linea)

    def imagen_jpeg(
        self, x: float, y_top: float, ancho: float, alto: float,
        datos: bytes, width: int, height: int,
    ) -> None:
        if not datos or width <= 0 or height <= 0 or ancho <= 0 or alto <= 0:
            return
        indice = len(self.imagenes)
        nombre = f'Im{indice}'
        self.imagenes.append({
            'nombre': nombre,
            'datos': datos,
            'width': int(width),
            'height': int(height),
        })
        y = PAGE_H - y_top - alto
        self._op(
            f'q {ancho:.2f} 0 0 {alto:.2f} {x:.2f} {y:.2f} cm /{nombre} Do Q'
        )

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
        imagen_ids: list[int] = []
        for _imagen in self.imagenes:
            imagen_ids.append(siguiente)
            siguiente += 1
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
            xobject = ''
            if self.imagenes:
                refs = ' '.join(
                    f'/{img["nombre"]} {oid} 0 R'
                    for img, oid in zip(self.imagenes, imagen_ids)
                )
                xobject = f'/XObject << {refs} >> '
            page_dict = (
                f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.0f} {PAGE_H:.0f}] '
                f'/Resources << /Font << /F1 3 0 R /F2 4 0 R >> {xobject}>> '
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
        for imagen, oid in zip(self.imagenes, imagen_ids):
            cabecera = (
                f'<< /Type /XObject /Subtype /Image /Width {int(imagen["width"])} '
                f'/Height {int(imagen["height"])} /ColorSpace /DeviceRGB '
                f'/BitsPerComponent 8 /Filter /DCTDecode '
                f'/Length {len(imagen["datos"])} >>\nstream\n'
            ).encode('ascii')
            objetos.append((oid, cabecera + imagen['datos'] + b'\nendstream'))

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


def _es_clave_g(clave: str) -> bool:
    return clave.startswith('g') and clave[1:].isdigit()


def _texto_celda(fila: Mapping[str, Any], clave: str) -> str:
    if clave == 'fecha':
        return str(fila.get('fecha_display') or '')
    if clave == 'codigo':
        return str(fila.get('codigo_historia') or '')
    if clave == 'lote':
        return str(fila.get('lote') or '')
    if clave == 'enf':
        return str(fila.get('enfermedad_codigo') or '')
    if clave == 'edad':
        return str(int(fila.get('semana') or 0))
    if clave == 'lab':
        return str(fila.get('laboratorio_nombre') or 'Sin especificar')
    if clave == 'kit':
        return str(fila.get('kit_nombre') or 'Sin especificar')
    if clave == 'pg':
        return str(fila.get('media_g_fmt') or '')
    if clave == 'cv':
        return str(fila.get('cv_pct_fmt') or '')
    if clave == 'min':
        return str(fila.get('minimo_fmt') or '')
    if clave == 'max':
        return str(fila.get('maximo_fmt') or '')
    if clave == 'pdf':
        return 'PDF' if fila.get('id_adjunto') else '\u2014'
    if _es_clave_g(clave):
        indice = int(clave[1:])
        valores = fila.get('g_valores') or fila.get('histograma') or []
        valor = int(valores[indice]) if indice < len(valores) else 0
        return f'{valor:,}' if valor > 0 else ''
    return ''


def _estilo_celda(fila: Mapping[str, Any], clave: str) -> tuple[
    tuple[float, float, float], tuple[float, float, float], str
]:
    if clave == 'kit':
        tono = int(fila.get('kit_tono') or 0) % len(KIT_TONOS_PALETA)
        paleta = KIT_TONOS_PALETA[tono]
        return _hex_rgb(paleta['bg']), _hex_rgb(paleta['text']), 'F2'
    if _es_clave_g(clave):
        indice = int(clave[1:])
        inicio = fila.get('ref_inicio')
        fin = fila.get('ref_fin')
        if inicio is not None and fin is not None and int(inicio) <= indice <= int(fin):
            return COLOR_SALMON, COLOR_BLACK, 'F1'
        return COLOR_WHITE, COLOR_BLACK, 'F1'
    resaltado = ''
    if clave == 'pg':
        resaltado = str(fila.get('pg_resaltado') or '').lower()
    elif clave == 'min':
        resaltado = str(fila.get('min_resaltado') or '').lower()
    elif clave == 'max':
        resaltado = str(fila.get('max_resaltado') or '').lower()
    if resaltado == 'verde':
        return COLOR_VERDE_BG, COLOR_VERDE_TX, 'F2'
    if resaltado == 'rojo':
        return COLOR_ROJO_BG, COLOR_ROJO_TX, 'F2'
    if clave == 'pdf' and fila.get('id_adjunto'):
        return COLOR_WHITE, COLOR_PDF_RED, 'F2'
    return COLOR_WHITE, COLOR_BLACK, 'F1'


def _dibujar_celda(
    escritor: _EscritorPDF, x: float, y: float, ancho: float, alto: float,
    texto: str, *, relleno=COLOR_WHITE, color=COLOR_BLACK, fuente='F1',
    tam_base: float = 5.1, alineacion: str = 'center',
) -> None:
    escritor.rect(x, y, ancho, alto, relleno=relleno, borde=COLOR_GRID, grosor=0.22)
    if not texto:
        return
    tam = min(tam_base, max(3.2, (ancho - 1.1) / max(1.0, len(texto) * 0.52)))
    ajustado = _recortar_texto(str(texto), ancho - 1.1, tam)
    if not ajustado:
        return
    ancho_texto = _ancho_aprox(ajustado, tam)
    if alineacion == 'right':
        tx = x + max(0.8, ancho - 1.1 - ancho_texto)
    elif alineacion == 'left':
        tx = x + 1.0
    else:
        tx = x + max(0.6, (ancho - ancho_texto) / 2.0)
    baseline = y + alto / 2.0 + tam * 0.34
    escritor.texto(tx, baseline, ajustado, fuente=fuente, tam=tam, color=color)


def _dibujar_mini_hist(
    escritor: _EscritorPDF, x: float, y: float, ancho: float, alto: float,
    valores, color_barra, color_base,
) -> None:
    lista: list[int] = []
    for valor in (valores or []):
        try:
            lista.append(max(0, int(valor or 0)))
        except (TypeError, ValueError):
            lista.append(0)
    if not lista:
        return
    maximo = max(lista) if lista else 0
    base_y = y + alto - 0.6
    escritor.linea(x, base_y, x + ancho, base_y, color=color_base, grosor=0.35)
    if maximo <= 0:
        return
    slot = ancho / max(1, len(lista))
    bar_w = max(0.45, slot * 0.72)
    for indice, valor in enumerate(lista):
        if valor <= 0:
            continue
        bar_h = max(0.6, (float(valor) / float(maximo)) * (alto - 1.2))
        bx = x + indice * slot + (slot - bar_w) / 2.0
        escritor.rect(bx, base_y - bar_h, bar_w, bar_h, relleno=color_barra)


def _dibujar_mini_grafico_pg(
    escritor: _EscritorPDF, x: float, y: float, ancho: float, alto: float,
    filas: Iterable[Mapping[str, Any]],
) -> None:
    puntos: list[float] = []
    for fila in sorted(
        list(filas or []),
        key=lambda f: (
            int(f.get('semana') or 0),
            str(f.get('fecha_iso') or ''),
            int(f.get('id') or 0),
        ),
    ):
        valor = fila.get('media_g')
        if valor is None or str(valor).strip() == '':
            continue
        try:
            puntos.append(float(valor))
        except (TypeError, ValueError):
            continue
    base_y = y + alto - 0.8
    escritor.linea(x, base_y, x + ancho, base_y, color=COLOR_GRID, grosor=0.35)
    if not puntos:
        _dibujar_celda(
            escritor, x, y + alto / 2 - 4, ancho, 8, 'Sin PG',
            relleno=COLOR_WHITE, color=COLOR_MUTED, tam_base=4.6,
        )
        return
    maximo = max(puntos) if puntos else 0
    if maximo <= 0:
        return
    slot = ancho / len(puntos)
    bar_w = max(0.8, min(5.0, slot * 0.62))
    for indice, valor in enumerate(puntos):
        bar_h = max(0.7, (valor / maximo) * (alto - 1.5))
        bx = x + indice * slot + (slot - bar_w) / 2.0
        escritor.rect(bx, base_y - bar_h, bar_w, bar_h, relleno=COLOR_BLUE)


def _paginar_unidades(lotes: list[Mapping[str, Any]], max_rows: int):
    unidades: list[dict[str, Any]] = []
    for lote in lotes:
        grupos = list(lote.get('grupos') or [])
        for indice_grupo, grupo in enumerate(grupos):
            filas = list(grupo.get('filas') or [])
            es_fin_lote = indice_grupo == len(grupos) - 1
            base = {'lote': lote, 'grupo': grupo, 'es_fin_lote': es_fin_lote}
            if len(filas) + 1 <= max_rows:
                unidades.append({**base, 'filas': filas, 'incluye_total': True})
            else:
                pendientes = list(filas)
                while pendientes:
                    if len(pendientes) + 1 <= max_rows:
                        unidades.append({
                            **base, 'filas': pendientes, 'incluye_total': True,
                        })
                        pendientes = []
                    else:
                        take = max(1, max_rows - 1)
                        unidades.append({
                            **base, 'filas': pendientes[:take], 'incluye_total': False,
                        })
                        pendientes = pendientes[take:]
    paginas: list[list[dict[str, Any]]] = []
    actual: list[dict[str, Any]] = []
    usadas = 0
    for unidad in unidades:
        alto = len(unidad['filas']) + (1 if unidad['incluye_total'] else 0)
        if actual and usadas + alto > max_rows:
            paginas.append(actual)
            actual = []
            usadas = 0
        actual.append(unidad)
        usadas += alto
    if actual or not paginas:
        paginas.append(actual)
    return paginas


def construir_pdf_listado_general(
    lotes: list[Mapping[str, Any]],
    columnas: list[Mapping[str, Any]],
    *,
    resumen_filtros: str,
    generado_en: datetime | None = None,
) -> bytes:
    """Construye el PDF horizontal fiel al Listado General visible."""
    lotes_lista = list(lotes or [])
    specs = [dict(c) for c in (columnas or COLUMNAS_EXPORTACION_PDF)]
    momento = generado_en or datetime.now()
    filas_total = sum(
        len(grupo.get('filas') or [])
        for lote in lotes_lista
        for grupo in (lote.get('grupos') or [])
    )
    lineas_filtros = _envolver_texto(
        'Filtros activos: ' + (resumen_filtros or 'Sin filtros'),
        max_caracteres=195,
    )
    ancho_disponible = PAGE_W - MARGIN_X * 2.0
    suma_pesos = sum(max(4.0, float(c.get('width') or 40.0)) for c in specs)
    escala = ancho_disponible / suma_pesos if suma_pesos > 0 else 1.0
    cols: list[dict[str, Any]] = []
    x_actual = MARGIN_X
    for spec in specs:
        ancho = max(4.0, float(spec.get('width') or 40.0)) * escala
        cols.append({
            **spec,
            'x': x_actual,
            'w': ancho,
        })
        x_actual += ancho
    ancho_tabla = sum(c['w'] for c in cols)
    cols_mapa = {c['key']: c for c in cols}
    claves = [c['key'] for c in cols]

    y_titulo = 18.0
    y_generado = 27.5
    y_filtros_base = 36.0
    table_top = y_filtros_base + (len(lineas_filtros) - 1) * 7.5 + 8.0
    max_rows = max(1, int((TABLE_BOTTOM - (table_top + HEADER_H)) // ROW_H))
    paginas = _paginar_unidades(lotes_lista, max_rows)
    total_paginas = len(paginas)

    escritor = _EscritorPDF()

    def dibujar_encabezado(numero_pagina: int) -> None:
        escritor.texto(MARGIN_X, y_titulo, 'Serolog\u00edas \u00b7 Listado general', fuente='F2', tam=11.0)
        escritor.texto(
            MARGIN_X, y_generado,
            f'Generado: {momento:%d/%m/%Y %H:%M} \u00b7 {filas_total} mediciones \u00b7 '
            f'{len(lotes_lista)} lotes',
            fuente='F1', tam=6.6, color=COLOR_MUTED,
        )
        for indice, linea in enumerate(lineas_filtros):
            escritor.texto(
                MARGIN_X, y_filtros_base + indice * 7.5, linea,
                fuente='F1', tam=6.0, color=COLOR_MUTED,
            )
        escritor.linea(MARGIN_X, table_top - 3.0, MARGIN_X + ancho_tabla, table_top - 3.0,
                       color=COLOR_BLACK, grosor=0.8)
        escritor.linea(MARGIN_X, PAGE_H - 18.0, MARGIN_X + ancho_tabla, PAGE_H - 18.0,
                       color=COLOR_GRID, grosor=0.4)
        escritor.texto(
            MARGIN_X, PAGE_H - 8.0,
            'Sistema Av\u00edcola San Mart\u00edn \u00b7 M\u00f3dulo Serolog\u00edas \u00b7 data_vargas',
            tam=5.8, color=COLOR_MUTED,
        )
        escritor.texto(
            PAGE_W - MARGIN_X - 95.0, PAGE_H - 8.0,
            f'P\u00e1gina {numero_pagina} de {total_paginas}',
            tam=5.8, color=COLOR_MUTED,
        )

    def dibujar_cabecera_tabla() -> None:
        for col in cols:
            x = col['x']
            w = col['w']
            escritor.rect(x, table_top, w, HEADER_H, relleno=COLOR_WHITE,
                          borde=COLOR_GRID, grosor=0.3)
            etiqueta = str(col.get('label') or '')
            tam = min(5.5, max(3.2, (w - 1.0) / max(1.0, len(etiqueta) * 0.52)))
            texto = _recortar_texto(etiqueta, w - 0.8, tam)
            tx = x + max(0.5, (w - _ancho_aprox(texto, tam)) / 2.0)
            escritor.texto(
                tx, table_top + HEADER_H / 2.0 + tam * 0.34, texto,
                fuente='F2', tam=tam, color=COLOR_BLACK,
            )

    def dibujar_fila_medicion(y: float, fila: Mapping[str, Any]) -> None:
        for col in cols:
            clave = col['key']
            if clave == 'grafico':
                continue
            if clave == 'hist':
                x, w = col['x'], col['w']
                escritor.rect(x, y, w, ROW_H, relleno=COLOR_WHITE,
                              borde=COLOR_GRID, grosor=0.22)
                _dibujar_mini_hist(
                    escritor, x + 1.3, y + 2.0, w - 2.6, ROW_H - 4.0,
                    fila.get('g_valores') or fila.get('histograma') or [],
                    COLOR_BLUE, COLOR_BLACK,
                )
                continue
            relleno, color, fuente = _estilo_celda(fila, clave)
            if clave == 'fecha':
                fuente = 'F2'
            _dibujar_celda(
                escritor, col['x'], y, col['w'], ROW_H,
                _texto_celda(fila, clave),
                relleno=relleno, color=color, fuente=fuente,
                tam_base=5.1, alineacion=str(col.get('align') or 'center'),
            )

    def dibujar_fila_total(y: float, lote: Mapping[str, Any], grupo: Mapping[str, Any]) -> None:
        grupos_lote = list(lote.get('grupos') or [])
        etiqueta = f"Total {lote.get('lote') or ''}"
        if len(grupos_lote) > 1 and grupo.get('enfermedad_codigo'):
            etiqueta += ' \u00b7 ' + str(grupo.get('enfermedad_codigo'))
        indices_base = [i for i, c in enumerate(cols) if c['key'] in BASE_TOTAL_KEYS]
        if indices_base:
            x_base = cols[indices_base[0]]['x']
            x_fin_base = cols[indices_base[-1]]['x'] + cols[indices_base[-1]]['w']
            ancho_base = x_fin_base - x_base
            escritor.rect(x_base, y, ancho_base, ROW_H,
                          relleno=COLOR_YELLOW, borde=COLOR_GRID, grosor=0.22)
            _dibujar_texto_simple(
                escritor, x_base + 2.4, y, ancho_base - 4.0, ROW_H,
                etiqueta, fuente='F2', tam_base=5.4, color=COLOR_BLACK,
            )
        for col in cols:
            clave = col['key']
            if clave in BASE_TOTAL_KEYS or clave == 'grafico':
                continue
            x, w = col['x'], col['w']
            if clave == 'hist':
                escritor.rect(x, y, w, ROW_H, relleno=COLOR_YELLOW,
                              borde=COLOR_GRID, grosor=0.22)
                _dibujar_mini_hist(
                    escritor, x + 1.3, y + 2.0, w - 2.6, ROW_H - 4.0,
                    grupo.get('sumas_g') or [], COLOR_BLACK, COLOR_BLACK,
                )
                continue
            if clave == 'kit':
                escritor.rect(x, y, w, ROW_H, relleno=COLOR_YELLOW,
                              borde=COLOR_GRID, grosor=0.22)
                kits = list(grupo.get('kits') or [])
                if len(kits) > 1:
                    lado = 3.2
                    total_ancho = len(kits) * lado + (len(kits) - 1) * 1.2
                    cursor = x + max(1.0, (w - total_ancho) / 2.0)
                    for kit in kits:
                        tono = int(kit.get('tono') or 0) % len(KIT_TONOS_PALETA)
                        color = _hex_rgb(KIT_TONOS_PALETA[tono]['border'])
                        escritor.rect(cursor, y + (ROW_H - lado) / 2.0, lado, lado,
                                      relleno=color, borde=COLOR_BLACK, grosor=0.15)
                        cursor += lado + 1.2
                continue
            texto = ''
            if _es_clave_g(clave):
                indice = int(clave[1:])
                sumas = grupo.get('sumas_g') or []
                if indice < len(sumas):
                    texto = f'{int(sumas[indice]):,}'
            _dibujar_celda(
                escritor, x, y, w, ROW_H, texto,
                relleno=COLOR_YELLOW, color=COLOR_BLACK, fuente='F2',
                tam_base=5.1, alineacion=str(col.get('align') or 'center'),
            )

    def _dibujar_texto_simple(
        escritor_obj: _EscritorPDF, x: float, y: float, ancho: float, alto: float,
        texto: str, *, fuente='F1', tam_base=5.4, color=COLOR_BLACK,
    ) -> None:
        tam = min(tam_base, max(3.2, (ancho - 1.0) / max(1.0, len(texto) * 0.52)))
        ajustado = _recortar_texto(str(texto), ancho - 0.8, tam)
        if ajustado:
            escritor_obj.texto(
                x, y + alto / 2.0 + tam * 0.34, ajustado,
                fuente=fuente, tam=tam, color=color,
            )

    for numero_pagina, pagina in enumerate(paginas, start=1):
        escritor.nueva_pagina()
        dibujar_encabezado(numero_pagina)
        dibujar_cabecera_tabla()
        y = table_top + HEADER_H
        lineas_lotes: list[float] = []
        for unidad in pagina:
            y_inicio = y
            for fila in unidad['filas']:
                dibujar_fila_medicion(y, fila)
                y += ROW_H
            if unidad['incluye_total']:
                dibujar_fila_total(y, unidad['lote'], unidad['grupo'])
                y += ROW_H
            if 'grafico' in cols_mapa:
                col_graf = cols_mapa['grafico']
                alto_graf = y - y_inicio
                escritor.rect(col_graf['x'], y_inicio, col_graf['w'], alto_graf,
                              relleno=COLOR_WHITE, borde=COLOR_GRID, grosor=0.25)
                _dibujar_mini_grafico_pg(
                    escritor, col_graf['x'] + 2.0, y_inicio + 2.0,
                    col_graf['w'] - 4.0, alto_graf - 4.0,
                    unidad['grupo'].get('filas') or [],
                )
            if unidad['incluye_total'] and unidad['es_fin_lote']:
                lineas_lotes.append(y)
        if not pagina:
            _dibujar_celda(
                escritor, MARGIN_X, y + 4.0, ancho_tabla, 16.0,
                'Sin mediciones para los filtros seleccionados.',
                relleno=COLOR_WHITE, color=COLOR_MUTED, tam_base=7.0,
            )
            y += 22.0
        escritor.rect(MARGIN_X, table_top, ancho_tabla, max(HEADER_H, y - table_top),
                      borde=COLOR_BLACK, grosor=0.8)
        for y_linea in lineas_lotes:
            escritor.linea(MARGIN_X, y_linea, MARGIN_X + ancho_tabla, y_linea,
                           color=COLOR_BLACK, grosor=1.4)

    return escritor.construir()


def _decodificar_imagen(data_url: Any) -> tuple[bytes, int, int]:
    """Decodifica una imagen JPEG o PNG enviada por el navegador."""
    texto = str(data_url or '').strip()
    if not texto or ',' not in texto or ';base64' not in texto[:80]:
        raise ErrorValidacion('La imagen del gráfico no es válida.')
    cabecera, contenido_b64 = texto.split(',', 1)
    cabecera_inf = cabecera.lower()
    es_jpeg = 'image/jpeg' in cabecera_inf or 'image/jpg' in cabecera_inf
    es_png = 'image/png' in cabecera_inf
    if not (es_jpeg or es_png):
        raise ErrorValidacion('El gráfico debe exportarse en formato JPEG o PNG.')
    try:
        datos = base64.b64decode(contenido_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ErrorValidacion('No se pudo decodificar la imagen del gráfico.') from exc
    if len(datos) < 8 or len(datos) > MAX_IMAGEN_PDF_BYTES:
        raise ErrorValidacion('La imagen del gráfico no es válida o supera el límite de 8 MB.')

    if es_jpeg:
        if datos[:2] != b'\xff\xd8':
            raise ErrorValidacion('La imagen del gráfico JPEG no es válida.')
        width = height = 0
        i = 2
        while i + 9 < len(datos):
            if datos[i] != 0xFF:
                i += 1
                continue
            marcador = datos[i + 1]
            if marcador in (0xD8, 0xD9):
                i += 2
                continue
            if i + 4 > len(datos):
                break
            longitud = int.from_bytes(datos[i + 2:i + 4], 'big')
            if marcador in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 9 <= len(datos):
                    height = int.from_bytes(datos[i + 5:i + 7], 'big')
                    width = int.from_bytes(datos[i + 7:i + 9], 'big')
                break
            if longitud <= 0:
                break
            i += 2 + longitud
        if width <= 0 or height <= 0 or width > MAX_IMAGEN_DIMENSION or height > MAX_IMAGEN_DIMENSION:
            raise ErrorValidacion('No se pudieron leer las dimensiones del gráfico.')
        return datos, width, height

    if datos[:8] != b'\x89PNG\r\n\x1a\n':
        raise ErrorValidacion('La imagen del gráfico PNG no es válida.')
    try:
        from PIL import Image
    except ImportError as exc:
        raise ErrorValidacion('El soporte de imágenes PNG no est? disponible en el servidor.') from exc
    try:
        with Image.open(io.BytesIO(datos)) as imagen:
            if str(imagen.format or '').upper() != 'PNG':
                raise ErrorValidacion('La imagen del gráfico PNG no es válida.')
            ancho, alto = imagen.size
            if ancho <= 0 or alto <= 0 or ancho > MAX_IMAGEN_DIMENSION or alto > MAX_IMAGEN_DIMENSION:
                raise ErrorValidacion('Las dimensiones de la imagen del gráfico no son válidas.')
            if imagen.mode != 'RGB':
                imagen = imagen.convert('RGB')
            salida = io.BytesIO()
            imagen.save(salida, format='JPEG', quality=92, optimize=True)
            convertido = salida.getvalue()
    except ErrorValidacion:
        raise
    except Exception as exc:
        raise ErrorValidacion('No se pudo procesar la imagen PNG del gráfico.') from exc
    if not convertido or len(convertido) > MAX_IMAGEN_PDF_BYTES:
        raise ErrorValidacion('La imagen PNG convertida supera el límite permitido.')
    return convertido, int(ancho), int(alto)


def construir_pdf_graficos(
    reporte: Mapping[str, Any],
    *,
    generado_en: datetime | None = None,
) -> bytes:
    """Construye un PDF horizontal claro para los reportes de gráficos.

    Soporta hasta 24 bloques/páginas por exportación. La primera página lleva
    la cabecera completa; las continuaciones usan una cabecera compacta para
    aprovechar el alto de la hoja A4 horizontal.
    """
    datos = dict(reporte or {})
    momento = generado_en or datetime.now()
    vista = str(datos.get('vista') or '').strip().lower()
    if vista not in ('analisis', 'serologias-x-enfermedad', 'x-enfermedad', 'x_enfermedad'):
        raise ErrorValidacion('Vista de exportación no válida.')
    titulo = str(datos.get('titulo') or (
        'SEROLOGIAS-PRODUCCION' if vista == 'analisis' else 'SEROLOGIAS X ENFERMEDAD'
    )).strip()[:120]
    filtros = [
        str(item).strip() for item in (datos.get('filtros') or [])
        if str(item or '').strip()
    ][:12]
    metricas = []
    for item in (datos.get('metricas') or []):
        if isinstance(item, Mapping):
            etiqueta = str(item.get('etiqueta') or '').strip()
            valor = str(item.get('valor') or '').strip()
            if etiqueta or valor:
                metricas.append((etiqueta, valor))
        else:
            texto = str(item or '').strip()
            if texto:
                metricas.append(('', texto))
    metricas = metricas[:10]

    graficos = []
    total_imagenes_bytes = 0
    for indice, bruto in enumerate((datos.get('graficos') or [])[:MAX_GRAFICOS_PDF]):
        if not isinstance(bruto, Mapping):
            continue
        imagen = bruto.get('imagen')
        if not imagen:
            continue
        datos_img, ancho_img, alto_img = _decodificar_imagen(imagen)
        total_imagenes_bytes += len(datos_img)
        if total_imagenes_bytes > MAX_TOTAL_IMAGENES_PDF_BYTES:
            raise ErrorValidacion('El tamaño total de las imágenes del PDF supera el máximo permitido.')
        titulo_grafico = str(bruto.get('titulo') or f'Gráfico {indice + 1}').strip()[:100]
        subtitulo = str(bruto.get('subtitulo') or '').strip()[:160]
        filtros_grafico = [
            str(item).strip() for item in (bruto.get('filtros') or [])
            if str(item or '').strip()
        ][:8]
        graficos.append({
            'titulo': titulo_grafico,
            'subtitulo': subtitulo,
            'filtros': filtros_grafico,
            'datos': datos_img,
            'width': ancho_img,
            'height': alto_img,
        })
    if not graficos:
        graficos = [{
            'titulo': 'Sin gráfico activo',
            'subtitulo': '',
            'filtros': [],
            'datos': b'',
            'width': 0,
            'height': 0,
        }]

    escritor = _EscritorPDF()
    margen_x = 12.0
    lineas_filtros = []
    for filtro in filtros:
        lineas_filtros.extend(_envolver_texto(filtro, max_caracteres=182))
    lineas_metricas = []
    if metricas:
        texto_metricas = ' · '.join(
            f'{etiqueta}: {valor}' if etiqueta else valor
            for etiqueta, valor in metricas
        )
        lineas_metricas = _envolver_texto(texto_metricas, max_caracteres=182)
    total_paginas = len(graficos)
    for numero, grafico in enumerate(graficos, start=1):
        escritor.nueva_pagina()
        escritor.rect(0, 0, PAGE_W, PAGE_H, relleno=COLOR_WHITE)
        es_primera = numero == 1
        escritor.texto(margen_x, 17.0, titulo, fuente='F2', tam=11.5, color=COLOR_BLACK)
        if es_primera:
            escritor.texto(
                margen_x, 25.5,
                f'Generado: {momento:%d/%m/%Y %H:%M} · Reporte horizontal · '
                f'Página {numero} de {total_paginas}',
                tam=6.2, color=COLOR_MUTED,
            )
            y = 34.5
            for linea in lineas_filtros:
                escritor.texto(margen_x, y, linea, tam=6.0, color=COLOR_MUTED)
                y += 6.8
            for linea in lineas_metricas:
                escritor.texto(margen_x, y, linea, fuente='F2', tam=6.3, color=COLOR_BLACK)
                y += 7.2
            escritor.linea(margen_x, y - 1.5, PAGE_W - margen_x, y - 1.5,
                           color=COLOR_BLACK, grosor=0.7)
            y += 6.5
            escritor.texto(margen_x, y, grafico['titulo'], fuente='F2', tam=8.8)
            y += 8.5
            if grafico['subtitulo']:
                escritor.texto(margen_x, y, grafico['subtitulo'], fuente='F2', tam=7.8,
                               color=COLOR_BLACK)
                y += 8.0
            for linea in grafico['filtros']:
                for envuelta in _envolver_texto(linea, max_caracteres=188):
                    escritor.texto(margen_x, y, envuelta, tam=5.8, color=COLOR_MUTED)
                    y += 6.5
            y += 2.5
        else:
            # Continuación compacta: título, filtros resumidos y subtítulo.
            resumen = []
            if filtros:
                resumen.extend(filtros)
            if grafico['filtros']:
                resumen.extend(
                    filtro for filtro in grafico['filtros']
                    if filtro not in filtros
                )
            y = 25.0
            if resumen:
                for linea in _envolver_texto(' · '.join(resumen), max_caracteres=245):
                    escritor.texto(margen_x, y, linea, tam=5.6, color=COLOR_MUTED)
                    y += 6.2
            escritor.linea(margen_x, y - 1.0, PAGE_W - margen_x, y - 1.0,
                           color=COLOR_BLACK, grosor=0.6)
            y += 5.0
            escritor.texto(margen_x, y, grafico['titulo'], fuente='F2', tam=8.5)
            y += 8.0
            if grafico['subtitulo']:
                escritor.texto(margen_x, y, grafico['subtitulo'], fuente='F2', tam=7.8,
                               color=COLOR_BLACK)
                y += 7.8
            y += 2.0
        pie_y = PAGE_H - 12.0
        disponible_alto = max(60.0, pie_y - 6.0 - y)
        disponible_ancho = PAGE_W - margen_x * 2.0
        if grafico['datos']:
            ancho = disponible_ancho
            alto = ancho * grafico['height'] / grafico['width']
            if alto > disponible_alto:
                alto = disponible_alto
                ancho = alto * grafico['width'] / grafico['height']
            x = margen_x + (disponible_ancho - ancho) / 2.0
            escritor.rect(x - 1.2, y - 1.2, ancho + 2.4, alto + 2.4,
                          relleno=COLOR_WHITE, borde=COLOR_GRID, grosor=0.4)
            escritor.imagen_jpeg(
                x, y, ancho, alto, grafico['datos'],
                grafico['width'], grafico['height'],
            )
        else:
            escritor.rect(margen_x, y, disponible_ancho, min(120.0, disponible_alto),
                          relleno=COLOR_WHITE, borde=COLOR_GRID, grosor=0.4)
            escritor.texto(
                margen_x + 10.0, y + 24.0,
                'No hay un gráfico activo para los filtros seleccionados.',
                tam=9.0, color=COLOR_MUTED,
            )
        escritor.linea(margen_x, PAGE_H - 17.0, PAGE_W - margen_x, PAGE_H - 17.0,
                       color=COLOR_GRID, grosor=0.4)
        escritor.texto(
            margen_x, PAGE_H - 9.0,
            'Sistema Avícola San Martín · Módulo Serologías · data_vargas',
            tam=5.6, color=COLOR_MUTED,
        )
        escritor.texto(
            PAGE_W - margen_x - 70.0, PAGE_H - 9.0,
            f'Página {numero} de {total_paginas}',
            tam=5.6, color=COLOR_MUTED,
        )
    return escritor.construir()


def construir_pdf_serologias(
    filas: Iterable[Mapping[str, Any]],
    *,
    resumen_filtros: str,
    generado_en: datetime | None = None,
) -> bytes:
    """Compatibilidad: PDF a partir de una lista plana de mediciones."""
    filas_lista = list(filas or [])
    lotes_map: dict[str, dict[str, Any]] = {}
    for fila in filas_lista:
        clave_lote = str(fila.get('lote') or '')
        lote = lotes_map.get(clave_lote)
        if lote is None:
            lote = {
                'lote': clave_lote,
                'grupos': [{
                    'enfermedad_codigo': str(fila.get('enfermedad_codigo') or ''),
                    'kits': [],
                    'sumas_g': [0] * len(G_FIELDS),
                    'filas': [],
                }],
            }
            lotes_map[clave_lote] = lote
        grupo = lote['grupos'][0]
        grupo['filas'].append(fila)
        valores = fila.get('g_valores') or []
        for i in range(min(len(valores), len(G_FIELDS))):
            grupo['sumas_g'][i] += int(valores[i] or 0)
    return construir_pdf_listado_general(
        list(lotes_map.values()),
        list(COLUMNAS_EXPORTACION_PDF),
        resumen_filtros=resumen_filtros,
        generado_en=generado_en,
    )
