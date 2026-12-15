"""Human-labeled relevance data, Jev probability collection and threshold calibration.

  python scripts/relevance-calibration.py fetch --dataset dsm        # download, verify SHA-256, write gold
  python scripts/relevance-calibration.py collect --dataset dsm --split calibration   # paid Jev calls, resumable
  python scripts/relevance-calibration.py calibrate --dataset dsm    # choose on calibration, verify on test

Datasets: crisislex (CrisisLexT26, split by crisis) and dsm (Disasters on Social Media via CrisisBench; its dev
split calibrates, its test split verifies). Data stays under runtime/datasets/ (ignored by git). Jev needs
AI_GATEWAY_API_KEY and NCRISIS_JEV_URL set to the Vercel AI Gateway route; pin NCRISIS_JEV_MODEL to a versioned
model so thresholds match the model that produced them.
"""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path
from urllib import request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

from ncrisis.calibration import choose_thresholds, collect, simulate  # noqa: E402
from ncrisis.datasets import (CRISISBENCH_SHA256, CRISISBENCH_URL, CRISISLEX_SHA256, CRISISLEX_SPLITS,  # noqa: E402
                              CRISISLEX_URL, crisislex_gold, dsm_gold, load_crisislex, load_dsm, sample)
from ncrisis.evaluation import evaluate  # noqa: E402
from ncrisis.providers import Providers  # noqa: E402

DATASETS = ('crisislex', 'dsm')
SPLITS = ('calibration', 'test')
PREVIOUS = {'accept': 0.9, 'reject': 0.1}
SAMPLE = {'calibration': 200, 'test': 240}  # CrisisLexT26 per crisis: 6 x 200 + 5 x 240 = 2,400 Jev calls
DSM_FILES = {'calibration': 'dev', 'test': 'test'}  # 935 + 1,710 = 2,645 Jev calls
SEED = 20261215
MAX_BYTES = {'crisislex': 16 * 1024 * 1024, 'dsm': 32 * 1024 * 1024}


def data(dataset):
    return ROOT / 'runtime' / 'datasets' / dataset


def download(url, target, sha256, max_bytes):
    """Download once, refuse oversize payloads and remove a file whose SHA-256 does not match."""
    if not target.exists():
        with request.urlopen(url, timeout=120) as response:
            payload = response.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise SystemExit(f'{target.name}: download exceeds {max_bytes // (1024 * 1024)} MiB; refusing it')
        target.write_bytes(payload)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != sha256:
        target.unlink()
        raise SystemExit(f'{target.name}: SHA-256 mismatch ({digest}); the file was removed')


