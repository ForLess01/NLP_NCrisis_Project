import json
import os
import subprocess
import sys
from pathlib import Path

from ncrisis.evaluation import indeci_extraction, indeci_gold, indeci_link_pairs, indeci_linking


def report(title, description, context='', province='CANGALLO', district='TOTOS', department='AYACUCHO'):
    return {'number': '1', 'title': title, 'description': description, 'context': context,
            'location': {'department': department, 'province': province, 'district': district}}


def test_evaluation_describes_the_label_sources_without_changing_the_comparison(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = tmp_path / 'scripts' / 'indeci-evaluation.py'
    script.parent.mkdir()
    script.write_bytes((root / 'scripts' / script.name).read_bytes())
    cache = tmp_path / 'runtime' / 'datasets' / 'indeci' / 'reports.jsonl'
    cache.parent.mkdir(parents=True)
    item = report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO', 'Se registró un incendio forestal.')
    cache.write_text(''.join(json.dumps(dict(item, number=n)) + '\n' for n in ('1', '2')), encoding='utf-8')
    output = tmp_path / 'reports' / 'evidence' / 'indeci-evaluation.json'
    output.parent.mkdir(parents=True)
    expected = {}
    for label in ('before', 'after'):
        run = subprocess.run([sys.executable, str(script), 'evaluate', '--label', label],
                             env={**os.environ, 'PYTHONPATH': str(root / 'src')},
                             capture_output=True, text=True, check=True)
        assert not run.stderr
        expected[label] = json.loads(run.stdout)
        saved = json.loads(output.read_text(encoding='utf-8'))
        assert saved['results'] == expected
        assert expected[label]['test']['event_type']['correct'] == 1
        assert expected[label]['test']['district']['found'] == 0
        assert 'department and district from the title' in saved['labels']
        assert 'province from the location or damage table' in saved['labels']
        assert 'description and context only' in saved['labels']


def test_gold_type_comes_from_the_title_through_a_fixed_table():
    assert indeci_gold(report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO', ''))['event_type'] == 'fire'
    assert indeci_gold(report('LLUVIAS INTENSAS EN EL DISTRITO DE MANCOS - ÁNCASH', ''))['event_type'] == 'storm'
    assert indeci_gold(report('HUAICO EN EL DISTRITO DE HUASTA - ÁNCASH', ''))['event_type'] == 'landslide'
    assert indeci_gold(report('INUNDACIÓN POR DESBORDE DE RÍO EN EL DISTRITO DE JUANJUI - SAN MARTÍN', ''))['event_type'] == 'flood'
    # Hazards outside the six-type taxonomy are not scored for type.
    assert indeci_gold(report('OLEAJE ANÓMALO EN EL DISTRITO DE SAN BARTOLO - LIMA', ''))['event_type'] is None
    assert indeci_gold(report('ACCIDENTE DE TRANSPORTE EN EL DISTRITO DE HUATASANI - PUNO', ''))['event_type'] is None


def test_extraction_is_scored_on_the_narrative_only_never_the_title():
    found = report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO',
                   'Se registró un incendio forestal en la comunidad de Yuta, distrito de Totos, provincia de Cangallo.')
    missed = report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO', 'Se registraron daños en la zona.')
    fake = lambda text: ([{'event_type': 'fire', 'locations': [{'value': 'Totos'}, {'value': 'Cangallo'}]}]
                         if 'Totos' in text else [])
    result = indeci_extraction([found, missed], fake)
    assert result['reports'] == 2
    assert result['event_type'] == {'scored': 2, 'correct': 1, 'correct_with_other_types': 0, 'no_event': 1,
                                    'wrong_only': 0, 'out_of_taxonomy': 0}
    assert result['district'] == {'labeled': 2, 'found': 1, 'recall': 0.5}
    assert result['province'] == {'labeled': 2, 'found': 1, 'recall': 0.5}
    assert result['department'] == {'labeled': 2, 'found': 0, 'recall': 0.0}


def test_place_matching_ignores_case_and_accents_and_skips_unknown_labels():
    item = report('HUAICO EN EL DISTRITO DE ACRAQUÍA - HUANCAVELICA', 'texto', province=None, district='ACRAQUÍA')
    fake = lambda text: [{'event_type': 'flood', 'locations': [{'value': 'Acraquia'}]}]
    result = indeci_extraction([item], fake)
    assert result['district']['found'] == 1 and result['province']['labeled'] == 0 and result['province']['recall'] is None
    assert result['event_type']['wrong_only'] == 1


def test_extra_types_on_a_correct_report_are_counted():
    item = report('INUNDACIÓN EN EL DISTRITO DE PIURA - PIURA', 'texto')
    fake = lambda text: [{'event_type': 'storm', 'locations': []}, {'event_type': 'flood', 'locations': []}]
    assert indeci_extraction([item], fake)['event_type']['correct_with_other_types'] == 1


def chain_report(number, previous, title, description, event_time):
    return {'number': number, 'previous': previous, 'title': title, 'description': description, 'context': '',
            'event_time': event_time, 'location': {'department': None, 'province': None, 'district': None}}


CHAIN = [
    chain_report('100', [], 'INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO',
                 'Se registró un incendio forestal en el distrito de Totos, provincia de Cangallo.', '2026-12-12T11:00:00-05:00'),
    chain_report('101', [], 'LLUVIAS INTENSAS EN EL DISTRITO DE MANCOS - ÁNCASH',
                 'Se registraron lluvias intensas en el distrito de Mancos, provincia de Yungay.', '2026-11-24T16:00:00-05:00'),
    chain_report('102', ['100'], 'INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO',
                 'Se registró un incendio forestal en el distrito de Totos, provincia de Cangallo.', '2026-12-12T11:00:00-05:00'),
    chain_report('103', [], 'INCENDIO URBANO EN EL DISTRITO DE ATE - LIMA',
                 'Se registró un incendio urbano en el distrito de Ate, provincia de Lima.', '2026-12-13T09:00:00-05:00'),
    chain_report('104', ['102'], 'INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO',
                 'Se registró un incendio forestal en el distrito de Totos, provincia de Cangallo.', '2026-12-12T11:00:00-05:00'),
]


def test_citations_label_pairs_transitively_and_only_earlier_reports_are_candidates():
    pairs = indeci_link_pairs(CHAIN, source_time=True)
    by_pair = {(p['query'], p['candidate']): p for p in pairs}
    assert all(int(p['candidate']) < int(p['query']) for p in pairs) and len(pairs) == 10
    # 104 cites 102, which cites 100: both earlier reports are the same incident.
    assert by_pair[('104', '102')]['truth'] and by_pair[('104', '100')]['truth'] and by_pair[('102', '100')]['truth']
    assert not by_pair[('104', '103')]['truth'] and not by_pair[('103', '100')]['truth']
    # Different hazard types never reach review.
    assert by_pair[('102', '101')]['score'] == 0.0 and not by_pair[('102', '101')]['eligible']


def test_linking_report_ranks_the_cited_incident_first():
    result = indeci_linking(CHAIN, source_time=True)
    assert result['ranking'] == {'queries': 2, 'hits_at_1': 1.0, 'mrr': 1.0}
    assert result['pairs'] == 10 and result['positives'] == 3
    assert result['at_policy_threshold']['threshold'] == 0.86


def test_reports_citing_the_same_absent_report_are_one_incident():
    # 17251 and 17252 both cite 17170, which is outside the evaluated set.
    left = chain_report('200', ['150'], 'LLUVIAS INTENSAS EN EL DISTRITO DE CHONGOYAPE - LAMBAYEQUE', 'Se registraron lluvias intensas.', None)
    right = chain_report('201', ['150'], 'LLUVIAS INTENSAS EN EL DISTRITO DE CHONGOYAPE - LAMBAYEQUE', 'Se registraron lluvias intensas.', None)
    assert [p['truth'] for p in indeci_link_pairs([left, right])] == [True]
