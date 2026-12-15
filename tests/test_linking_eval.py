import json
import os
import subprocess
import sys

import pytest

from ncrisis.evaluation import evaluate_linking, load_linking_documents
from ncrisis.ingestion import normalize
from ncrisis.store import Store

T0 = '2026-12-14T16:20:51'


def doc(namespace, source_id, text, lat, lon, event_time=T0):
    return {'source_namespace': namespace, 'source_id': source_id, 'text': text,
            'lat': lat, 'lon': lon, 'event_time': event_time}


def test_silver_gold_labels_come_from_source_coordinates_and_origin_time():
    docs = [
        doc('usgs', 'us1', 'M 4.6 - Mariana Islands region (earthquake)', 19.67, 146.10),
        doc('usgs', 'us2', 'M 5.1 - southern Peru (earthquake)', -15.8, -70.0),
        doc('gdacs', 'EQ-1', 'Green M 4.6 Earthquake in Mariana Islands Region at: 14 Dec 2026 16:20:51.',
            19.6776, 146.1037, '2026-12-14T16:20:52'),
        doc('gdacs', 'WF-9', 'Green Forest fires in Mariana Islands.', 19.67, 146.10),
    ]
    gold = evaluate_linking(docs)['gold']
    assert gold['usgs'] == 2 and gold['gdacs_earthquakes'] == 1  # non-earthquake GDACS alerts are outside the gold
    assert gold['pairs'] == 2 and gold['positives'] == 1
    assert gold['max_km'] == 50 and gold['max_seconds'] == 120
    assert gold['closest_negative_km'] > 3000


