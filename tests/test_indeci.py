import json

import pytest

from ncrisis.sources import INDECI_UPLOADS, SourceError, Sources, indeci_items, indeci_report, pdf_text
from ncrisis.store import Store

FOOTER = ('Distribución: A los tres niveles de Gobierno (Nacional, Regional y Local).\n'
          'CENTRO DE OPERACIONES DE EMERGENCIA NACIONAL\nAv. El Sol Cdra. 4 S/N - Chorrillos, Lima – Perú.\n'
          'Tel. +511 224-1687 • www.indeci.gob.pe\n COEN Perú P á g i n a 1 | 5\n')

# Same layout pypdf returns for real COEN-INDECI complementary reports (observed 2026-12-15).
FOREST_FIRE = FOOTER + '''REPORTE COMPLEMENTARIO N.° 17439 - 15/12/2026 / COEN - INDECI / 07:40 HORAS
(Reporte N.º 3)

INCENDIO FORESTAL EN EL DISTRITO
DE TOTOS - AYACUCHO

1. HECHOS:

Fecha y hora de
la ocurrencia
Descripción
12/12/2026
11:00 horas
Se registró un incendio forestal que ocasionó daños a sectores
diversos (cobertura natural) en la comunidad de Yuta, distrito de
Totos, provincia de Cangallo.

2. UBICACIÓN:

DEPARTAMENTO PROVINCIA DISTRITO COMUNIDAD
AYACUCHO CANGALLO TOTOS YUTA

''' + FOOTER + '''3. EVALUACIÓN DE DAÑOS:

3.1 Reporte de daños
DPTO. AYACUCHO
PROV. CANGALLO
DIST. TOTOS 30

3.2 Información contextual

• La Oficina de Gestión del Riesgo de Desastres de la Municipalidad Distrital de Totos
informó que:
- El incendio forestal se encuentra extinguido.
- No se reportaron daños a la vida y a la salud de las personas.

4. ACCIONES DE RESPUESTA Y REHABILITACIÓN:

4.1 Acciones programadas y/o ejecutadas

5. FUENTES:
- Oficina de Gestión del Riesgo de Desastres de la Municipalidad distrital de Totos
- REPORTE COMPLEMENTARIO N.º 17353 - 13/12/2026 / COEN - INDECI / 21:45
HORAS (Reporte N.º 2)

7. CONTROL DE CAMBIOS
Elaborado por: Nombre Ficticio Analista del Módulo de Operaciones
'''

WINDS = FOOTER + '''REPORTE COMPLEMENTARIO N.º 17437 - 15/12/2026 / COEN - INDECI / 07:14 HORAS
(Reporte N.° 1)

VIENTOS FUERTES EN EL DISTRITO DE
HUAYLLAY GRANDE - HUANCAVELICA

1. HECHOS:

Fecha y hora de
la ocurrencia Descripción
14/12/2026
15:40 horas
Se registró vientos fuertes que causaron daños materiales (vivienda)
en la localidad y distrito de Huayllay Grande, provincia de Angaraes.

2. UBICACIÓN:

DEPARTAMENTO PROVINCIA DISTRITO LOCALIDAD
HUANCAVELICA ANGARAES HUAYLLAY GRANDE HUAYLLAY GRANDE

''' + FOOTER + '''3. EVALUACIÓN DE DAÑOS:

3.1 Evaluación preliminar

4. ACCIONES DE RESPUESTA Y REHABILITACIÓN:
'''


def make_pdf(lines):
    """Smallest valid PDF whose text layer pypdf reads back line by line."""
    def escape(line):
        return line.encode('cp1252').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')
    stream = b'BT /F1 9 Tf 12 TL 40 800 Td ' + b' '.join(b'(' + escape(line) + b') Tj T*' for line in lines) + b' ET'
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
               b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    out, offsets = bytearray(b'%PDF-1.4\n'), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1) + b''.join(b'%010d 00000 n \n' % o for o in offsets)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref)
    return bytes(out)


def media(number, filename):
    return {'id': number, 'date': '2026-12-15T07:50:53', 'modified': '2026-12-15T07:51:00', 'mime_type': 'application/pdf',
            'source_url': f'{INDECI_UPLOADS}2026/12/{filename}'}


class Fake:
    def __init__(self, listing, files):
        self.listing, self.files, self.json_calls, self.byte_calls = listing, files, [], []

    def json(self, method, url, body, timeout):
        self.json_calls.append(url)
        if isinstance(self.listing, Exception):
            raise self.listing
        return self.listing

    def bytes(self, url, timeout):
        self.byte_calls.append(url)
        value = self.files[url]
        if isinstance(value, Exception):
            raise value
        return value


