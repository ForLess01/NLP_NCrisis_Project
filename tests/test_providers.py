import pytest
from ncrisis.providers import Providers, ProviderError


@pytest.fixture(autouse=True)
def isolated_provider_configuration(monkeypatch):
    # Never inherit real credentials or destinations into transport-only tests.
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.delenv("NCRISIS_JEV_URL", raising=False)
    monkeypatch.delenv("NCRISIS_JEV_MODEL", raising=False)
    monkeypatch.setenv("NCRISIS_OLLAMA_ENABLED", "true")


def test_jev_missing_key_never_calls(monkeypatch):
    monkeypatch.delenv('TYPESAFE_API_KEY', raising=False)
    p = Providers(transport=lambda *a: pytest.fail('network call'))
    with pytest.raises(ProviderError, match='unconfigured'):
        p.analyze('jev', 'Flood in Lima.')


def test_ollama_malformed_and_timeout(monkeypatch):
    p = Providers(transport=lambda *a: {'response': 'not-json'})
    with pytest.raises(ProviderError, match='malformed'):
        p.analyze('ollama', 'Flood in Lima.')
    def timeout(*a):
        raise TimeoutError()
    p = Providers(transport=timeout)
    with pytest.raises(ProviderError, match='timeout'):
        p.analyze('ollama', 'Flood in Lima.')


def test_candidate_ids_cannot_fabricate_spans():
    p = Providers(transport=lambda *a: {'response': '{"event_ids":["not-a-candidate"]}'})
    with pytest.raises(ProviderError, match='schema'):
        p.analyze('ollama', 'Flood in Lima.')


def test_fake_jev_transport_uses_verified_typed_answers(monkeypatch):
    monkeypatch.setenv('TYPESAFE_API_KEY', 'fake-test-key')
    calls = []
    def transport(method, url, body, headers, timeout):
        calls.append(body)
        return {'model': 'jev-test', 'answers': {'event_0': {'type': 'noul', 'noul': 0.95}}, 'usage': {}}
    events, model = Providers(transport=transport).analyze('jev', 'Flood in Lima.')
    assert len(events) == 1 and model == 'jev-test'
    assert calls[0]['questions']['event_0']['type'] == 'noul'


def test_offline_ollama_does_not_fake_success_for_no_lexical_events():
    def offline(*args):
        raise ProviderError('offline')
    with pytest.raises(ProviderError,match='offline'):
        Providers(transport=offline).analyze('ollama','Library open.')


def test_fake_jev_relevance_cannot_invent_outside_lexicon_event(monkeypatch):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':{'report_relevance':{'type':'noul','noul':0.95}}})
    with pytest.raises(ProviderError,match='outside_lexicon'):
        p.analyze('jev','A novel emergency vocabulary without lexicon trigger.')


@pytest.mark.parametrize('probability,count',[(0.95,1),(0.0,0)])
def test_fake_jev_numeric_probability_decision_and_evidence(monkeypatch,probability,count):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':{'event_0':{'type':'noul','noul':probability}}})
    events,model=p.analyze('jev','Flood in Lima.')
    assert len(events)==count
    assert events.provider_evidence['answers']['event_0']['probability']==probability
    assert events.provider_evidence['answers']['event_0']['decision']==('accepted' if count else 'rejected')
    if count:
        assert events[0]['provider_evidence']['probability']==probability


def test_fake_jev_midpoint_abstains_without_creating_event(monkeypatch):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':{'event_0':{'type':'noul','noul':0.5}}})
    with pytest.raises(ProviderError,match='provider_uncertain') as caught:
        p.analyze('jev','Flood in Lima.')
    assert caught.value.evidence['answers']['event_0']=={'probability':0.5,'decision':'uncertain'}
    assert caught.value.model=='jev-test'


