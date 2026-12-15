"""Diagnostic metrics against user-supplied annotated gold, plus a linking check whose labels come from source metadata."""
import hashlib
import json
import math
import sqlite3
from pathlib import Path

from .nlp import _instant, distance_km, extract, score_candidate, source_difference

def validate_gold(data):
    if not isinstance(data, dict) or not isinstance(data.get('records'), list) or not 1 <= len(data['records']) <= 500:
        raise ValueError('Gold must be an object with 1–500 records')
    if not isinstance(data.get('name'), str) or not 1 <= len(data['name']) <= 120:
        raise ValueError('Gold name is required (maximum 120 characters)')
    if not isinstance(data.get('synthetic', False), bool):
        raise ValueError('Gold synthetic flag must be a boolean')
    ids = set()
    for row in data['records']:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] in ids:
            raise ValueError('Gold records require unique string IDs')
        ids.add(row['id'])
        if not isinstance(row.get('text'), str) or not 0 < len(row['text']) <= 30000 or not isinstance(row.get('relevant'), bool):
            raise ValueError('Gold text and boolean relevance are required')
        if not isinstance(row.get('spans'), list) or not isinstance(row.get('event_types'), list):
            raise ValueError('Gold spans and event_types are required')
        for span in row['spans']:
            if not isinstance(span, dict) or not isinstance(span.get('start'), int) or not isinstance(span.get('end'), int) or not 0 <= span['start'] < span['end'] <= len(row['text']) or not isinstance(span.get('event_type'), str):
                raise ValueError('Gold spans require valid offsets and event_type')
        if row.get('incident') is not None and not isinstance(row['incident'], str):
            raise ValueError('Gold incident IDs must be strings or null')
    return data


def metric(tp, fp, fn):
    precision = tp/(tp+fp) if tp+fp else None
    recall = tp/(tp+fn) if tp+fn else None
    f1 = 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None
    return {'precision':precision,'recall':recall,'f1':f1,'tp':tp,'fp':fp,'fn':fn}


def evaluate(providers, provider, gold):
    if gold is None:
        raise ValueError('Annotated gold is required; NCrisis has no built-in evaluation data')
    rows = validate_gold(gold)['records']
    predicted = []
    rel = [0, 0, 0]
    spans = [0, 0, 0]
    for row in rows:
        events, _model = providers.analyze(provider, row['text'], language=row.get('language', 'unknown'))
        expected, actual = row['relevant'], bool(events)
        rel[0] += expected and actual
        rel[1] += not expected and actual
        rel[2] += expected and not actual
        ps = {(e['start'], e['end'], e['event_type']) for e in events}
        gs = {(e['start'], e['end'], e['event_type']) for e in row['spans']}
        spans[0] += len(ps & gs)
        spans[1] += len(ps - gs)
        spans[2] += len(gs - ps)
        for e in events:
            e['event_time'] = row.get('event_time')
        predicted.append(events)
    pair = [0, 0, 0]
    considered = decided = false_merges = 0
    for i, row in enumerate(rows):
        for j in range(i):
            if not row.get('incident') or not rows[j].get('incident'):
                continue
            considered += 1
            truth = row['incident'] == rows[j]['incident']
            if not predicted[i] or not predicted[j]:
                if truth:
                    pair[2] += 1
                continue
            decision = score_candidate(predicted[i][0], predicted[j][0])['decision']
            decided += decision != 'uncertain'
            match = decision == 'same_candidate'
            pair[0] += truth and match
            pair[1] += not truth and match
            pair[2] += truth and not match
            false_merges += not truth and match
    synthetic = gold.get('synthetic', False)
    origin = 'Uploaded synthetic examples.' if synthetic else 'Uploaded annotations are not independently verified.'
    return {
        'name': gold['name'],
        'records_hash': hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        'synthetic': synthetic, 'provider': provider, 'records': len(rows),
        'relevance': metric(*rel), 'spans': metric(*spans), 'pairs': metric(*pair),
        'pair_coverage': decided/considered if considered else None,
        'pair_count': considered, 'false_merges': false_merges,
        'limitations': f'Diagnostic only. {origin} Exact sentence-span scoring; pair scoring uses first mention per matched record. Not corpus-wide accuracy, general NER, or causal evidence.',
    }


# Distant supervision for linking: source coordinates and origin times label USGS/GDACS earthquake identity;
# predictions come from the text pipeline. The gold is never fed to the scorer under evaluation.
GOLD_MAX_KM = 50
GOLD_MAX_SECONDS = 120
OPERATING_THRESHOLD = 0.86
SWEEP = [round(0.3 + 0.05*i, 2) for i in range(14)]


