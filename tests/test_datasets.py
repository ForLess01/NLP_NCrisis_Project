import json

import pytest

from ncrisis.datasets import CRISISLEX_SPLITS, crisislex_gold, load_crisislex, sample
from ncrisis.evaluation import validate_gold

HEADER = 'Tweet ID, Tweet Text, Information Source, Information Type, Informativeness\n'


def _event(root, name, kind, rows):
    folder = root / name
    folder.mkdir()
    (folder / f'{name}-event_description.json').write_text(json.dumps({'name': name, 'categorization': {'type': kind}}))
    lines = ''.join(f'"{tid}","{text}",Media,Other,{label}\n' for tid, text, label in rows)
    (folder / f'{name}-tweets_labeled.csv').write_text(HEADER + lines, encoding='utf-8')


def test_related_labels_are_relevant_and_not_applicable_is_dropped(tmp_path):
    _event(tmp_path, 'quake', 'Earthquake', [
        ('1', 'Fuerte sismo en Guatemala, hay heridos', 'Related and informative'),
        ('2', 'Fuerza Guatemala', 'Related - but not informative'),
        ('3', 'My heart is shaking, lol', 'Not related'),
        ('4', 'ok', 'Not applicable'),
    ])
    records = load_crisislex(tmp_path, ['quake'])
    assert [(r['id'], r['relevant'], r['event_type']) for r in records] == [
        ('quake:1', True, 'earthquake'), ('quake:2', True, 'earthquake'), ('quake:3', False, 'earthquake')]
    assert records[0]['text'] == 'Fuerte sismo en Guatemala, hay heridos'


def test_event_types_map_to_the_lexicon_and_others_are_refused(tmp_path):
    for name, kind in (('fire', 'Wildfire'), ('flood', 'Floods'), ('storm', 'Typhoon'), ('blast', 'Explosion')):
        _event(tmp_path, name, kind, [('1', 'text', 'Related and informative')])
    assert [r['event_type'] for r in load_crisislex(tmp_path, ['fire', 'flood', 'storm'])] == ['fire', 'flood', 'storm']
    with pytest.raises(ValueError, match='Explosion'):
        load_crisislex(tmp_path, ['blast'])


def test_unknown_label_is_refused(tmp_path):
    _event(tmp_path, 'quake', 'Earthquake', [('1', 'text', 'Maybe')])
    with pytest.raises(ValueError, match='Maybe'):
        load_crisislex(tmp_path, ['quake'])


def test_sample_is_per_event_deterministic_and_bounded(tmp_path):
    _event(tmp_path, 'a', 'Earthquake', [(str(i), f'a {i}', 'Related and informative') for i in range(10)])
    _event(tmp_path, 'b', 'Floods', [(str(i), f'b {i}', 'Not related') for i in range(3)])
    records = load_crisislex(tmp_path, ['a', 'b'])
    first, second = sample(records, 4, seed=7), sample(records, 4, seed=7)
    assert first == second
    assert sum(r['event'] == 'a' for r in first) == 4 and sum(r['event'] == 'b' for r in first) == 3
    assert sample(records, 4, seed=8) != first


def test_gold_is_relevance_only_and_valid_beyond_the_upload_cap(tmp_path):
    _event(tmp_path, 'a', 'Earthquake', [(str(i), f'Earthquake {i}', 'Related and informative') for i in range(600)])
    gold = crisislex_gold(load_crisislex(tmp_path, ['a']), 'crisislex-test')
    assert gold['synthetic'] is False and gold['spans_annotated'] is False
    assert gold['records'][0]['event_types'] == ['earthquake'] and gold['records'][0]['spans'] == []
    with pytest.raises(ValueError, match='1–500'):
        validate_gold(gold)
    assert validate_gold(gold, max_records=5000) is gold


def test_splits_never_share_an_event():
    assert not set(CRISISLEX_SPLITS['calibration']) & set(CRISISLEX_SPLITS['test'])


from ncrisis.datasets import dsm_gold, load_dsm


def _crisisbench(tmp_path, rows):
    target = tmp_path / 'dev.json'
    target.write_text(json.dumps([{'id': i, 'event': 'disaster_events', 'source': source, 'text': text,
                                   'lang': 'en', 'lang_conf': '1', 'class_label': label}
                                  for i, source, text, label in rows]), encoding='utf-8')
    return target


def test_dsm_keeps_only_its_source_and_maps_related_labels(tmp_path):
    path = _crisisbench(tmp_path, [
        ('1', 'dsm-cf', 'Forest fire near La Ronge Sask. Canada', 'informative'),
        ('2', 'dsm-cf', 'I love fruits', 'not_informative'),
        ('3', 'crisislext26', 'Fuerte sismo en Guatemala', 'informative'),
    ])
    records = load_dsm(path)
    assert [(r['id'], r['relevant'], r['event']) for r in records] == [('dsm:1', True, 'dsm'), ('dsm:2', False, 'dsm')]
    assert records[0]['text'] == 'Forest fire near La Ronge Sask. Canada'


def test_dsm_unknown_label_is_refused(tmp_path):
    with pytest.raises(ValueError, match='maybe'):
        load_dsm(_crisisbench(tmp_path, [('1', 'dsm-cf', 'text', 'maybe')]))


def test_dsm_gold_is_relevance_only_without_event_types(tmp_path):
    gold = dsm_gold(load_dsm(_crisisbench(tmp_path, [('1', 'dsm-cf', 'Flood in town', 'informative')])), 'dsm-dev')
    assert gold['synthetic'] is False and gold['spans_annotated'] is False and 'Disasters on Social Media' in gold['source']
    assert gold['records'] == [{'id': 'dsm:1', 'text': 'Flood in town', 'relevant': True, 'spans': [], 'event_types': []}]
    assert validate_gold(gold) is gold