@pytest.mark.parametrize('answer',[
    {'type':'noul','noul':True}, {'type':'noul','noul':False},
    {'type':'noul','noul':float('nan')}, {'type':'noul','noul':float('inf')},
    {'type':'noul','noul':-0.1}, {'type':'noul','noul':1.1},
    {'type':'choice','noul':0.95}, {'noul':0.95}, {'type':'noul','noul':'0.95'},
])
def test_fake_jev_rejects_invalid_probability_schema(monkeypatch,answer):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':{'event_0':answer}})
    with pytest.raises(ProviderError,match='schema_invalid'):
        p.analyze('jev','Flood in Lima.')


@pytest.mark.parametrize('answers',[{}, {'wrong_id':{'type':'noul','noul':0.95}}, {'event_0':{'type':'noul','noul':0.95},'extra':{'type':'noul','noul':0.05}}])
def test_fake_jev_exact_answer_ids(monkeypatch,answers):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':answers})
    with pytest.raises(ProviderError,match='schema_invalid'):
        p.analyze('jev','Flood in Lima.')


@pytest.mark.parametrize('probability,expected_status,expected_mentions',[(0.95,'success',1),(0.0,'success',0),(0.5,'failed',0)])
def test_fake_jev_job_persists_probability_and_abstention_without_secret(monkeypatch,tmp_path,probability,expected_status,expected_mentions):
    import json
    import time
    from ncrisis.store import Store
    from ncrisis.ingestion import normalize
    from ncrisis.jobs import Jobs
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    provider=Providers(transport=lambda *args:{'model':'jev-test','answers':{'event_0':{'type':'noul','noul':probability}}})
    store=Store(tmp_path/'db.sqlite')
    document,_=store.add_document(normalize({'text':'Flood in Lima.'}))
    jobs=Jobs(store,provider)
    try:
        identifier=jobs.submit_analysis([document],'jev')
        for _ in range(100):
            job=next(j for j in store.jobs() if j['id']==identifier)
            if job['status'] not in ('pending','running'):
                break
            time.sleep(.01)
        assert job['status']==expected_status
        assert len(store.mentions())==expected_mentions
        trace=store.document(document)['traces'][0]
        assert trace['evidence']['answers']['event_0']['probability']==probability
        assert trace['model']=='jev-test'
        assert 'fake-test-key' not in json.dumps(store.export())
        if probability==0.5:
            assert trace['status']=='uncertain' and trace['error_code']=='provider_uncertain'
            assert store.document(document)['analysis_status']=='failed'
            assert store.pending_ids()==[document]
    finally:
        jobs.close()


@pytest.mark.parametrize('accept,reject',[('nan','0.1'),('0.9','inf'),('0.4','0.1'),('0.9','0.8'),('not-numeric','0.1')])
def test_jev_threshold_configuration_is_bounded(monkeypatch,accept,reject):
    monkeypatch.setenv('NCRISIS_JEV_ACCEPT_THRESHOLD',accept)
    monkeypatch.setenv('NCRISIS_JEV_REJECT_THRESHOLD',reject)
    with pytest.raises(ValueError,match='threshold'):
        Providers()


def test_jev_mixed_candidates_abstain_atomically(monkeypatch):
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-test-key')
    p=Providers(transport=lambda *args:{'model':'jev-test','answers':{'event_0':{'type':'noul','noul':0.95},'event_1':{'type':'noul','noul':0.5}}})
    with pytest.raises(ProviderError,match='provider_uncertain') as caught:
        p.analyze('jev','Flood in Lima. Fire in Cusco.')
    assert caught.value.evidence['answers']['event_0']['decision']=='accepted'
    assert caught.value.evidence['answers']['event_1']['decision']=='uncertain'


def test_baseline_unsupported_declared_language_is_not_negative_classification():
    with pytest.raises(ProviderError,match='unsupported_language') as caught:
        Providers().analyze('baseline','Des personnes ont besoin de secours.',language='fr')
    assert caught.value.evidence['declared_language']=='fr'


