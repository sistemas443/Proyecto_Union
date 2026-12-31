# -*- coding: utf-8 -*-
"""Lectura en memoria de reportes serológicos PDF (SERVET y formatos similares).

No usa dependencias externas ni escribe archivos temporales: recorre los
streams de contenido del PDF, descomprime los que están en FlateDecode y
extrae el texto de los operadores BT/ET (Tm, Td, Tj y TJ). De allí obtiene
solo los campos que tengan una coincidencia clara en el reporte.
"""
from __future__ import annotations

import re
import unicodedata
import zlib
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any


_RE_STREAM = re.compile(rb'stream\r?\n(.*?)\r?\nendstream', re.S)
_RE_BT_BLOCK = re.compile(r'BT(.*?)ET', re.S)
_RE_TM = re.compile(r'1\s+0\s+0\s+1\s+(-?[\d.]+)\s+(-?[\d.]+)\s+Tm')
_RE_TD = re.compile(r'(-?[\d.]+)\s+(-?[\d.]+)\s+(?:Td|TD)')
_RE_SHOW_TOKEN = re.compile(
    r'(\[(?:[^\[\]]|\((?:\\.|[^\\()])*\))*\]\s*TJ'
    r'|\((?:\\.|[^\\()])*\)\s*Tj'
    r'|\((?:\\.|[^\\()])*\)\s*\''
    r'|\((?:\\.|[^\\()])*\)\s*")',
    re.S,
)
_RE_LITERAL = re.compile(r'\((?:\\.|[^\\()])*\)', re.S)
_RE_ARRAY_NUM = re.compile(r'\((?:\\.|[^\\()])*\)|(-?\d+(?:\.\d+)?)', re.S)

_MESES = {
    'ENERO': 1, 'FEBRERO': 2, 'MARZO': 3, 'ABRIL': 4, 'MAYO': 5,
    'JUNIO': 6, 'JULIO': 7, 'AGOSTO': 8, 'SEPTIEMBRE': 9, 'SETIEMBRE': 9,
    'OCTUBRE': 10, 'NOVIEMBRE': 11, 'DICIEMBRE': 12,
}


def _decode_pdf_string(texto: str) -> str:
    """Decodifica una cadena literal PDF con escapes y octales."""
    salida: list[str] = []
    i = 0
    largo = len(texto)
    while i < largo:
        caracter = texto[i]
        if caracter != '\\':
            salida.append(caracter)
            i += 1
            continue
        i += 1
        if i >= largo:
            break
        caracter = texto[i]
        reemplazos = {
            'n': '\n', 'r': '\r', 't': '\t', 'b': '\b', 'f': '\f',
        }
        if caracter in reemplazos:
            salida.append(reemplazos[caracter])
            i += 1
        elif caracter in '()\\':
            salida.append(caracter)
            i += 1
        elif caracter in '\r\n':
            if caracter == '\r' and i + 1 < largo and texto[i + 1] == '\n':
                i += 1
            i += 1
        elif caracter.isdigit():
            j = i
            while j < largo and j < i + 3 and texto[j].isdigit():
                j += 1
            try:
                salida.append(chr(int(texto[i:j], 8)))
            except ValueError:
                pass
            i = j
        else:
            salida.append(caracter)
            i += 1
    return ''.join(salida)


def _texto_de_array_tj(contenido: str) -> str:
    """Une las cadenas y ajustes de espaciado de un arreglo TJ."""
    partes: list[str] = []
    for coincidencia in _RE_ARRAY_NUM.finditer(contenido):
        token = coincidencia.group(0)
        if token.startswith('(') and token.endswith(')'):
            partes.append(_decode_pdf_string(token[1:-1]))
        else:
            try:
                if float(token) < -150:
                    partes.append(' ')
            except ValueError:
                pass
    return ''.join(partes)


def _texto_stream(contenido: str) -> str:
    """Extrae texto legible de un stream de contenido PDF."""
    lineas: dict[float, list[tuple[float, str]]] = {}
    for bloque in _RE_BT_BLOCK.finditer(contenido):
        cuerpo = bloque.group(1)
        actual_x = 0.0
        actual_y = 0.0
        eventos: list[tuple[int, float, float, str]] = []
        for coincidencia in re.finditer(
            r'1\s+0\s+0\s+1\s+(-?[\d.]+)\s+(-?[\d.]+)\s+Tm'
            r'|(-?[\d.]+)\s+(-?[\d.]+)\s+(?:Td|TD)'
            r'|T\*'
            r'|\[(?:[^\[\]]|\((?:\\.|[^\\()])*\))*\]\s*TJ'
            r'|\((?:\\.|[^\\()])*\)\s*Tj'
            r'|\((?:\\.|[^\\()])*\)\s*\''
            r'|\((?:\\.|[^\\()])*\)\s*"',
            cuerpo,
            re.S,
        ):
            token = coincidencia.group(0)
            if coincidencia.group(1) is not None:
                actual_x = float(coincidencia.group(1))
                actual_y = float(coincidencia.group(2))
                continue
            if coincidencia.group(3) is not None:
                actual_x += float(coincidencia.group(3))
                actual_y += float(coincidencia.group(4))
                continue
            if token == 'T*':
                actual_y -= 12.0
                continue
            if token.endswith('TJ'):
                inicio = token.find('[')
                fin = token.rfind(']')
                if inicio != -1 and fin > inicio:
                    texto = _texto_de_array_tj(token[inicio + 1:fin])
                    eventos.append((round(actual_y, 1), actual_x, actual_y, texto))
                continue
            literal = _RE_LITERAL.search(token)
            if literal:
                texto = _decode_pdf_string(literal.group(0)[1:-1])
                eventos.append((round(actual_y, 1), actual_x, actual_y, texto))
        for y_clave, x, _y, texto in eventos:
            if texto.strip():
                lineas.setdefault(y_clave, []).append((x, texto))
    filas: list[str] = []
    for y in sorted(lineas.keys(), reverse=True):
        partes = [
            texto.strip()
            for _x, texto in sorted(lineas[y], key=lambda item: item[0])
            if texto.strip()
        ]
        if partes:
            filas.append(' '.join(partes))
    return '\n'.join(filas)


