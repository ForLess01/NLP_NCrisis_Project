"""Diagnostic metrics against user-supplied annotated gold. There is no built-in gold."""
import hashlib
import json

from .nlp import extract, score_candidate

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