def test_baseline_unknown_language_policy_does_not_claim_detection():
    events,_=Providers().analyze('baseline','Flood in Lima.',language='unknown')
    assert events.provider_evidence['language_policy']['automatic_detection'] is False
    assert events.provider_evidence['language_policy']['declared_language']=='unknown'


def test_unsupported_language_job_retains_source_and_retryability(tmp_path):
    import time
    from ncrisis.store import Store
    from ncrisis.ingestion import normalize
    from ncrisis.jobs import Jobs
    store=Store(tmp_path/'db.sqlite')
    document,_=store.add_document(normalize({'text':'Des personnes ont besoin de secours.','language':'fr'}))
    jobs=Jobs(store,Providers())
    try:
        identifier=jobs.submit_analysis([document],'baseline')
        for _ in range(100):
            job=next(j for j in store.jobs() if j['id']==identifier)
            if job['status'] not in ('pending','running'):
                break
            time.sleep(.01)
        assert job['status']=='failed' and job['failed']==1
        result=store.document(document)
        assert result['analysis_status']=='unsupported'
        assert result['mentions']==[]
        assert result['traces'][0]['error_code']=='unsupported_language'
        assert result['traces'][0]['evidence']['declared_language']=='fr'
        assert store.pending_ids()==[document]
    finally:
        jobs.close()


@pytest.mark.parametrize('url',[
    'http://api.typesafe.ai/v1/systemone',
    'https://api.typesafe.ai/v1/systemone/',
    'https://api.typesafe.ai/v1/systemone?key=ignored',
    'https://api.typesafe.ai/v1/systemone#fragment',
    'https://api.typesafe.ai./v1/systemone',
    'https://API.TYPESAFE.AI/v1/systemone',
    'https://user@api.typesafe.ai/v1/systemone',
    'https://api.typesafe.ai.evil.invalid/v1/systemone',
    'https://ai-gateway.vercel.sh:443/typesafe/v1/systemone',
    'https://ai-gateway.vercel.sh/typesafe/v1/systemone?extra=1',
    'https://ai-gateway.vercel.sh/other/v1/systemone',
    'https://127.0.0.1/typesafe/v1/systemone',
])
def test_jev_endpoint_allowlist_rejects_variants_before_transport(monkeypatch,url):
    monkeypatch.setenv('NCRISIS_JEV_URL',url)
    with pytest.raises(ValueError,match='endpoint'):
        Providers(transport=lambda *a:pytest.fail('must not call'))


@pytest.mark.parametrize('url,key_name,model',[
    ('https://api.typesafe.ai/v1/systemone','TYPESAFE_API_KEY','jev-latest'),
    ('https://ai-gateway.vercel.sh/typesafe/v1/systemone','AI_GATEWAY_API_KEY','typesafe-ai/jev-1.14.0'),
])
def test_jev_route_uses_only_endpoint_specific_key_and_model(monkeypatch,url,key_name,model):
    monkeypatch.setenv('NCRISIS_JEV_URL',url)
    monkeypatch.delenv('NCRISIS_JEV_MODEL',raising=False)
    monkeypatch.setenv('TYPESAFE_API_KEY','fake-direct-key')
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-gateway-key')
    calls=[]
    def fake(method,endpoint,body,headers,timeout):
        calls.append((endpoint,body,headers))
        return {'model':model,'answers':{'event_0':{'type':'noul','noul':0.95}},'usage':{'input_tokens':99,'output_tokens':4},'cost':0.00001}
    provider=Providers(transport=fake)
    events,resolved=provider.analyze('jev','Flood in Lima.')
    assert resolved==model and len(events)==1
    endpoint,body,headers=calls[0]
    assert endpoint==url and body['model']==model
    assert headers['Authorization']=='Bearer '+('fake-direct-key' if key_name=='TYPESAFE_API_KEY' else 'fake-gateway-key')
    assert events.provider_evidence['usage']=={'input_tokens':99,'output_tokens':4}
    assert events.provider_evidence['cost']==0.00001
    assert events.provider_evidence['http_request_status']=='success'


