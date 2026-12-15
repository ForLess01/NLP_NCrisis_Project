"""Public source connectors: parsing, idempotent sync, explicit failure, no fallback data.

Payload shapes mirror live USGS/GDACS responses captured on 2026-12-14.
"""
import pytest
from ncrisis.api import create_app
from ncrisis.providers import Providers
from ncrisis.sources import SourceError, Sources
from ncrisis.store import Store
from test_asgi import invoke

USGS = {'type': 'FeatureCollection', 'features': [{
    'type': 'Feature', 'id': 'us7000u64m',
    'properties': {'mag': 4.6, 'place': 'Mariana Islands region', 'time': 1797265251525, 'updated': 1797267046040,
                   'url': 'https://earthquake.usgs.gov/earthquakes/eventpage/us7000u64m', 'type': 'earthquake',
                   'title': 'M 4.6 - Mariana Islands region', 'tsunami': 0, 'alert': None},
    'geometry': {'type': 'Point', 'coordinates': [146.1037, 19.6776, 62.416]}}]}

GDACS = {'type': 'FeatureCollection', 'features': [{
    'type': 'Feature',
    'properties': {'eventtype': 'FL', 'eventid': '1102983', 'episodeid': '7', 'name': 'Flood in Peru',
                   'htmldescription': '<b>Orange</b> flood alert in Peru at: 14 Dec 2026 16:20:51.',
                   'alertlevel': 'Orange', 'country': 'Peru', 'fromdate': '2026-12-10T00:00:00',
                   'datemodified': '2026-12-14T17:01:04',
                   'url': {'report': 'https://www.gdacs.org/report.aspx?eventtype=FL&eventid=1102983'}},
    'geometry': {'type': 'Point', 'coordinates': [-75.0, -9.2]}}]}

RELIEFWEB = {'totalCount': 1, 'count': 1, 'data': [{'id': 4100, 'fields': {
    'title': 'Peru: Floods in Puno - Situation report',
    'body': 'Heavy rain caused flooding in Puno. 120 families need shelter.',
    'url': 'https://reliefweb.int/report/peru/4100', 'date': {'created': '2026-12-13T10:00:00+00:00'},
    'primary_country': {'name': 'Peru'}, 'language': [{'code': 'en'}], 'source': [{'name': 'OCHA'}]}}]}


class FakeTransport:
    def __init__(self, payloads):
        self.payloads, self.calls = payloads, []

    def __call__(self, method, url, body, timeout):
        self.calls.append((method, url, body))
        for host, payload in self.payloads.items():
            if host in url:
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise AssertionError(f'unexpected url {url}')


def test_usgs_rows_keep_source_title_coordinates_and_time(tmp_path):
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'earthquake.usgs.gov': USGS}))
    result = sources.sync('usgs')
    assert result['status'] == 'success' and result['fetched'] == 1 and result['inserted'] == 1
    document = sources.store.document(result['document_ids'][0])
    assert document['source_namespace'] == 'usgs' and document['source_id'] == 'us7000u64m'
    assert 'M 4.6 - Mariana Islands region' in document['text'] and 'earthquake' in document['text']
    assert (document['lat'], document['lon']) == (19.6776, 146.1037)
    assert document['event_time'].startswith('2026-12-14')
    assert document['metadata']['source_url'].endswith('us7000u64m')
    assert set(document['metadata']['source_fields']) >= {'lat', 'lon', 'event_time'}


def test_gdacs_strips_html_and_records_alert(tmp_path):
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'gdacs.org': GDACS}))
    document = sources.store.document(sources.sync('gdacs')['document_ids'][0])
    assert document['text'] == 'Orange flood alert in Peru at: 14 Dec 2026 16:20:51.'
    assert document['source_id'] == 'FL-1102983' and document['country'] == 'Peru'
    assert document['metadata']['alert_level'] == 'Orange'
    assert document['metadata']['source_url'].startswith('https://www.gdacs.org/report.aspx')


