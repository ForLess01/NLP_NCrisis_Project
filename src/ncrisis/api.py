"""Single-origin, loopback-only API and static evidence workbench."""
import json
import os
import secrets
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from .store import Store
from .providers import Providers
from .jobs import Jobs
from .ingestion import MAX_BYTES, normalize, parse_records
from .evaluation import validate_gold
from .assistant import ask
from .field_demo import load_field_demo
from .sources import SourceError, Sources
from . import neural


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Report(StrictModel):
    text: str = Field(min_length=1, max_length=30000)
    source_namespace: str = Field(default='manual', min_length=1, max_length=120)
    source_id: str | None = Field(default=None, max_length=200)
    version: str = Field(default='1', max_length=80)
    language: str = Field(default='unknown', max_length=30)
    published_at: str | None = None
    event_time: str | None = None
    country: str | None = None
    lat: float | None = None
    lon: float | None = None
    metadata: dict = Field(default_factory=dict)


class Analysis(StrictModel):
    provider: str = 'baseline'
    document_ids: list[str] | None = Field(default=None, max_length=100000)


class Review(StrictModel):
    decision: str
    version: int = Field(ge=1)
    note: str = Field(min_length=1, max_length=2000)


class Evaluation(StrictModel):
    provider: str = 'baseline'
    gold: dict | None = None


class SourceSync(StrictModel):
    analyze: bool = True


class Question(StrictModel):
    question: str = Field(min_length=1, max_length=500)
    context: list[str] = Field(default_factory=list, max_length=6)
    engine: Literal['lexical', 'minilm'] = 'lexical'
    language: Literal['en', 'es'] = 'en'
    generate: bool = False