@pytest.mark.parametrize('url,present_key',[
    ('https://api.typesafe.ai/v1/systemone','AI_GATEWAY_API_KEY'),
    ('https://ai-gateway.vercel.sh/typesafe/v1/systemone','TYPESAFE_API_KEY'),
])
def test_jev_wrong_route_key_does_not_fallback(monkeypatch,url,present_key):
    monkeypatch.setenv('NCRISIS_JEV_URL',url)
    monkeypatch.delenv('TYPESAFE_API_KEY',raising=False)
    monkeypatch.delenv('AI_GATEWAY_API_KEY',raising=False)
    monkeypatch.setenv(present_key,'fake-wrong-route-key')
    p=Providers(transport=lambda *a:pytest.fail('must not call'))
    with pytest.raises(ProviderError,match='unconfigured'):
        p.analyze('jev','Flood in Lima.')


def test_ollama_disabled_guards_health_analysis_and_evaluation(monkeypatch):
    from ncrisis.evaluation import evaluate
    from fixtures import SYNTHETIC_GOLD
    monkeypatch.setenv('NCRISIS_OLLAMA_ENABLED','false')
    p=Providers(transport=lambda *a:pytest.fail('Ollama must never be contacted'))
    health=p.health()
    assert next(x for x in health if x['id']=='ollama')['status']=='disabled_by_user'
    with pytest.raises(ProviderError,match='disabled_by_user'):
        p.analyze('ollama','Flood in Lima.')
    with pytest.raises(ProviderError,match='disabled_by_user'):
        evaluate(p,'ollama',SYNTHETIC_GOLD)


def test_jev_gateway_uncertainty_is_http_success_with_safe_usage(monkeypatch):
    monkeypatch.setenv('NCRISIS_JEV_URL','https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-gateway-key')
    p=Providers(transport=lambda *a:{'model':'typesafe-ai/jev','answers':{'event_0':{'type':'noul','noul':0.55}},'usage':{'input_tokens':73,'output_tokens':1},'metadata':{'cost':0.000003,'ignored_secret':'not-retained'}})
    with pytest.raises(ProviderError,match='provider_uncertain') as caught:
        p.analyze('jev','Flood in Lima.')
    trace=caught.value.evidence
    assert trace['http_request_status']=='success'
    assert trace['answers']['event_0']['decision']=='uncertain'
    assert trace['usage']['input_tokens']==73
    assert trace['cost']==0.000003
    assert 'ignored_secret' not in str(trace)


