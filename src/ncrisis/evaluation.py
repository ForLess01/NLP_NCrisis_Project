"""Diagnostic metrics against user-supplied annotated gold, plus a linking check whose labels come from source metadata."""
import collections
import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path

from .providers import ProviderError
from .stats import upper_bound
from .nlp import (SOURCE_LINK_THRESHOLD, STRONG_LINK_THRESHOLD, _instant, _place_key, distance_km, extract, score_candidate,
                  source_difference)

def validate_gold(data, max_records=500):
    """Uploads keep the 500-record cap; local command-line evaluation may raise it."""
    if not isinstance(data, dict) or not isinstance(data.get('records'), list) or not 1 <= len(data['records']) <= max_records:
        raise ValueError(f'Gold must be an object with 1–{max_records} records')
    if not isinstance(data.get('name'), str) or not 1 <= len(data['name']) <= 120:
        raise ValueError('Gold name is required (maximum 120 characters)')
    if not isinstance(data.get('synthetic', False), bool):
        raise ValueError('Gold synthetic flag must be a boolean')
    if not isinstance(data.get('spans_annotated', True), bool):
        raise ValueError('Gold spans_annotated flag must be a boolean')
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


# Errors that would repeat on every record: the run stops instead of reporting them as coverage.
RUN_STOPPING_ERRORS = {'disabled_by_user', 'unconfigured', 'unknown_provider', 'http_401', 'http_403'}


def evaluate(providers, provider, gold, max_records=500):
    if gold is None:
        raise ValueError('Annotated gold is required; NCrisis has no built-in evaluation data')
    rows = validate_gold(gold, max_records)['records']
    predicted, decided_rows = [], []
    outcomes = collections.Counter()
    rel = [0, 0, 0]
    spans = [0, 0, 0]
    for row in rows:
        try:
            events, _model = providers.analyze(provider, row['text'], language=row.get('language', 'unknown'))
        except ProviderError as exc:
            if str(exc) in RUN_STOPPING_ERRORS:
                raise
            # An abstaining or failing provider made no prediction: count it as lost coverage, never as a negative.
            outcomes[str(exc)] += 1
            continue
        outcomes['decided'] += 1
        decided_rows.append(row)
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
    for i, row in enumerate(decided_rows):
        for j in range(i):
            if not row.get('incident') or not decided_rows[j].get('incident'):
                continue
            considered += 1
            truth = row['incident'] == decided_rows[j]['incident']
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
        # Relevance-only gold (spans_annotated: false) has no span annotation to score against.
        'relevance': metric(*rel), 'spans': metric(*spans) if gold.get('spans_annotated', True) else None, 'pairs': metric(*pair),
        'pair_coverage': decided/considered if considered else None,
        'pair_count': considered, 'false_merges': false_merges,
        'outcomes': dict(outcomes), 'coverage': outcomes['decided']/len(rows),
        'limitations': f'Diagnostic only. {origin} Metrics cover decided records; coverage is the decided share. Exact sentence-span scoring; pair scoring uses first mention per matched record. Not corpus-wide accuracy, general NER, or causal evidence.',
    }


# Distant supervision for linking: source coordinates and origin times label USGS/GDACS earthquake identity;
# predictions come from the text pipeline. The gold is never fed to the scorer under evaluation.
GOLD_MAX_KM = 50
GOLD_MAX_SECONDS = 120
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
    # The threshold production applies: calibrated for timed USGS-GDACS pairs, policy for pairs without times.
    threshold = SOURCE_LINK_THRESHOLD if source_time else STRONG_LINK_THRESHOLD
    scored = []
    for left, right, truth in pairs:
        a, b = mentions[source_time][id(left)], mentions[source_time][id(right)]
        scored.append((left, right, truth, score_candidate(a, b, threshold) if a and b else None))
    def counts(predict):
        tp = sum(truth and predict(s) for _, _, truth, s in scored)
        fp = sum(not truth and predict(s) for _, _, truth, s in scored)
        fn = sum(truth and not predict(s) for _, _, truth, s in scored)
        return metric(tp, fp, fn)
    point = {'threshold': threshold, **counts(lambda s: bool(s) and s['decision'] == 'same_candidate')}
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


