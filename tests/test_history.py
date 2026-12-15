from urllib import parse

import pytest

from ncrisis.history import fetch_period
from ncrisis.sources import SourceError, gdacs_row, usgs_row


def usgs_feature(i, day):
    return {'id': f'us{i}', 'geometry': {'type': 'Point', 'coordinates': [146.1, 19.67, 10]},
            'properties': {'title': f'M 4.6 - {i} km N of Saipan, Northern Mariana Islands', 'type': 'earthquake',
                           'time': 1790000000000 + day*86400000, 'updated': 1790000000000, 'place': 'Saipan', 'mag': 4.6}}


def gdacs_feature(i, day):
    return {'geometry': {'type': 'Point', 'coordinates': [146.1, 19.67]},
            'properties': {'eventtype': 'EQ', 'eventid': i, 'episodeid': 1, 'datemodified': 'x',
                           'fromdate': f'2026-09-{day:02d}T00:00:00', 'country': 'Northern Mariana Islands',
                           'htmldescription': f'Green M 4.6 Earthquake in Northern Mariana Islands at: {day} Sep 2026.'}}


class Transport:
    def __init__(self, gdacs_counts=None):
        self.urls, self.gdacs_counts = [], gdacs_counts or {}

    def __call__(self, method, url, body, timeout):
        self.urls.append(url)
        query = dict(parse.parse_qsl(parse.urlsplit(url).query))
        if url.startswith('https://earthquake.usgs.gov/fdsnws/event/1/query?'):
            return {'features': [usgs_feature(1, 1), usgs_feature(2, 2)]}
        assert url.startswith('https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?')
        assert query['eventlist'] == 'EQ'
        count = self.gdacs_counts.get((query['fromDate'], query['toDate']), 1)
        start = int(query['fromDate'][-2:])
        return {'features': [gdacs_feature(1000 + start*1000 + n, start) for n in range(count)] + [gdacs_feature(7, 1)]}


def test_documents_use_the_production_row_builders():
    transport = Transport()
    docs = fetch_period('2026-09-01', '2026-09-03', transport)
    usgs = [d for d in docs if d['source_namespace'] == 'usgs']
    assert [d['text'] for d in usgs] == [usgs_row(usgs_feature(1, 1))['text'], usgs_row(usgs_feature(2, 2))['text']]
    gdacs = next(d for d in docs if d['source_id'] == 'EQ-7')
    assert gdacs['text'] == gdacs_row(gdacs_feature(7, 1))['text'] and gdacs['event_time'] == '2026-09-01T00:00:00'
    assert set(docs[0]) == {'source_namespace', 'source_id', 'text', 'lat', 'lon', 'event_time'}


def test_gdacs_is_queried_in_windows_and_duplicates_are_dropped():
    transport = Transport()
    docs = fetch_period('2026-09-01', '2026-09-07', transport)
    windows = [dict(parse.parse_qsl(parse.urlsplit(u).query)) for u in transport.urls if 'gdacs' in u]
    assert [(w['fromDate'], w['toDate']) for w in windows] == [('2026-09-01', '2026-09-03'), ('2026-09-04', '2026-09-06'), ('2026-09-07', '2026-09-07')]
    assert sum(d['source_id'] == 'EQ-7' for d in docs) == 1


def test_a_truncated_gdacs_window_is_split_and_a_full_day_is_refused():
    transport = Transport({('2026-09-01', '2026-09-03'): 100})
    fetch_period('2026-09-01', '2026-09-03', transport)
    windows = [dict(parse.parse_qsl(parse.urlsplit(u).query)) for u in transport.urls if 'gdacs' in u]
    assert [(w['fromDate'], w['toDate']) for w in windows][1:] == [('2026-09-01', '2026-09-02'), ('2026-09-03', '2026-09-03')]
    with pytest.raises(SourceError, match='gdacs_window_truncated'):
        fetch_period('2026-09-01', '2026-09-01', Transport({('2026-09-01', '2026-09-01'): 100}))


def test_transient_failures_are_retried_a_bounded_number_of_times(monkeypatch):
    monkeypatch.setattr('ncrisis.history.time.sleep', lambda seconds: None)
    inner, failures = Transport(), {'left': 2}
    def flaky(method, url, body, timeout):
        if 'gdacs' in url and failures['left']:
            failures['left'] -= 1
            raise SourceError('timeout')
        return inner(method, url, body, timeout)
    assert fetch_period('2026-09-01', '2026-09-01', flaky)
    failures['left'] = 3
    with pytest.raises(SourceError, match='timeout'):
        fetch_period('2026-09-01', '2026-09-01', flaky)


def test_client_errors_are_not_retried():
    calls = []
    def refused(method, url, body, timeout):
        calls.append(url)
        raise SourceError('http_404')
    with pytest.raises(SourceError, match='http_404'):
        fetch_period('2026-09-01', '2026-09-01', refused)
    assert len(calls) == 1