def test_report_keeps_spanish_narrative_and_source_location():
    report = indeci_report(FOREST_FIRE)
    assert report['number'] == '17439' and report['sequence'] == 3 and report['previous'] == ['17353']
    assert report['published_at'] == '2026-12-15T07:40:00-05:00'
    assert report['event_time'] == '2026-12-12T11:00:00-05:00'
    assert report['title'] == 'INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO'
    assert report['location'] == {'department': 'AYACUCHO', 'province': 'CANGALLO', 'district': 'TOTOS'}
    assert report['description'] == ('Se registró un incendio forestal que ocasionó daños a sectores diversos (cobertura natural) '
                                     'en la comunidad de Yuta, distrito de Totos, provincia de Cangallo.')
    assert report['context'].startswith('• La Oficina de Gestión del Riesgo de Desastres de la Municipalidad Distrital de Totos informó que:')
    assert '- No se reportaron daños a la vida y a la salud de las personas.' in report['context']
    assert 'Elaborado' not in report['text'] and 'Ficticio' not in report['text'] and 'Chorrillos' not in report['text']
    assert report['text'].startswith('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO\n\nSe registró un incendio forestal')


def test_multiword_district_and_missing_context():
    report = indeci_report(WINDS)
    assert report['location'] == {'department': 'HUANCAVELICA', 'province': 'ANGARAES', 'district': 'HUAYLLAY GRANDE'}
    assert report['sequence'] == 1 and report['previous'] == [] and report['context'] == ''
    assert report['event_time'] == '2026-12-14T15:40:00-05:00'


def test_unreadable_layout_is_rejected_not_guessed():
    with pytest.raises(ValueError):
        indeci_report('Documento sin el formato de reporte complementario')
    no_description = FOREST_FIRE.split('1. HECHOS:')[0] + '1. HECHOS:\n\n2. UBICACIÓN:\n'
    with pytest.raises(ValueError):
        indeci_report(no_description)


def test_pdf_text_reads_the_text_layer_and_rejects_garbage():
    text = pdf_text(make_pdf(['REPORTE COMPLEMENTARIO N.º 1', 'Descripción con tildes: inundación']))
    assert 'REPORTE COMPLEMENTARIO N.º 1' in text and 'inundación' in text
    with pytest.raises(SourceError, match='malformed_pdf'):
        pdf_text(b'not a pdf')


def test_sync_lists_downloads_and_stores_reports(tmp_path):
    first = media(1, 'REPORTE-COMPLEMENTARIO-N.o-17439-15DIC2026-INCENDIO-FORESTAL-EN-EL-DISTRITO-DE-TOTOS-AYACUCHO-3.pdf')
    other = {**media(2, 'logo.png'), 'mime_type': 'image/png'}
    fake = Fake([first, other], {first['source_url']: make_pdf(FOREST_FIRE.splitlines())})
    sources = Sources(Store(tmp_path / 'db.sqlite'), transport=fake.json, binary_transport=fake.bytes)
    result = sources.sync('indeci')
    assert result['status'] == 'success' and result['fetched'] == 1 and result['inserted'] == 1
    assert fake.byte_calls == [first['source_url']]
    listing = fake.json_calls[0]
    assert listing.startswith('https://portal.indeci.gob.pe/wp-json/wp/v2/media?') and 'search=REPORTE-COMPLEMENTARIO' in listing
    document = sources.store.document(result['document_ids'][0])
    assert document['source_namespace'] == 'indeci' and document['source_id'] == '17439' and document['language'] == 'es'
    assert document['country'] == 'Perú' and document['event_time'] == '2026-12-12T11:00:00-05:00'
    metadata = document['metadata'] if isinstance(document['metadata'], dict) else json.loads(document['metadata'])
    assert metadata['department'] == 'AYACUCHO' and metadata['province'] == 'CANGALLO' and metadata['district'] == 'TOTOS'
    assert metadata['sequence'] == 3 and metadata['previous_reports'] == ['17353'] and metadata['source_url'] == first['source_url']
    assert 'Ficticio' not in document['text']
    assert sources.sync('indeci')['duplicates'] == 1


def test_foreign_urls_are_never_downloaded(tmp_path):
    evil = {**media(1, 'REPORTE-COMPLEMENTARIO-1.pdf'), 'source_url': 'https://example.com/REPORTE-COMPLEMENTARIO-1.pdf'}
    fake = Fake([evil], {})
    result = Sources(Store(tmp_path / 'db.sqlite'), transport=fake.json, binary_transport=fake.bytes).sync('indeci')
    assert fake.byte_calls == [] and result['fetched'] == 0 and result['inserted'] == 0


def test_failed_download_or_bad_pdf_is_counted_and_others_kept(tmp_path):
    good = media(1, 'REPORTE-COMPLEMENTARIO-N.o-17437-VIENTOS.pdf')
    down = media(2, 'REPORTE-COMPLEMENTARIO-N.o-1-A.pdf')
    broken = media(3, 'REPORTE-COMPLEMENTARIO-N.o-2-B.pdf')
    fake = Fake([good, down, broken], {good['source_url']: make_pdf(WINDS.splitlines()),
                                       down['source_url']: SourceError('timeout'), broken['source_url']: b'%PDF-broken'})
    result = Sources(Store(tmp_path / 'db.sqlite'), transport=fake.json, binary_transport=fake.bytes).sync('indeci')
    assert result['status'] == 'partial' and result['inserted'] == 1 and result['rejected'] == 2