def choose_link_threshold(pairs, max_error=0.05, confidence=0.95):
    """Pick the strong-recommendation threshold that recommends the most true pairs while the one-sided upper
    confidence bound of the wrong-recommendation rate stays at or below max_error. Each pair carries its label
    (truth), production score and whether anything but the score blocks a recommendation (eligible)."""
    best = None
    # Every value the score can take: 0.20 (no text, place or time evidence) to 1.00.
    for threshold in [round(0.2 + 0.01*i, 2) for i in range(81)]:
        result = link_threshold_report(pairs, threshold, confidence)
        if result['recommended'] and result['upper_bound'] <= max_error:
            if best is None or (result['true_recommended'], threshold) > (best['true_recommended'], best['threshold']):
                best = result
    if best is None:
        return None
    return {'threshold': best['threshold'], 'max_error': max_error, 'confidence': confidence, 'calibration': best}


def link_threshold_report(pairs, threshold, confidence=0.95):
    recommended = [p for p in pairs if p['eligible'] and p['score'] >= threshold]
    wrong = sum(not p['truth'] for p in recommended)
    positives = sum(p['truth'] for p in pairs)
    return {'threshold': threshold, 'pairs': len(pairs), 'positives': positives, 'recommended': len(recommended),
            'wrong': wrong, 'true_recommended': len(recommended) - wrong,
            'recall': (len(recommended) - wrong) / positives if positives else None,
            'upper_bound': upper_bound(wrong, len(recommended), confidence)}


def production_link_pairs(documents, max_km=GOLD_MAX_KM, max_seconds=GOLD_MAX_SECONDS):
    """USGS x GDACS earthquake pairs that the source-metadata rules let through to scoring, as production sees them,
    each with its metadata label, production score (text plus source event time) and eligibility for a strong
    recommendation apart from the score."""
    usgs = [d for d in documents if d['source_namespace'] == 'usgs' and None not in (d['lat'], d['lon'], d['event_time'])]
    gdacs = [d for d in documents if d['source_namespace'] == 'gdacs' and d['source_id'].startswith('EQ-')
             and None not in (d['lat'], d['lon'], d['event_time'])]
    mentions = {id(d): _mention(d, True) for d in usgs + gdacs}
    pairs = []
    for left in usgs:
        for right in gdacs:
            if source_difference(left, right):
                continue
            seconds = _seconds(left, right)
            truth = seconds is not None and distance_km(left, right) <= max_km and seconds <= max_seconds
            a, b = mentions[id(left)], mentions[id(right)]
            scored = score_candidate(a, b) if a and b else None
            pairs.append({'usgs': left['source_id'], 'gdacs': right['source_id'], 'truth': truth,
                          'score': scored['score'] if scored else 0.0,
                          'eligible': bool(scored) and score_candidate(a, b, threshold=0.0)['decision'] == 'same_candidate'})
    return pairs


# COEN-INDECI hazard names (report titles) mapped to the extractor's six event types. Hazards outside
# that taxonomy (frost, swell, transport accidents...) map to None and are not scored for type.
INDECI_HAZARDS = [
    (r'INCENDIO', 'fire'),
    (r'INUNDACI[ÓO]N|DESBORDE', 'flood'),
    (r'HUAICO|DESLIZAMIENTO|DERRUMBE|DESPRENDIMIENTO|ALUD', 'landslide'),
    (r'SISMO|TERREMOTO', 'earthquake'),
    (r'LLUVIAS?|PRECIPITACI|GRANIZADA|NEVADA|VIENTOS? FUERTES?|TORMENTA', 'storm'),
    (r'SEQU[ÍI]A|D[ÉE]FICIT H[ÍI]DRICO', 'drought'),
]


def indeci_gold(report):
    """Distant labels for one COEN-INDECI report: hazard type from its title, places from its tables."""
    hits = [(match.start(), kind) for pattern, kind in INDECI_HAZARDS for match in [re.search(pattern, report['title'])] if match]
    return {'event_type': min(hits)[1] if hits else None, **report['location']}


