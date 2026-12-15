"""Conservative bilingual lexicon baseline; not a general-purpose NER model."""
import math
import re
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher

EVENTS = {
    'flood': r'\b(?:flood(?:ing|s)?|inundaci[oó]n(?:es)?|desbordes?)\b',
    'fire': r'\b(?:fire(?:s)?|wildfire(?:s)?|incendio(?:s)?)\b',
    'earthquake': r'\b(?:earthquake(?:s)?|terremoto(?:s)?|sismo(?:s)?)\b',
    # Peruvian reports name heavy rain, hail, snowfall and strong wind as separate hazards; they count as storms.
    'storm': r'\b(?:storm(?:s)?|hurricane(?:s)?|tormenta(?:s)?|hurac[aá]n(?:es)?|lluvias? (?:intensas?|fuertes?)'
             r'|precipitaciones (?:intensas|pluviales)|granizadas?|nevadas?|vientos? fuertes?)\b',
    'landslide': r'\b(?:landslide(?:s)?|deslizamiento(?:s)?|huaico(?:s)?|derrumbes?|desprendimientos? de rocas|aluvi[oó]n(?:es)?)\b',
    'drought': r'\b(?:drought|sequ[ií]a)\b',
}
LOCATION = re.compile(r'\b(?:in|near|en|cerca de)\s+([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ-]*(?:(?:\s+(?:de|del))?\s+[A-ZÁÉÍÓÚÑ][\w-]*){0,3})')
# "36 km WNW of Ollagüe, Chile": the place and each enclosing region become separate location evidence.
OFFSET = re.compile(r'\b\d+(?:\.\d+)?\s*km\s+[NSEW]{1,3}\s+of\s+')
CONNECTORS = {'de', 'del', 'la', 'las', 'los'}
# Spanish administrative nouns that introduce place names: "distrito de Totos", "distrito y provincia de Piura",
# "los sectores de Coapata y Barrerías", "distrito Lurigancho Chosica".
_ADMIN_NOUN = (r'(?:distritos?|provincias?|departamentos?|regi[oó]n(?:es)?|centros? poblados?|localidad(?:es)?'
               r'|comunidad(?:es)?(?: (?:campesinas?|nativas?))?|caser[ií]os?|sector(?:es)?|anexos?|barrios?)')
ADMIN_PLACE = re.compile(rf'\b{_ADMIN_NOUN}(?: y {_ADMIN_NOUN})? (?:del? (?:(?:la|las|los) )?)?(?=[A-ZÁÉÍÓÚÑ])', re.I)
QUANTITY = re.compile(r'\b(\d[\d,.]*)\s+(homes?|houses?|deaths?|dead|injured|people|families|viviendas?|casas?|muertos?|heridos?|personas?|familias)\b', re.I)
NEEDS = re.compile(r'\b(?:needs?|requires?|necesita(?:n)?|requiere(?:n)?)\s+(water|food|shelter|medicine|agua|alimentos|refugio|medicinas)\b', re.I)
DATES = re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|today|yesterday|hoy|ayer)\b', re.I)


def evidence(text, start, end, kind, value):
    return {'kind': kind, 'value': value, 'start': start, 'end': end, 'evidence': text[start:end]}


def _offset_places(fragment):
    """Yield (start, end) of capitalized place names after a distance-direction phrase, split at commas."""
    for match in OFFSET.finditer(fragment):
        position = match.end()
        while True:
            chunk = re.match(r'[^,()\n]*', fragment[position:]).group()
            first = last = None
            for word in re.finditer(r'\S+', chunk):
                token = word.group().rstrip('.;:')
                if token[:1].isupper():
                    first = position + word.start() if first is None else first
                    last = position + word.start() + len(token)
                elif token not in CONNECTORS or last is None:
                    break
            if last is None:
                break
            yield first, last
            comma = re.match(r'\s*,\s*', fragment[last:])
            if not comma:
                break
            position = last + comma.end()


def _name_end(fragment, position):
    """End of a capitalized place name starting at `position`; connectors may join words but never end a name."""
    end = None
    for word in re.finditer(r'\S+', fragment[position:]):
        token = word.group()
        clean = token.rstrip('.,;:)')
        if clean[:1].isupper():
            end = position + word.start() + len(clean)
            if clean != token:
                break
        elif token not in CONNECTORS or end is None:
            break
    return end


def _admin_places(fragment):
    """Yield (start, end) of place names introduced by Spanish administrative nouns, lists included."""
    for match in ADMIN_PLACE.finditer(fragment):
        position = match.end()
        while (end := _name_end(fragment, position)) is not None:
            yield position, end
            more = re.match(r'(?:\s*,\s*|\s+y\s+)(?=[A-ZÁÉÍÓÚÑ])', fragment[end:])
            if not more:
                break
            position = end + more.end()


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
            locations += [evidence(text, sentence.start()+a, sentence.start()+b, 'location', fragment[a:b]) for a, b in _offset_places(fragment)]
            seen = {(loc['start'], loc['end']) for loc in locations}
            locations += [evidence(text, sentence.start()+a, sentence.start()+b, 'location', fragment[a:b])
                          for a, b in _admin_places(fragment) if (sentence.start()+a, sentence.start()+b) not in seen]
            claims = [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'quantity', {'quantity': m.group(1), 'unit': m.group(2).lower()}) for m in QUANTITY.finditer(fragment)]
            claims += [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'need', m.group(1).lower()) for m in NEEDS.finditer(fragment)]
            times = [evidence(text, sentence.start()+m.start(), sentence.start()+m.end(), 'time_expression', m.group()) for m in DATES.finditer(fragment)]
            mentions.append({'event_type': kind, 'start': start, 'end': end,
                             'trigger_start': sentence.start()+match.start() if match else None,
                             'trigger_end': sentence.start()+match.end() if match else None,
                             'evidence': text[start:end], 'locations': locations, 'times': times,
                             'claims': claims, 'ambiguous': len({k for k, _ in found}) > 1, 'event_time': None})
    return mentions


