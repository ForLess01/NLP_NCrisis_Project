"""Historical USGS and GDACS earthquake records for linking calibration, built with the production row builders.

USGS comes from the FDSN event query (same GeoJSON properties as the 4.5+ feed); GDACS from its event search, which
returns at most 100 events per request, so it is read in short windows and a full window is split, never truncated.
"""
import time
from datetime import date, timedelta
from urllib import parse

from .sources import TIMEOUT, SourceError, _features, gdacs_row, http_json, usgs_row

USGS_QUERY = 'https://earthquake.usgs.gov/fdsnws/event/1/query'
GDACS_SEARCH = 'https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH'
GDACS_PAGE = 100
WINDOW_DAYS = 3
RETRIES = 2  # transient failures only: a timeout or a 5xx answer


def _get(transport, url):
    for attempt in range(RETRIES + 1):
        try:
            return _features(transport('GET', url, None, TIMEOUT))
        except SourceError as exc:
            transient = str(exc) == 'timeout' or str(exc).startswith('http_5')
            if not transient or attempt == RETRIES:
                raise
            time.sleep(2 ** attempt)


FIELDS =('source_namespace', 'source_id', 'text', 'lat', 'lon', 'event_time')


def _month_end(day):
    following = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return following - timedelta(days=1)


def fetch_period(start, end, transport=http_json):
    """Return USGS (magnitude 4.5+) and GDACS earthquake documents with origin dates in [start, end]."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    documents = {}

    def keep(row):
        documents.setdefault((row['source_namespace'], row['source_id']), {k: row[k] for k in FIELDS})

    cursor = first
    while cursor <= last:
        stop = min(last, _month_end(cursor))
        query = parse.urlencode({'format': 'geojson', 'starttime': cursor.isoformat(),
                                 'endtime': (stop + timedelta(days=1)).isoformat(), 'minmagnitude': '4.5'})
        for feature in _get(transport, f'{USGS_QUERY}?{query}'):
            keep(usgs_row(feature))
        cursor = stop + timedelta(days=1)

    def gdacs(window_start, window_end):
        query = parse.urlencode({'eventlist': 'EQ', 'fromDate': window_start.isoformat(), 'toDate': window_end.isoformat(),
                                 'alertlevel': 'Green;Orange;Red'}, safe=';')
        features = _get(transport, f'{GDACS_SEARCH}?{query}')
        if len(features) < GDACS_PAGE:
            return features
        if window_start == window_end:
            raise SourceError('gdacs_window_truncated')
        middle = window_start + (window_end - window_start) // 2
        return gdacs(window_start, middle) + gdacs(middle + timedelta(days=1), window_end)

    cursor = first
    while cursor <= last:
        stop = min(last, cursor + timedelta(days=WINDOW_DAYS - 1))
        for feature in gdacs(cursor, stop):
            keep(gdacs_row(feature))
        cursor = stop + timedelta(days=1)
    return list(documents.values())