def test_listing_failure_inserts_nothing(tmp_path):
    fake = Fake(SourceError('offline'), {})
    sources = Sources(Store(tmp_path / 'db.sqlite'), transport=fake.json, binary_transport=fake.bytes)
    with pytest.raises(SourceError, match='offline'):
        sources.sync('indeci')
    assert fake.byte_calls == [] and sources.store.last_syncs()[0]['indeci']['status'] == 'failed'


def test_catalog_lists_indeci_as_available(tmp_path):
    names = {item['name']: item for item in Sources(Store(tmp_path / 'db.sqlite')).list()}
    assert names['indeci']['status'] == 'available' and 'COEN' in names['indeci']['label']


def test_real_layout_variants_seen_on_the_portal():
    # Title separators without spaces or with an en dash (reports 17425 and 17410).
    dash = FOREST_FIRE.replace('DE TOTOS - AYACUCHO', 'DE TOTOS – AYACUCHO')
    assert indeci_report(dash)['location']['district'] == 'TOTOS'
    tight = FOREST_FIRE.replace('DE TOTOS - AYACUCHO', 'DE TOTOS- AYACUCHO')
    assert indeci_report(tight)['location']['department'] == 'AYACUCHO'
    # Location row after a list of localities (report 17435).
    listed = FOREST_FIRE.replace('DEPARTAMENTO PROVINCIA DISTRITO COMUNIDAD\nAYACUCHO CANGALLO TOTOS YUTA',
                                 'DEPARTAMENTO PROVINCIA DISTRITO LOCALIDADES\nYUTA\nCHACOLLA\nAYACUCHO CANGALLO TOTOS')
    assert indeci_report(listed)['location']['province'] == 'CANGALLO'
    # Cells glued in another order (reports 17418, 17427): the damage table gives the province.
    glued = FOREST_FIRE.replace('AYACUCHO CANGALLO TOTOS YUTA', 'YUTATOTOSCANGALLOAYACUCHO')
    assert indeci_report(glued)['location']['province'] == 'CANGALLO'
    # Glued cells and no damage table: unknown, never guessed from the narrative.
    bare = glued.replace('PROV. CANGALLO\n', '')
    assert indeci_report(bare)['location']['province'] is None
    # Misnumbered headings (report 17410 has "5. ACCIONES" before "5. FUENTES").
    misnumbered = FOREST_FIRE.replace('4. ACCIONES DE RESPUESTA', '5. ACCIONES DE RESPUESTA')
    assert indeci_report(misnumbered)['previous'] == ['17353']
    # Source typos: "14/12//2026" (17399), "DISTRITO DEL MANU" (17399), "DISTRITO JESÚS" (17387).
    typo = FOREST_FIRE.replace('15/12/2026 / COEN', '15/12//2026 / COEN')
    assert indeci_report(typo)['published_at'] == '2026-12-15T07:40:00-05:00'
    for spelled in ('DISTRITO DEL\nTOTOS - AYACUCHO', 'DISTRITO\nTOTOS - AYACUCHO'):
        variant = FOREST_FIRE.replace('DISTRITO\nDE TOTOS - AYACUCHO', spelled)
        assert indeci_report(variant)['location']['district'] == 'TOTOS', spelled
    # Singular heading (report 17430 says "5. FUENTE:").
    singular = FOREST_FIRE.replace('5. FUENTES:', '5. FUENTE:')
    assert indeci_report(singular)['previous'] == ['17353']


def test_numbers_inside_the_narrative_are_not_headings():
    text = FOREST_FIRE.replace('- El incendio forestal se encuentra extinguido.',
                               '- El incendio afectó:\n2. Viviendas sin daños.')
    report = indeci_report(text)
    assert '2. Viviendas sin daños.' in report['context'] and report['previous'] == ['17353']


def test_upload_urls_with_dot_segments_or_queries_are_refused():
    base = INDECI_UPLOADS + '2026/12/REPORTE-COMPLEMENTARIO-1.pdf'
    bad = [INDECI_UPLOADS + '../../x/REPORTE-COMPLEMENTARIO-1.pdf', INDECI_UPLOADS + '2026/%2e%2e/REPORTE-COMPLEMENTARIO-1.pdf',
           base + '?redirect=https://example.com', base + '#x', 'https://portal.indeci.gob.pe.evil.com/wp-content/uploads/REPORTE-COMPLEMENTARIO-1.pdf']
    listing = [{**media(i, 'x'), 'source_url': url} for i, url in enumerate([base, *bad])]
    assert [item['source_url'] for item in indeci_items(listing)] == [base]
