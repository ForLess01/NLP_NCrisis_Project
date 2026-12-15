"""Spanish administrative places and hazard words as written in Peruvian emergency reports.

Sentences follow the style of the development half of the COEN-INDECI reports; the held-out half is never
used to write patterns.
"""
from ncrisis.nlp import extract


def places(text):
    return [(loc['value'], text[loc['start']:loc['end']]) for m in extract(text) for loc in m['locations']]


def values(text):
    return sorted({value for value, _ in places(text)})


def test_district_and_province_with_their_admin_nouns():
    text = 'Se registró un incendio forestal en la comunidad de Yuta, distrito de Totos, provincia de Cangallo.'
    assert values(text) == ['Cangallo', 'Totos', 'Yuta']
    # Offsets point at the name only, inside the original text.
    assert all(value == span for value, span in places(text))


def test_shared_noun_and_name_without_de():
    assert values('Se registraron lluvias intensas en el distrito y provincia de Piura.') == ['Piura']
    assert values('Se registró un derrumbe en el distrito Lurigancho Chosica, provincia de Lima.') == ['Lima', 'Lurigancho Chosica']
    assert values('Se registró granizada en el sector y distrito de Huayllati, provincia de Grau.') == ['Grau', 'Huayllati']


def test_plural_nouns_list_several_places():
    text = 'Se registra un incendio forestal en los sectores de Coapata y Barrerías, distrito de Polobaya, provincia de Arequipa.'
    assert values(text) == ['Arequipa', 'Barrerías', 'Coapata', 'Polobaya']


def test_compound_names_keep_their_connectors():
    text = 'Lluvias intensas en el centro poblado de Acopalca, distrito de San Juan del Oro, provincia de Sandia.'
    assert values(text) == ['Acopalca', 'San Juan del Oro', 'Sandia']


def test_admin_noun_without_a_capitalized_name_is_not_a_place():
    assert values('Se registró un incendio urbano que afectó al distrito, según la provincia.') == []


def test_peruvian_hazard_words_map_to_the_six_types():
    def kinds(text):
        return sorted({m['event_type'] for m in extract(text)})
    assert kinds('Se registraron lluvias intensas que causaron daños materiales.') == ['storm']
    assert kinds('Se registró granizada que ocasionó daños a la producción agrícola.') == ['storm']
    assert kinds('Se registraron vientos fuertes que causaron daños en viviendas.') == ['storm']
    assert kinds('Se registró un derrumbe de rocas que afectó una vivienda.') == ['landslide']
    assert kinds('Se produjo el desborde del río que afectó viviendas.') == ['flood']


def test_english_sources_keep_their_previous_extraction():
    usgs = 'M 4.5 - 36 km WNW of Ollagüe, Chile (earthquake)'
    assert [(m['event_type'], [loc['value'] for loc in m['locations']]) for m in extract(usgs)] == [('earthquake', ['Ollagüe', 'Chile'])]
    gdacs = 'Green M 4.5 Earthquake in Chile at: 13 Dec 2026 00:32:25.'
    assert [(m['event_type'], [loc['value'] for loc in m['locations']]) for m in extract(gdacs)] == [('earthquake', ['Chile'])]
