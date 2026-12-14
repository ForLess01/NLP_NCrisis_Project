"""On-demand public emergency sources.

Fixed HTTPS destinations, bounded responses, no proxy or redirects. A failed fetch
records the error and inserts nothing: there is no fallback or sample data.
Text is taken verbatim from source fields; coordinates and times reported by the
source are stored as source metadata, never presented as NLP extraction.
"""
import html
import json
import os
import re
import socket
from datetime import datetime, timezone
from urllib import error, parse, request
from .ingestion import MAX_TEXT, normalize

MAX_RESPONSE = 8 * 1024 * 1024
TIMEOUT = 20
USGS_URL = 'https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson'
GDACS_URL = 'https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventlist=EQ;TC;FL;VO;DR;WF&alertlevel=Green;Orange;Red'
RELIEFWEB_URL = 'https://api.reliefweb.int/v2/reports'
RELIEFWEB_LIMIT = 25

CATALOG = {
    'usgs': {'label': 'USGS earthquakes', 'description': 'Magnitude 4.5+ earthquakes worldwide, past 7 days.',
             'homepage': 'https://earthquake.usgs.gov/earthquakes/feed/', 'license': 'Public domain (U.S. Geological Survey)'},
    'gdacs': {'label': 'GDACS alerts', 'description': 'Current earthquake, cyclone, flood, volcano, drought and wildfire alerts.',
              'homepage': 'https://www.gdacs.org/', 'license': 'GDACS terms of use (UN / European Commission)'},
    'reliefweb': {'label': 'ReliefWeb reports', 'description': f'Latest {RELIEFWEB_LIMIT} humanitarian reports in full text.',
                  'homepage': 'https://reliefweb.int/', 'license': 'Per-report source terms (UN OCHA ReliefWeb)'},
}


class SourceError(RuntimeError):
    pass


def http_json(method, url, body, timeout):
    payload = json.dumps(body).encode() if body is not None else None
    req = request.Request(url, data=payload, method=method, headers={'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'NCrisis/2 (local research workbench)'})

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


class Sources:
    def __init__(self, store, transport=None, reliefweb_appname=...):
        self.store = store
        self.transport = transport or http_json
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
        if not self.reliefweb_appname:
            raise SourceError('reliefweb_unconfigured')
        url = RELIEFWEB_URL + '?' + parse.urlencode({'appname': self.reliefweb_appname})
        body = {'limit': RELIEFWEB_LIMIT, 'sort': ['date.created:desc'],
                'fields': {'include': ['title', 'body', 'url', 'date.created', 'date.changed', 'primary_country.name', 'language.code', 'source.name']}}
        return reliefweb_items(self.transport('POST', url, body, TIMEOUT)), reliefweb_row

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
            except (KeyError, TypeError, ValueError, AttributeError, IndexError):
                # Malformed item or conflicting source version: skipped and counted, never repaired.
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
