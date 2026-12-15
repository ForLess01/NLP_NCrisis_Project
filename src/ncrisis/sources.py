"""On-demand public emergency sources.

Fixed HTTPS destinations, bounded responses, no proxy or redirects. A failed fetch
records the error and inserts nothing: there is no fallback or sample data.
Text is taken verbatim from source fields; coordinates and times reported by the
source are stored as source metadata, never presented as NLP extraction.
"""
import html
import io
import json
import os
import re
import socket
from datetime import datetime, timedelta, timezone
from urllib import error, parse, request
from .ingestion import MAX_TEXT, normalize

MAX_RESPONSE = 8 * 1024 * 1024
TIMEOUT = 20
USGS_URL = 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson'
GDACS_URL = 'https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventlist=EQ;TC;FL;VO;DR;WF&alertlevel=Green;Orange;Red'
RELIEFWEB_URL = 'https://api.reliefweb.int/v2/reports'
RELIEFWEB_LIMIT = 25
INDECI_LIMIT = 30
INDECI_UPLOADS = 'https://portal.indeci.gob.pe/wp-content/uploads/'
# Public WordPress media listing of the COEN-INDECI portal: newest complementary reports first.
INDECI_MEDIA_URL = 'https://portal.indeci.gob.pe/wp-json/wp/v2/media?' + parse.urlencode({
    'search': 'REPORTE-COMPLEMENTARIO', 'mime_type': 'application/pdf', 'per_page': INDECI_LIMIT,
    'orderby': 'date', 'order': 'desc', '_fields': 'id,date,modified,mime_type,source_url'})
MAX_PDF_PAGES = 40
PERU_TIME = timezone(timedelta(hours=-5))

CATALOG = {
    'usgs': {'label': 'USGS earthquakes', 'description': 'Magnitude 4.5+ earthquakes worldwide, past 7 days.',
             'homepage': 'https://earthquake.usgs.gov/earthquakes/feed/', 'license': 'Public domain (U.S. Geological Survey)'},
    'gdacs': {'label': 'GDACS alerts', 'description': 'Current earthquake, cyclone, flood, volcano, drought and wildfire alerts.',
              'homepage': 'https://www.gdacs.org/', 'license': 'GDACS terms of use (UN / European Commission)'},
    'reliefweb': {'label': 'ReliefWeb reports', 'description': f'Latest {RELIEFWEB_LIMIT} humanitarian reports in full text.',
                  'homepage': 'https://reliefweb.int/', 'license': 'Per-report source terms (UN OCHA ReliefWeb)'},
    'indeci': {'label': 'COEN-INDECI reports (Peru)', 'description': f'Latest {INDECI_LIMIT} complementary emergency reports in Spanish, read from their PDF.',
               'homepage': 'https://portal.indeci.gob.pe/', 'license': 'Public reports of the Peruvian State (INDECI)'},
}


class SourceError(RuntimeError):
    pass


