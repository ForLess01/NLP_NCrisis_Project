"""Human-labeled tweets as relevance-only evaluation gold.

CrisisLexT26 (Olteanu, Vieweg and Castillo, CSCW 2015): each labeled tweet carries the majority label of at least
three crowd workers. "Related" (informative or not) is relevant; "Not related" is not; "Not applicable" is dropped.
"Not related" means unrelated to that crisis, so a tweet about a different real event can be labeled not relevant.

Disasters on Social Media (CrowdFlower / Figure Eight), as redistributed in CrisisBench (Alam et al., ICWSM 2021,
CC BY-NC-SA 4.0): about 10,000 tweets labeled related vs. not related to disasters, which CrisisBench names
informative vs. not informative, with exact and near duplicates removed and its own dev/test splits.
"""
import csv
import json
import random
from pathlib import Path

CRISISLEX_URL = 'https://github.com/sajao/CrisisLex/blob/master/releases/CrisisLexT26-v1.0.zip?raw=true'
CRISISLEX_SHA256 = '2f3c8ff38ae3ec182339bb25bcfce0c312538d19d6e3736bb3be623f15e8ce82'

CRISISBENCH_URL = 'https://huggingface.co/datasets/QCRI/CrisisBench-all-lang/resolve/main/informativeness/{split}.json'
CRISISBENCH_SHA256 = {'dev': '78537c209a11ef10c3c041f9a18703fcaa131d1172b565ab037385d3fef92e4d',
                      'test': '928757121ad19488855f8a247b67bbfe49509860e78a100637c4b940d60e62f4'}
DSM_SOURCE = 'dsm-cf'
DSM_LABELS = {'informative': True, 'not_informative': False}

# Splits by crisis, so no event contributes to both. Each split holds a Spanish-majority earthquake, a wildfire,
# floods and a typhoon. Italian-majority (Italy, Sardinia) and Tagalog-heavy (Manila) crises are left out because
# the lexicon covers English and Spanish only; human-induced crises fall outside the six event types.
CRISISLEX_SPLITS = {
    'calibration': ['2012_Guatemala_earthquake', '2013_Bohol_earthquake', '2012_Colorado_wildfires',
                    '2012_Philipinnes_floods', '2013_Alberta_floods', '2012_Typhoon_Pablo'],
    'test': ['2012_Costa_Rica_earthquake', '2013_Australia_bushfire', '2013_Colorado_floods',
             '2013_Queensland_floods', '2013_Typhoon_Yolanda'],
}
EVENT_TYPES = {'Earthquake': 'earthquake', 'Wildfire': 'fire', 'Floods': 'flood', 'Typhoon': 'storm'}
LABELS = {'Related and informative': True, 'Related - but not informative': True, 'Not related': False}


def load_crisislex(root, events):
    """Return labeled tweets of the named crisis folders, in file order."""
    records = []
    for event in events:
        folder = Path(root) / event
        kind = json.loads((folder / f'{event}-event_description.json').read_text(encoding='utf-8'))['categorization']['type']
        if kind not in EVENT_TYPES:
            raise ValueError(f'{event}: event type {kind} is outside the lexicon')
        with open(folder / f'{event}-tweets_labeled.csv', encoding='utf-8', newline='') as source:
            rows = csv.reader(source)
            next(rows)
            for row in rows:
                tweet_id, text, label = row[0].strip(), row[1], row[-1].strip()
                if label == 'Not applicable':
                    continue
                if label not in LABELS:
                    raise ValueError(f'{event}: unknown label {label}')
                records.append({'id': f'{event}:{tweet_id}', 'text': text, 'relevant': LABELS[label],
                                'event': event, 'event_type': EVENT_TYPES[kind]})
    return records


def sample(records, per_event, seed):
    """Simple random sample of up to per_event tweets from each crisis, at its natural label prevalence."""
    chosen = []
    for event in dict.fromkeys(r['event'] for r in records):
        pool = [r for r in records if r['event'] == event]
        picked = set(random.Random(f'{seed}:{event}').sample(range(len(pool)), min(per_event, len(pool))))
        chosen += [r for i, r in enumerate(pool) if i in picked]
    return chosen


def crisislex_gold(records, name):
    return {'name': name, 'synthetic': False, 'spans_annotated': False,
            'source': 'CrisisLexT26 v1.0 (Olteanu, Vieweg and Castillo, CSCW 2015)',
            'records': [{'id': r['id'], 'text': r['text'], 'relevant': r['relevant'], 'spans': [],
                         'event_types': [r['event_type']] if r['relevant'] else []} for r in records]}


def load_dsm(path):
    """Return the Disasters on Social Media tweets of one CrisisBench informativeness file, in file order."""
    records = []
    for row in json.loads(Path(path).read_text(encoding='utf-8')):
        if row['source'] != DSM_SOURCE:
            continue
        if row['class_label'] not in DSM_LABELS:
            raise ValueError(f"dsm:{row['id']}: unknown label {row['class_label']}")
        records.append({'id': f"dsm:{row['id']}", 'text': row['text'], 'relevant': DSM_LABELS[row['class_label']],
                        'event': 'dsm'})
    return records


def dsm_gold(records, name):
    return {'name': name, 'synthetic': False, 'spans_annotated': False,
            'source': 'Disasters on Social Media (CrowdFlower), via CrisisBench (Alam et al., ICWSM 2021)',
            'records': [{'id': r['id'], 'text': r['text'], 'relevant': r['relevant'], 'spans': [], 'event_types': []}
                        for r in records]}
