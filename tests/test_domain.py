from ncrisis.nlp import extract, score_candidate
from ncrisis.ingestion import parse_records
import pytest


def test_bilingual_events_and_offsets():
    text = "A flood in Lima damaged 12 homes. Un incendio en Cusco dejó 3 heridos y necesita agua."
    events = extract(text)
    assert [e['event_type'] for e in events] == ['flood', 'fire']
    assert events[0]['locations'][0]['value'] == 'Lima'
    for event in events:
        assert text[event['start']:event['end']] == event['evidence']
        for claim in event['claims']:
            assert text[claim['start']:claim['end']] == claim['evidence']


def test_unknown_location_abstains():
    event = extract('A flood damaged 12 homes.')[0]
    assert score_candidate(event, event)['decision'] == 'uncertain'


def test_distinct_event_types_do_not_merge():
    events = extract('A flood in Lima. A fire in Lima.')
    assert score_candidate(events[0], events[1])['score'] == 0


def test_multiple_types_same_sentence_mark_ambiguous():
    assert all(e['ambiguous'] for e in extract('Flood and fire in Lima damaged 12 homes.'))


def test_csv_bom_and_stable_source():
    records = list(parse_records(b'\xef\xbb\xbfsource_id,text\na,Flood in Lima\n', 'x.csv', 'generic'))
    assert records[0]['source_id'] == 'a'


def test_humset_time_is_publication_not_event():
    rows = list(parse_records(b'{"entry_id": "e1", "excerpt": "Flood in Lima", "created_at": "2024-01-01", "sectors": ["shelter"]}\n', 'x.jsonl', 'humset'))
    assert rows[0]['event_time'] is None
    assert rows[0]['metadata']['created_at'] == '2024-01-01'


def test_malformed_line_is_explicit():
    with pytest.raises(ValueError, match='line 2'):
        list(parse_records(b'{"text":"Flood"}\nnot-json\n', 'x.jsonl', 'generic'))


def test_decimal_numbers_do_not_split_sentences():
    from ncrisis.nlp import extract
    text = 'Green M 4.6 Earthquake in Mariana Islands Region. A flood displaced 1.5 people.'
    mentions = extract(text)
    assert mentions[0]['evidence'] == 'Green M 4.6 Earthquake in Mariana Islands Region.'
    assert mentions[0]['locations'][0]['value'] == 'Mariana Islands Region'
    assert mentions[1]['evidence'] == 'A flood displaced 1.5 people.'


def test_structured_sources_hours_apart_are_different_events():
    from ncrisis.nlp import source_difference
    usgs = {'source_namespace': 'usgs', 'source_id': 'us1', 'lat': -20.0, 'lon': -68.0, 'event_time': '2026-12-13T00:32:25+00:00'}
    gdacs = {'source_namespace': 'gdacs', 'source_id': 'EQ-1', 'lat': -20.5, 'lon': -68.3, 'event_time': '2026-12-13T05:10:00'}
    assert 'hours apart' in source_difference(usgs, gdacs)
    assert source_difference(usgs, {**gdacs, 'event_time': '2026-12-13T00:32:25'}) is None
    manual = {'source_namespace': 'manual', 'source_id': 'm1', 'lat': -20.0, 'lon': -68.0, 'event_time': '2026-12-14'}
    assert source_difference(usgs, manual) is None  # report dates are not origin times


def _places(text):
    return [(p['value'], text[p['start']:p['end']]) for p in extract(text)[0]['locations']]


def test_distance_direction_place_and_its_region_are_separate_locations():
    assert _places('M 4.5 - 36 km WNW of Ollagüe, Chile (earthquake)') == [('Ollagüe', 'Ollagüe'), ('Chile', 'Chile')]
    assert _places('M 4.6 - 45 km W of San Agustín de Valle Fértil, Argentina (earthquake)') == [
        ('San Agustín de Valle Fértil', 'San Agustín de Valle Fértil'), ('Argentina', 'Argentina')]
    assert _places('An earthquake struck 12 km N of Lima on Monday.') == [('Lima', 'Lima')]


def test_lowercase_offset_phrases_and_existing_prepositions_keep_their_behavior():
    assert _places('M 4.9 - east of the Kuril Islands (earthquake)') == []
    assert _places('Un sismo cerca de Arequipa dejó 3 heridos.') == [('Arequipa', 'Arequipa')]


def _quake(text, event_time):
    event = extract(text)[0]
    event['event_time'] = event_time
    return event


def test_same_instant_in_different_formats_is_a_time_match():
    left = _quake('Earthquake in Chile.', '2026-12-13T00:32:25.551000+00:00')
    right = _quake('Earthquake in Chile.', '2026-12-13T00:32:25')
    assert score_candidate(left, right) == {'score': 1.0, 'decision': 'same_candidate',
                                            'reason': 'Strong candidate evidence; not causal proof'}


def test_times_minutes_apart_or_on_other_days_still_conflict():
    left = _quake('Earthquake in Chile.', '2026-12-13T00:32:25')
    assert score_candidate(left, _quake('Earthquake in Chile.', '2026-12-13T00:42:25'))['decision'] == 'uncertain'
    assert score_candidate(_quake('Earthquake in Chile.', '2026-12-13'), _quake('Earthquake in Chile.', '2026-12-14'))['decision'] == 'uncertain'
    assert score_candidate(_quake('Earthquake in Chile.', '2026-12-13'), _quake('Earthquake in Chile.', '2026-12-13'))['decision'] == 'same_candidate'


def test_places_compare_without_accents_or_case():
    assert score_candidate(extract('Earthquake in México.')[0], extract('Earthquake in MEXICO.')[0])['decision'] != 'different'


def test_different_places_go_to_review_without_the_place_bonus():
    left, right = extract('Earthquake in Peru.')[0], extract('Earthquake in Chile.')[0]
    for event, when in ((left, '2026-12-13'), (right, '2026-12-13')):
        event['event_time'] = when
    result = score_candidate(left, right)
    assert result['decision'] == 'uncertain'
    assert result['reason'] == 'Observed places differ; a person decides whether they name one area'
    assert result['score'] < 0.7  # base, text and time only: no place bonus


def test_different_places_reach_the_review_queue_but_event_types_do_not(tmp_path):
    from ncrisis.ingestion import normalize
    from ncrisis.store import Store
    store = Store(tmp_path / 'places.sqlite')
    for source_id, text in (('a', 'Earthquake in Lima.'), ('b', 'Earthquake in Cusco.'), ('c', 'Flood in Lima.')):
        identifier, _ = store.add_document(normalize({'text': text, 'source_namespace': 'reports', 'source_id': source_id}))
        store.analyze(identifier, 'baseline')
    relations = store.relations()
    assert len(relations) == 1 and {relations[0]['left_evidence'], relations[0]['right_evidence']} == {'Earthquake in Lima.', 'Earthquake in Cusco.'}


def test_strong_link_threshold_is_a_parameter_with_the_module_default():
    from ncrisis.nlp import STRONG_LINK_THRESHOLD
    left, right = _quake('Earthquake in Chile.', '2026-12-13'), _quake('Earthquake in Chile now.', '2026-12-13')
    score = score_candidate(left, right)['score']
    assert score_candidate(left, right, threshold=score)['decision'] == 'same_candidate'
    assert score_candidate(left, right, threshold=score + 0.01)['decision'] == 'uncertain'
    assert score_candidate(left, right) == score_candidate(left, right, threshold=STRONG_LINK_THRESHOLD)