def write_gold(dataset, split, gold, records, extra=None):
    gold.update(extra or {})
    (data(dataset) / f'{split}.json').write_text(json.dumps(gold, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{dataset} {split}: {len(records)} records, {sum(r["relevant"] for r in records)} relevant')


def fetch(dataset):
    root = data(dataset)
    root.mkdir(parents=True, exist_ok=True)
    if dataset == 'dsm':
        for split, name in DSM_FILES.items():
            target = root / f'crisisbench-{name}.json'
            download(CRISISBENCH_URL.format(split=name), target, CRISISBENCH_SHA256[name], MAX_BYTES[dataset])
            records = load_dsm(target)
            write_gold(dataset, split, dsm_gold(records, f'Disasters on Social Media {split} (CrisisBench {name})'),
                       records, {'events': {r['id']: r['event'] for r in records}})
        return
    archive = root / 'CrisisLexT26-v1.0.zip'
    download(CRISISLEX_URL, archive, CRISISLEX_SHA256, MAX_BYTES[dataset])
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(root, members=[m for m in bundle.namelist() if m.startswith('CrisisLexT26/') and '..' not in m])
    for split, events in CRISISLEX_SPLITS.items():
        records = sample(load_crisislex(root / 'CrisisLexT26', events), SAMPLE[split], SEED)
        write_gold(dataset, split, crisislex_gold(records, f'CrisisLexT26 {split} (seed {SEED})'), records,
                   {'events': {r['id']: r['event'] for r in records}})


def run_collect(dataset, split, workers):
    gold = json.loads((data(dataset) / f'{split}.json').read_text(encoding='utf-8'))
    records = [{**r, 'event': gold['events'][r['id']]} for r in gold['records']]
    written = collect(Providers(), records, data(dataset) / f'jev-{split}.jsonl', workers=workers)
    print(f'{dataset} {split}: {written} new rows')


def _rows(dataset, split):
    rows = [json.loads(line) for line in (data(dataset) / f'jev-{split}.jsonl').read_text(encoding='utf-8').splitlines()
            if line.strip()]
    expected = len(json.loads((data(dataset) / f'{split}.json').read_text(encoding='utf-8'))['records'])
    if len(rows) != expected:
        raise SystemExit(f'{dataset} {split}: {len(rows)} of {expected} records collected; finish collect first')
    return rows


def _baseline(dataset, split):
    gold = json.loads((data(dataset) / f'{split}.json').read_text(encoding='utf-8'))
    result = evaluate(Providers(), 'baseline', gold, max_records=len(gold['records']))
    return {'relevance': result['relevance'], 'coverage': result['coverage']}


def calibrate(dataset):
    calibration, test = _rows(dataset, 'calibration'), _rows(dataset, 'test')
    chosen = choose_thresholds(calibration)
    by_event = {}
    for row in test:
        by_event.setdefault(row['event'], []).append(row)
    report = {
        'dataset': dataset, 'seed': SEED if dataset == 'crisislex' else None,
        'splits': CRISISLEX_SPLITS if dataset == 'crisislex' else DSM_FILES,
        'models': sorted({r['model'] for r in calibration + test if r['model']}),
        'criterion': 'most decided records with the one-sided 95% Clopper-Pearson upper bound of the error rate <= 5% '
                     'for accepted and for rejected decisions, each',
        'chosen': {'accept': chosen['accept'], 'reject': chosen['reject']} if chosen else None,
        'calibration': chosen['calibration'] if chosen else None,
        'test': simulate(test, chosen['accept'], chosen['reject']) if chosen else None,
        'test_by_event': {event: simulate(rows, chosen['accept'], chosen['reject'])
                          for event, rows in by_event.items()} if chosen else None,
        'previous': {'thresholds': PREVIOUS, 'calibration': simulate(calibration, **PREVIOUS),
                     'test': simulate(test, **PREVIOUS)},
        'baseline_lexicon': {split: _baseline(dataset, split) for split in SPLITS},
        'rows': f'reports/evidence/jev-rows-{dataset}.jsonl',
    }
    evidence = ROOT / 'reports' / 'evidence'
    (evidence / f'jev-calibration-{dataset}.json').write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n',
                                                               encoding='utf-8')
    # One answer per line (id, label, outcome, probabilities, model; no tweet text): thresholds can be re-chosen
    # from these rows without paying for Jev calls again.
    (evidence / f'jev-rows-{dataset}.jsonl').write_text(
        ''.join(json.dumps({**row, 'split': split}, ensure_ascii=False) + '\n'
                for split, rows in (('calibration', calibration), ('test', test)) for row in rows), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('models', 'chosen', 'calibration', 'test')}, indent=1))
    if chosen is None:
        raise SystemExit('No threshold pair meets the error bound on the calibration split')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['fetch', 'collect', 'calibrate'])
    parser.add_argument('--dataset', choices=DATASETS, required=True)
    parser.add_argument('--split', choices=SPLITS)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.command == 'fetch':
        fetch(args.dataset)
    elif args.command == 'calibrate':
        calibrate(args.dataset)
    elif not args.split:
        parser.error('collect requires --split')
    else:
        run_collect(args.dataset, args.split, args.workers)
