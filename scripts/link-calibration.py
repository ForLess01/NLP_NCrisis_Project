"""Calibrate the strong same-incident threshold on historical USGS/GDACS earthquakes and verify it on a later period.

  python scripts/link-calibration.py

Labels come from source coordinates and origin times (distant supervision); scores come from the production text
pipeline with source event time, on the pairs that the source-metadata rules let through. Raw records are cached
under runtime/datasets/history/; the summary is written to reports/evidence/link-calibration.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

from ncrisis.evaluation import choose_link_threshold, link_threshold_report, production_link_pairs  # noqa: E402
from ncrisis.history import fetch_period  # noqa: E402
from ncrisis.nlp import STRONG_LINK_THRESHOLD  # noqa: E402

PERIODS = {'calibration': ('2026-07-01', '2026-09-30'), 'test': ('2026-10-01', '2026-11-30')}
CACHE = ROOT / 'runtime' / 'datasets' / 'history'
EVIDENCE = ROOT / 'reports' / 'evidence' / 'link-calibration.json'


def documents(split):
    start, end = PERIODS[split]
    cached = CACHE / f'{split}-{start}-{end}.json'
    if not cached.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(fetch_period(start, end), ensure_ascii=False), encoding='utf-8')
    return json.loads(cached.read_text(encoding='utf-8'))


def summary(docs, pairs):
    return {'usgs': sum(d['source_namespace'] == 'usgs' for d in docs),
            'gdacs_earthquakes': sum(d['source_namespace'] == 'gdacs' for d in docs),
            'pairs_after_metadata_rules': len(pairs), 'positives': sum(p['truth'] for p in pairs)}


if __name__ == '__main__':
    calibration_docs, test_docs = documents('calibration'), documents('test')
    calibration, test = production_link_pairs(calibration_docs), production_link_pairs(test_docs)
    chosen = choose_link_threshold(calibration)
    report = {
        'periods': PERIODS, 'gold': 'same event if source coordinates within 50 km and origin times within 120 s',
        'criterion': 'most true recommendations with the one-sided 95% Clopper-Pearson upper bound of wrong recommendations <= 5%',
        'calibration': summary(calibration_docs, calibration), 'test': summary(test_docs, test),
        'chosen': chosen,
        'test_at_chosen': link_threshold_report(test, chosen['threshold']) if chosen else None,
        'previous_threshold': {'threshold': STRONG_LINK_THRESHOLD,
                               'calibration': link_threshold_report(calibration, STRONG_LINK_THRESHOLD),
                               'test': link_threshold_report(test, STRONG_LINK_THRESHOLD)},
    }
    EVIDENCE.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('calibration', 'test', 'chosen', 'test_at_chosen')}, indent=1))
