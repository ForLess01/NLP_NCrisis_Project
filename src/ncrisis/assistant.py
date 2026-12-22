"""Retrieve active, citable observations. The browser supplies IDs, never trusted history."""
from collections import defaultdict
from datetime import date, timedelta
import re
import unicodedata

from . import neural
from .nlp import EVENTS


WINDOW = 500
MAX_SOURCES = 6
STOP = set('''a de el la en y que un una por los las del lo al hay hubo paso ocurrio reportes
reportan dicen se sobre con cuantas cuantos donde fueron han sido mostrar muestrame me
como fueron afectadas afectados registraron what happened how many were are reports the in
on near did to of at and about there tell me show please is was have affected from'''.split())
UNITS = {
    'homes': {'homes', 'home', 'houses', 'house', 'viviendas', 'vivienda', 'casas', 'casa'},
    'injured': {'injured', 'heridos', 'heridas', 'herido', 'lesionados'},
    'deaths': {'deaths', 'dead', 'muertos', 'fallecidos'},
    'people': {'people', 'personas'}, 'families': {'families', 'familias'}
}
UNIT = {word: key for key, words in UNITS.items() for word in words}
NEEDS = {'agua': 'water', 'water': 'water', 'food': 'food', 'alimentos': 'food',
         'medicine': 'medicine', 'medicinas': 'medicine', 'shelter': 'shelter', 'refugio': 'shelter'}
SPANISH = {'flood': 'Inundación', 'earthquake': 'Sismo', 'fire': 'Incendio', 'storm': 'Tormenta',
           'landslide': 'Deslizamiento', 'drought': 'Sequía', 'homes': 'viviendas', 'injured': 'heridos',
           'deaths': 'fallecidos', 'people': 'personas', 'families': 'familias', 'water': 'agua',
           'medicine': 'medicinas', 'shelter': 'refugio', 'food': 'alimentos'}


def fold(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold()) if not unicodedata.combining(c))


def words(value):
    return set(re.findall(r'\w+', fold(value)))


def places(row):
    names = [loc['value'] for loc in row['data']['locations']]
    if row['country']:
        names.append(row['country'])
    return {fold(name) for name in names}


def date_filter(query):
    dates = set(re.findall(r'\b\d{4}-\d\d-\d\d\b', query))
    years = set(re.findall(r'\b(?:19|20)\d{2}\b', query))
    today = date.today()
    if re.search(r'\b(?:hoy|today)\b', query):
        dates.add(today.isoformat())
    if re.search(r'\b(?:ayer|yesterday)\b', query):
        dates.add((today - timedelta(days=1)).isoformat())
    recent = re.search(r'\b(?:ultim[oa]s?|last|past)\s+(?:(\d{1,3})\s+)?(semanas?|weeks?|dias?|days?)\b', query)
    if recent:
        count = int(recent[1] or (2 if recent[2].endswith('s') else 1))
        days = count * (7 if recent[2].startswith(('semana', 'week')) else 1)
        start = (today - timedelta(days=days-1)).isoformat()
        return lambda value: start <= value[:10] <= today.isoformat()
    if dates:
        return lambda value: value[:10] in dates
    if years:
        return lambda value: value[:4] in years
    return None


