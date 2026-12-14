from ncrisis import neural
from ncrisis.assistant import ask
from ncrisis.field_demo import load_field_demo
from ncrisis.store import Store


def test_semantic_expansion_does_not_override_specific_requests(tmp_path, monkeypatch):
    store = Store(tmp_path / 'evidence.sqlite')
    load_field_demo(store)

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
    load_field_demo(store)
    answer = ask(store, '¿Qué necesitan?', ['missing'], 'lexical', 'es', False)
    assert not answer['sources']
    assert answer['status'] == 'no_evidence'


def test_different_counts_block_generation(tmp_path, monkeypatch):
    store = Store(tmp_path / 'evidence.sqlite')
    load_field_demo(store)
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
