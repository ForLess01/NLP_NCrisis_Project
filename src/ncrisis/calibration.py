"""Collect Jev probabilities on labeled data so decision thresholds are chosen offline, on held-out events."""
import collections
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .evaluation import RUN_STOPPING_ERRORS
from .providers import ProviderError
from .stats import upper_bound


def _probabilities(evidence):
    return {key: answer['probability'] for key, answer in ((evidence or {}).get('answers') or {}).items()}


def collect(providers, records, out, workers=4):
    """Call Jev once per record not already in the JSONL file `out`, appending one row per answer.

    Rows are written as they arrive, so an interrupted run resumes without paying for a record twice. Errors that
    would repeat on every record (rejected credentials, an unconfigured route) stop the run.
    """
    out = Path(out)
    done = {json.loads(line)['id'] for line in out.read_text(encoding='utf-8').splitlines() if line.strip()} if out.exists() else set()
    todo = [r for r in records if r['id'] not in done]
    stop = threading.Event()

    def one(record):
        if stop.is_set():
            return None
        try:
            events, model = providers.analyze('jev', record['text'], language=record.get('language', 'unknown'))
            outcome, evidence = 'decided', events.provider_evidence
        except ProviderError as exc:
            if str(exc) in RUN_STOPPING_ERRORS:
                stop.set()
                raise
            outcome, evidence, model = str(exc), exc.evidence, exc.model
        return {'id': record['id'], 'event': record.get('event'), 'relevant': record['relevant'],
                'outcome': outcome, 'probabilities': _probabilities(evidence), 'model': model}

    written, failure = 0, None
    with open(out, 'a', encoding='utf-8') as sink, ThreadPoolExecutor(max_workers=workers) as pool:
        for future in [pool.submit(one, record) for record in todo]:
            try:
                row = future.result()
            except ProviderError as exc:
                failure = failure or exc
                continue
            if row is not None:
                sink.write(json.dumps(row, ensure_ascii=False) + '\n')
                sink.flush()
                written += 1
    if failure:
        raise failure
    return written


def simulate(rows, accept, reject, confidence=0.95):
    """Apply the production Jev rule (Providers.analyze) to stored probabilities."""
    outcomes = collections.Counter()
    accepted = accepted_wrong = rejected = rejected_wrong = 0
    for row in rows:
        probabilities = row['probabilities']
        if not probabilities:
            outcomes['no_probabilities'] += 1
            continue
        if any(reject < p < accept for p in probabilities.values()):
            outcomes['provider_uncertain'] += 1
            continue
        if 'report_relevance' in probabilities and probabilities['report_relevance'] >= accept:
            outcomes['relevant_event_outside_lexicon'] += 1  # relevant, but no lexicon candidate to cite
            continue
        outcomes['decided'] += 1
        relevant = 'report_relevance' not in probabilities and any(p >= accept for p in probabilities.values())
        if relevant:
            accepted += 1
            accepted_wrong += not row['relevant']
        else:
            rejected += 1
            rejected_wrong += row['relevant']
    total = len(rows)
    return {'accept': accept, 'reject': reject, 'total': total, 'decided': outcomes['decided'],
            'coverage': outcomes['decided'] / total if total else None, 'outcomes': dict(outcomes),
            'accepted': accepted, 'accepted_wrong': accepted_wrong, 'accepted_upper_bound': upper_bound(accepted_wrong, accepted, confidence),
            'rejected': rejected, 'rejected_wrong': rejected_wrong, 'rejected_upper_bound': upper_bound(rejected_wrong, rejected, confidence)}


def choose_thresholds(rows, max_error=0.05, confidence=0.95):
    """Pick accept/reject thresholds that decide the most rows while, for each non-empty decision kind,
    the one-sided upper confidence bound of its error rate stays at or below max_error.
    Ties go to the lower combined bound, then to the more conservative pair. Returns None when no pair qualifies."""
    best = None
    for accept in [round(0.5 + 0.01*i, 2) for i in range(1, 51)]:
        for reject in [round(0.01*i, 2) for i in range(0, 50)]:
            result = simulate(rows, accept, reject, confidence)
            if not result['decided']:
                continue
            bounds = [result[f'{kind}_upper_bound'] for kind in ('accepted', 'rejected') if result[kind]]
            if max(bounds) > max_error:
                continue
            key = (result['decided'], -sum(bounds), accept, -reject)
            if best is None or key > best[0]:
                best = (key, result)
    if best is None:
        return None
    result = best[1]
    return {'accept': result['accept'], 'reject': result['reject'], 'max_error': max_error, 'confidence': confidence,
            'calibration': result}
