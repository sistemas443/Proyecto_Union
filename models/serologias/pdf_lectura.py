# -*- coding: utf-8 -*-
"""Lectura en memoria de reportes serológicos PDF (SERVET, ANIMED y ATP).

Estrategia en cascada, sin OCR ni dependencias binarias pesadas:

1. ``pypdf.PdfReader`` (Python puro) por página, evaluando extracción
   estándar y ``extraction_mode="layout"`` para quedarse con la versión más
   limpia. Detecta páginas con imágenes y poco texto útil para avisar que las
   métricas deben digitarse manualmente.
2. Respaldo legado sobre streams ``FlateDecode`` si ``pypdf`` no está
   disponible o falla por completo.

Los parsers devuelven campos crudos; ``services.py`` resuelve catálogos.
"""
from __future__ import annotations

import io
import re
import unicodedata
import zlib
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

try:  # Dependencia liviana en Python puro; si falta se usa el respaldo legado.
    import pypdf as _pypdf  # type: ignore
except Exception:  # pragma: no cover - entorno sin pypdf
    _pypdf = None


AVISO_PAGINA_IMAGEN = (
    'Una o más páginas de resultados vienen como imagen/escaneadas; '
    'se autocompletaron los datos de texto disponibles y debes ingresar '
    'manualmente las métricas numéricas'
)
AVISO_HISTOGRAMA_NO_CUADRA = (
    'El histograma detectado no coincide con el total de muestras del '
    'reporte; se omitió para evitar datos incorrectos'
)

