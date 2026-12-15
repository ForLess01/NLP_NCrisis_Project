"""Measure extraction on real COEN-INDECI reports in Spanish against labels taken from the reports themselves.

  python scripts/indeci-evaluation.py fetch [--count 240]
  python scripts/indeci-evaluation.py evaluate --label before|after
  python scripts/indeci-evaluation.py link

Labels are distant supervision: the title supplies the hazard type (through a fixed mapping), department
and district. The province comes from the location or damage table. Extraction uses only the narrative
(description and context). Reports are split by number: the newer half is for development (patterns may be
written while looking at it), the older half is held out and only measured. Parsed reports are cached under
runtime/datasets/indeci/; the summary is written to reports/evidence/indeci-evaluation.json without report text.

Linking: reports connected by the COEN's own citations of earlier reports are one incident. Each report is paired
with every earlier report of its half and scored by the production linker. The strong-recommendation threshold is
chosen on the development half (most true recommendations with a one-sided 95% Clopper-Pearson bound <= 5%) and
only verified on the held-out half.
"""
import argparse
import json
import sys
from pathlib import Path
from urllib import parse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

from ncrisis.evaluation import (choose_link_threshold, indeci_extraction, indeci_link_pairs,  # noqa: E402
                                indeci_linking, link_threshold_report)
from ncrisis.sources import (INDECI_MEDIA_URL, TIMEOUT, SourceError, http_bytes, http_json, indeci_items,  # noqa: E402
                             indeci_report, pdf_text)

CACHE = ROOT / 'runtime' / 'datasets' / 'indeci' / 'reports.jsonl'
EVIDENCE = ROOT / 'reports' / 'evidence' / 'indeci-evaluation.json'
FIELDS = ('number', 'sequence', 'previous', 'title', 'description', 'context', 'location', 'event_time', 'published_at')


def fetch(count):
    base, query = INDECI_MEDIA_URL.split('?', 1)
    params = dict(parse.parse_qsl(query))
    items, page = [], 1
    while len(items) < count:
        listing = http_json('GET', base + '?' + parse.urlencode({**params, 'per_page': 100, 'page': page}), None, TIMEOUT)
        if not listing:
            break
        items += indeci_items(listing)
        page += 1
    reports, failed = {}, []
    for item in items:
        if len(reports) >= count:
            break
        try:
            report = indeci_report(pdf_text(http_bytes(item['source_url'], TIMEOUT)))
        except (SourceError, ValueError) as exc:
            failed.append({'url': item['source_url'], 'error': str(exc)})
            continue
        reports.setdefault(report['number'], {**{k: report[k] for k in FIELDS}, 'url': item['source_url']})
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in reports.values()), encoding='utf-8')
    print(f'cached {len(reports)} reports, {len(failed)} unreadable')
    return failed


def splits():
    reports = sorted((json.loads(line) for line in CACHE.read_text(encoding='utf-8').splitlines()), key=lambda r: int(r['number']))
    half = len(reports) // 2
    return {'test': reports[:half], 'development': reports[half:]}


def evaluate(label):
    parts = splits()
    summary = json.loads(EVIDENCE.read_text(encoding='utf-8')) if EVIDENCE.exists() else {}
    summary.update({
        'source': 'COEN-INDECI complementary reports, portal.indeci.gob.pe (public, no key)',
        'labels': 'distant supervision: hazard type from the report title (ncrisis.evaluation.INDECI_HAZARDS); '
                  'department and district from the title; province from the location or damage table; '
                  'extraction predictions from description and context only',
        'splits': {name: {'reports': len(items), 'numbers': [items[0]['number'], items[-1]['number']]} for name, items in parts.items()},
    })
    summary.setdefault('results', {})[label] = {name: indeci_extraction(items) for name, items in parts.items()}
    EVIDENCE.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary['results'][label], indent=1))


def link():
    parts = splits()
    summary = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    linking = {'labels': 'same incident when connected by the reports\' own citations of earlier reports (transitively)',
               'pairs': 'each report with every earlier report of the same half'}
    for name, source_time in (('text', False), ('text_and_source_time', True)):
        pairs = {split: indeci_link_pairs(items, source_time) for split, items in parts.items()}
        result = {split: indeci_linking(None, pairs=pairs[split]) for split in parts}
        chosen = choose_link_threshold(pairs['development'])
        result['chosen_on_development'] = chosen
        result['test_at_chosen'] = link_threshold_report(pairs['test'], chosen['threshold']) if chosen else None
        linking[name] = result
    summary['linking'] = linking
    EVIDENCE.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(linking, indent=1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('fetch').add_argument('--count', type=int, default=240)
    commands.add_parser('evaluate').add_argument('--label', choices=['before', 'after'], required=True)
    commands.add_parser('link')
    args = parser.parse_args()
    if args.command == 'fetch':
        fetch(args.count)
    elif args.command == 'link':
        link()
    else:
        evaluate(args.label)
