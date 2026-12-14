"""Test-only synthetic data. The application never loads or offers these records."""
from ncrisis.ingestion import normalize
from ncrisis.nlp import extract

REPORTS = [
    ('PE-01', 'es', '2026-10-16', 'Peru', -15.84, -70.02,
     'Una inundación en Puno afectó a 120 familias que necesitan agua.'),
    ('PE-02', 'es', '2026-10-16', 'Peru', -15.84, -70.02,
     'La inundación en Puno afectó a 135 familias que necesitan alimentos.'),
    ('PE-03', 'es', '2026-10-17', 'Peru', -13.53, -71.97,
     'Un incendio en Cusco dejó 3 heridos.'),
    ('EC-04', 'en', '2026-10-17', 'Ecuador', -0.18, -78.47,
     'An earthquake in Quito damaged 20 homes.'),
    ('PH-05', 'en', '2026-10-18', 'Philippines', 14.60, 120.98,
     'A storm in Manila displaced 80 people who need shelter.'),
    ('KE-06', 'en', '2026-10-19', 'Kenya', -1.29, 36.82,
     'Drought in Nairobi affected 42 families who need water.'),
    ('CO-07', 'es', '2026-10-20', 'Colombia', 6.25, -75.56,
     'Un deslizamiento en Medellín dañó 6 viviendas.'),
    ('ES-08', 'es', '2026-10-21', 'Spain', 39.47, -0.38,
     'Una tormenta en Valencia afectó a 15 familias que necesitan refugio.'),
]


def load_reports(store):
    """Insert and analyze the synthetic reports with the baseline extractor."""
    inserted = 0
    for source_id, language, event_time, country, lat, lon, text in REPORTS:
        identifier, status = store.add_document(normalize({
            'text': text, 'language': language, 'event_time': event_time, 'country': country,
            'source_namespace': 'test-synthetic', 'source_id': source_id,
            'lat': lat, 'lon': lon, 'metadata': {'synthetic': True}}))
        if status == 'inserted':
            store.analyze(identifier, 'baseline')
            inserted += 1
    return inserted


_GOLD_ROWS = [
    {'id': 'f1', 'event_time': '2024-02-01', 'text': 'Flood in Lima damaged 12 homes.', 'relevant': True, 'event_types': ['flood'], 'incident': 'flood-lima'},
    {'id': 'f2', 'event_time': '2024-02-01', 'text': 'Flood in Lima damaged 15 homes.', 'relevant': True, 'event_types': ['flood'], 'incident': 'flood-lima'},
    {'id': 'f3', 'event_time': '2024-03-02', 'text': 'Un incendio en Cusco dejó 3 heridos.', 'relevant': True, 'event_types': ['fire'], 'incident': 'fire-cusco'},
    {'id': 'f4', 'event_time': '2024-03-02', 'text': 'Incendio en Cusco dejó 4 heridos.', 'relevant': True, 'event_types': ['fire'], 'incident': 'fire-cusco'},
    {'id': 'f5', 'event_time': '2024-04-03', 'text': 'An earthquake in Quito damaged 20 homes.', 'relevant': True, 'event_types': ['earthquake'], 'incident': 'quake-quito'},
    {'id': 'f6', 'text': 'A flood damaged homes.', 'relevant': True, 'event_types': ['flood'], 'incident': 'unknown-flood'},
    {'id': 'f7', 'text': 'The library opens at nine.', 'relevant': False, 'event_types': [], 'incident': None},
    {'id': 'f8', 'text': 'El museo presenta una exposición.', 'relevant': False, 'event_types': [], 'incident': None},
]
# Spans come from the baseline itself: this gold only checks metric plumbing, never accuracy.
SYNTHETIC_GOLD = {'name': 'synthetic-bilingual-v1', 'synthetic': True, 'records': [
    {**row, 'spans': [{'start': e['start'], 'end': e['end'], 'event_type': e['event_type']} for e in extract(row['text'])]}
    for row in _GOLD_ROWS]}