def test_text_only_scoring_reports_operating_point_sweep_and_ranking():
    docs = [
        doc('usgs', 'us1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
        doc('usgs', 'us2', 'Earthquake in Peru.', -15.8, -70.0),
        doc('gdacs', 'EQ-1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
    ]
    text_only = evaluate_linking(docs)['configurations']['text_only']
    point = text_only['operating_point']
    # Without a time signal the score tops out at 0.8, below the 0.86 recommendation threshold.
    assert point['threshold'] == 0.86 and (point['tp'], point['fp'], point['fn']) == (0, 0, 1)
    low = next(row for row in text_only['threshold_sweep'] if row['threshold'] == 0.5)
    assert (low['tp'], low['fp'], low['fn']) == (1, 0, 0)
    assert text_only['ranking'] == {'queries': 1, 'hits_at_1': 1.0, 'mrr': 1.0}


def test_source_time_configuration_uses_each_documents_source_event_time():
    docs = [
        doc('usgs', 'us1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
        doc('gdacs', 'EQ-1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
    ]
    configurations = evaluate_linking(docs)['configurations']
    assert configurations['text_only']['operating_point']['tp'] == 0
    assert configurations['source_time']['operating_point']['tp'] == 1
    # Each configuration is scored at the threshold production applies to it.
    assert configurations['text_only']['operating_point']['threshold'] == 0.86
    assert configurations['source_time']['operating_point']['threshold'] == 0.46


def test_missing_earthquake_mention_is_a_false_negative_and_ties_rank_pessimistically():
    docs = [
        doc('usgs', 'us1', 'M 4.6 - Mariana Islands region', 19.67, 146.10),
        doc('usgs', 'us2', 'M 5.1 - southern Peru', -15.8, -70.0),
        doc('gdacs', 'EQ-1', 'Green M 4.6 Earthquake in Mariana Islands Region.', 19.67, 146.10),
    ]
    result = evaluate_linking(docs)
    assert result['extraction'] == {'documents': 3, 'with_earthquake_mention': 1, 'with_location': 1}
    text_only = result['configurations']['text_only']
    assert all(row['fn'] == 1 and row['tp'] == 0 for row in text_only['threshold_sweep'])
    assert text_only['ranking'] == {'queries': 1, 'hits_at_1': 0.0, 'mrr': 0.5}


def test_metadata_rules_report_how_many_pairs_and_positives_they_keep():
    docs = [
        doc('usgs', 'us1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
        doc('usgs', 'us2', 'Earthquake in Peru.', -15.8, -70.0),
        doc('gdacs', 'EQ-1', 'Earthquake in Mariana Islands.', 19.67, 146.10),
    ]
    assert evaluate_linking(docs)['metadata_rules'] == {'pairs_kept': 1, 'positives_kept': 1}


def test_empty_workspace_has_no_gold_and_unknown_metrics():
    result = evaluate_linking([])
    assert result['gold']['pairs'] == 0 and result['gold']['closest_negative_km'] is None
    assert result['configurations']['text_only']['ranking'] == {'queries': 0, 'hits_at_1': None, 'mrr': None}


def _seed(path):
    store = Store(path)
    for namespace, source_id, version, text, lat in [
        ('usgs', 'us1', '1', 'Earthquake in Chile.', -20.0),
        ('usgs', 'us1', '2', 'Earthquake in Mariana Islands.', 19.67),
        ('gdacs', 'EQ-1', '1', 'Earthquake in Mariana Islands.', 19.67),
        ('reliefweb', '7', '1', 'Earthquake in Mariana Islands.', 19.67),
    ]:
        store.add_document(normalize({'text': text, 'source_namespace': namespace, 'source_id': source_id, 'version': version,
                                      'event_time': T0, 'lat': lat, 'lon': 146.10}))


def test_loader_reads_latest_usgs_and_gdacs_versions_without_creating_files(tmp_path):
    _seed(tmp_path / 'ws.sqlite')
    docs = load_linking_documents(tmp_path / 'ws.sqlite')
    assert sorted((d['source_namespace'], d['text']) for d in docs) == [
        ('gdacs', 'Earthquake in Mariana Islands.'), ('usgs', 'Earthquake in Mariana Islands.')]
    with pytest.raises(FileNotFoundError):
        load_linking_documents(tmp_path / 'missing.sqlite')
    assert not (tmp_path / 'missing.sqlite').exists()


def _cli(*args):
    env = {**os.environ, 'PYTHONPATH': 'src'}
    return subprocess.run([sys.executable, '-m', 'ncrisis', *args], capture_output=True, text=True, env=env, timeout=60)


def test_cli_evaluate_linking_prints_json_report(tmp_path):
    _seed(tmp_path / 'ws.sqlite')
    result = _cli('evaluate-linking', '--db', str(tmp_path / 'ws.sqlite'))
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['gold']['positives'] == 1 and 'limitations' in report


def test_cli_evaluate_linking_missing_database_fails_cleanly(tmp_path):
    result = _cli('evaluate-linking', '--db', str(tmp_path / 'missing.sqlite'))
    assert result.returncode == 2 and 'does not exist' in result.stderr
    assert not (tmp_path / 'missing.sqlite').exists()


def test_cli_evaluate_still_requires_gold():
    result = _cli('evaluate')
    assert result.returncode == 2 and 'evaluate requires --gold' in result.stderr


def test_true_pairs_with_differently_named_places_are_not_discarded():
    docs = [
        doc('usgs', 'us1', 'Earthquake in Alaska.', 52.0, 174.0),
        doc('gdacs', 'EQ-1', 'Earthquake in United States.', 52.0, 174.0),
    ]
    text_only = evaluate_linking(docs)['configurations']['text_only']
    assert text_only['positives_discarded'] == 0
    low = next(row for row in text_only['threshold_sweep'] if row['threshold'] == 0.3)
    assert low['tp'] == 1


from ncrisis.evaluation import choose_link_threshold


def test_link_threshold_maximizes_true_recommendations_under_the_error_bound():
    pairs = [{'truth': True, 'score': 0.9, 'eligible': True}] * 80 + [{'truth': True, 'score': 0.7, 'eligible': True}] * 80
    pairs += [{'truth': False, 'score': 0.75, 'eligible': True}] * 20 + [{'truth': True, 'score': 0.95, 'eligible': False}] * 5
    chosen = choose_link_threshold(pairs, max_error=0.05)
    assert 0.75 < chosen['threshold'] <= 0.9
    assert (chosen['calibration']['recommended'], chosen['calibration']['wrong']) == (80, 0)
    assert chosen['calibration']['positives'] == 165


def test_no_link_threshold_is_invented_when_none_meets_the_bound():
    pairs = [{'truth': True, 'score': 0.8, 'eligible': True}] * 10 + [{'truth': False, 'score': 0.8, 'eligible': True}] * 10
    assert choose_link_threshold(pairs, max_error=0.05) is None


from ncrisis.evaluation import production_link_pairs


def test_production_pairs_keep_only_what_metadata_rules_let_through():
    docs = [
        doc('usgs', 'main', 'M 6.1 - 20 km N of Hihifo, Tonga (earthquake)', -15.8, -173.8, '2026-09-01T10:00:00+00:00'),
        doc('usgs', 'after', 'M 4.9 - 25 km N of Hihifo, Tonga (earthquake)', -15.75, -173.8, '2026-09-01T10:20:00+00:00'),
        doc('usgs', 'far', 'M 5.0 - 10 km S of Ovalle, Chile (earthquake)', -30.7, -71.4, '2026-09-01T10:00:00+00:00'),
        doc('gdacs', 'EQ-1', 'Green M 6.1 Earthquake in Tonga at: 01 Sep 2026 10:00:00.', -15.8, -173.8, '2026-09-01T10:00:00'),
    ]
    pairs = production_link_pairs(docs)
    assert sorted((p['usgs'], p['truth']) for p in pairs) == [('after', False), ('main', True)]  # 'far' is ruled out by distance
    main = next(p for p in pairs if p['usgs'] == 'main')
    assert main['eligible'] is True and 0 < main['score'] <= 1


def _gold(tmp_path, count):
    records = [{'id': f'r{i}', 'text': 'Earthquake in Chile.', 'relevant': True, 'spans': [], 'event_types': ['earthquake']}
               for i in range(count)]
    target = tmp_path / 'gold.json'
    target.write_text(json.dumps({'name': 'cli', 'records': records, 'synthetic': True, 'spans_annotated': False}))
    return str(target)


def test_cli_evaluate_keeps_the_500_record_cap_by_default(tmp_path):
    result = _cli('evaluate', '--gold', _gold(tmp_path, 501))
    assert result.returncode == 1 and 'Gold must be an object with 1–500 records' in result.stderr
    assert _cli('evaluate', '--gold', _gold(tmp_path, 500)).returncode == 0


def test_cli_evaluate_max_records_raises_the_cap(tmp_path):
    result = _cli('evaluate', '--gold', _gold(tmp_path, 501), '--max-records', '1200')
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['coverage'] == 1.0
