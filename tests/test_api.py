"""Foreground real HTTP integration, no HTTPX dependency or mocked API success."""
import json
import os
import socket
import subprocess
import sys
import time
from urllib import request, error
import pytest
from fixtures import SYNTHETIC_GOLD


@pytest.fixture
def server(tmp_path):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {**os.environ, 'PYTHONPATH': 'src', 'NCRISIS_OLLAMA_URL': 'http://127.0.0.1:1', 'NCRISIS_OLLAMA_ENABLED':'false'}
    process = subprocess.Popen([sys.executable,'-m','ncrisis','serve','--port',str(port),'--db',str(tmp_path/'test.sqlite')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(100):
            try:
                with request.urlopen(base+'/api/session',timeout=1) as response:
                    token = json.load(response)['token']
                break
            except (OSError,error.URLError):
                if process.poll() is not None:
                    pytest.fail(process.stderr.read().decode())
                time.sleep(.05)
        else:
            pytest.fail('Server did not become ready')
        yield base, token
    finally:
        process.terminate()
        process.wait(timeout=10)


def call(server,path,body=None,headers=None,raw=False):
    base, token = server
    headers = {'X-NCrisis-Token':token,'Content-Type':'application/json',**(headers or {})}
    data = body if raw else json.dumps(body).encode() if body is not None else None
    try:
        with request.urlopen(request.Request(base+path,data=data,headers=headers),timeout=10) as response:
            return response.status,json.load(response)
    except error.HTTPError as exc:
        return exc.code,json.load(exc)


def wait_job(server,identifier):
    for _ in range(100):
        jobs = call(server,'/api/jobs')[1]['items']
        job = next(j for j in jobs if j['id']==identifier)
        if job['status'] not in ('pending','running'):
            return job
        time.sleep(.05)
    pytest.fail('Job did not finish')


def test_conversation_cites_sources_and_honors_review(server):
    def ask(question, context=None):
        status, answer = call(server, '/api/ask', {
            'question': question, 'context': context or [], 'engine': 'lexical', 'language': 'es'
        })
        assert status == 200
        return answer

    assert ask('¿Qué pasó en Puno?')['status'] == 'no_evidence'
    assert call(server, '/api/ask', {'question': '    '})[0] == 422
    assert call(server, '/api/ask', {'question': 'Lima', 'engine': 'jev'})[0] == 422
    for text in ['Flood in Lima damaged 12 homes.', 'Flood in Lima damaged 15 homes.',
                 'Incendio en Cusco dejó 3 heridos.', 'No hubo inundación en Lima.']:
        call(server, '/api/documents', {'text': text, 'event_time': '2024-02-01'})
    job = call(server, '/api/analysis', {})[1]
    assert wait_job(server, job['job_id'])['status'] == 'success'
    result = ask('¿Qué pasó en Lima?')
    assert result['status'] == 'different_counts'
    assert len(result['sources']) == 2
    for source in result['sources']:
        doc = call(server, '/api/documents/' + source['document_id'])[1]
        assert doc['text'][source['start']:source['end']] == source['quote']
    context = [s['mention_id'] for s in result['sources']]
    follow = ask('¿Y cuántas viviendas?', context)
    assert '12' in follow['answer'] and '15' in follow['answer'] and '27' not in follow['answer']
    assert ask('¿Y cuántos heridos?', context)['status'] == 'no_evidence'
    assert ask('¿Hubo inundaciones en París?', context)['sources'] == []
    assert ask('¿Qué ocurrió en Cusco?', context)['sources'][0]['quote'].startswith('Incendio')
    relation = next(r for r in call(server, '/api/relations')[1]['items']
                    if 'homes' in r['left_evidence'] and 'homes' in r['right_evidence'])
    call(server, '/api/relations/'+relation['id']+'/review', {
        'decision': 'reject', 'version': 1, 'note': 'Discard the later observation.'
    })
    assert len(ask('¿Y cuántas viviendas?', context)['sources']) == 1


def test_no_prepared_content_is_offered(server):
    for path in ('/api/demo', '/api/field-demo'):
        assert call(server, path, {})[0] == 404
    assert call(server, '/api/challenge')[0] == 404
    assert call(server, '/api/overview')[1]['counts']['documents'] == 0
    assert call(server, '/api/evaluation', {'provider': 'baseline'})[0] == 422
    assert call(server, '/api/datasets')[1] == {'items': [], 'total_documents': 0}


def test_datasets_are_computed_from_stored_documents(server):
    call(server, '/api/documents', {'text': 'Flood in Lima damaged 12 homes.', 'language': 'en', 'lat': -12.0, 'lon': -77.0})
    call(server, '/api/documents', {'text': 'Inundación en Puno.', 'language': 'es'})
    call(server, '/api/import', b'text\nFire in Quito.\n', {'X-Filename': 'r.csv', 'Content-Type': 'text/csv'}, True)
    data = call(server, '/api/datasets')[1]
    assert data['total_documents'] == 3
    items = {item['source']: item for item in data['items']}
    assert items['manual']['documents'] == 2 and items['manual']['mapped'] == 1
    assert items['manual']['languages'] == {'en': 1, 'es': 1}
    assert items['upload']['documents'] == 1 and items['upload']['pending'] == 1
    assert wait_job(server, call(server, '/api/analysis', {'provider': 'baseline'})[1]['job_id'])['status'] == 'success'
    assert {i['source']: i for i in call(server, '/api/datasets')[1]['items']}['manual']['analyzed'] == 2


def test_map_shows_latest_version_of_each_source_record(server):
    for version, lat in (('1', 10.0), ('2', 11.0)):
        call(server, '/api/documents', {'text': f'Flood update {version}.', 'source_namespace': 'gdacs', 'source_id': 'FL-1', 'version': version, 'lat': lat, 'lon': 20.0})
    points = call(server, '/api/overview')[1]['points']
    assert [p['lat'] for p in points] == [11.0]


def test_full_import_analysis_review_export(server):
    status, result = call(server,'/api/import',b'source_id,text,event_time\na,Flood in Lima damaged 12 homes.,2024-02-01\nb,Flood in Lima damaged 15 homes.,2024-02-01\n',{'X-Filename':'reports.csv','Content-Type':'text/csv'},True)
    assert status == 200 and result['inserted']==2
    status, result = call(server,'/api/analysis',{'provider':'baseline'})
    assert status==202 and wait_job(server,result['job_id'])['status']=='success'
    relations = call(server,'/api/relations')[1]['items']
    assert len(relations)==1
    relation = relations[0]
    assert call(server,f"/api/relations/{relation['id']}/review",{'decision':'same','version':relation['version'],'note':'Verified fixed synthetic evidence'})[0]==200
    assert call(server,f"/api/relations/{relation['id']}/review",{'decision':'new','version':relation['version'],'note':'stale'})[0]==409
    export = call(server,'/api/export')[1]
    assert len(export['incidents'])==1 and export['incidents'][0]['conflicts']
    assert len(export['claims'])==2
    assert all('fake-test-key' not in json.dumps(t) for t in export['traces'])


def test_security_and_atomic_validation(server):
    assert call(server,'/api/documents',{'text':'Flood'}, {'Origin':'https://attacker.invalid'})[0]==403
    assert call(server,'/api/overview',headers={'Host':'attacker.invalid'})[0]==403
    assert call(server,'/api/documents',{'text':'Flood'}, {'X-NCrisis-Token':'bad'})[0]==403
    assert call(server,'/api/documents',{'text':'Flood','unknown':1})[0]==422
    assert call(server,'/api/documents',{'text':'x'*30001})[0]==422
    assert call(server,'/api/import',b'{"text":"Flood"}\nbroken',{'X-Filename':'bad.jsonl','Content-Type':'application/jsonl'},True)[0]==422
    assert call(server,'/api/overview')[1]['counts']['documents']==0
    assert call(server,'/api/import',b'text\nFlood',{'X-Filename':'../bad.csv','Content-Type':'text/csv'},True)[0]==422
    status, result = call(server,'/api/documents',{'text':'<script>alert(1)</script> Flood in Lima.'})
    assert status==201
    document = call(server,'/api/documents/'+result['id'])[1]
    assert '<script>' in document['text']  # Stored literally; browser test proves safe rendering.
    assert call(server,'/api/analysis',{'provider':'jev'})[0]==422


def test_evaluation_actual_metrics(server):
    status,result = call(server,'/api/evaluation',{'provider':'baseline','gold':SYNTHETIC_GOLD})
    assert status==202 and wait_job(server,result['job_id'])['status']=='success'
    metric = call(server,'/api/evaluation')[1]['items'][0]
    assert metric['synthetic'] is True and metric['records']==8
    assert metric['relevance']['tp']==6
    assert metric['false_merges']==0


def test_incident_exact_full_page_has_no_next(server):
    for identifier in ['page-a','page-b']:
        assert call(server,'/api/documents',{'text':'Flood in Lima.','source_id':identifier})[0]==201
    job=call(server,'/api/analysis',{'provider':'baseline'})[1]['job_id']
    assert wait_job(server,job)['status']=='success'
    result=call(server,'/api/incidents?limit=2&page=1')[1]
    assert len(result['items'])==2
    assert result['total']==2 and result['has_next'] is False
    second=call(server,'/api/incidents?limit=2&page=2')[1]
    assert second['items']==[] and second['total']==2 and second['has_next'] is False
