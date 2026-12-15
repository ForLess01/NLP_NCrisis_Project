import json
import pytest
from fixtures import SYNTHETIC_GOLD
from ncrisis.ingestion import parse_records, normalize, MAX_BYTES
from ncrisis.store import Store
from ncrisis.providers import Providers, ProviderError
from ncrisis.evaluation import evaluate, validate_gold


@pytest.mark.parametrize('row',[
    {'text':5}, {'text':''}, {'text':'Flood','lat':'nan','lon':0},
    {'text':'Flood','lat':10}, {'text':'Flood','event_time':'today'},
    {'text':'Flood','metadata':[]}, {'text':'Flood','source_id':[]},
    {'text':'Flood','country':['Peru']},
])
def test_invalid_types_and_unknowns(row):
    with pytest.raises(ValueError):
        normalize(row)


def test_utf8_oversize_and_humset_identity():
    with pytest.raises(ValueError,match='UTF-8'):
        list(parse_records(b'\xff','bad.jsonl','generic'))
    with pytest.raises(ValueError,match='32 MiB'):
        list(parse_records(b'a'*(MAX_BYTES+1),'big.csv','generic'))
    with pytest.raises(ValueError,match='entry_id'):
        list(parse_records(b'{"excerpt":"Flood"}','x.jsonl','humset'))


def test_source_namespace_and_metadata_versions_do_not_erase_provenance(tmp_path):
    store=Store(tmp_path/'db.sqlite')
    first=normalize({'text':'Flood in Lima.','source_id':'same','source_namespace':'agency-a'})
    second=normalize({'text':'Flood in Lima.','source_id':'same','source_namespace':'agency-b'})
    assert store.add_document(first)[1]=='inserted'
    assert store.add_document(second)[1]=='inserted'
    with pytest.raises(ValueError,match='different content'):
        store.add_document({**first,'metadata':{'updated':True}})
    assert store.documents()['total']==2


def test_atomic_source_conflict_rolls_back_batch(tmp_path):
    store=Store(tmp_path/'db.sqlite')
    store.add_document(normalize({'text':'Flood in Lima.','source_id':'a'}))
    with pytest.raises(ValueError):
        store.import_records([normalize({'text':'Fire in Cusco.','source_id':'b'}),normalize({'text':'Changed','source_id':'a'})])
    assert store.documents()['total']==1


def test_restart_marks_unfinished_jobs_truthfully(tmp_path):
    store=Store(tmp_path/'db.sqlite')
    identifier=store.create_job('analysis','baseline',2)
    store.update_job(identifier,status='running',processed=1,succeeded=1)
    reopened=Store(tmp_path/'db.sqlite')
    reopened.interrupt_jobs()
    job=reopened.jobs()[0]
    assert job['status']=='interrupted' and job['processed']==1


def test_fixed_candidate_limit_avoids_unbounded_provider_requests(monkeypatch):
    monkeypatch.setenv('NCRISIS_OLLAMA_ENABLED','true')
    p=Providers(transport=lambda *a: pytest.fail('must not call'))
    with pytest.raises(ProviderError,match='candidate_limit'):
        p.analyze('ollama','Flood in Lima. '*65)


def test_synthetic_metrics_reproducible_and_zero_denominator_unknown():
    p=Providers(transport=lambda *a:{})
    assert evaluate(p,'baseline',SYNTHETIC_GOLD)==evaluate(p,'baseline',SYNTHETIC_GOLD)
    with pytest.raises(ValueError,match='gold is required'):
        evaluate(p,'baseline',None)
    gold={'name':'no-positive-gold','records':[{'id':'a','text':'Library is open.','relevant':False,'spans':[],'event_types':[],'incident':None}]}
    result=evaluate(p,'baseline',gold)
    assert result['relevance']['precision'] is None
    assert result['pair_coverage'] is None
    assert result['synthetic'] is False


def test_uploaded_synthetic_examples_keep_their_provenance():
    gold = {'name': 'context challenge', 'synthetic': True, 'records': [
        {'id': 'denial', 'text': 'No hubo inundación.', 'relevant': False, 'spans': [], 'event_types': []}
    ]}
    result = evaluate(Providers(), 'baseline', gold)
    assert result['synthetic'] is True
    assert result['relevance']['fp'] == 1
    gold['synthetic'] = 'false'
    with pytest.raises(ValueError, match='synthetic'):
        validate_gold(gold)


def test_gold_offsets_and_duplicate_ids_validated():
    row={'id':'a','text':'Flood','relevant':True,'spans':[{'start':0,'end':900,'event_type':'flood'}],'event_types':['flood']}
    with pytest.raises(ValueError,match='offsets'):
        validate_gold({'name':'bad','records':[row]})
    row['spans']=[]
    with pytest.raises(ValueError,match='unique'):
        validate_gold({'name':'bad','records':[row,row]})


def test_bundled_context_challenge_is_valid_synthetic_gold():
    import json
    from pathlib import Path
    gold = json.loads((Path(__file__).parent/'data'/'pe-es-challenge-v1.json').read_text(encoding='utf8'))
    assert validate_gold(gold)['synthetic'] is True and len(gold['records']) == 24


class _AbstainingProvider:
    """Returns baseline events except for one record, where it abstains like Jev does."""
    def __init__(self, abstain_on):
        self.abstain_on, self.base = abstain_on, Providers()

    def analyze(self, provider, text, language='unknown'):
        if text == self.abstain_on:
            raise ProviderError('provider_uncertain', {'answers': {}}, 'jev-test')
        return self.base.analyze('baseline', text, language=language)


def test_provider_abstention_is_reported_as_coverage_not_a_crash():
    gold = {'name': 'abstention', 'records': [
        {'id': 'a', 'text': 'A flood in Lima damaged 12 homes.', 'relevant': True, 'spans': [], 'event_types': ['flood']},
        {'id': 'b', 'text': 'A fire in Cusco destroyed two homes.', 'relevant': True, 'spans': [], 'event_types': ['fire']},
        {'id': 'c', 'text': 'The library opens at nine.', 'relevant': False, 'spans': [], 'event_types': []},
    ]}
    result = evaluate(_AbstainingProvider('A fire in Cusco destroyed two homes.'), 'jev', gold)
    assert result['outcomes'] == {'decided': 2, 'provider_uncertain': 1}
    assert result['coverage'] == 2/3
    assert (result['relevance']['tp'], result['relevance']['fp'], result['relevance']['fn']) == (1, 0, 0)


def test_baseline_evaluation_decides_every_record():
    result = evaluate(Providers(), 'baseline', SYNTHETIC_GOLD)
    assert result['coverage'] == 1.0 and result['outcomes'] == {'decided': len(SYNTHETIC_GOLD['records'])}


def test_rejected_credentials_stop_the_evaluation_after_one_request():
    calls = []
    def transport(*args):
        calls.append(args)
        raise ProviderError('http_401')
    providers = Providers(transport=transport)
    providers.jev_key = 'expired'
    with pytest.raises(ProviderError, match='http_401'):
        evaluate(providers, 'jev', SYNTHETIC_GOLD)
    assert len(calls) == 1


def test_relevance_only_gold_reports_no_span_metric():
    gold = {'name': 'relevance only', 'spans_annotated': False, 'records': [
        {'id': 'a', 'text': 'A flood in Lima damaged 12 homes.', 'relevant': True, 'spans': [], 'event_types': ['flood']}]}
    result = evaluate(Providers(), 'baseline', gold)
    assert result['spans'] is None and result['relevance']['tp'] == 1