def retrieve(rows, question, context, engine):
    q = fold(question)
    terms = words(q) - STOP
    kinds = {kind for kind, pattern in EVENTS.items() if re.search(pattern, q)}
    if terms & {'temblo', 'temblor', 'temblores', 'telurico', 'tremor', 'quake'}:
        kinds.add('earthquake')
    units = {UNIT[t] for t in terms if t in UNIT}
    needs = {NEEDS[t] for t in terms if t in NEEDS}
    wants_needs = bool(needs or terms & {'need', 'needs', 'necesitan', 'necesidades', 'requieren', 'necesita'})
    wants_count = bool(units or re.search(r'\b(cuant[oa]s|how many|cifras|counts?)\b', q))
    in_period = date_filter(q)
    known = {name for row in rows for name in places(row) if re.search(rf'\b{re.escape(name)}\b', q)}
    # A named location must match literally. Similarity alone cannot move an event to another city.
    locations = re.findall(r'\b(?:en|cerca de|in|near)\s+([a-z]+(?:\s+(?!(?:y|and|durante|el|en|in|on|del|hoy|ayer|last|today|yesterday|que|con|se|fue|were|was)\b)[a-z]+){0,2})', q)
    locations = [name for name in locations if name.split()[0] not in {'la', 'el', 'los', 'las', 'the', 'ese', 'esa'}]
    if not (kinds or units or wants_needs or known or locations or in_period) and engine == 'minilm':
        # Short questions can match an event description better than a long report.
        sims = neural.similarities(question, [ref for _, ref in neural.REFERENCES])
        best = max(range(len(sims)), key=sims.__getitem__)
        concept = neural.REFERENCES[best][0]
        if sims[best] >= 0.47 and concept != 'other':
            kinds.add(concept)
    follow = context and not (known or locations or kinds) and (
        wants_count or (wants_needs and not needs) or re.search(r'^(?:¿?(?:y |cuando|que mas)|and |when|what else)', q))
    broad = bool(terms & {'emergencias', 'incidentes', 'emergencies', 'incidents', 'resumen', 'overview', 'summary'})
    candidates = []
    for row in rows:
        data = row['data']
        quote = data['evidence']
        if neural.NON_EVENT.search(quote) or (follow and row['mention_id'] not in context):
            continue
        if kinds and row['event_type'] not in kinds:
            continue
        if in_period and not in_period(row['event_time'] or ''):
            continue
        tokens = words(quote + ' ' + (row['country'] or ''))
        if known and not (known & places(row) or any(set(n.split()) <= tokens for n in known)):
            continue
        if locations and not any(words(name) <= tokens for name in locations):
            continue
        quantities = [c['value'] for c in data['claims'] if c['kind'] == 'quantity']
        requested = {NEEDS.get(c['value']) for c in data['claims'] if c['kind'] == 'need'}
        if wants_count and not any(not units or UNIT.get(c['unit']) in units for c in quantities):
            continue
        if wants_needs and (not requested or (needs and not needs & requested)):
            continue
        hits = len(terms & tokens)
        anchored = bool(follow or broad or kinds or known or locations or in_period or units or wants_needs)
        candidates.append((row, hits, anchored))
    if not candidates:
        return []
    scores = (neural.similarities(question, [r['data']['evidence'][:900] for r, _, _ in candidates])
              if engine == 'minilm' else [None] * len(candidates))
    ranked = []
    for (row, hits, anchored), cosine in zip(candidates, scores):
        if not anchored and not hits and (cosine is None or cosine < 0.38):
            continue
        ranked.append(((cosine or 0) + 0.15 * hits, row, cosine))
    sources = []
    seen = set()
    for _, row, cosine in sorted(ranked, key=lambda item: -item[0]):
        data = row['data']
        key = row['document_id'], data['start'], data['end']
        if key in seen:
            continue
        seen.add(key)
        sources.append({k: v for k, v in row.items() if k != 'data'} | {
            'quote': data['evidence'], 'start': data['start'], 'end': data['end'],
            'locations': [p['value'] for p in data['locations']],
            'quantities': [c['value'] for c in data['claims'] if c['kind'] == 'quantity'],
            'needs': [NEEDS[c['value']] for c in data['claims'] if c['kind'] == 'need'],
            'cosine': round(cosine, 3) if cosine is not None else None,
        })
        if len(sources) == MAX_SOURCES:
            break
    return sources


def differing_counts(sources):
    counts = defaultdict(set)
    for s in sources:
        if not s['locations'] or not s['event_time']:
            continue
        for value in s['quantities']:
            key = (s['event_type'], tuple(map(fold, s['locations'])), s['event_time'][:10],
                   UNIT.get(value['unit'], value['unit']), s['synthetic'])
            counts[key].add(value['quantity'])
    return any(len(values) > 1 for values in counts.values())


def observation(source, es):
    kind = source['event_type']
    title = SPANISH[kind] if es else kind.capitalize()
    place = ', '.join(source['locations']) if source['locations'] else (source.get('country') or '')
    if place:
        title += (' en ' if es else ' in ') + place
    if source['event_time']:
        title += ' · ' + source['event_time'][:10]
    facts = []
    for quantity in source['quantities']:
        unit = UNIT.get(quantity['unit'], quantity['unit'])
        facts.append(f"{quantity['quantity']} {SPANISH.get(unit, unit) if es else unit}")
    if source['needs']:
        facts.append(('Necesidades: ' if es else 'Needs: ') +
                     ', '.join(SPANISH[n] if es else n for n in source['needs']))
    return ' · '.join([title, *facts])


def ask(store, question, context, engine, language, generate):
    question = question.strip()
    if not question:
        raise ValueError('Enter a question')
    if engine == 'minilm' and not neural.installed('minilm'):
        raise neural.ModelUnavailable('MiniLM is not installed. Prepare local models or select keyword search.')
    rows = store.active_evidence(WINDOW + 1)
    sources = retrieve(rows[:WINDOW], question, context, engine)
    es = language == 'es'
    result = {'engine': engine, 'sources': sources, 'truncated': len(rows) > WINDOW,
              'searched': min(WINDOW, len(rows)), 'draft': None}
    if not sources:
        return result | {'status': 'no_evidence', 'answer': (
            'No encontré evidencia suficiente en las menciones analizadas. Prueba con otro lugar o tipo de evento.'
            if es else 'I found no supporting evidence in the analyzed mentions. Try another place or event type.')}
    different = differing_counts(sources)
    summary = []
    if different:
        summary.append('Las fuentes dan cifras distintas para el mismo lugar y día. No las sumes: podrían ser actualizaciones o eventos separados.'
                       if es else 'Reports give different counts for the same place and day. Do not add them: they may be updates or separate events.')
    for i, source in enumerate(sources, 1):
        summary.append(f'[{i}] ' + observation(source, es))
    result.update(status='different_counts' if different else 'supported', answer='\n'.join(summary))
    if generate and not different:
        try:
            result['draft'] = neural.draft(question, sources[0], language)
            if not result['draft']:
                result['draft_notice'] = 'Draft withheld: could not verify it against the source.'
        except neural.ModelUnavailable as exc:
            result['draft_notice'] = str(exc)
    return result
