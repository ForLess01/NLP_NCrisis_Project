from ncrisis.evaluation import indeci_extraction, indeci_gold


def report(title, description, context='', province='CANGALLO', district='TOTOS', department='AYACUCHO'):
    return {'number': '1', 'title': title, 'description': description, 'context': context,
            'location': {'department': department, 'province': province, 'district': district}}


def test_gold_type_comes_from_the_title_through_a_fixed_table():
    assert indeci_gold(report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO', ''))['event_type'] == 'fire'
    assert indeci_gold(report('LLUVIAS INTENSAS EN EL DISTRITO DE MANCOS - ÁNCASH', ''))['event_type'] == 'storm'
    assert indeci_gold(report('HUAICO EN EL DISTRITO DE HUASTA - ÁNCASH', ''))['event_type'] == 'landslide'
    assert indeci_gold(report('INUNDACIÓN POR DESBORDE DE RÍO EN EL DISTRITO DE JUANJUI - SAN MARTÍN', ''))['event_type'] == 'flood'
    # Hazards outside the six-type taxonomy are not scored for type.
    assert indeci_gold(report('OLEAJE ANÓMALO EN EL DISTRITO DE SAN BARTOLO - LIMA', ''))['event_type'] is None
    assert indeci_gold(report('ACCIDENTE DE TRANSPORTE EN EL DISTRITO DE HUATASANI - PUNO', ''))['event_type'] is None


def test_extraction_is_scored_on_the_narrative_only_never_the_title():
    found = report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO',
                   'Se registró un incendio forestal en la comunidad de Yuta, distrito de Totos, provincia de Cangallo.')
    missed = report('INCENDIO FORESTAL EN EL DISTRITO DE TOTOS - AYACUCHO', 'Se registraron daños en la zona.')
    fake = lambda text: ([{'event_type': 'fire', 'locations': [{'value': 'Totos'}, {'value': 'Cangallo'}]}]
                         if 'Totos' in text else [])
    result = indeci_extraction([found, missed], fake)
    assert result['reports'] == 2
    assert result['event_type'] == {'scored': 2, 'correct': 1, 'correct_with_other_types': 0, 'no_event': 1,
                                    'wrong_only': 0, 'out_of_taxonomy': 0}
    assert result['district'] == {'labeled': 2, 'found': 1, 'recall': 0.5}
    assert result['province'] == {'labeled': 2, 'found': 1, 'recall': 0.5}
    assert result['department'] == {'labeled': 2, 'found': 0, 'recall': 0.0}


def test_place_matching_ignores_case_and_accents_and_skips_unknown_labels():
    item = report('HUAICO EN EL DISTRITO DE ACRAQUÍA - HUANCAVELICA', 'texto', province=None, district='ACRAQUÍA')
    fake = lambda text: [{'event_type': 'flood', 'locations': [{'value': 'Acraquia'}]}]
    result = indeci_extraction([item], fake)
    assert result['district']['found'] == 1 and result['province']['labeled'] == 0 and result['province']['recall'] is None
    assert result['event_type']['wrong_only'] == 1


def test_extra_types_on_a_correct_report_are_counted():
    item = report('INUNDACIÓN EN EL DISTRITO DE PIURA - PIURA', 'texto')
    fake = lambda text: [{'event_type': 'storm', 'locations': []}, {'event_type': 'flood', 'locations': []}]
    assert indeci_extraction([item], fake)['event_type']['correct_with_other_types'] == 1