def extraer_texto_pdf(contenido: bytes) -> str:
    """Devuelve el texto extraíble de un PDF; cadena vacía si es escaneado."""
    if not contenido or not isinstance(contenido, (bytes, bytearray)):
        return ''
    paginas: list[str] = []
    for coincidencia in _RE_STREAM.finditer(bytes(contenido)):
        crudo = coincidencia.group(1)
        decodificado: bytes | None = None
        for intento in (
            lambda valor: zlib.decompress(valor),
            lambda valor: zlib.decompress(valor, -15),
            lambda valor: valor,
        ):
            try:
                decodificado = intento(crudo)
                break
            except Exception:
                decodificado = None
        if not decodificado:
            continue
        if b'BT' not in decodificado or (b'TJ' not in decodificado and b'Tj' not in decodificado):
            continue
        if not re.search(rb'BT\b.*?(?:TJ|Tj)', decodificado, re.S):
            continue
        try:
            texto_stream = decodificado.decode('latin-1', errors='ignore')
        except Exception:
            continue
        texto = _texto_stream(texto_stream)
        if texto.strip():
            paginas.append(texto)
    return '\n\f\n'.join(paginas)


def _normalizar(texto) -> str:
    valor = unicodedata.normalize('NFKD', str(texto or ''))
    valor = ''.join(c for c in valor if not unicodedata.combining(c))
    return ' '.join(valor.upper().split())


def _limpiar_numero(token) -> str:
    return str(token or '').replace(' ', '').replace(',', '.')


def _decimal(token) -> float | None:
    texto = _limpiar_numero(token)
    if not texto or not re.match(r'^\d+(?:\.\d+)?$', texto):
        return None
    try:
        valor = float(Decimal(texto))
    except (InvalidOperation, ValueError):
        return None
    return valor if valor == valor and abs(valor) != float('inf') else None