def indeci_extraction(reports, extract_fn=extract):
    """Extraction measured on the narrative (description and context, never the title) against distant labels."""
    types = collections.Counter()
    places = {level: collections.Counter() for level in ('department', 'province', 'district')}
    for report in reports:
        gold = indeci_gold(report)
        mentions = extract_fn(f"{report['description']}\n\n{report['context']}".strip())
        predicted = {mention['event_type'] for mention in mentions}
        if gold['event_type'] is None:
            types['out_of_taxonomy'] += 1
        else:
            types['scored'] += 1
            types['correct' if gold['event_type'] in predicted else 'no_event' if not predicted else 'wrong_only'] += 1
            # A correct report may still carry other types (rain that caused a flood): counted, not hidden.
            types['correct_with_other_types'] += gold['event_type'] in predicted and len(predicted) > 1
        found = {_place_key(loc['value']) for mention in mentions for loc in mention['locations']}
        for level, counter in places.items():
            if gold[level]:
                counter['labeled'] += 1
                counter['found'] += _place_key(gold[level]) in found
    result = {'reports': len(reports),
              'event_type': {key: types[key] for key in ('scored', 'correct', 'correct_with_other_types', 'no_event',
                                                         'wrong_only', 'out_of_taxonomy')}}
    for level, counter in places.items():
        result[level] = {'labeled': counter['labeled'], 'found': counter['found'],
                         'recall': round(counter['found'] / counter['labeled'], 3) if counter['labeled'] else None}
    return result


def _indeci_text(report):
    """The document text production stores for a COEN-INDECI report."""
    return '\n\n'.join(part for part in (report['title'], report['description'], report.get('context')) if part)


def _incidents(reports):
    """Report number -> incident root, joining reports through the COEN's own citations (transitively).

    A cited report outside the evaluated set still joins the reports that cite it.
    """
    parent = {number: number for r in reports for number in (r['number'], *r.get('previous', []))}

    def root(number):
        while parent[number] != number:
            parent[number] = parent[parent[number]]
            number = parent[number]
        return number
    for report in reports:
        for cited in report.get('previous', []):
            parent[root(report['number'])] = root(cited)
    return {number: root(number) for number in parent}


def indeci_link_pairs(reports, source_time=True):
    """Each report paired with every earlier report, as production would see them arrive: label from the
    citations, score from the production linker (best mention pair), eligibility apart from the score."""
    incident = _incidents(reports)
    mentions = {}
    for report in reports:
        found = extract(_indeci_text(report))
        for mention in found:
            mention['event_time'] = report.get('event_time') if source_time else None
        mentions[report['number']] = found
    ordered = sorted(reports, key=lambda r: int(r['number']))
    pairs = []
    for i, query in enumerate(ordered):
        for candidate in ordered[:i]:
            best = None
            for a in mentions[query['number']]:
                for b in mentions[candidate['number']]:
                    scored = score_candidate(a, b, threshold=0.0)
                    if scored['decision'] != 'different' and (best is None or scored['score'] > best['score']):
                        best = scored
            pairs.append({'query': query['number'], 'candidate': candidate['number'],
                          'truth': incident[query['number']] == incident[candidate['number']],
                          'score': best['score'] if best else 0.0,
                          'eligible': bool(best) and best['decision'] == 'same_candidate'})
    return pairs


def indeci_linking(reports, source_time=True, pairs=None):
    """Ranking of each report's earlier reports, and the strong-recommendation policy threshold on the same pairs."""
    pairs = indeci_link_pairs(reports, source_time) if pairs is None else pairs
    by_query = collections.defaultdict(list)
    for pair in pairs:
        by_query[pair['query']].append(pair)
    ranks = []
    for candidates in by_query.values():
        true_scores = [p['score'] for p in candidates if p['truth']]
        if true_scores:
            # Ties count against the true incident.
            ranks.append(1 + sum(p['score'] >= max(true_scores) for p in candidates if not p['truth']))
    return {'pairs': len(pairs), 'positives': sum(p['truth'] for p in pairs),
            'ranking': {'queries': len(ranks), 'hits_at_1': round(sum(r == 1 for r in ranks) / len(ranks), 3) if ranks else None,
                        'mrr': round(sum(1 / r for r in ranks) / len(ranks), 3) if ranks else None},
            'at_policy_threshold': link_threshold_report(pairs, STRONG_LINK_THRESHOLD)}
