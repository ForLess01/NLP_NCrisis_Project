"""In-process ASGI boundary proof without a mocked route transport."""
import asyncio
import json
from ncrisis.api import create_app
from ncrisis.providers import Providers
from fixtures import SYNTHETIC_GOLD


def invoke(app, path, method='GET', body=None, token='', host='127.0.0.1', origin=None):
    async def run():
        payload = json.dumps(body).encode() if body is not None else b''
        headers = [(b'host',host.encode()),(b'content-type',b'application/json'),(b'x-ncrisis-token',token.encode()),(b'content-length',str(len(payload)).encode())]
        if origin:
            headers.append((b'origin',origin.encode()))
        sent = []
        delivered = False
        done = asyncio.Event()
        async def receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type':'http.request','body':payload,'more_body':False}
            await done.wait()
            return {'type':'http.disconnect'}
        async def send(message):
            sent.append(message)
            if message['type']=='http.response.body' and not message.get('more_body'):
                done.set()
        await app({'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','scheme':'http','method':method,'path':path,'raw_path':path.encode(),'query_string':b'','headers':headers,'server':('127.0.0.1',8000),'client':('127.0.0.1',50000),'root_path':''},receive,send)
        status = next(m['status'] for m in sent if m['type']=='http.response.start')
        data = b''.join(m.get('body',b'') for m in sent if m['type']=='http.response.body')
        return status,json.loads(data)
    return asyncio.run(run())


def test_asgi_import_document_export_and_origin(tmp_path):
    app = create_app(tmp_path/'db.sqlite',Providers(transport=lambda *a:{}))
    try:
        token = invoke(app,'/api/session')[1]['token']
        assert invoke(app,'/api/documents','POST',{'text':'Flood in Lima.'},token,origin='https://evil.invalid')[0]==403
        status,result=invoke(app,'/api/documents','POST',{'text':'Flood in Lima.'},token)
        assert status==201
        assert invoke(app,'/api/export')[1]['documents'][0]['id']==result['id']
    finally:
        app.state.jobs.close()


def test_malformed_loopback_hosts_are_rejected(tmp_path):
    app=create_app(tmp_path/'db.sqlite',Providers(transport=lambda *a:{}))
    try:
        for host in ['evil.invalid','127.0.0.1?query','127.0.0.1#fragment','127.0.0.1:bad','127.0.0.1@evil.invalid']:
            assert invoke(app,'/api/session',host=host)[0]==403
    finally:
        app.state.jobs.close()


def test_api_disabled_ollama_rejects_analysis_and_evaluation_before_network(monkeypatch,tmp_path):
    import pytest
    monkeypatch.setenv('NCRISIS_OLLAMA_ENABLED','false')
    app=create_app(tmp_path/'disabled.sqlite',Providers(transport=lambda *a:pytest.fail('network forbidden')))
    try:
        token=invoke(app,'/api/session')[1]['token']
        assert invoke(app,'/api/providers')[0]==200
        for path in ['/api/analysis','/api/evaluation']:
            body={'provider':'ollama','gold':SYNTHETIC_GOLD} if path=='/api/evaluation' else {'provider':'ollama'}
            status,data=invoke(app,path,'POST',body,token)
            assert status==422 and 'disabled by user' in data['detail']
        assert app.state.store.jobs()==[]
    finally:
        app.state.jobs.close()


def test_gateway_job_keeps_http_success_separate_from_policy_abstention(monkeypatch,tmp_path):
    import time
    monkeypatch.setenv('NCRISIS_OLLAMA_ENABLED','false')
    monkeypatch.setenv('NCRISIS_JEV_URL','https://ai-gateway.vercel.sh/typesafe/v1/systemone')
    monkeypatch.setenv('AI_GATEWAY_API_KEY','fake-test-gateway-key')
    def fake(method,url,body,headers,timeout):
        assert method=='POST' and url=='https://ai-gateway.vercel.sh/typesafe/v1/systemone'
        return {'model':'typesafe-ai/jev','answers':{'event_0':{'type':'noul','noul':0.84}},'usage':{'input_tokens':88,'output_tokens':1},'cost':0.000004}
    app=create_app(tmp_path/'gateway.sqlite',Providers(transport=fake))
    try:
        token=invoke(app,'/api/session')[1]['token']
        document=invoke(app,'/api/documents','POST',{'text':'Flood in Lima.','language':'en'},token)[1]['id']
        status,result=invoke(app,'/api/analysis','POST',{'provider':'jev','document_ids':[document]},token)
        assert status==202
        for _ in range(100):
            job=next(j for j in app.state.store.jobs() if j['id']==result['job_id'])
            if job['status'] not in ('pending','running'):
                break
            time.sleep(.01)
        data=invoke(app,'/api/documents/'+document)[1]
        assert data['mentions']==[] and data['analysis_status']=='failed'
        trace=data['traces'][0]
        assert trace['status']=='uncertain' and trace['error_code']=='provider_uncertain'
        assert trace['evidence']['http_request_status']=='success'
        assert trace['evidence']['route']=='vercel_gateway'
        assert trace['evidence']['usage']=={'input_tokens':88,'output_tokens':1}
        assert trace['evidence']['cost']==0.000004
        assert 'fake-test-gateway-key' not in json.dumps(invoke(app,'/api/export')[1])
    finally:
        app.state.jobs.close()
