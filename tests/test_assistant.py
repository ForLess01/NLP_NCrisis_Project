from ncrisis import neural
from ncrisis.assistant import ask
from fixtures import load_reports
from ncrisis.store import Store


def test_semantic_expansion_does_not_override_specific_requests(tmp_path, monkeypatch):
    store = Store(tmp_path / 'evidence.sqlite')
    load_reports(store)

    def misleading_neighbor(query, candidates):
        return [0.7 if 'prolongada' in text else 0.0 for text in candidates]

    monkeypatch.setattr(neural, 'installed', lambda name: True)
    monkeypatch.setattr(neural, 'similarities', misleading_neighbor)
    for question, expected in [
        ('¿Dónde necesitan agua?', {'PE-01', 'KE-06'}),
        ('¿Dónde tembló la tierra?', {'EC-04'}),
        ('¿Qué pasó en Cusco?', {'PE-03'}),
        ('¿Qué ocurrió en Puno en 2025?', set()),
        ('¿Qué pasó en Puno hoy?', set()),
        ('¿Hubo un sismo en San Francisco?', set()),
    ]:
        result = ask(store, question, [], 'minilm', 'es', False)
        assert {s['source_id'] for s in result['sources']} == expected, question


def test_followup_cannot_reintroduce_a_rejected_or_missing_source(tmp_path):
    store = Store(tmp_path / 'evidence.sqlite')
    load_reports(store)
    answer = ask(store, '¿Qué necesitan?', ['missing'], 'lexical', 'es', False)
    assert not answer['sources']
    assert answer['status'] == 'no_evidence'


def test_different_counts_block_generation(tmp_path, monkeypatch):
    store = Store(tmp_path / 'evidence.sqlite')
    load_reports(store)
    def fail(*args):
        raise AssertionError('Do not generate a total from conflicting evidence')
    monkeypatch.setattr(neural, 'draft', fail)
    answer = ask(store, 'What happened in Puno?', [], 'lexical', 'en', True)
    assert answer['draft'] is None
    assert answer['status'] == 'different_counts'


def test_implicit_mention_has_real_offsets_and_no_fictional_trigger(monkeypatch):
    monkeypatch.setattr(neural, 'installed', lambda name: True)
    monkeypatch.setattr(neural, 'similarities', lambda text, refs: [0.8] + [0] * (len(refs)-1))
    text = 'No hubo incendio. El río cubrió 12 viviendas.'
    events, _ = neural.contextual_extract(text)
    event, = events
    assert event['trigger_start'] is None and event['trigger_end'] is None
    assert text[event['start']:event['end']] == 'El río cubrió 12 viviendas.'
    assert event['claims'][0]['evidence'] == '12 viviendas'


def test_assistant_includes_source_country_when_text_has_no_in_near_location(tmp_path):
    store = Store(tmp_path / 'usgs.sqlite')
    doc_id, _ = store.add_document({
        'source_namespace': 'usgs', 'source_id': 'us7000u609', 'version': '1',
        'text': 'M 4.6 - southern Chile (earthquake)', 'language': 'en',
        'published_at': None, 'event_time': '2026-12-13T12:41:11+00:00',
        'country': 'southern Chile', 'lat': -30.67, 'lon': -71.43,
        'metadata': {'source_fields': ['text', 'country', 'event_time', 'lat', 'lon']},
    })
    store.analyze(doc_id, 'baseline')
    es_answer = ask(store, '¿Dónde se reporta terremoto?', [], 'lexical', 'es', False)
    assert es_answer['status'] == 'supported'
    assert 'Sismo en southern Chile · 2026-12-13' in es_answer['answer']
    en_answer = ask(store, 'Where is earthquake reported?', [], 'lexical', 'en', False)
    assert 'Earthquake in southern Chile · 2026-12-13' in en_answer['answer']


def test_assistant_names_places_extracted_from_a_distance_direction_title(tmp_path):
    store = Store(tmp_path / 'offset.sqlite')
    doc_id, _ = store.add_document({
        'source_namespace': 'usgs', 'source_id': 'us7000u609', 'version': '1',
        'text': 'M 4.6 - 24 km WSW of Ovalle, Chile (earthquake)', 'language': 'en',
        'published_at': None, 'event_time': '2026-12-13T12:41:11+00:00',
        'country': '24 km WSW of Ovalle, Chile', 'lat': -30.67, 'lon': -71.43, 'metadata': {},
    })
    store.analyze(doc_id, 'baseline')
    answer = ask(store, '¿Dónde se reporta terremoto?', [], 'lexical', 'es', False)
    assert 'Sismo en Ovalle, Chile · 2026-12-13' in answer['answer']


def test_relations_include_source_context_for_cross_source_earthquake_pair(tmp_path):
    store = Store(tmp_path / 'pair.sqlite')
    usgs_id, _ = store.add_document({
        'source_namespace': 'usgs', 'source_id': 'us7000u609', 'version': '1',
        'text': 'M 4.6 - 24 km WSW of Ovalle, Chile (earthquake)', 'language': 'en',
        'published_at': None, 'event_time': '2026-12-13T12:41:11+00:00',
        'country': '24 km WSW of Ovalle, Chile', 'lat': -30.67, 'lon': -71.43, 'metadata': {},
    })
    gdacs_id, _ = store.add_document({
        'source_namespace': 'gdacs', 'source_id': 'EQ-1', 'version': '1',
        'text': 'Green M 4.6 Earthquake in Chile at: 13 Dec 2026 12:41:11.', 'language': 'en',
        'published_at': None, 'event_time': '2026-12-13T12:41:11+00:00',
        'country': 'Chile', 'lat': -30.68, 'lon': -71.42, 'metadata': {},
    })
    store.analyze(usgs_id, 'baseline')
    store.analyze(gdacs_id, 'baseline')
    pending = store.relations('uncertain')
    assert len(pending) == 1
    rel = pending[0]
    assert {rel['left_source'], rel['right_source']} == {'usgs', 'gdacs'}
    assert rel['left_source_id'] and rel['right_source_id']
    assert rel['left_time'].startswith('2026-12-13')
    assert rel['right_time'].startswith('2026-12-13')