def _read(req, timeout):
    class NoRedirect(request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise SourceError('redirect_refused')
    try:
        with request.build_opener(request.ProxyHandler({}), NoRedirect()).open(req, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except error.HTTPError as exc:
        raise SourceError(f'http_{exc.code}') from None
    except (TimeoutError, socket.timeout):
        raise SourceError('timeout') from None
    except error.URLError:
        raise SourceError('offline') from None
    if len(raw) > MAX_RESPONSE:
        raise SourceError('oversize_response')
    return raw


def http_bytes(url, timeout):
    req = request.Request(url, method='GET', headers={'Accept': 'application/pdf', 'User-Agent': 'NCrisis/2 (local research workbench)'})
    return _read(req, timeout)


def http_json(method, url, body, timeout):
    payload = json.dumps(body).encode() if body is not None else None
    req = request.Request(url, data=payload, method=method, headers={'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'NCrisis/2 (local research workbench)'})
    raw = _read(req, timeout)
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise SourceError('malformed_response') from None


def _point(feature):
    geometry = feature.get('geometry') or {}
    coordinates = geometry.get('coordinates')
    if geometry.get('type') == 'Point' and isinstance(coordinates, list) and len(coordinates) >= 2:
        return float(coordinates[1]), float(coordinates[0])
    return None, None


def _features(payload):
    features = payload.get('features') if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise SourceError('malformed_response')
    return features


def usgs_row(feature):
    props = feature['properties']
    lat, lon = _point(feature)
    return {
        'text': f"{props['title']} ({props.get('type') or 'event'})",
        'source_namespace': 'usgs', 'source_id': feature['id'], 'version': str(props.get('updated') or props['time']),
        'language': 'en', 'country': (props.get('place') or None) and props['place'][:100],
        'event_time': datetime.fromtimestamp(props['time'] / 1000, timezone.utc).isoformat(),
        'lat': lat, 'lon': lon,
        'metadata': {'source_url': props.get('url'), 'magnitude': props.get('mag'), 'tsunami': props.get('tsunami'),
                     'alert_level': props.get('alert'), 'source_fields': ['text', 'country', 'event_time', 'lat', 'lon']}}


def gdacs_row(feature):
    props = feature['properties']
    text = html.unescape(re.sub(r'<[^>]+>', '', props.get('htmldescription') or props.get('description') or '')).strip()
    url = props.get('url')
    if isinstance(url, dict):
        url = url.get('report')
    lat, lon = _point(feature)
    return {
        'text': text, 'source_namespace': 'gdacs', 'source_id': f"{props['eventtype']}-{props['eventid']}",
        'version': f"{props.get('episodeid', '')}:{props.get('datemodified', '')}", 'language': 'en',
        'country': (props.get('country') or None) and props['country'][:100],
        'event_time': props.get('fromdate') or None, 'lat': lat, 'lon': lon,
        'metadata': {'source_url': url if isinstance(url, str) else None, 'alert_level': props.get('alertlevel'),
                     'event_type': props.get('eventtype'), 'source_fields': ['text', 'country', 'event_time', 'lat', 'lon']}}


def reliefweb_items(payload):
    items = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise SourceError('malformed_response')
    return items


def reliefweb_row(item):
    fields = item['fields']
    text = f"{fields['title']}\n\n{fields.get('body') or ''}".strip()
    truncated = len(text) > MAX_TEXT
    languages = fields.get('language') or []
    country = (fields.get('primary_country') or {}).get('name')
    return {
        'text': text[:MAX_TEXT], 'source_namespace': 'reliefweb', 'source_id': str(item['id']),
        'version': (fields.get('date') or {}).get('changed') or (fields.get('date') or {}).get('created') or '1',
        'language': (languages[0].get('code') if languages else None) or 'unknown',
        'published_at': (fields.get('date') or {}).get('created'), 'country': country and country[:100],
        'metadata': {'source_url': fields.get('url'), 'publisher': [s.get('name') for s in fields.get('source') or []],
                     'truncated': truncated, 'source_fields': ['text', 'country', 'published_at']}}


def pdf_text(raw):
    """Text layer of a PDF, page by page. Scanned pages yield no text and are not OCRed."""
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(raw))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise SourceError('oversize_pdf')
        return '\n'.join(page.extract_text() or '' for page in reader.pages)
    except SourceError:
        raise
    except Exception:
        # pypdf signals malformed input with many exception types; none of them is recoverable here.
        raise SourceError('malformed_pdf') from None


_PAGE_FURNITURE = re.compile(r'^(Distribución:|Centro de Operaciones de Emergencia Nacional|Av\. El Sol|Tel\. |COEN\s*Per)', re.I)
_NUMBER = r'N\.?\s*[º°o]\s*'
_HEADER = re.compile(rf'REPORTE COMPLEMENTARIO {_NUMBER}(\d+)\s*-\s*(\d{{1,2}})/+(\d{{1,2}})/+(\d{{4}})\s*/\s*COEN\s*-\s*INDECI\s*/\s*(\d{{1,2}}):(\d{{2}})\s*HORAS', re.I)
_SEQUENCE = re.compile(rf'\s*\(Reporte {_NUMBER}(\d+)\)', re.I)
# Headings are recognized by the COEN's own section names, never by numbering alone:
# reports misnumber them, and narrative lines can start with "2." too.
_SECTION = re.compile(r'^\d(?:\.\d)?\.?\s+(HECHOS|UBICACI[ÓO]N|EVALUACI[ÓO]N|REPORTE DE DA[ÑN]OS|INFORMACI[ÓO]N CONTEXTUAL'
                      r'|ACCIONES|DESARROLLO DE ACCIONES|FUENTES?|ANEXOS?|CONTROL DE CAMBIOS)\b[^\n]*$', re.M | re.I)
_DATE = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})')
_TIME = re.compile(r'\s*(\d{1,2}):(\d{2})\s*horas', re.I)
_TITLE_PLACE = re.compile(r'DISTRITO (?:DEL? )?(.+?)\s*[-–—]\s*([A-ZÁÉÍÓÚÑ ]+)$')


def _section(text, name):
    """Body of the first heading whose name starts with `name`, up to the next heading."""
    found = list(_SECTION.finditer(text))
    for i, match in enumerate(found):
        if match.group(1).upper().startswith(name):
            return text[match.end():found[i + 1].start() if i + 1 < len(found) else len(text)]
    return ''


def _lines(block):
    return [line.strip() for line in block.splitlines() if line.strip()]


def _items(block):
    """Bulleted text with wrapped lines joined back to their bullet."""
    items = []
    for line in _lines(block):
        if line[0] in '•-' or not items:
            items.append(line)
        else:
            items[-1] += ' ' + line
    return '\n'.join(items)


def _location(title, block, damages):
    """Department and district from the title; province only from the report's own tables.

    The province is never read from the narrative, which later serves to measure extraction.
    """
    place = _TITLE_PLACE.search(title)
    if not place:
        return {'department': None, 'province': None, 'district': None}
    district, department = place.group(1).strip(), place.group(2).strip()
    province = None
    for line in _lines(block):
        # A location row reads DEPARTMENT PROVINCE DISTRICT [SECTOR]; the district is known from the title.
        if line.startswith(department + ' '):
            rest = line[len(department) + 1:]
            match = re.search(rf'(?<=\s){re.escape(district)}(?=\s|$)', rest)
            if match and rest[:match.start()].strip():
                province = rest[:match.start()].strip()
                break
    if province is None:
        # Word often glues the row's cells; the damage table lists "PROV. NAME" on its own line.
        named = {line[5:].strip() for line in _lines(damages) if line.startswith('PROV.')}
        province = named.pop() if len(named) == 1 else None
    return {'department': department, 'province': province, 'district': district}


def indeci_report(text):
    """Fields of one COEN-INDECI complementary report, from its PDF text.

    Only the narrative (title, description of the facts and contextual information) becomes
    document text; staff names, tables and page furniture are left out.
    """
    text = '\n'.join(line.strip() for line in text.splitlines() if not _PAGE_FURNITURE.match(line.strip()))
    header = _HEADER.search(text)
    sequence = header and _SEQUENCE.match(text, header.end())
    if not sequence:
        raise ValueError('Not a COEN-INDECI complementary report')
    number = header.group(1)
    day, month, year, hour, minute = (int(header.group(i)) for i in range(2, 7))
    rest = text[sequence.end():]
    title_end = re.search(r'^1\.\s*HECHOS', rest, re.M)
    if not title_end:
        raise ValueError('Report without a facts section')
    title = ' '.join(_lines(rest[:title_end.start()]))
    facts = _section(rest, 'HECHOS')
    for label in ('Fecha y hora de', 'la ocurrencia', 'Descripción'):
        facts = facts.replace(label, ' ')
    when = _DATE.search(facts)
    clock = when and _TIME.match(facts, when.end())
    start = clock.end() if clock else when.end() if when else 0
    description = ' '.join(' '.join(_lines(facts[start:])).split())
    if not title or not description:
        raise ValueError('Report without title or description')
    event_time = None
    if when:
        d, m, y = (int(v) for v in when.groups())
        h, mi = (int(v) for v in clock.groups()) if clock else (0, 0)
        event_time = datetime(y, m, d, h, mi, tzinfo=PERU_TIME).isoformat()
    context = _items(_section(rest, 'INFORMACI'))
    previous = [n for n in re.findall(rf'REPORTE COMPLEMENTARIO {_NUMBER}(\d+)', _section(rest, 'FUENTE'), re.I) if n != number]
    narrative = f'{title}\n\n{description}' + (f'\n\n{context}' if context else '')
    return {'number': number, 'sequence': int(sequence.group(1)), 'title': title, 'description': description,
            'context': context, 'previous': previous,
            'location': _location(title, _section(rest, 'UBICACI'), _section(rest, 'REPORTE DE DA')),
            'published_at': datetime(year, month, day, hour, minute, tzinfo=PERU_TIME).isoformat(),
            'event_time': event_time, 'text': narrative[:MAX_TEXT], 'truncated': len(narrative) > MAX_TEXT}


def _indeci_upload(url):
    """True only for a plain file under the portal's upload folder: no dot segments, query or fragment."""
    if not isinstance(url, str) or not url.startswith(INDECI_UPLOADS):
        return False
    parts = parse.urlsplit(url)
    segments = parse.unquote(parts.path).split('/')
    return not parts.query and not parts.fragment and '.' not in segments and '..' not in segments


def indeci_items(payload):
    if not isinstance(payload, list):
        raise SourceError('malformed_response')
    # Only PDFs on the portal's own upload folder are ever downloaded.
    return [item for item in payload if isinstance(item, dict) and item.get('mime_type') == 'application/pdf'
            and _indeci_upload(item.get('source_url')) and 'REPORTE-COMPLEMENTARIO' in item['source_url'].upper()]


class Sources:
    def __init__(self, store, transport=None, reliefweb_appname=..., binary_transport=None):
        self.store = store
        self.transport = transport or http_json
        self.binary_transport = binary_transport or http_bytes
        self.reliefweb_appname = os.getenv('NCRISIS_RELIEFWEB_APPNAME') if reliefweb_appname is ... else reliefweb_appname

    def list(self):
        syncs, totals = self.store.last_syncs()
        items = []
        for name, info in CATALOG.items():
            status = 'unconfigured' if name == 'reliefweb' and not self.reliefweb_appname else 'available'
            items.append({'name': name, **info, 'status': status, 'documents': totals.get(name, 0), 'last_sync': syncs.get(name)})
        return items

    def _fetch(self, name):
        if name == 'usgs':
            return _features(self.transport('GET', USGS_URL, None, TIMEOUT)), usgs_row
        if name == 'gdacs':
            return _features(self.transport('GET', GDACS_URL, None, TIMEOUT)), gdacs_row
        if name == 'indeci':
            return indeci_items(self.transport('GET', INDECI_MEDIA_URL, None, TIMEOUT)), self._indeci_row
        if not self.reliefweb_appname:
            raise SourceError('reliefweb_unconfigured')
        url = RELIEFWEB_URL + '?' + parse.urlencode({'appname': self.reliefweb_appname})
        body = {'limit': RELIEFWEB_LIMIT, 'sort': ['date.created:desc'],
                'fields': {'include': ['title', 'body', 'url', 'date.created', 'date.changed', 'primary_country.name', 'language.code', 'source.name']}}
        return reliefweb_items(self.transport('POST', url, body, TIMEOUT)), reliefweb_row

    def _indeci_row(self, item):
        url = item['source_url']
        report = indeci_report(pdf_text(self.binary_transport(url, TIMEOUT)))
        return {
            'text': report['text'], 'source_namespace': 'indeci', 'source_id': report['number'],
            'version': item.get('modified') or item.get('date') or '1', 'language': 'es', 'country': 'Perú',
            'event_time': report['event_time'], 'published_at': report['published_at'],
            'metadata': {'source_url': url, 'title': report['title'], 'sequence': report['sequence'],
                         'previous_reports': report['previous'], **report['location'], 'truncated': report['truncated'],
                         'source_fields': ['country', 'event_time', 'published_at', 'department', 'province', 'district']}}

    def sync(self, name):
        if name not in CATALOG:
            raise ValueError('Unknown source')
        try:
            items, to_row = self._fetch(name)
        except SourceError as exc:
            self.store.record_sync(name, 'failed', error=str(exc))
            raise
        ids, duplicates, rejected = [], 0, 0
        for item in items:
            try:
                identifier, status = self.store.add_document(normalize(to_row(item)))
            except (KeyError, TypeError, ValueError, AttributeError, IndexError, SourceError):
                # Malformed item, failed per-item download or conflicting source version: skipped and counted, never repaired.
                rejected += 1
                continue
            if status == 'inserted':
                ids.append(identifier)
            else:
                duplicates += 1
        status = 'success' if not rejected else 'failed' if rejected == len(items) else 'partial'
        self.store.record_sync(name, status, len(items), len(ids), duplicates, rejected,
                               error='Every item was rejected; the source format may have changed' if status == 'failed' else None)
        return {'source': name, 'status': status, 'fetched': len(items), 'inserted': len(ids),
                'duplicates': duplicates, 'rejected': rejected, 'document_ids': ids}