def create_app(db_path=None, providers=None, source_transport=None):
    store = Store(db_path or os.getenv('NCRISIS_DB', 'runtime/ncrisis.sqlite'))
    providers = providers or Providers()
    jobs = Jobs(store, providers)
    sources = Sources(store, transport=source_transport)
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        store.interrupt_jobs()
        yield
        jobs.close()

    app = FastAPI(title='NCrisis', lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.store, app.state.jobs = store, jobs

    @app.middleware('http')
    async def boundary(request: Request, call_next):
        host = request.headers.get('host', '')
        try:
            parsed = urlsplit('http://'+host)
            valid = parsed.hostname in ('localhost','127.0.0.1','::1') and not parsed.username and not parsed.password and parsed.path == '' and not parsed.query and not parsed.fragment
            _port = parsed.port
        except ValueError:
            valid = False
        if not valid:
            return JSONResponse({'detail':'Loopback Host required'}, status_code=403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin = request.headers.get('origin')
            if origin and origin != 'http://'+host:
                return JSONResponse({'detail':'Same-origin request required'}, status_code=403)
            if not secrets.compare_digest(request.headers.get('x-ncrisis-token',''), token):
                return JSONResponse({'detail':'Session token required; reload the workbench'}, status_code=403)
            length = request.headers.get('content-length')
            try:
                if length is not None and (int(length) < 0 or int(length) > MAX_BYTES):
                    return JSONResponse({'detail':'Request exceeds 32 MiB'}, status_code=413)
            except ValueError:
                return JSONResponse({'detail':'Invalid content length'}, status_code=400)
            # Bound chunked bodies as well as Content-Length requests.
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > MAX_BYTES:
                    return JSONResponse({'detail':'Request exceeds 32 MiB'}, status_code=413)
            request._body = bytes(raw)
        response = await call_next(request)
        response.headers.update({'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",'Cache-Control':'no-store'})
        return response

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({'detail':str(exc)}, status_code=422)

    @app.exception_handler(KeyError)
    async def key_error(request, exc):
        return JSONResponse({'detail':'Record not found'}, status_code=404)

    @app.get('/api/session')
    def session():
        return {'token':token,'security':'Loopback single-user trust model; not multi-user authentication'}

    @app.get('/api/overview')
    def overview():
        return store.overview()

    @app.post('/api/ask')
    def assistant(body: Question):
        try:
            return ask(store, **body.model_dump())
        except neural.ModelUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.post('/api/field-demo', status_code=201)
    def field_demo():
        return load_field_demo(store)

    @app.get('/api/sources')
    def source_list():
        return {'items':sources.list()}

    @app.post('/api/sources/{name}/sync')
    def source_sync(name:str, body:SourceSync|None=None):
        try:
            result = sources.sync(name)
        except ValueError as exc:
            raise HTTPException(404,'Unknown source') from exc
        except SourceError as exc:
            if str(exc) == 'reliefweb_unconfigured':
                raise HTTPException(409,'ReliefWeb needs an approved appname in NCRISIS_RELIEFWEB_APPNAME; no request was sent') from exc
            raise HTTPException(502,f'{name} could not be fetched ({exc}); nothing was imported') from exc
        result['job_id'] = jobs.submit_analysis(result['document_ids'], 'baseline') if (body is None or body.analyze) and result['document_ids'] else None
        return result

    @app.get('/api/providers')
    def provider_health():
        return {'items':providers.health()}

    @app.get('/api/documents')
    def documents(page:int=Query(1,ge=1,le=1000000), limit:int=Query(25,ge=1,le=100), q:str=Query('',max_length=200), language:str=Query('',max_length=30), source:str=Query('',max_length=120)):
        return store.documents(page, limit, q, language, source)

    @app.get('/api/documents/{identifier}')
    def document(identifier:str):
        return store.document(identifier)

    @app.post('/api/documents', status_code=201)
    def add_document(report:Report):
        identifier, status = store.add_document(normalize(report.model_dump()))
        return {'id':identifier,'status':status}

    @app.post('/api/import')
    async def import_file(request:Request, schema:str=Query('generic')):
        filename = request.headers.get('x-filename','')
        if not filename or len(filename)>200 or '/' in filename or '\\' in filename or '..' in filename:
            raise HTTPException(422,'A simple CSV/JSONL filename is required')
        media = request.headers.get('content-type','').split(';')[0]
        if media not in ('text/csv','application/jsonl','application/x-ndjson','application/octet-stream'):
            raise HTTPException(415,'Unsupported upload content type')
        data = await request.body()
        def run_import():
            # Disk spool enables full validation with bounded memory and atomic import.
            with tempfile.TemporaryFile(mode='w+t', encoding='utf8') as spool:
                count = 0
                for row in parse_records(data, filename, schema):
                    spool.write(json.dumps(row)+'\n')
                    count += 1
                spool.seek(0)
                ids, duplicates = store.import_records(json.loads(line) for line in spool)
            return {'inserted':len(ids),'duplicates':duplicates,'records':count,'document_ids':ids[:100],'policy':'Atomic: malformed records or source-version conflicts reject the entire upload'}
        return await run_in_threadpool(run_import)

    def validate_provider(provider):
        if provider not in ('baseline','ollama','jev','minilm'):
            raise ValueError('Unknown provider')
        if provider == 'minilm' and not neural.installed('minilm'):
            raise ValueError('Prepare MiniLM with scripts/prepare-models.py first')
        if provider == 'ollama' and not providers.ollama_enabled:
            raise ValueError('Ollama is disabled by user configuration; no request will be sent')
        if provider == 'jev' and not providers.jev_key:
            raise ValueError('Jev is unconfigured for the selected server-side route; configure its matching key first')

    @app.post('/api/analysis',status_code=202)
    def analysis(body:Analysis):
        validate_provider(body.provider)
        ids = body.document_ids if body.document_ids is not None else store.pending_ids()
        for identifier in ids:
            store.document(identifier)
        if not ids:
            raise ValueError('No pending documents to analyze')
        return {'job_id':jobs.submit_analysis(ids, body.provider)}

    @app.get('/api/jobs')
    def get_jobs():
        return {'items':store.jobs()}

    @app.get('/api/incidents')
    def incidents(page:int=Query(1,ge=1),limit:int=Query(50,ge=1,le=100)):
        return store.incident_page(page,limit)

    @app.get('/api/relations')
    def relations(state:str|None='uncertain'):
        return {'items':store.relations(state)}

    @app.post('/api/relations/{identifier}/review')
    def review(identifier:str, body:Review):
        try:
            return store.review(identifier, body.decision, body.version, body.note)
        except ValueError as exc:
            if 'stale' in str(exc) or 'resolved' in str(exc):
                raise HTTPException(409,str(exc)) from exc
            raise

    @app.get('/api/export')
    def export():
        return JSONResponse(store.export(),headers={'Content-Disposition':'attachment; filename="ncrisis-evidence.json"'})

    @app.post('/api/evaluation',status_code=202)
    def evaluation(body:Evaluation):
        validate_provider(body.provider)
        if body.gold is not None:
            validate_gold(body.gold)
        return {'job_id':jobs.submit_evaluation(body.provider,body.gold)}

    @app.get('/api/evaluation')
    def evaluations():
        return {'items':store.evaluations()}

    @app.get('/api/challenge')
    def challenge():
        path = Path('data/evaluation/pe-es-challenge-v1.json')
        if not path.is_file():
            raise HTTPException(404, 'Launch NCrisis from the project root to use the context challenge.')
        return validate_gold(json.loads(path.read_text(encoding='utf8')))

    @app.post('/api/demo',status_code=201)
    def demo():
        from .evaluation import FIXTURES, FIXTURE_VERSION
        ids, duplicates = store.import_records(normalize({'text':row['text'],'source_namespace':'synthetic-demo','source_id':row['id'],'language':'es' if row['id'] in ('f3','f4','f8') else 'en','event_time':row['event_time'],'metadata':{'synthetic':True,'fixture_version':FIXTURE_VERSION}}) for row in FIXTURES)
        return {'inserted':len(ids),'duplicates':duplicates,'synthetic':True}

    static = Path(__file__).parent/'static'
    app.mount('/static',StaticFiles(directory=static),name='static')

    @app.get('/')
    def index():
        return FileResponse(static/'index.html')

    return app
