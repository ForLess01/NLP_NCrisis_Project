import pytest
from ncrisis.store import Store
from ncrisis.ingestion import normalize


def test_provenance_versions_review_and_restart(tmp_path):
    path = tmp_path / 'db.sqlite'
    store = Store(path)
    a, status = store.add_document(normalize({'text': 'Flood in Lima damaged 12 homes.', 'source_id': 'a'}))
    assert status == 'inserted'
    assert store.add_document(normalize({'text': 'Flood in Lima damaged 12 homes.', 'source_id': 'a'}))[1] == 'duplicate'
    with pytest.raises(ValueError, match='different content'):
        store.add_document(normalize({'text': 'Different', 'source_id': 'a'}))
    b, _ = store.add_document(normalize({'text': 'Flood in Lima damaged 15 homes.', 'source_id': 'b'}))
    store.analyze(a, 'baseline')
    store.analyze(b, 'baseline')
    mentions = store.mentions()
    assert len(mentions) == 2
    relation = store.relations()[0]
    store.review(relation['id'], 'same', relation['version'], 'Evidence matches')
    with pytest.raises(ValueError, match='stale'):
        store.review(relation['id'], 'new', relation['version'], 'stale')
    export = Store(path).export()
    assert len(export['documents']) == 2
    assert len(export['reviews']) == 1
    assert len(export['incidents']) == 1
    assert export['incidents'][0]['conflicts']


def test_rejection_hides_active_relations_but_retains_export_history(tmp_path):
    store=Store(tmp_path/'db.sqlite')
    for identifier in ['a','b','c']:
        document,_=store.add_document(normalize({'text':'Flood in Lima.','source_id':identifier}))
        store.analyze(document,'baseline')
    relation=store.relations()[0]
    store.review(relation['id'],'reject',relation['version'],'Source mention is not supported')
    assert all(relation['left_id'] not in (r['left_id'],r['right_id']) for r in store.relations('uncertain'))
    exported=store.export()
    assert len(exported['mentions'])==3 and len(exported['reviews'])==1
    assert len(exported['relations'])==3


def test_probability_trace_schema_migrates_existing_database(tmp_path):
    import sqlite3
    path=tmp_path/'existing.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE traces (id TEXT PRIMARY KEY, document_id TEXT, provider TEXT NOT NULL, model TEXT, status TEXT NOT NULL, error_code TEXT, duration_ms REAL, created_at TEXT NOT NULL)')
        db.execute("INSERT INTO traces VALUES ('old',NULL,'baseline','v1','success',NULL,1,'2024-01-01')")
    store=Store(path)
    assert store.export()['traces'][0]['evidence']=={}
    store.trace(None,'jev','jev-test','uncertain',error_code='provider_uncertain',evidence={'answers':{'event_0':{'probability':0.5,'decision':'uncertain'}}})
    assert store.export()['traces'][1]['evidence']['answers']['event_0']['probability']==0.5


def test_incident_pagination_filters_rejected_groups_before_limit(tmp_path):
    store=Store(tmp_path/'db.sqlite')
    for identifier in ['a','b','c']:
        document,_=store.add_document(normalize({'text':'Flood in Lima.','source_id':identifier}))
        store.analyze(document,'baseline')
    relation=store.relations()[0]
    store.review(relation['id'],'reject',relation['version'],'Unsupported mention')
    page=store.incident_page(page=1,limit=2)
    assert len(page['items'])==2 and page['total']==2 and page['has_next'] is False


