"""Conservative bilingual lexicon baseline; not a general-purpose NER model."""
import math
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

EVENTS = {
    'flood': r'\b(?:flood(?:ing|s)?|inundaci[oó]n(?:es)?)\b',
    'fire': r'\b(?:fire(?:s)?|wildfire(?:s)?|incendio(?:s)?)\b',
    'earthquake': r'\b(?:earthquake(?:s)?|terremoto(?:s)?|sismo(?:s)?)\b',
    'storm': r'\b(?:storm(?:s)?|hurricane(?:s)?|tormenta(?:s)?|hurac[aá]n(?:es)?)\b',
    'landslide': r'\b(?:landslide(?:s)?|deslizamiento(?:s)?|huaico(?:s)?)\b',
    'drought': r'\b(?:drought|sequ[ií]a)\b',
}
LOCATION = re.compile(r'\b(?:in|near|en|cerca de)\s+([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ-]*(?:\s+(?:[A-ZÁÉÍÓÚÑ][\w-]*|de|del)){0,3})')
QUANTITY = re.compile(r'\b(\d[\d,.]*)\s+(homes?|houses?|deaths?|dead|injured|people|families|viviendas?|casas?|muertos?|heridos?|personas?|familias)\b', re.I)
NEEDS = re.compile(r'\b(?:needs?|requires?|necesita(?:n)?|requiere(?:n)?)\s+(water|food|shelter|medicine|agua|alimentos|refugio|medicinas)\b', re.I)
DATES = re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|today|yesterday|hoy|ayer)\b', re.I)


def evidence(text, start, end, kind, value):
    return {'kind': kind, 'value': value, 'start': start, 'end': end, 'evidence': text[start:end]}


def extract(text, classify=None):
    mentions = []
    for sentence in re.finditer(r'(?:[^.!?\n]|(?<=\d)\.(?=\d))+(?:[.!?]|$)', text):
        fragment = sentence.group()
        found = [(kind, match) for kind, pattern in EVENTS.items() for match in re.finditer(pattern, fragment, re.I)]
        found.sort(key=lambda item: item[1].start())
        if classify:
            inferred = classify(fragment.strip(), bool(found))
            if inferred is None:
                continue
            if not found:
                found = [(inferred, None)]
        for kind, match in found:
            start, end = sentence.start(), sentence.end()
            while start < end and text[start].isspace():
                start += 1
            locations = [evidence(text, sentence.start()+m.start(1), sentence.start()+m.end(1), 'location', m.group(1)) for m in LOCATION.finditer(fragment)]
            claims = [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'quantity', {'quantity': m.group(1), 'unit': m.group(2).lower()}) for m in QUANTITY.finditer(fragment)]
            claims += [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'need', m.group(1).lower()) for m in NEEDS.finditer(fragment)]
            times = [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'time_expression', m.group()) for m in DATES.finditer(fragment)]
            mentions.append({'event_type': kind, 'start': start, 'end': end,
                             'trigger_start': sentence.start()+match.start() if match else None,
                             'trigger_end': sentence.start()+match.end() if match else None,
                             'evidence': text[start:end], 'locations': locations, 'times': times,
                             'claims': claims, 'ambiguous': len({k for k, _ in found}) > 1, 'event_time': None})
    return mentions


def score_candidate(left, right):
    if left['event_type'] != right['event_type']:
        return {'score': 0.0, 'decision': 'different', 'reason': 'Event types differ'}
    lp = {p['value'].casefold() for p in left.get('locations', [])}
    rp = {p['value'].casefold() for p in right.get('locations', [])}
    similarity = SequenceMatcher(None, left['evidence'].casefold(), right['evidence'].casefold()).ratio()
    place = bool(lp & rp)
    if lp and rp and not place:
        return {'score': round(0.2*similarity, 3), 'decision': 'different', 'reason': 'Observed places differ'}
    time_l, time_r = left.get('event_time'), right.get('event_time')
    time_match = bool(time_l and time_r and time_l == time_r)
    time_conflict = bool(time_l and time_r and time_l != time_r)
    score = 0.2 + 0.3*similarity + 0.3*place + 0.2*time_match
    decision = 'same_candidate' if score >= 0.86 and not time_conflict and not left.get('ambiguous') and not right.get('ambiguous') else 'uncertain'
    return {'score': round(score, 3), 'decision': decision, 'reason': 'Type/text/place/time evidence; unknown time or place requires review' if decision == 'uncertain' else 'Strong candidate evidence; not causal proof'}


# Sources whose record IDs each denote one distinct real-world event.
DISTINCT_EVENT_SOURCES = ('usgs', 'gdacs')
SOURCE_DISTANCE_KM = 300
SOURCE_ORIGIN_HOURS = 1


def _instant(value):
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (AttributeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def source_difference(left, right):
    """Return a reason when source metadata already proves two documents describe different events."""
    if left['source_namespace'] == right['source_namespace'] in DISTINCT_EVENT_SOURCES and left['source_id'] != right['source_id']:
        return 'The source assigns distinct event IDs'
    if None not in (left['lat'], left['lon'], right['lat'], right['lon']):
        p1, p2 = math.radians(left['lat']), math.radians(right['lat'])
        dp, dl = p2-p1, math.radians(right['lon']-left['lon'])
        km = 2*6371*math.asin(math.sqrt(math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2))
        if km > SOURCE_DISTANCE_KM:
            return f'Source coordinates are {round(km)} km apart'
    if left['source_namespace'] in DISTINCT_EVENT_SOURCES and right['source_namespace'] in DISTINCT_EVENT_SOURCES:
        # Both report precise origin times; report dates from other sources are not comparable.
        start, end = _instant(left.get('event_time')), _instant(right.get('event_time'))
        if start and end and abs((start-end).total_seconds()) > SOURCE_ORIGIN_HOURS*3600:
            return f'Source origin times are {round(abs((start-end).total_seconds())/3600, 1)} hours apart'
    return None
