"""Fictional training reports. Coordinates are illustrative city centers, not incident sites."""
from .ingestion import normalize


EXAMPLES = [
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


def load_field_demo(store):
    inserted = 0
    for source_id, language, date, country, lat, lon, text in EXAMPLES:
        identifier, status = store.add_document(normalize({
            'source_namespace': 'synthetic-field-v1', 'source_id': source_id,
            'text': text, 'language': language, 'event_time': date, 'country': country,
            'lat': lat, 'lon': lon, 'metadata': {'synthetic': True, 'location': 'Illustrative city center'}
        }))
        inserted += status == 'inserted'
        store.analyze(identifier, 'baseline')
    return {'inserted': inserted, 'synthetic': True}