def test_sync_is_idempotent_and_recorded(tmp_path):
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'earthquake.usgs.gov': USGS}))
    sources.sync('usgs')
    second = sources.sync('usgs')
    assert (second['inserted'], second['duplicates']) == (0, 1)
    listed = {item['name']: item for item in sources.list()}
    assert listed['usgs']['last_sync']['status'] == 'success'
    assert sources.store.documents()['total'] == 1


def test_network_failure_is_reported_and_inserts_nothing(tmp_path):
    from ncrisis.sources import SourceError
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'gdacs.org': SourceError('timeout')}))
    with pytest.raises(SourceError, match='timeout'):
        sources.sync('gdacs')
    assert sources.store.documents()['total'] == 0
    assert {i['name']: i for i in sources.list()}['gdacs']['last_sync']['error'] == 'timeout'


def test_malformed_payload_is_rejected(tmp_path):
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'earthquake.usgs.gov': {'features': 'nope'}}))
    with pytest.raises(SourceError, match='malformed_response'):
        sources.sync('usgs')


def test_reliefweb_requires_approved_appname_and_sends_nothing_without_it(tmp_path):
    transport = FakeTransport({'reliefweb.int': RELIEFWEB})
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=transport, reliefweb_appname=None)
    assert {i['name']: i for i in sources.list()}['reliefweb']['status'] == 'unconfigured'
    with pytest.raises(SourceError, match='reliefweb_unconfigured'):
        sources.sync('reliefweb')
    assert transport.calls == []


def test_reliefweb_posts_with_appname_and_keeps_full_text(tmp_path):
    transport = FakeTransport({'reliefweb.int': RELIEFWEB})
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=transport, reliefweb_appname='ncrisis-test')
    document = sources.store.document(sources.sync('reliefweb')['document_ids'][0])
    method, url, body = transport.calls[0]
    assert method == 'POST' and url.startswith('https://api.reliefweb.int/v2/reports?appname=ncrisis-test')
    assert body['sort'] == ['date.created:desc']
    assert document['text'].startswith('Peru: Floods in Puno - Situation report')
    assert '120 families need shelter' in document['text']
    assert document['language'] == 'en' and document['country'] == 'Peru' and document['lat'] is None


def test_unknown_source_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({})).sync('twitter')


def test_api_lists_and_syncs_sources(tmp_path):
    transport = FakeTransport({'earthquake.usgs.gov': USGS, 'gdacs.org': SourceError('http_503')})
    app = create_app(tmp_path/'db.sqlite', Providers(transport=lambda *a: {}), source_transport=transport)
    try:
        token = invoke(app, '/api/session')[1]['token']
        names = [item['name'] for item in invoke(app, '/api/sources')[1]['items']]
        assert names == ['usgs', 'gdacs', 'reliefweb', 'indeci']
        status, result = invoke(app, '/api/sources/usgs/sync', 'POST', {'analyze': False}, token)
        assert status == 200 and result['inserted'] == 1
        status, result = invoke(app, '/api/sources/gdacs/sync', 'POST', {'analyze': False}, token)
        assert status == 502 and 'http_503' in result['detail']
        assert invoke(app, '/api/sources/nope/sync', 'POST', {}, token)[0] == 404
    finally:
        app.state.jobs.close()


def test_bad_items_are_counted_not_repaired(tmp_path):
    broken = {'type': 'Feature', 'id': 'x1', 'properties': {'place': 'Nowhere'}, 'geometry': None}
    sources = Sources(Store(tmp_path/'db.sqlite'), transport=FakeTransport({'earthquake.usgs.gov': {'features': [broken, *USGS['features']]}}))
    result = sources.sync('usgs')
    assert (result['status'], result['inserted'], result['rejected']) == ('partial', 1, 1)
    only_broken = Sources(Store(tmp_path/'other.sqlite'), transport=FakeTransport({'earthquake.usgs.gov': {'features': [broken]}}))
    assert only_broken.sync('usgs')['status'] == 'failed'
    assert {i['name']: i for i in only_broken.list()}['usgs']['last_sync']['error'].startswith('Every item was rejected')