def _fecha_iso(valor: str) -> str | None:
    texto = re.sub(r'\s*([/-])\s*', r'\1', str(valor or '').strip())
    if not texto:
        return None
    candidato = None
    m = re.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$', texto)
    if m:
        candidato = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    else:
        m = re.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$', texto)
        if m:
            candidato = (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if not candidato:
        return None
    try:
        fecha = date(*candidato)
    except ValueError:
        return None
    if fecha.year < 2018 or fecha.year > 2100:
        return None
    return fecha.isoformat()


def _buscar_fecha(texto: str, patrones: list[str]) -> str | None:
    for patron in patrones:
        m = re.search(patron, texto, re.I)
        if not m:
            continue
        valor = _fecha_iso(m.group(1))
        if valor:
            return valor
    return None


def parsear_reporte_servet(texto: str) -> dict[str, Any]:
    """Extrae campos crudos del texto de un reporte SERVET.

    Los catálogos (lote, enfermedad, kit, laboratorio y sede) se resuelven
    después en services.py contra las opciones reales del formulario.
    """
    texto = str(texto or '')
    if not texto.strip():
        return {}
    plano = re.sub(r'[ \t]+', ' ', texto)
    salida: dict[str, Any] = {}

    fecha_toma = _buscar_fecha(plano, [
        r'FECHA\s+TOMA\s+DE\s+MUESTRA\s*:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})',
        r'Fecha\s+Sangrado\s*:\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})',
    ])
    if fecha_toma:
        salida['fecha'] = fecha_toma
    fecha_ingreso = _buscar_fecha(plano, [
        r'FECHA\s+INGRESO\s*:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})',
    ])
    if fecha_ingreso:
        salida['fecha_ingreso_lab'] = fecha_ingreso
    fecha_analisis = _buscar_fecha(plano, [
        r'FECHA\s+DE\s+ANALISIS\s*:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})',
    ])
    if fecha_analisis:
        salida['fecha_analisis_lab'] = fecha_analisis
    fecha_emision = _buscar_fecha(plano, [
        r'EMISI[OÓ]N\s+DE\s+RESULTADO\s*:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})',
    ])
    if fecha_emision:
        salida['fecha_emision_lab'] = fecha_emision

    m = re.search(r'HISTORIA\s*:\s*([A-Za-z0-9][A-Za-z0-9._/-]{0,79})', plano, re.I)
    if m:
        salida['codigo_historia'] = m.group(1).strip()

    m = re.search(r'EDAD\s*:\s*(\d{1,3})\s*SEMANAS?', plano, re.I)
    if m:
        semana = int(m.group(1))
        if 1 <= semana <= 120:
            salida['semana'] = semana

    m = re.search(
        r'GRANJA\s*:\s*(.+?)(?=\s+(?:HISTORIA|FECHA|TECNICO|PRUEBA|LOTE)\s*:|\n|$)',
        plano, re.I,
    )
    if m:
        salida['granja_sede_texto'] = m.group(1).strip()

    m = re.search(r'LOTE\s*:\s*([^\n]+)', plano, re.I)
    if m:
        salida['lote_texto'] = m.group(1).strip()

    m = re.search(r'Test\s*:\s*([A-Za-z0-9 .-]+?)(?=\s+Lote\s*:|\s*$|\n)', plano, re.I)
    if m:
        salida['enfermedad_texto'] = m.group(1).strip()
    if 'enfermedad_texto' not in salida:
        m = re.search(r'Identificacion\s+Reporte\s*:\s*EL([A-Za-z0-9]{2,5})\b', plano, re.I)
        if m:
            salida['enfermedad_texto'] = m.group(1).strip()

    m = re.search(r'EL\s+KIT\s+USADO[^\n]*?\bES\s+([A-Za-z0-9 .-]+?)(?:\.|\n|$)', plano, re.I)
    if m:
        salida['kit_texto'] = m.group(1).strip()

    if re.search(r'servetlaboratorio\.com|\bSERVET\b', texto, re.I):
        salida['laboratorio_texto'] = 'SERVET'
    else:
        for nombre in ('ANIMED', 'UNAL', 'BIOARA', 'CEVA', 'ATP'):
            if re.search(r'\b' + re.escape(nombre) + r'\b', texto, re.I):
                salida['laboratorio_texto'] = nombre
                break

    m = re.search(
        r'T[ií]\s*t\s*u\s*l\s*o\s+M\s*e\s*d\s*i\s*a\s+G\s*M\s*T\s*:\s*([\d.,]+)',
        plano, re.I,
    )
    if m:
        valor = _decimal(m.group(1))
        if valor is not None and valor >= 0:
            salida['media_g'] = valor
    m = re.search(r'%\s*C\s*V\s*:\s*([\d.,]+)', plano, re.I)
    if m:
        valor = _decimal(m.group(1))
        if valor is not None and valor >= 0:
            salida['cv_pct'] = valor
    m = re.search(
        r'T[ií]\s*t\s*u\s*l\s*o\s+M\s*i\s*n\s*\.?\s*[-–]\s*M\s*a\s*x\s*\.?\s*:\s*'
        r'([\d.,]+)\s*[-–]\s*([\d.,]+)',
        plano, re.I,
    )
    if m:
        minimo = _decimal(m.group(1))
        maximo = _decimal(m.group(2))
        if minimo is not None and minimo >= 0:
            salida['minimo'] = minimo
        if maximo is not None and maximo >= 0:
            salida['maximo'] = maximo
    m = re.search(
        r'N\s*e\s*g\s*/\s*D\s*u\s*d\s*/\s*P\s*o\s*s\s*:\s*(\d+)\s*/\s*(\d+)\s*/\s*(\d+)',
        plano, re.I,
    )
    if m:
        salida['muestras_negativas'] = int(m.group(1))
        salida['muestras_dudosas'] = int(m.group(2))
        salida['muestras_positivas'] = int(m.group(3))

    conteo_g = [0] * 19
    muestras = 0
    for linea in texto.splitlines():
        limpia = linea.strip()
        if not limpia:
            continue
        tokens = limpia.split()
        if len(tokens) < 6:
            continue
        if not re.match(r'^\d{1,3}$', tokens[0]):
            continue
        if not re.match(r'^[A-H]\d{1,2}$', tokens[1], re.I):
            continue
        resultado = tokens[-1].lower()
        if resultado not in ('neg', 'pos', 'dud'):
            continue
        if not re.match(r'^\d{1,2}$', tokens[-2]):
            continue
        grupo = int(tokens[-2])
        if 0 <= grupo <= 18:
            conteo_g[grupo] += 1
            muestras += 1
    if muestras > 0:
        for indice, cantidad in enumerate(conteo_g):
            salida[f'g{indice}'] = cantidad
        salida['_histograma_detectado'] = True
    return salida


def extraer_campos_pdf(contenido: bytes) -> dict[str, Any]:
    """Extrae campos crudos desde los bytes de un PDF (sin tocar disco)."""
    texto = extraer_texto_pdf(contenido)
    return parsear_reporte_servet(texto)