@pytest.mark.parametrize('cost',[True,float('nan'),float('inf'),-1,'0.01',1_000_000_001])
def test_jev_untrusted_cost_is_rejected(monkeypatch,cost):
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-gateway-key')
    monkeypatch.setenv('NCRISIS_JEV_URL','https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    p=Providers(transport=lambda *a:{'model':'typesafe-ai/jev','answers':{'event_0':{'type':'noul','noul':0.95}},'cost':cost})
    with pytest.raises(ProviderError,match='schema_invalid_metadata'):
        p.analyze('jev','Flood in Lima.')


@pytest.mark.parametrize('usage',[{'input_tokens':True},{'output_tokens':-1},{'input_tokens':1.5},'invalid'])
def test_jev_untrusted_usage_is_rejected(monkeypatch,usage):
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-gateway-key')
    monkeypatch.setenv('NCRISIS_JEV_URL','https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    p=Providers(transport=lambda *a:{'model':'typesafe-ai/jev','answers':{'event_0':{'type':'noul','noul':0.95}},'usage':usage})
    with pytest.raises(ProviderError,match='schema_invalid_metadata'):
        p.analyze('jev','Flood in Lima.')


@pytest.mark.parametrize('status',[401,403,429])
def test_http_error_transport_does_not_retain_response_or_credentials(monkeypatch,status):
    from urllib.error import HTTPError
    from ncrisis.providers import transport
    class FakeOpener:
        def open(self,req,timeout):
            raise HTTPError(req.full_url,status,'secret-error-body',{'Authorization':'secret-header'},None)
    monkeypatch.setattr('ncrisis.providers.request.build_opener',lambda *a:FakeOpener())
    with pytest.raises(ProviderError) as caught:
        transport('POST','https://ai-gateway.vercel.sh/typesafe/v1/systemone',{}, {'Authorization':'Bearer fake-key'},3)
    assert str(caught.value)==f'http_{status}'
    assert caught.value.evidence=={}


def test_transport_refuses_redirect_before_sending_credentials(monkeypatch):
    from ncrisis.providers import transport
    seen=[]
    def fake_opener(*handlers):
        redirect=next(h for h in handlers if hasattr(h,'redirect_request'))
        proxy=next(h for h in handlers if hasattr(h,'proxies'))
        assert proxy.proxies=={}
        class FakeOpener:
            def open(self,req,timeout):
                seen.append(req.full_url)
                redirect.redirect_request(req,None,302,'redirect',{},'https://attacker.invalid')
        return FakeOpener()
    monkeypatch.setattr('ncrisis.providers.request.build_opener',fake_opener)
    with pytest.raises(ProviderError,match='redirect_refused'):
        transport('POST','https://ai-gateway.vercel.sh/typesafe/v1/systemone',{}, {'Authorization':'Bearer fake-key'},3)
    assert seen==['https://ai-gateway.vercel.sh/typesafe/v1/systemone']


def test_health_gateway_reports_public_route_without_network_or_key(monkeypatch):
    import json
    monkeypatch.setenv('NCRISIS_OLLAMA_ENABLED','false')
    monkeypatch.setenv('NCRISIS_JEV_URL','https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-secret-not-for-browser')
    p=Providers(transport=lambda *a:pytest.fail('health cannot call any provider'))
    health=p.health()
    jev=next(h for h in health if h['id']=='jev')
    assert jev['route']=='vercel_gateway' and jev['model']=='typesafe-ai/jev-1.14.0'
    assert jev['status']=='configured_unverified'
    assert 'fake-secret-not-for-browser' not in json.dumps(health)


def test_jev_defaults_are_the_calibrated_thresholds_and_pinned_gateway_model(monkeypatch):
    for name in ('NCRISIS_JEV_ACCEPT_THRESHOLD', 'NCRISIS_JEV_REJECT_THRESHOLD', 'NCRISIS_JEV_MODEL'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('NCRISIS_JEV_URL', 'https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    p = Providers(transport=lambda *a: pytest.fail('construction cannot call a provider'))
    assert (p.jev_accept, p.jev_reject, p.jev_model) == (0.61, 0.0, 'typesafe-ai/jev-1.14.0')
    monkeypatch.setenv('NCRISIS_JEV_ACCEPT_THRESHOLD', '0.9')
    monkeypatch.setenv('NCRISIS_JEV_REJECT_THRESHOLD', '0.1')
    assert (Providers().jev_accept, Providers().jev_reject) == (0.9, 0.1)


def test_jev_low_probability_abstains_by_default_instead_of_rejecting(monkeypatch):
    monkeypatch.setenv('TYPESAFE_API_KEY', 'fake-test-key')
    p = Providers(transport=lambda *args: {'model': 'jev-test', 'answers': {'event_0': {'type': 'noul', 'noul': 0.05}}})
    with pytest.raises(ProviderError, match='provider_uncertain') as caught:
        p.analyze('jev', 'Flood in Lima.')
    assert caught.value.evidence['answers']['event_0'] == {'probability': 0.05, 'decision': 'uncertain'}