def test_structured_source_records_do_not_flood_review(tmp_path):
    from ncrisis.ingestion import normalize
    store = Store(tmp_path / 'sources.sqlite')
    def add(namespace, source_id, text, lat, lon):
        identifier, _ = store.add_document(normalize({'text': text, 'source_namespace': namespace, 'source_id': source_id,
                                                      'event_time': '2026-12-14T16:20:51', 'lat': lat, 'lon': lon}))
        store.analyze(identifier, 'baseline')
    add('usgs', 'us1', 'M 4.6 - Mariana Islands region (earthquake)', 19.67, 146.10)
    add('usgs', 'us2', 'M 5.1 - southern Peru (earthquake)', -15.8, -70.0)
    add('usgs', 'us3', 'M 4.8 - Mariana Islands region (earthquake)', 19.70, 146.12)
    assert store.relations() == []  # USGS itself asserts distinct IDs are distinct events
    add('gdacs', 'EQ-1', 'Green M 4.6 Earthquake in Mariana Islands Region at: 14 Dec 2026 16:20:51.', 19.6776, 146.1037)
    relations = store.relations()
    assert len(relations) == 2  # cross-source candidates only within 300 km: us1 and us3, never us2
    assert all('Peru' not in (r['left_evidence'] + r['right_evidence']) for r in relations)


def test_manual_reports_without_coordinates_still_reach_review(tmp_path):
    from ncrisis.ingestion import normalize
    store = Store(tmp_path / 'manual.sqlite')
    for source_id, text in (('a', 'Flood in Lima damaged 12 homes.'), ('b', 'Flood in Lima damaged 15 homes.')):
        identifier, _ = store.add_document(normalize({'text': text, 'source_id': source_id, 'event_time': '2024-02-01'}))
        store.analyze(identifier, 'baseline')
    assert len(store.relations()) == 1


def test_ruled_out_records_do_not_exhaust_the_candidate_window(tmp_path):
    from ncrisis.ingestion import normalize
    store = Store(tmp_path / 'window.sqlite')
    def add(namespace, source_id, text, lat, lon):
        identifier, _ = store.add_document(normalize({'text': text, 'source_namespace': namespace, 'source_id': source_id,
                                                      'event_time': '2026-12-14T16:20:51', 'lat': lat, 'lon': lon}))
        store.analyze(identifier, 'baseline')
    add('usgs', 'target', 'M 4.6 - Mariana Islands region (earthquake)', 19.67, 146.10)
    for index in range(105):
        add('usgs', f'far{index}', f'M 4.{index % 9} - Chile (earthquake)', -40.0, -72.0)
    add('gdacs', 'EQ-1', 'Green M 4.6 Earthquake in Mariana Islands Region at: 14 Dec 2026 16:20:51.', 19.6776, 146.1037)
    relations = store.relations()
    assert len(relations) == 1 and 'Mariana' in relations[0]['right_evidence']


def test_calibrated_threshold_applies_only_to_timed_usgs_gdacs_pairs(tmp_path):
    from ncrisis.nlp import SOURCE_LINK_THRESHOLD, STRONG_LINK_THRESHOLD
    store = Store(tmp_path / 'scoped.sqlite')
    def add(namespace, source_id, text, event_time=None, lat=None, lon=None):
        identifier, _ = store.add_document(normalize({'text': text, 'source_namespace': namespace, 'source_id': source_id,
                                                      'event_time': event_time, 'lat': lat, 'lon': lon}))
        store.analyze(identifier, 'baseline')
    add('usgs', 'us1', 'M 4.6 - 85 km N of Yelizovo, Russia (earthquake)', '2026-10-01T10:00:00+00:00', 53.9, 158.4)
    add('gdacs', 'EQ-1', 'Green M 4.6 Earthquake in Russia at: 01 Oct 2026 10:00:00.', '2026-10-01T10:00:00', 53.9, 158.4)
    add('user', 'a', 'Flood in Lima.')
    add('user', 'b', 'Heavy rains caused a flood in Lima overnight, residents report.')
    relations = {frozenset((r['left_evidence'][:5], r['right_evidence'][:5])): r for r in store.relations()}
    source = relations[frozenset(('M 4.6', 'Green'))]
    user = relations[frozenset(('Flood', 'Heavy'))]
    assert SOURCE_LINK_THRESHOLD <= source['score'] < STRONG_LINK_THRESHOLD
    assert source['reason'] == 'Strong candidate evidence; not causal proof' and source['state'] == 'uncertain'
    assert SOURCE_LINK_THRESHOLD <= user['score'] < STRONG_LINK_THRESHOLD
    assert user['reason'].startswith('Type/text/place/time evidence')