# ---------------------------------------------------------------------------
# Respaldo legado: lectura de streams FlateDecode (sin dependencias)
# ---------------------------------------------------------------------------
_RE_STREAM = re.compile(rb'stream\r?\n(.*?)\r?\nendstream', re.S)
_RE_BT_BLOCK = re.compile(r'BT(.*?)ET', re.S)
_RE_TM = re.compile(r'1\s+0\s+0\s+1\s+(-?[\d.]+)\s+(-?[\d.]+)\s+Tm')
_RE_TD = re.compile(r'(-?[\d.]+)\s+(-?[\d.]+)\s+(?:Td|TD)')
_RE_SHOW_TOKEN = re.compile(
    r'(\[(?:[^\[\]]|\((?:\\.|[^\\()])*\))*\]\s*TJ'
    r'|\((?:\\.|[^\\()])*\)\s*Tj'
    r'|\((?:\\.|[^\\()])*\)\s*\'' r'|\((?:\\.|[^\\()])*\)\s*")',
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
    """Extrae texto legible de un stream de contenido PDF legado."""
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
            r'|\((?:\\.|[^\\()])*\)\s*\'' r'|\((?:\\.|[^\\()])*\)\s*"',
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


def _extraer_texto_streams(contenido: bytes) -> str:
    """Respaldo legado: texto de streams FlateDecode, sin dependencias."""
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


# ---------------------------------------------------------------------------
# Normalización de texto
# ---------------------------------------------------------------------------
def _reparar_palabras_linea(linea: str) -> str:
    """Repara etiquetas partidas por espacios en los PDF (Título M edio)."""
    l = linea
    reemplazos = (
        (r'\bTITULO\s+M\s+EDIA\s+G\s*M\s*T\b', 'TITULO MEDIA GMT'),
        (r'\bTITULO\s+M\s+EDIA\b', 'TITULO MEDIA'),
        (r'\bTITULO\s+M\s+EDIO\b', 'TITULO MEDIO'),
        (r'\bTITULO\s+M\s+IN\b', 'TITULO MIN'),
        (r'\bTITULO\s+M\s+AX\b', 'TITULO MAX'),
        (r'\bM\s+UESTRAS\b', 'MUESTRAS'),
        (r'\bM\s+EDIA\b', 'MEDIA'),
        (r'\bM\s+EDIO\b', 'MEDIO'),
        (r'\bM\s+IN\b(?=\b|\s*\.)', 'MIN'),
        (r'\bM\s+AX\b(?=\b|\s*\.)', 'MAX'),
        (r'%\s*C\s*V\b', '%CV'),
        (r'\bNEG\s*/\s*D\s*UD\s*/\s*P\s*OS\b', 'NEG/DUD/POS'),
        (r'\bN\s*[°ºO]?\.?\s*MUESTRAS\b', 'N MUESTRAS'),
        (r'\bEMISI\s+ON\b', 'EMISION'),
    )
    for patron, reemplazo in reemplazos:
        l = re.sub(patron, reemplazo, l)
    return l


def _normalizar_texto_pdf(texto) -> str:
    """Normaliza a mayúsculas sin tildes, líneas limpias y etiquetas unidas."""
    valor = unicodedata.normalize('NFKD', str(texto or ''))
    valor = ''.join(c for c in valor if not unicodedata.combining(c))
    valor = (
        valor.replace('\u00a0', ' ')
        .replace('\u2013', '-')
        .replace('\u2014', '-')
        .replace('\u2212', '-')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
    )
    paginas_salida: list[str] = []
    for pagina in valor.split('\f'):
        lineas: list[str] = []
        for cruda in pagina.split('\n'):
            linea = re.sub(r'[ \t]+', ' ', cruda).strip().upper()
            if not linea:
                continue
            lineas.append(_reparar_palabras_linea(linea))
        paginas_salida.append('\n'.join(lineas))
    return '\n\f\n'.join(paginas_salida)


def _normalizar(texto) -> str:
    return _normalizar_texto_pdf(texto)


def normalizar_lote_numerico(texto) -> tuple[str, ...]:
    """Extrae la secuencia numérica normalizada de un lote.

    Omite etiquetas y separadores (LOTE, G, #, GALPON, /, -, .) y quita ceros
    a la izquierda: ``"58 - G#12A"`` -> ``("58", "12")``.
    """
    valor = str(texto or '').upper()
    salida: list[str] = []
    for numero in re.findall(r'\d+', valor):
        try:
            salida.append(str(int(numero)))
        except (TypeError, ValueError):
            continue
    return tuple(salida)


def clave_lote_numerico(texto) -> str:
    """Clave de comparación de lote solo con números: ``58 - G#12`` -> ``58-12``."""
    return '-'.join(normalizar_lote_numerico(texto))


def sufijo_lote_numerico(texto) -> str:
    """Última letra de sufijo asociada al número final del lote (A/B...)."""
    valor = str(texto or '').upper()
    coincidencias = list(re.finditer(r'(\d+)([A-Z]*)', valor))
    if not coincidencias:
        return ''
    return (coincidencias[-1].group(2) or '').strip().upper()


_RE_CORTE_LOTE = re.compile(
    r'\s+(?:EDAD|SEMANA|SEMANAS|FECHA|PRUEBA|EXPLOTACION|SEXO|METODO|TECNICO|'
    r'PROPIETARIO|HISTORIA|RAZA|LINEA\s+COMERCIAL|MUNICIPIO|PREDIO|EMPRESA|'
    r'N\s*[°ºO]?\.?\s*DE\s+REPORTE|NO\.?\s+DE|NUMERO\s+DE|MUESTRA|CANTIDAD)\b'
)


def _extraer_lote_texto(plano: str) -> str:
    """Captura la expresión completa del lote sin cortar en ``G#12``.

    Conserva separadores, etiquetas intermedias (GALPON/G#) y guiones; el
    corte solo ocurre cuando inicia otra columna o etiqueta del reporte.
    """
    for m in re.finditer(r'\bLOTE\b[ \t]*[:#.]?[ \t]*([^\n]{0,120})', plano):
        valor = m.group(1)
        corte = _RE_CORTE_LOTE.search(valor)
        if corte:
            valor = valor[:corte.start()]
        valor = valor.strip(' \t:-/.,#')
        if not valor or not re.search(r'\d', valor):
            continue
        return valor.strip()
    return ''


# ---------------------------------------------------------------------------
# Extracción con pypdf y detección de páginas imagen
# ---------------------------------------------------------------------------
def _puntuar_texto_pagina(texto_norm: str) -> int:
    """Puntúa una extracción de página para elegir la más limpia y completa."""
    if not texto_norm.strip():
        return -100
    marcadores = (
        r'\bHISTORIA\b', r'\bFECHA\b', r'\bEMISION\b', r'\bLOTE\b', r'\bEDAD\b',
        r'\bRECUENTO\b', r'\bMEDIAG\b', r'\bG\.?M\.?T\.?\b', r'%CV\b',
        r'\bMIN\b', r'\bMAX\b', r'NEG\s*/\s*DUD', r'\bTITULO\b',
        r'\bPACIENTE\b', r'\bRADICACION\b', r'\bREPORTE\b', r'\bGRANJA\b',
    )
    score = sum(3 for patron in marcadores if re.search(patron, texto_norm))
    score += min(len(texto_norm) / 600.0, 8.0)
    filas = re.findall(r'(?m)^\s*\d{1,2}\s+[A-H]\d{1,2}\b', texto_norm)
    score += len(filas) * 2
    if re.search(
        r'(?m)^\s*\d{1,2}\s+[A-H]\d{1,2}\b.*\[?(?:NEG|POS|DUD)\]?\s*$',
        texto_norm,
    ):
        score += 15
    if re.search(r'(?m)^\s*\d{1,2}\s+[A-H]\d{1,2}\s+[\d.,]+\s+[\d.,]+\s+[A-Z]\s+[\d.,]+\s+\d{1,2}\s*$', texto_norm):
        score += 25
    return score


def _requiere_evaluar_layout(plain_norm: str, score_plain: int) -> bool:
    """Solo prueba layout donde puede aportar estructura (ATP) o el texto es pobre."""
    if score_plain < 30:
        return True
    return bool(re.search(
        r'ATPLABORATORIO|ATP\s+LABORATORIO|ANALISIS\s+DE\s+UN\s+SOLO\s+ARCHIVO|'
        r'REPORTE\s+DE\s+ANALISIS\s+DE\s+CASOS|G\.?M\.?T\.?|N[°ºO]?\s+DE\s+REPORTE',
        plain_norm,
    ))


def _elegir_texto_pagina_norm(plain_n: str, layout_n: str) -> str:
    if not plain_n:
        return layout_n
    if not layout_n:
        return plain_n
    return layout_n if _puntuar_texto_pagina(layout_n) > _puntuar_texto_pagina(plain_n) else plain_n


def _recursos_tienen_imagen(recursos, profundidad: int = 0) -> bool:
    if recursos is None or profundidad > 2:
        return False
    try:
        xobjects = recursos.get('/XObject')
    except Exception:
        return False
    if not xobjects:
        return False
    try:
        xobjects = xobjects.get_object()
    except Exception:
        pass
    try:
        items = list(xobjects.items())
    except Exception:
        return False
    for _clave, referencia in items:
        try:
            obj = referencia.get_object()
        except Exception:
            continue
        try:
            subtipo = str(obj.get('/Subtype') or '')
        except Exception:
            subtipo = ''
        if subtipo == '/Image':
            return True
        if subtipo == '/Form':
            try:
                subrec = obj.get('/Resources')
                if subrec is not None:
                    try:
                        subrec = subrec.get_object()
                    except Exception:
                        pass
                    if _recursos_tienen_imagen(subrec, profundidad + 1):
                        return True
            except Exception:
                pass
    return False


def _pagina_tiene_imagen(page) -> bool:
    try:
        recursos = page.get('/Resources')
        if recursos is None:
            return False
        try:
            recursos = recursos.get_object()
        except Exception:
            pass
        return _recursos_tienen_imagen(recursos)
    except Exception:
        return False


_RE_BOILERPLATE = re.compile(
    r'(?:LABORATORIO\s+DE\s+DIAGNOSTICO|ANIMED\s+LTDA|NUMERO\s+DE\s+REGISTRO\s+ICA|'
    r'DIRECCION\s+CALLE|MAIL\s*:|TELEFONO|PAGINA\s+\d+\s+DE\s+\d+|ANDXP\d*|'
    r'ATP\s+LABORATORIO|CARRERA\s+20|TEL\s*:|RESULTADOS@|COMERCIAL@|INSTAGRAM|'
    r'CALLE\s+5B|WWW\.|FIN\s+DEL\s+INFORME|DIRECTOR\s+TECNICO|APROBADO\s+POR|'
    r'^\s*ANALISTA\s*$|REGISTRO\s+ICA|LABORATORIO\s+(?:REGISTRADO|CERTIFICADO)|'
    r'ESTE\s+RESULTADO\s+ES\s+VALIDO|LAS\s+MUESTRAS\s+HAN\s+SIDO|'
    r'DECLARACION\s*:|INFORME\s+DE\s+RESULTADOS\s*$)'
)


def _texto_util_pagina(paginas: list[str], indice: int) -> int:
    """Caracteres alfanuméricos propios de una página, sin cabeceras repetidas."""
    lineas_pagina = [l.strip() for l in paginas[indice].splitlines() if l.strip()]
    if not lineas_pagina:
        return 0
    if len(paginas) > 1:
        from collections import Counter
        conteo: Counter = Counter()
        for pagina in paginas:
            for linea in {l.strip() for l in pagina.splitlines() if l.strip()}:
                conteo[linea] += 1
        propias = [l for l in lineas_pagina if conteo[l] < 2]
    else:
        propias = lineas_pagina
    utiles = [l for l in propias if not _RE_BOILERPLATE.search(l)]
    return sum(1 for c in ' '.join(utiles) if c.isalnum())


def _extraer_con_pypdf(contenido: bytes) -> dict[str, Any] | None:
    """Extrae páginas con pypdf; devuelve None si la librería no está o falla."""
    modulo = _pypdf
    if modulo is None:
        return None
    try:
        lector = modulo.PdfReader(io.BytesIO(bytes(contenido)))
        paginas_obj = list(lector.pages)
    except Exception:
        return None
    if not paginas_obj:
        return None
    paginas: list[str] = []
    imagenes: list[bool] = []
    for page in paginas_obj:
        plain_n = ''
        try:
            plain_n = _normalizar_texto_pdf(page.extract_text() or '')
        except Exception:
            plain_n = ''
        layout_n = ''
        if (not plain_n) or _requiere_evaluar_layout(plain_n, _puntuar_texto_pagina(plain_n)):
            try:
                layout_n = _normalizar_texto_pdf(
                    page.extract_text(extraction_mode='layout') or ''
                )
            except Exception:
                layout_n = ''
        paginas.append(_elegir_texto_pagina_norm(plain_n, layout_n))
        imagenes.append(_pagina_tiene_imagen(page))
    paginas_imagen = [
        i + 1 for i in range(len(paginas))
        if imagenes[i] and _texto_util_pagina(paginas, i) < 40
    ]
    advertencias: list[str] = []
    if paginas_imagen:
        advertencias.append(AVISO_PAGINA_IMAGEN)
    return {
        'paginas': paginas,
        'advertencias': advertencias,
        'paginas_imagen': paginas_imagen,
        'motor': 'pypdf',
    }


def _leer_documento_pdf(contenido: bytes) -> dict[str, Any]:
    """Obtiene páginas normalizadas y avisos; usa respaldo legado si hace falta."""
    if not contenido or not isinstance(contenido, (bytes, bytearray)):
        return {'texto': '', 'paginas': [], 'advertencias': [], 'motor': 'none'}
    resultado = _extraer_con_pypdf(bytes(contenido))
    if resultado is not None and (
        any(p.strip() for p in resultado['paginas']) or resultado['paginas_imagen']
    ):
        resultado['texto'] = '\n\f\n'.join(resultado['paginas'])
        return resultado
    texto_legado = _extraer_texto_streams(bytes(contenido))
    paginas = [
        _normalizar_texto_pdf(p)
        for p in re.split(r'\n?\f\n?', texto_legado)
        if p.strip()
    ]
    return {
        'texto': '\n\f\n'.join(paginas),
        'paginas': paginas,
        'advertencias': [],
        'paginas_imagen': [],
        'motor': 'streams',
    }


def extraer_texto_pdf(contenido: bytes) -> str:
    """Devuelve el texto extraíble de un PDF; cadena vacía si es escaneado."""
    return _leer_documento_pdf(contenido)['texto']


# ---------------------------------------------------------------------------
# Utilidades de fechas, números y enfermedades
# ---------------------------------------------------------------------------
_DATE_TOKEN = r'(\d{4}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{1,2}|\d{1,2}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{4}|\d{1,2}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{2})'


def _limpiar_numero(token) -> str:
    return str(token or '').replace(' ', '').replace(',', '.')


def _decimal(token) -> float | None:
    texto = _limpiar_numero(token)
    if not texto:
        return None
    if ',' in str(token or '') and '.' in str(token or ''):
        crudo = str(token or '').replace(' ', '')
        if crudo.rfind(',') > crudo.rfind('.'):
            texto = crudo.replace('.', '').replace(',', '.')
        else:
            texto = crudo.replace(',', '')
    if not re.match(r'^\d+(?:\.\d+)?$', texto):
        return None
    try:
        valor = float(Decimal(texto))
    except (InvalidOperation, ValueError):
        return None
    return valor if valor == valor and abs(valor) != float('inf') else None


def _decimal_colombiano(token) -> float | None:
    """Número de reportes ATP: punto como miles y coma decimal (10.289)."""
    crudo = str(token or '').replace(' ', '').strip()
    if not crudo:
        return None
    if ',' in crudo:
        crudo = crudo.replace('.', '').replace(',', '.')
    elif re.match(r'^\d{1,3}(?:\.\d{3})+$', crudo):
        crudo = crudo.replace('.', '')
    return _decimal(crudo)


def _numero_texto(valor) -> str | None:
    if valor is None:
        return None
    numero = float(valor)
    if numero.is_integer():
        return str(int(numero))
    return str(numero).rstrip('0').rstrip('.')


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
        m = re.search(patron, texto, re.I | re.M)
        if not m:
            continue
        valor = _fecha_iso(m.group(1))
        if valor:
            return valor
    return None


_ALIAS_ENFERMEDADES = (
    ('AMPV', (
        r'\bEL\s*APV\b', r'\bAPV\b', r'\bAMPV\b', r'\bEL\s*AMPV\b',
        r'PNEUMOVIRUS', r'PNEMOVIRUS', r'METANEUMOVIRUS', r'METAPNEUMOVIRUS',
        r'AVIAN\s+METAPNEUMOVIRUS',
    )),
    ('NDV', (
        r'\bEL\s*NDV\b', r'\bNDV\b', r'NEWCASTLE', r'NEW\s*CASTLE',
        r'ENFERMEDAD\s+DE\s+NEWCASTLE', r'HNC\b',
    )),
    ('IBV', (
        r'\bEL\s*IBV\b', r'\bIBV\b', r'BRONQUITIS', r'BRONCHITIS',
        r'INFECCIOSA\s+AVIAR',
    )),
    ('ILT', (
        r'\bEL\s*ILT\b', r'\bILT\b', r'LARINGOTRAQUEITIS',
        r'LARYNGOTRACHEITIS',
    )),
    ('IBD', (
        r'\bEL\s*IBD\b', r'\bIBD\b', r'GUMBORO', r'INFECCIOSA\s+DE\s+LA\s+BOLSA',
        r'INFECTIOUS\s+BURSAL',
    )),
    ('MG', (
        r'\bEL\s*MG\b', r'\bMG\b', r'GALLISEPTICUM',
        r'MICOPLASMA\s+GALLISEPTICUM', r'MYCOPLASMA\s+GALLISEPTICUM',
    )),
    ('MS', (
        r'\bEL\s*MS\b', r'\bMS\b', r'SYNOVIAE', r'SINOVIE',
        r'MICOPLASMA\s+SYNOVIAE', r'MYCOPLASMA\s+SYNOVIAE',
    )),
)


def _canonical_enfermedad(texto: str) -> str | None:
    valor = _normalizar_texto_pdf(texto)
    if not valor:
        return None
    for codigo, patrones in _ALIAS_ENFERMEDADES:
        if any(re.search(p, valor) for p in patrones):
            return codigo
    return None


def _enfermedades_en_texto(texto: str) -> list[str]:
    valor = _normalizar_texto_pdf(texto)
    encontradas: list[str] = []
    for codigo, patrones in _ALIAS_ENFERMEDADES:
        if any(re.search(p, valor) for p in patrones):
            if codigo not in encontradas:
                encontradas.append(codigo)
    return encontradas


# ---------------------------------------------------------------------------
# Parser SERVET
# ---------------------------------------------------------------------------
def _total_muestras_servet(plano: str) -> int | None:
    for patron in (
        r'\bN\s*MUESTRAS\s*:\s*(\d{1,4})\b',
        r'\bRECUENTO\s*:?\s*(\d{1,4})\b',
    ):
        m = re.search(patron, plano)
        if m:
            valor = int(m.group(1))
            if valor > 0:
                return valor
    m = re.search(r'NEG\s*/\s*DUD\s*/\s*POS\s*:\s*(\d+)\s*/\s*(\d+)\s*/\s*(\d+)', plano)
    if m:
        total = sum(int(x) for x in m.groups())
        if total > 0:
            return total
    return None


def _parsear_histograma_servet(
    paginas: list[str],
    plano: str,
    advertencias: list[str],
) -> tuple[list[int] | None, dict[str, int]]:
    """Histograma g0..g18 y conteo neg/dud/pos de filas SERVET."""
    lineas: list[str] = []
    for pagina in paginas or [plano]:
        for cruda in pagina.splitlines():
            l = cruda.strip()
            if not l:
                continue
            if (
                re.fullmatch(r'[\[\(]?(?:NEG|POS|DUD)[\]\)]?', l)
                and lineas
                and re.match(r'^\d{1,2}\s+[A-H]\d{1,2}\s', lineas[-1])
            ):
                lineas[-1] = lineas[-1] + ' ' + l
            else:
                lineas.append(l)

    fila_re = re.compile(r'^\s*(\d{1,2})\s+([A-H]\d{1,2})\s+(.+)$')
    resultado_re = re.compile(r'[\[\(]?(NEG|POS|DUD)[\]\)]?')
    conteo_g = [0] * 19
    con_grupo = 0
    filas_sin_grupo = 0
    resultados_filas = {'NEG': 0, 'POS': 0, 'DUD': 0}
    for linea in lineas:
        m = fila_re.match(linea)
        if not m:
            continue
        tokens = m.group(3).split()
        if len(tokens) < 3:
            continue
        resultado = resultado_re.fullmatch(tokens[-1])
        if resultado:
            res = resultado.group(1)
            resultados_filas[res] += 1
            previo = tokens[-2]
            if re.fullmatch(r'\d{1,2}', previo) and 0 <= int(previo) <= 18:
                conteo_g[int(previo)] += 1
                con_grupo += 1
            else:
                filas_sin_grupo += 1
            continue
        # Algunas extracciones pierden la columna Resultado de una fila,
        # pero conservan el grupo al final (fila ... títulos grupo).
        if (
            len(tokens) >= 4
            and re.fullmatch(r'\d{1,2}', tokens[-1])
            and 0 <= int(tokens[-1]) <= 18
            and re.match(r'^\d+(?:[.,]\d+)?$', tokens[-2])
        ):
            conteo_g[int(tokens[-1])] += 1
            con_grupo += 1

    total_reportado = _total_muestras_servet(plano)
    histograma: list[int] | None = None
    if con_grupo >= 2:
        histograma = conteo_g
    elif filas_sin_grupo >= 2:
        # Formato viejo: bloque de números "Grupo" antes de la tabla de muestras.
        for indice, linea in enumerate(lineas):
            if re.fullmatch(r'GRUPOS?(?:\s+DE\s+TITULOS)?', linea):
                valores: list[int] = []
                for siguiente in lineas[indice + 1:]:
                    if re.fullmatch(r'\d{1,2}', siguiente):
                        valor = int(siguiente)
                        if 0 <= valor <= 18:
                            valores.append(valor)
                            continue
                    break
                if len(valores) >= 2:
                    candidato = [0] * 19
                    for valor in valores:
                        candidato[valor] += 1
                    if total_reportado is None or len(valores) == total_reportado:
                        histograma = candidato
                    break
    if histograma is not None and total_reportado is not None:
        if sum(histograma) != total_reportado:
            histograma = None
            if AVISO_HISTOGRAMA_NO_CUADRA not in advertencias:
                advertencias.append(AVISO_HISTOGRAMA_NO_CUADRA)
    if histograma is None and total_reportado is not None and filas_sin_grupo >= 2:
        # pudo haberse detectado bloque de grupos con conteo distinto
        if AVISO_HISTOGRAMA_NO_CUADRA not in advertencias and any(
            re.fullmatch(r'GRUPOS?(?:\s+DE\s+TITULOS)?', l) for l in lineas
        ):
            advertencias.append(AVISO_HISTOGRAMA_NO_CUADRA)
    return histograma, resultados_filas


def _parsear_servet(
    texto: str,
    paginas: list[str] | None = None,
    advertencias: list[str] | None = None,
) -> dict[str, Any]:
    texto_norm = _normalizar_texto_pdf(texto)
    if not texto_norm.strip():
        return {}
    avisos = advertencias if advertencias is not None else []
    paginas_norm = paginas or [texto_norm]
    plano = texto_norm
    salida: dict[str, Any] = {}

    m = re.search(r'HISTORIA\s*:\s*([A-Z0-9][A-Z0-9._/-]{0,79})', plano, re.I)
    if m:
        salida['codigo_historia'] = m.group(1).strip()

    m = re.search(r'EDAD\s*:\s*(\d{1,3})\s*SEMANAS?', plano)
    if m:
        semana = int(m.group(1))
        if 1 <= semana <= 120:
            salida['semana'] = semana

    m = re.search(
        r'GRANJA\s*:\s*([^\n]+?)(?=\s+(?:HISTORIA|PROPIETARIO|FECHA|TECNICO|'
        r'PRUEBA|LOTE|EDAD|SEXO|EXPLOTACION|METODO|IDENTIFICACION)\s*:|\n|$)',
        plano,
    )
    if m:
        salida['granja_sede_texto'] = m.group(1).strip()

    lote_texto = _extraer_lote_texto(plano)
    if lote_texto:
        salida['lote_texto'] = lote_texto

    # Enfermedad: código de Identificacion Reporte o nombre único en el título.
    enfermedad = None
    m = re.search(r'IDENTIFICACION\s+REPORTE\s*:\s*EL\s*([A-Z0-9]{2,6})\b', plano)
    if m:
        enfermedad = _canonical_enfermedad(m.group(1))
    if not enfermedad:
        m = re.search(r'TEST\s*:\s*([A-Z0-9]{2,8})\s+LOTE\s*:', plano)
        if m:
            enfermedad = _canonical_enfermedad(m.group(1))
    if not enfermedad:
        detectadas = _enfermedades_en_texto(plano)
        if len(detectadas) == 1:
            enfermedad = detectadas[0]
    if enfermedad:
        salida['enfermedad_texto'] = enfermedad

    kit = None
    m = re.search(
        r'RESULTADO\s+EMITIDO\s+CON\s+KIT\s+(?:DE\s+)?'
        r'([A-Z0-9][A-Z0-9. ]{0,30}?)\.?[ \t]*(?:\n|$)',
        plano,
    )
    if m:
        kit = m.group(1).strip().rstrip('.')
    if not kit:
        m = re.search(
            r'EL\s+KIT\s+USADO[^\n]*?\bES\s+([A-Z0-9][A-Z0-9. ]{0,30}?)\.?[ \t]*(?:\n|$)',
            plano,
        )
        if m:
            kit = m.group(1).strip().rstrip('.')
    if kit:
        salida['kit_texto'] = kit

    m = re.search(r'IDENTIFICACION\s+REPORTE\s*:\s*([^\n]+)', plano)
    if m:
        salida['id_reporte_laboratorio'] = m.group(1).strip()

    m = re.search(
        r'\b(?:TEST|MS)\b[^\n]*?\bLOTE[ \t]*:[ \t]*([A-Z0-9][A-Z0-9 .-]{1,30}?)(?:[ \t]*\n|$)',
        plano,
    )
    if m:
        lote_kit = m.group(1).strip().rstrip('.')
        if lote_kit and not lote_kit.startswith('PAGINA '):
            salida['lote_kit'] = lote_kit

    # Fechas: distinguir toma/sangrado de ingreso, análisis y emisión.
    fecha_toma = _buscar_fecha(plano, [
        r'FECHA\s+TOMA\s+DE\s+MUESTRA\s*:\s*' + _DATE_TOKEN,
    ])
    if not fecha_toma:
        prefijo = paginas_norm[0] if paginas_norm else plano
        placeholder = bool(re.search(
            r'FECHA\s+TOMA\s+DE\s+MUESTRA\s*:\s*(?:EL[A-Z0-9]{1,4}\s+)?'
            r'(?:DDMM|ELXX|EL[A-Z]{2,4})', prefijo,
        ))
        if placeholder and len(paginas_norm) > 1:
            for pagina in paginas_norm[1:3]:
                fecha_toma = _buscar_fecha(pagina, [
                    r'FECHA\s+TOMA\s+DE\s+MUESTRA\s*:\s*' + _DATE_TOKEN,
                    r'FECHA\s+SANGRADO\s*:?\s*' + _DATE_TOKEN,
                ])
                if fecha_toma:
                    break
    if not fecha_toma:
        fecha_toma = _buscar_fecha(plano, [
            r'FECHA\s+SANGRADO\s*:\s*' + _DATE_TOKEN,
            r'FECHA\s+SANGRADO\s*:?\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})',
            r'(?m)^\s*FECHA\s*:\s*' + _DATE_TOKEN,
        ])
    if fecha_toma:
        salida['fecha'] = fecha_toma
    fecha_ingreso = _buscar_fecha(plano, [
        r'FECHA\s+(?:DE\s+)?INGRESO\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_ingreso:
        salida['fecha_ingreso_lab'] = fecha_ingreso
    fecha_analisis = _buscar_fecha(plano, [
        r'FECHA\s+DE\s+ANALISIS\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_analisis:
        salida['fecha_analisis_lab'] = fecha_analisis
    fecha_emision = _buscar_fecha(plano, [
        r'EMISION\s+DE\s+RESULTADO\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_emision:
        salida['fecha_emision_lab'] = fecha_emision

    # Métricas: formato nuevo (Título ...) y formato viejo (MediaG, % CV, Mín, Máx).
    media_g = None
    m = re.search(r'TITULO\s+MEDIA\s+GMT\s*:?\s*([\d.,]+)', plano)
    if m:
        media_g = _decimal(m.group(1))
    if media_g is None:
        m = re.search(r'(?m)^\s*MEDIAG\s*:?\s*([\d.,]+)\s*$', plano)
        if m:
            media_g = _decimal(m.group(1))
    if media_g is not None and media_g >= 0:
        salida['media_g'] = media_g

    cv = None
    m = re.search(r'%\s*CV\s*:?\s*([\d.,]+)', plano)
    if m:
        cv = _decimal(m.group(1))
    if cv is not None and cv >= 0:
        salida['cv_pct'] = cv

    minimo = maximo = None
    m = re.search(
        r'TITULO\s+MIN\s*\.?\s*-\s*MAX\s*\.?\s*:\s*([\d.,]+)\s*-\s*([\d.,]+)',
        plano,
    )
    if m:
        minimo = _decimal(m.group(1))
        maximo = _decimal(m.group(2))
    if minimo is None:
        m = re.search(r'(?m)^\s*MIN\s*:?\s*([\d.,]+)\s*$', plano)
        if m:
            minimo = _decimal(m.group(1))
    if maximo is None:
        m = re.search(r'(?m)^\s*MAX\s*:?\s*([\d.,]+)\s*$', plano)
        if m:
            maximo = _decimal(m.group(1))
    if minimo is not None and minimo >= 0:
        salida['minimo'] = minimo
    if maximo is not None and maximo >= 0:
        salida['maximo'] = maximo

    m = re.search(r'TITULO\s+MEDIO\s*:?\s*([\d.,]+)', plano)
    if m:
        valor = _decimal(m.group(1))
        if valor is not None and valor >= 0:
            salida['media_aritmetica'] = valor
    else:
        m = re.search(r'(?m)^\s*MEDIA\s*:?\s*([\d.,]+)\s*$', plano)
        if m:
            valor = _decimal(m.group(1))
            if valor is not None and valor >= 0:
                salida['media_aritmetica'] = valor

    m = re.search(r'(?m)^\s*SD\s*:?\s*([\d.,]+)(?:\s+([\d.,]+))?', plano)
    if m:
        valores_sd = [v for v in m.groups() if v is not None]
        elegido = None
        if len(valores_sd) >= 2:
            segundo = _decimal(valores_sd[1])
            primero = _decimal(valores_sd[0])
            if segundo is not None and segundo > 0 and (primero is None or segundo > primero):
                elegido = segundo
            else:
                elegido = primero
        else:
            elegido = _decimal(valores_sd[0])
        if elegido is not None and elegido >= 0:
            salida['desviacion_estandar'] = elegido

    m = re.search(r'CUT+OFF\b[^\d]{0,140}?(\d+(?:[.,]\d+)?)', plano)
    if m:
        valor_cutoff = _decimal(m.group(1))
        if valor_cutoff is not None:
            salida['cutoff_sp'] = str(valor_cutoff) if not float(valor_cutoff).is_integer() else str(int(valor_cutoff))

    m = re.search(r'NEG\s*/\s*DUD\s*/\s*POS\s*:\s*(\d+)\s*/\s*(\d+)\s*/\s*(\d+)', plano)
    resultados_filas: dict[str, int] = {'NEG': 0, 'POS': 0, 'DUD': 0}
    if m:
        salida['muestras_negativas'] = int(m.group(1))
        salida['muestras_dudosas'] = int(m.group(2))
        salida['muestras_positivas'] = int(m.group(3))
    histograma, resultados_filas = _parsear_histograma_servet(paginas_norm, plano, avisos)
    if histograma is not None:
        for indice, cantidad in enumerate(histograma):
            salida[f'g{indice}'] = cantidad
        salida['_histograma_detectado'] = True
    if 'muestras_negativas' not in salida and sum(resultados_filas.values()) > 0:
        total_filas = sum(resultados_filas.values())
        total_reportado = _total_muestras_servet(plano)
        if total_reportado is None or total_filas == total_reportado:
            salida['muestras_negativas'] = resultados_filas['NEG']
            salida['muestras_dudosas'] = resultados_filas['DUD']
            salida['muestras_positivas'] = resultados_filas['POS']

    # Laboratorio: SERVET puede no mostrar el pie con www.servetlaboratorio.com.
    if (
        re.search(r'SERVETLABORATORIO|SERVET\b', plano)
        or re.search(r'IDENTIFICACION\s+REPORTE\s*:\s*EL', plano)
        or re.search(r'PRUEBA\s*:\s*ELISA\s+LOTE\s*:', plano)
    ):
        salida['laboratorio_texto'] = 'SERVET'
    return salida


def parsear_reporte_servet(texto: str, paginas=None, advertencias=None) -> dict[str, Any]:
    """Extrae campos crudos de un reporte SERVET (formato nuevo o viejo)."""
    return _parsear_servet(texto, paginas, advertencias)


# ---------------------------------------------------------------------------
# Parser ANIMED
# ---------------------------------------------------------------------------
_GRUPOS_ENFERMEDAD_ANIMED = (
    ('IBV', (r'BRONQUITIS\s+INFECCIOSA\s+AVIAR', r'BRONCHITIS', r'\bIBV\b')),
    ('ILT', (r'LARINGOTRAQUEITIS', r'LARYNGOTRACHEITIS', r'\bILT\b')),
    ('NDV', (r'NEWCASTLE', r'\bNDV\b')),
    ('MG', (r'MICOPLASMA\s+GALLISEPTICUM', r'MYCOPLASMA\s+GALLISEPTICUM', r'GALLISEPTICUM', r'\bMG\b')),
    ('MS', (r'MICOPLASMA\s+SYNOVIAE', r'MYCOPLASMA\s+SYNOVIAE', r'SYNOVIAE', r'SINOVIE', r'\bMS\b')),
    ('IBD', (r'GUMBORO', r'INFECCIOSA\s+DE\s+LA\s+BOLSA', r'\bIBD\b')),
    ('AMPV', (r'PNEUMOVIRUS', r'METANEUMOVIRUS', r'METAPNEUMOVIRUS', r'\bAMPV\b', r'\bAPV\b')),
)


def _enfermedades_animed(texto: str) -> list[str]:
    valor = _normalizar_texto_pdf(texto)
    encontradas: list[str] = []
    for codigo, patrones in _GRUPOS_ENFERMEDAD_ANIMED:
        if any(re.search(p, valor) for p in patrones):
            encontradas.append(codigo)
    return encontradas


def _parsear_animed(
    texto: str,
    advertencias: list[str] | None = None,
) -> dict[str, Any]:
    texto_norm = _normalizar_texto_pdf(texto)
    if not texto_norm.strip():
        return {}
    plano = texto_norm
    salida: dict[str, Any] = {}

    m = re.search(r'NO\.?\s*DE\s+RADICACION\s*:\s*([A-Z0-9][A-Z0-9._/-]{0,40})', plano)
    if m:
        codigo = m.group(1).strip()
        salida['codigo_historia'] = codigo
        salida['id_reporte_laboratorio'] = codigo

    m = re.search(r'EDAD\s*:\s*(\d{1,3})\s*-\s*\d+', plano)
    if m:
        semana = int(m.group(1))
        if 1 <= semana <= 120:
            salida['semana'] = semana

    lote_animed = _extraer_lote_texto(plano)
    if lote_animed:
        numeros_lote = normalizar_lote_numerico(lote_animed)
        m_galpon = re.search(r'\bGALP[OÓ]N\s*[:.]?\s*([A-Z0-9]{1,8})', plano)
        if len(numeros_lote) >= 2:
            salida['lote_texto'] = lote_animed
        elif numeros_lote and m_galpon:
            numeros_galpon = re.findall(r'\d+', m_galpon.group(1))
            if numeros_galpon:
                salida['lote_texto'] = f'{numeros_lote[0]}-{int(numeros_galpon[0])}'
            else:
                salida['lote_texto'] = numeros_lote[0]
        elif numeros_lote:
            salida['lote_texto'] = numeros_lote[0]

    m = re.search(
        r'GRANJA\s*:\s*([^\n]+?)(?=\s+(?:MUNICIPIO|LINEA\s+COMERCIAL|RAZA|LOTE|EDAD|FECHA|NO\.)\s*:|\n|$)',
        plano,
    )
    if m:
        salida['granja_sede_texto'] = m.group(1).strip()

    fecha_recepcion = _buscar_fecha(plano, [
        r'FECHA\s+DE\s+RECEPCION\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_recepcion:
        salida['fecha_ingreso_lab'] = fecha_recepcion
    fecha_analisis = _buscar_fecha(plano, [
        r'FECHA\s+DE\s+ANALISIS\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_analisis:
        salida['fecha_analisis_lab'] = fecha_analisis
    fecha_emision = _buscar_fecha(plano, [
        r'FECHA\s+DE\s+EMISION\s*:\s*' + _DATE_TOKEN,
    ])
    if fecha_emision:
        salida['fecha_emision_lab'] = fecha_emision

    enfermedades = _enfermedades_animed(plano)
    if len(enfermedades) == 1:
        salida['enfermedad_texto'] = enfermedades[0]

    if re.search(r'\bANIMED\b|LABORATORIO\s+ANIMED', plano):
        salida['laboratorio_texto'] = 'ANIMED'
    return salida


def parsear_reporte_animed(texto: str, advertencias=None) -> dict[str, Any]:
    """Extrae campos crudos de la carátula ANIMED y anexos con texto digital."""
    return _parsear_animed(texto, advertencias)


# ---------------------------------------------------------------------------
# Parser ATP
# ---------------------------------------------------------------------------
def _enfermedad_pagina_atp(pagina: str) -> str | None:
    valor = _normalizar_texto_pdf(pagina)
    detectadas = _enfermedades_en_texto(valor)
    if len(detectadas) == 1:
        return detectadas[0]
    # Página de reporte de casos: "SEMANAS-MG" / "SEMANAS-MS" / etc.
    for codigo in ('AMPV', 'NDV', 'IBV', 'ILT', 'IBD', 'MG', 'MS'):
        if re.search(r'\b' + codigo + r'\b', valor):
            if codigo in ('MG', 'MS') and re.search(r'SEMANAS\s*-\s*' + codigo + r'\b', valor):
                return codigo
    return None


def _metricas_pagina_atp(pagina: str) -> dict[str, Any]:
    salida: dict[str, Any] = {}
    metricas = (
        ('media_g', r'\bG\.?M\.?T\.?\s*:?\s*([\d.,]+)(?=\s|$)'),
        ('media_aritmetica', r'\bMEDIA\s*:?\s*([\d.,]+)(?=\s|$)'),
        ('cv_pct', r'%\s*CV\s*:?\s*([\d.,]+)'),
        ('minimo', r'\bMIN(?:IMO)?\s*:?\s*([\d.,]+)(?=\s|$)'),
        ('maximo', r'\bMAX(?:IMO)?\s*:?\s*([\d.,]+)(?=\s|$)'),
        ('desviacion_estandar', r'\bSD\s*:?\s*([\d.,]+)(?=\s|$)'),
    )
    for campo, patron in metricas:
        if not patron:
            continue
        m = re.search(patron, pagina)
        if not m:
            continue
        valor = _decimal_colombiano(m.group(1))
        if valor is not None and valor >= 0:
            salida[campo] = valor
    if 'media_g' not in salida:
        m = re.search(r'\bMEDIAG\s*:?\s*([\d.,]+)(?=\s|$)', pagina)
        if m:
            valor = _decimal_colombiano(m.group(1))
            if valor is not None and valor >= 0:
                salida['media_g'] = valor
    return salida


def _histograma_pagina_atp(
    pagina: str,
    advertencias: list[str],
) -> list[int] | None:
    conteo = [0] * 19
    filas = 0
    # Tablas de analizador ATP (layout): #  pocillo  DO  S/P  P  Titulo  Grupo
    patron_layout = re.compile(
        r'(?m)^\s*\d{1,2}\s+[A-H]\d{1,2}\s+[\d.,]+\s+[\d.,]+\s+[A-Z]\s+[\d.,]+\s+(\d{1,2})(?:[ \t]+.*)?$'
    )
    for m in patron_layout.finditer(pagina):
        grupo = int(m.group(1))
        if 0 <= grupo <= 18:
            conteo[grupo] += 1
            filas += 1
    if filas < 2:
        # Reporte de análisis de casos ATP: # pocillo OD S/P Titulo Grupo Resultado
        patron_reporte = re.compile(
            r'(?m)^\s*\d{1,2}\s+[A-H]\d{1,2}\s+[\d.,]+\s+[\d.,]+\s+[\d.,]+\s+(\d{1,2})\s+(?:NEG|POS|DUD)\b'
        )
        conteo = [0] * 19
        filas = 0
        for m in patron_reporte.finditer(pagina):
            grupo = int(m.group(1))
            if 0 <= grupo <= 18:
                conteo[grupo] += 1
                filas += 1
    if filas < 2:
        return None
    total = None
    m = re.search(r'\bN\s*[°ºO]?\.?\s*DE\s+MUESTRAS\s*:?\s*(\d{1,4})\b', pagina)
    if not m:
        m = re.search(r'\bRECUENTO\s*:?\s*(\d{1,4})\b', pagina)
    if not m:
        m = re.search(r'\bTOTAL\s+(\d{1,4})\s+[\d.,]+\s*%?', pagina)
    if m:
        total = int(m.group(1))
    if total is not None and total != sum(conteo):
        if AVISO_HISTOGRAMA_NO_CUADRA not in advertencias:
            advertencias.append(AVISO_HISTOGRAMA_NO_CUADRA)
        return None
    return conteo


def _conteos_pagina_atp(pagina: str, salida: dict[str, Any]) -> None:
    bloque = pagina
    marca = re.search(r'\bESTADISTICAS\b', pagina)
    if marca:
        bloque = pagina[marca.end():]
    m_pos = re.search(r'\bPOSITIVO\s+(\d{1,4})\b', bloque)
    m_neg = re.search(r'\bNEGATIVO\s+(\d{1,4})\b', bloque)
    if m_pos or m_neg:
        if m_pos:
            salida['muestras_positivas'] = int(m_pos.group(1))
        if m_neg:
            salida['muestras_negativas'] = int(m_neg.group(1))
        salida['muestras_dudosas'] = 0


def _parsear_atp(
    texto: str,
    paginas: list[str] | None = None,
    advertencias: list[str] | None = None,
) -> dict[str, Any]:
    texto_norm = _normalizar_texto_pdf(texto)
    if not texto_norm.strip():
        return {}
    avisos = advertencias if advertencias is not None else []
    paginas_norm = paginas or [texto_norm]
    plano = texto_norm
    salida: dict[str, Any] = {}

    m = re.search(
        r'N\s*[°ºO]?\.?\s*DE\s+REPORTE\s*:\s*([A-Z0-9][A-Z0-9._/-]{0,40})', plano,
    )
    if m:
        codigo = m.group(1).strip()
        salida['codigo_historia'] = codigo
        salida['id_reporte_laboratorio'] = codigo

    m = re.search(r'EDAD\s*:\s*(\d{1,3})\s*SEMANAS?', plano)
    if m:
        semana = int(m.group(1))
        if 1 <= semana <= 120:
            salida['semana'] = semana

    lote_atp = _extraer_lote_texto(plano)
    if lote_atp:
        numeros_lote = normalizar_lote_numerico(lote_atp)
        if len(numeros_lote) >= 2:
            salida['lote_texto'] = f'{numeros_lote[0]}-{numeros_lote[1]}'
        else:
            salida['lote_texto'] = numeros_lote[0] if numeros_lote else lote_atp

    m = re.search(r'DEPARTAMENTO/MUNICIPIO/VEREDA\s+([^\n]+)', plano)
    if m:
        partes = [p.strip() for p in m.group(1).split('/') if p.strip()]
        if partes:
            salida['granja_sede_texto'] = partes[-1]

    fecha_emision = _buscar_fecha(plano, [
        r'F\.?\s*EMISION\s*:?\s*' + _DATE_TOKEN,
    ])
    if fecha_emision:
        salida['fecha_emision_lab'] = fecha_emision
    fecha_analisis = _buscar_fecha(plano, [
        r'FECHA\s+FINALIZACION\s+(?:DE\s+)?ANALISIS\s*:?\s*' + _DATE_TOKEN,
        r'FECHA\s+INICIO\s+(?:DE\s+)?ANALISIS\s*:?\s*' + _DATE_TOKEN,
    ])
    if fecha_analisis:
        salida['fecha_analisis_lab'] = fecha_analisis

    if re.search(r'ATP\s+LABORATORIO|ATPLABORATORIO|@ATPLABORATORIO', plano):
        salida['laboratorio_texto'] = 'ATP'

    # Resultados por página: se usa el primer resultado con datos claros.
    candidatos: list[tuple[str, dict[str, Any], list[int] | None]] = []
    for pagina in paginas_norm[1:] if len(paginas_norm) > 1 else []:
        enfermedad = _enfermedad_pagina_atp(pagina)
        metricas = _metricas_pagina_atp(pagina)
        hist = _histograma_pagina_atp(pagina, avisos)
        if enfermedad and (metricas or hist):
            candidatos.append((enfermedad, metricas, hist))
    if not candidatos:
        # Respaldo cuando el PDF viene en un único bloque sin separador de página.
        enfermedad = _enfermedad_pagina_atp(plano)
        metricas = _metricas_pagina_atp(plano)
        hist = _histograma_pagina_atp(plano, avisos)
        if enfermedad and (metricas or hist):
            candidatos.append((enfermedad, metricas, hist))

    if candidatos:
        enfermedad_principal, metricas, hist = candidatos[0]
        salida['enfermedad_texto'] = enfermedad_principal
        for campo, valor in metricas.items():
            if campo not in salida:
                salida[campo] = valor
        if hist is not None:
            for indice, cantidad in enumerate(hist):
                salida[f'g{indice}'] = cantidad
            salida['_histograma_detectado'] = True
        _conteos_pagina_atp(paginas_norm[1] if len(paginas_norm) > 1 else plano, salida)
        enfermedades_distintas: list[str] = []
        for enf, _m, _h in candidatos:
            if enf not in enfermedades_distintas:
                enfermedades_distintas.append(enf)
        if len(enfermedades_distintas) > 1:
            avisos.append(
                'El reporte ATP contiene varios resultados de exámenes ('
                + ', '.join(enfermedades_distintas)
                + f'); se usaron los datos del primer resultado ({enfermedad_principal}). '
                'Verifica la enfermedad y las métricas antes de guardar.'
            )
    return salida


def parsear_reporte_atp(texto: str, paginas=None, advertencias=None) -> dict[str, Any]:
    """Extrae campos crudos de un reporte ATP con tablas y anexos."""
    return _parsear_atp(texto, paginas, advertencias)


# ---------------------------------------------------------------------------
# Detección de laboratorio y punto de entrada
# ---------------------------------------------------------------------------
def _detectar_laboratorio(texto: str) -> str | None:
    valor = _normalizar_texto_pdf(texto)
    if re.search(r'ATPLABORATORIO|ATP\s+LABORATORIO', valor):
        return 'ATP'
    if re.search(r'\bANIMED\b|LABORATORIO\s+ANIMED', valor):
        return 'ANIMED'
    if (
        re.search(r'SERVETLABORATORIO|\bSERVET\b', valor)
        or re.search(r'IDENTIFICACION\s+REPORTE\s*:\s*EL', valor)
        or re.search(r'PRUEBA\s*:\s*ELISA\s+LOTE\s*:', valor)
    ):
        return 'SERVET'
    return None


def parsear_reporte(
    texto: str,
    paginas: list[str] | None = None,
    advertencias: list[str] | None = None,
) -> dict[str, Any]:
    """Despacha al parser especializado según el laboratorio detectado."""
    texto_norm = _normalizar_texto_pdf(texto)
    if not texto_norm.strip():
        return {}
    paginas_norm = paginas or [p for p in texto_norm.split('\f')]
    lab = _detectar_laboratorio(texto_norm)
    avisos = list(advertencias or [])
    if lab == 'ATP':
        salida = _parsear_atp(texto_norm, paginas_norm, avisos)
    elif lab == 'ANIMED':
        salida = _parsear_animed(texto_norm, avisos)
    else:
        salida = _parsear_servet(texto_norm, paginas_norm, avisos)
    if avisos:
        salida['_advertencias'] = list(dict.fromkeys(avisos))
    return salida


def extraer_campos_pdf(contenido: bytes) -> dict[str, Any]:
    """Extrae campos crudos desde los bytes de un PDF (sin tocar disco)."""
    documento = _leer_documento_pdf(contenido)
    texto = documento.get('texto') or ''
    paginas = documento.get('paginas') or []
    advertencias = list(documento.get('advertencias') or [])
    if not texto.strip():
        return {'_advertencias': advertencias} if advertencias else {}
    campos = parsear_reporte(texto, paginas, advertencias)
    avisos_final = list(campos.pop('_advertencias', []) or [])
    for aviso in advertencias:
        if aviso not in avisos_final:
            avisos_final.append(aviso)
    if avisos_final:
        campos['_advertencias'] = avisos_final
    return campos
