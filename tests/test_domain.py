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