def load_linking_documents(path):
    """Read the latest version of each USGS and GDACS record without creating or changing the database."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f'Database {path} does not exist')
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    try:
        rows = db.execute('''SELECT source_namespace, source_id, text, lat, lon, event_time FROM documents
            WHERE rowid IN (SELECT max(rowid) FROM documents WHERE source_namespace IN ('usgs','gdacs')
                            GROUP BY source_namespace, source_id)''').fetchall()
    finally:
        db.close()
    return [dict(r) for r in rows]


def _seconds(a, b):
    start, end = _instant(a['event_time']), _instant(b['event_time'])
    return abs((start-end).total_seconds()) if start and end else None


def _mention(document, source_time):
    found = next((m for m in extract(document['text']) if m['event_type'] == 'earthquake'), None)
    if found is not None:
        found['event_time'] = document['event_time'] if source_time else None
    return found


def _configuration(pairs, mentions, source_time):
    scored = []
    for left, right, truth in pairs:
        a, b = mentions[source_time][id(left)], mentions[source_time][id(right)]
        scored.append((left, right, truth, score_candidate(a, b) if a and b else None))
    def counts(predict):
        tp = sum(truth and predict(s) for _, _, truth, s in scored)
        fp = sum(not truth and predict(s) for _, _, truth, s in scored)
        fn = sum(truth and not predict(s) for _, _, truth, s in scored)
        return metric(tp, fp, fn)
    point = {'threshold': OPERATING_THRESHOLD, **counts(lambda s: bool(s) and s['decision'] == 'same_candidate')}
    sweep = [{'threshold': t, **counts(lambda s, t=t: bool(s) and s['score'] >= t)} for t in SWEEP]
    # Rank each GDACS earthquake's true USGS match among all USGS candidates; ties count against the match.
    by_query = {}
    for _, right, truth, s in scored:
        by_query.setdefault(id(right), []).append((truth, s['score'] if s else 0.0))
    ranks = []
    for candidates in by_query.values():
        true_scores = [score for truth, score in candidates if truth]
        if true_scores:
            best = max(true_scores)
            ranks.append(1 + sum(score >= best for truth, score in candidates if not truth))
    ranking = {'queries': len(ranks), 'hits_at_1': sum(r == 1 for r in ranks)/len(ranks) if ranks else None,
               'mrr': sum(1/r for r in ranks)/len(ranks) if ranks else None}
    # Production drops a 'different' pair before review, so these true pairs would never reach a person.
    discarded = sum(truth and bool(s) and s['decision'] == 'different' for _, _, truth, s in scored)
    return {'operating_point': point, 'threshold_sweep': sweep, 'ranking': ranking, 'positives_discarded': discarded}


def evaluate_linking(documents, max_km=GOLD_MAX_KM, max_seconds=GOLD_MAX_SECONDS):
    usgs = [d for d in documents if d['source_namespace'] == 'usgs' and None not in (d['lat'], d['lon'], d['event_time'])]
    gdacs = [d for d in documents if d['source_namespace'] == 'gdacs' and d['source_id'].startswith('EQ-')
             and None not in (d['lat'], d['lon'], d['event_time'])]
    pairs, negatives_km, negatives_s, positives_km, positives_s = [], [], [], [], []
    for left in usgs:
        for right in gdacs:
            km, seconds = distance_km(left, right), _seconds(left, right)
            truth = seconds is not None and km <= max_km and seconds <= max_seconds
            pairs.append((left, right, truth))
            (positives_km if truth else negatives_km).append(km)
            if seconds is not None:
                (positives_s if truth else negatives_s).append(seconds)
    linked = usgs + gdacs
    mentions = {flag: {id(d): _mention(d, flag) for d in linked} for flag in (False, True)}
    located = sum(bool(m and m['locations']) for m in mentions[False].values())
    kept = [(l, r, truth) for l, r, truth in pairs if not source_difference(l, r)]
    return {
        'name': 'USGS-GDACS earthquake identity (distant supervision)',
        'gold': {'labels': 'source coordinates and origin time', 'max_km': max_km, 'max_seconds': max_seconds,
                 'usgs': len(usgs), 'gdacs_earthquakes': len(gdacs), 'pairs': len(pairs), 'positives': len(positives_km),
                 'farthest_positive_km': round(max(positives_km), 3) if positives_km else None,
                 'farthest_positive_seconds': round(max(positives_s), 3) if positives_s else None,
                 'closest_negative_km': round(min(negatives_km), 3) if negatives_km else None,
                 'closest_negative_seconds': round(min(negatives_s), 3) if negatives_s else None},
        'extraction': {'documents': len(linked), 'with_earthquake_mention': sum(m is not None for m in mentions[False].values()),
                       'with_location': located},
        'configurations': {'text_only': _configuration(pairs, mentions, False),
                           'source_time': _configuration(pairs, mentions, True)},
        'metadata_rules': {'pairs_kept': len(kept), 'positives_kept': sum(truth for _, _, truth in kept)},
        'limitations': ('Silver labels from source metadata, not human annotation. Source text partly renders the same '
                        'metadata (place, magnitude), so this measures whether the text pipeline recovers source identity, '
                        'not general incident linking. Metadata-rule retention is true by construction. The threshold '
                        'sweep is in-sample: a best threshold chosen here is not a held-out result.'),
    }