# Minimum score for a strong same-incident recommendation (never an automatic merge). Application policy for
# pairs without labeled data: user reports and any pair lacking source origin times.
STRONG_LINK_THRESHOLD = 0.86
# Calibrated for USGS x GDACS earthquakes that both carry a source origin time: chosen on July-September 2026
# (14 of 1,304 recommendations wrong) and verified on October-November 2026 (7 of 878 wrong; one-sided 95% upper
# bound 1.5%), with labels from source coordinates and origin times. See scripts/link-calibration.py.
SOURCE_LINK_THRESHOLD = 0.46
# Two reports of one origin time differ in format and sub-second precision, not by minutes.
SAME_TIME_SECONDS = 60


def _place_key(value):
    """Compare place names without case or accents: 'México' and 'MEXICO' are one name."""
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))


def _same_time(left, right):
    """True or False when both times are known, None otherwise; parsed values compare as instants."""
    if not left or not right:
        return None
    start, end = _instant(left), _instant(right)
    if start and end:
        return abs((start-end).total_seconds()) <= SAME_TIME_SECONDS
    return left == right


def score_candidate(left, right, threshold=None):
    threshold = STRONG_LINK_THRESHOLD if threshold is None else threshold
    if left['event_type'] != right['event_type']:
        return {'score': 0.0, 'decision': 'different', 'reason': 'Event types differ'}
    lp = {_place_key(p['value']) for p in left.get('locations', [])}
    rp = {_place_key(p['value']) for p in right.get('locations', [])}
    similarity = SequenceMatcher(None, left['evidence'].casefold(), right['evidence'].casefold()).ratio()
    place = bool(lp & rp)
    same_time = _same_time(left.get('event_time'), right.get('event_time'))
    time_match, time_conflict = same_time is True, same_time is False
    # The decision uses the same rounded score that is shown and stored.
    score = round(0.2 + 0.3*similarity + 0.3*place + 0.2*time_match, 3)
    if lp and rp and not place:
        # Sources name one area at different granularity (Alaska / United States), so a place mismatch
        # earns no bonus and goes to a person instead of being discarded.
        return {'score': score, 'decision': 'uncertain', 'reason': 'Observed places differ; a person decides whether they name one area'}
    decision = 'same_candidate' if score >= threshold and not time_conflict and not left.get('ambiguous') and not right.get('ambiguous') else 'uncertain'
    return {'score': score, 'decision': decision, 'reason': 'Type/text/place/time evidence; unknown time or place requires review' if decision == 'uncertain' else 'Strong candidate evidence; not causal proof'}


# Sources whose record IDs each denote one distinct real-world event.
DISTINCT_EVENT_SOURCES = ('usgs', 'gdacs')


def link_threshold(left_document, right_document):
    """The strong-recommendation threshold for a pair of documents: calibrated only where labels exist."""
    sources = {left_document.get('source_namespace'), right_document.get('source_namespace')}
    timed = left_document.get('event_time') and right_document.get('event_time')
    return SOURCE_LINK_THRESHOLD if sources == set(DISTINCT_EVENT_SOURCES) and timed else STRONG_LINK_THRESHOLD
SOURCE_DISTANCE_KM = 300
SOURCE_ORIGIN_HOURS = 1


def _instant(value):
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (AttributeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def distance_km(left, right):
    """Great-circle distance between two records' source coordinates."""
    p1, p2 = math.radians(left['lat']), math.radians(right['lat'])
    dp, dl = p2-p1, math.radians(right['lon']-left['lon'])
    return 2*6371*math.asin(math.sqrt(math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2))


def source_difference(left, right):
    """Return a reason when source metadata already proves two documents describe different events."""
    if left['source_namespace'] == right['source_namespace'] in DISTINCT_EVENT_SOURCES and left['source_id'] != right['source_id']:
        return 'The source assigns distinct event IDs'
    if None not in (left['lat'], left['lon'], right['lat'], right['lon']):
        km = distance_km(left, right)
        if km > SOURCE_DISTANCE_KM:
            return f'Source coordinates are {round(km)} km apart'
    if left['source_namespace'] in DISTINCT_EVENT_SOURCES and right['source_namespace'] in DISTINCT_EVENT_SOURCES:
        # Both report precise origin times; report dates from other sources are not comparable.
        start, end = _instant(left.get('event_time')), _instant(right.get('event_time'))
        if start and end and abs((start-end).total_seconds()) > SOURCE_ORIGIN_HOURS*3600:
            return f'Source origin times are {round(abs((start-end).total_seconds())/3600, 1)} hours apart'
    return None
