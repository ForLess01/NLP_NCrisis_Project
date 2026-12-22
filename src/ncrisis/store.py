"""SQLite evidence ledger: short transactions, retained claims and review history."""
import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .nlp import DISTINCT_EVENT_SOURCES, SOURCE_DISTANCE_KM, extract, link_threshold, score_candidate, source_difference


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid.uuid4().hex


SCHEMA = '''
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY, source_namespace TEXT NOT NULL, source_id TEXT NOT NULL,
 version TEXT NOT NULL, hash TEXT NOT NULL, text TEXT NOT NULL, language TEXT NOT NULL,
 metadata TEXT NOT NULL, published_at TEXT, ingested_at TEXT NOT NULL, event_time TEXT,
 country TEXT, lat REAL, lon REAL, analysis_status TEXT NOT NULL DEFAULT 'pending',
 UNIQUE(source_namespace, source_id, version));
CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, event_type TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mentions (id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
 incident_id TEXT REFERENCES incidents(id), event_type TEXT NOT NULL, evidence TEXT NOT NULL,
 data TEXT NOT NULL, provider TEXT NOT NULL, rejected INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS mentions_type ON mentions(event_type);
CREATE INDEX IF NOT EXISTS documents_search ON documents(source_namespace, analysis_status);
CREATE TABLE IF NOT EXISTS claims (id TEXT PRIMARY KEY, mention_id TEXT NOT NULL REFERENCES mentions(id), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS relations (id TEXT PRIMARY KEY, left_id TEXT NOT NULL REFERENCES mentions(id),
 right_id TEXT NOT NULL REFERENCES mentions(id), score REAL NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, UNIQUE(left_id,right_id));
CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, relation_id TEXT NOT NULL REFERENCES relations(id),
 decision TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL, previous_version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS traces (id TEXT PRIMARY KEY, document_id TEXT, provider TEXT NOT NULL,
 model TEXT, status TEXT NOT NULL, error_code TEXT, duration_ms REAL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, kind TEXT NOT NULL, provider TEXT NOT NULL, status TEXT NOT NULL,
 total INTEGER NOT NULL, processed INTEGER NOT NULL DEFAULT 0, succeeded INTEGER NOT NULL DEFAULT 0,
 failed INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0,
 error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evaluations (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_syncs (id TEXT PRIMARY KEY, source TEXT NOT NULL, status TEXT NOT NULL,
 fetched INTEGER NOT NULL DEFAULT 0, inserted INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0,
 rejected INTEGER NOT NULL DEFAULT 0, error TEXT, created_at TEXT NOT NULL);
'''


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)
            columns = {row['name'] for row in db.execute('PRAGMA table_info(traces)')}
            if 'evidence' not in columns:
                db.execute("ALTER TABLE traces ADD COLUMN evidence TEXT NOT NULL DEFAULT '{}'")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA journal_mode=WAL')
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def interrupt_jobs(self):
        with self.connection() as db:
            db.execute("UPDATE jobs SET status='interrupted',error='Process restarted; submit a new job',updated_at=? WHERE status IN ('pending','running')", (now(),))

    def add_document(self, row):
        with self.connection() as db:
            return self._insert(db, row)

    def _insert(self, db, row):
        digest = hashlib.sha256(row['text'].encode()).hexdigest()
        existing = db.execute('SELECT * FROM documents WHERE source_namespace=? AND source_id=? AND version=?', (row['source_namespace'], row['source_id'], row['version'])).fetchone()
        if existing:
            fields = ('language','published_at','event_time','country','lat','lon')
            metadata_changed = json.loads(existing['metadata']) != row['metadata']
            if existing['hash'] != digest or metadata_changed or any(existing[f] != row[f] for f in fields):
                raise ValueError('Existing source version has different content; supply a new version')
            return existing['id'], 'duplicate'
        identifier = uid()
        db.execute('INSERT INTO documents (id,source_namespace,source_id,version,hash,text,language,metadata,published_at,ingested_at,event_time,country,lat,lon) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (identifier, row['source_namespace'], row['source_id'], row['version'], digest, row['text'], row['language'], json.dumps(row['metadata']), row['published_at'], now(), row['event_time'], row['country'], row['lat'], row['lon']))
        return identifier, 'inserted'

    def record_sync(self, source, status, fetched=0, inserted=0, duplicates=0, rejected=0, error=None):
        with self.connection() as db:
            db.execute('INSERT INTO source_syncs VALUES (?,?,?,?,?,?,?,?,?)', (uid(), source, status, fetched, inserted, duplicates, rejected, error, now()))

    def last_syncs(self):
        with self.connection() as db:
            rows = db.execute('SELECT * FROM source_syncs WHERE rowid IN (SELECT max(rowid) FROM source_syncs GROUP BY source)').fetchall()
            totals = dict(db.execute('SELECT source_namespace, count(*) FROM documents GROUP BY source_namespace').fetchall())
            return {row['source']: dict(row) for row in rows}, totals

    def datasets(self):
        with self.connection() as db:
            rows = db.execute('''SELECT source_namespace AS source, count(*) AS documents,
                    count(DISTINCT source_id) AS records, sum(lat IS NOT NULL) AS mapped,
                    sum(analysis_status='pending') AS pending, sum(analysis_status='complete') AS analyzed,
                    min(ingested_at) AS first_ingested, max(ingested_at) AS last_ingested,
                    min(coalesce(event_time, published_at)) AS earliest_event, max(coalesce(event_time, published_at)) AS latest_event
                FROM documents GROUP BY source_namespace ORDER BY documents DESC''').fetchall()
            languages = {}
            for row in db.execute('SELECT source_namespace, language, count(*) FROM documents GROUP BY source_namespace, language'):
                languages.setdefault(row[0], {})[row[1]] = row[2]
            items = [{**dict(row), 'languages': languages.get(row['source'], {})} for row in rows]
            return {'items': items, 'total_documents': sum(item['documents'] for item in items)}

    def import_records(self, records):
        inserted, duplicates = [], 0
        # All records have already been validated. A conflicting source version rolls back this import.
        with self.connection() as db:
            for row in records:
                identifier, status = self._insert(db, row)
                if status == 'inserted':
                    inserted.append(identifier)
                else:
                    duplicates += 1
        return inserted, duplicates

    def document(self, identifier):
        with self.connection() as db:
            row = db.execute('SELECT * FROM documents WHERE id=?', (identifier,)).fetchone()
            if not row:
                raise KeyError(identifier)
            value = dict(row)
            value['metadata'] = json.loads(value['metadata'])
            value['traces'] = [{**dict(trace), 'evidence':json.loads(trace['evidence'])} for trace in db.execute('SELECT * FROM traces WHERE document_id=? ORDER BY rowid DESC', (identifier,))]
            value['mentions'] = [self._mention(r) for r in db.execute('SELECT * FROM mentions WHERE document_id=?', (identifier,))]
            return value

    @staticmethod
    def _mention(row):
        value = dict(row)
        value['data'] = json.loads(value['data'])
        return value

    def documents(self, page=1, limit=25, query='', language='', source=''):
        where, params = ['1=1'], []
        for expression, value in [('text LIKE ?', f'%{query}%' if query else ''), ('language=?', language), ('source_namespace=?', source)]:
            if value:
                where.append(expression)
                params.append(value)
        clause = ' AND '.join(where)
        with self.connection() as db:
            total = db.execute(f'SELECT count(*) FROM documents WHERE {clause}', params).fetchone()[0]
            rows = db.execute(f'SELECT id,source_namespace,source_id,version,language,substr(text,1,250) AS preview,analysis_status,ingested_at FROM documents WHERE {clause} ORDER BY ingested_at DESC,id LIMIT ? OFFSET ?', params+[limit, (page-1)*limit]).fetchall()
            return {'items': [dict(r) for r in rows], 'total': total, 'page': page, 'limit': limit}

    def pending_ids(self, limit=100000):
        with self.connection() as db:
            return [r[0] for r in db.execute("SELECT id FROM documents WHERE analysis_status IN ('pending','failed','unsupported') LIMIT ?", (limit,))]

    def analyze(self, document_id, provider, provider_events=None):
        document = self.document(document_id)
        events = extract(document['text']) if provider_events is None else provider_events
        with self.connection() as db:
            # Idempotent analysis preserves prior human decisions and trace history.
            if db.execute('SELECT analysis_status FROM documents WHERE id=?', (document_id,)).fetchone()[0] == 'complete':
                return 0
            for event in events:
                event['event_time'] = document['event_time']
                identifier, incident = uid(), uid()
                db.execute('INSERT INTO incidents VALUES (?,?,?)', (incident, event['event_type'], now()))
                db.execute('INSERT INTO mentions (id,document_id,incident_id,event_type,evidence,data,provider) VALUES (?,?,?,?,?,?,?)', (identifier, document_id, incident, event['event_type'], event['evidence'], json.dumps(event), provider))
                for claim in event['claims']:
                    db.execute('INSERT INTO claims VALUES (?,?,?)', (uid(), identifier, json.dumps(claim)))
                # Indexed type blocking, bounded latest candidates: no full-corpus quadratic sweep.
                # Prefilter what source metadata already rules out, so it cannot crowd the bounded window.
                candidates = db.execute(f'''SELECT m.*, d.source_namespace, d.source_id, d.lat, d.lon, d.event_time FROM mentions m JOIN documents d ON d.id=m.document_id
                    WHERE m.event_type=? AND m.document_id<>? AND m.rejected=0
                      AND NOT (d.source_namespace=? AND d.source_namespace IN ({",".join("?"*len(DISTINCT_EVENT_SOURCES))}) AND d.source_id<>?)
                      AND (? IS NULL OR d.lat IS NULL OR abs(d.lat-?) <= ?)
                    ORDER BY m.rowid DESC LIMIT 100''', (event['event_type'], document_id, document['source_namespace'], *DISTINCT_EVENT_SOURCES,
                                                         document['source_id'], document['lat'], document['lat'], SOURCE_DISTANCE_KM/111)).fetchall()
                for candidate in candidates:
                    # Structured source metadata can rule a pair out; it never makes a pair the same incident.
                    if source_difference(document, dict(candidate)):
                        continue
                    score = score_candidate(event, json.loads(candidate['data']), link_threshold(document, dict(candidate)))
                    if score['decision'] == 'different':
                        continue
                    db.execute('INSERT INTO relations (id,left_id,right_id,score,state,reason) VALUES (?,?,?,?,?,?)', (uid(), identifier, candidate['id'], score['score'], 'uncertain', score['reason']))
            db.execute("UPDATE documents SET analysis_status='complete' WHERE id=?", (document_id,))
        return len(events)

    def mentions(self):
        with self.connection() as db:
            return [self._mention(r) for r in db.execute('SELECT * FROM mentions ORDER BY rowid')]

    def active_evidence(self, limit):
        with self.connection() as db:
            rows = db.execute('''
                SELECT m.id AS mention_id, m.document_id, m.event_type, m.data,
                       d.source_namespace, d.source_id, d.language, d.country, d.event_time,
                       json_extract(d.metadata, '$.synthetic') IS 1 AS synthetic
                FROM mentions m JOIN documents d ON d.id=m.document_id
                WHERE m.rejected=0 AND d.analysis_status='complete'
                ORDER BY m.rowid DESC LIMIT ?''', (limit,))
            return [{**dict(row), 'data': json.loads(row['data']), 'synthetic': bool(row['synthetic'])}
                    for row in rows]

    def relations(self, state=None, limit=100):
        with self.connection() as db:
            rows = db.execute('''
                SELECT r.*, l.evidence AS left_evidence, l.document_id AS left_document,
                       ld.source_namespace AS left_source, ld.source_id AS left_source_id,
                       ld.event_time AS left_time, ld.country AS left_country,
                       rh.evidence AS right_evidence, rh.document_id AS right_document,
                       rd.source_namespace AS right_source, rd.source_id AS right_source_id,
                       rd.event_time AS right_time, rd.country AS right_country
                FROM relations r
                JOIN mentions l ON l.id=r.left_id JOIN documents ld ON ld.id=l.document_id
                JOIN mentions rh ON rh.id=r.right_id JOIN documents rd ON rd.id=rh.document_id
                WHERE l.rejected=0 AND rh.rejected=0 AND (? IS NULL OR r.state=?)
                ORDER BY r.rowid DESC LIMIT ?''', (state, state, limit)).fetchall()
            return [dict(r) for r in rows]

    def review(self, relation_id, decision, version, note):
        if decision not in ('same', 'new', 'reject'):
            raise ValueError('Invalid review decision')
        with self.connection() as db:
            row = db.execute('SELECT * FROM relations WHERE id=?', (relation_id,)).fetchone()
            if not row:
                raise KeyError(relation_id)
            if row['version'] != version:
                raise ValueError('Review is stale; reload evidence before deciding')
            if row['state'] != 'uncertain':
                raise ValueError('Review already resolved; history is immutable')
            left = db.execute('SELECT * FROM mentions WHERE id=?', (row['left_id'],)).fetchone()
            right = db.execute('SELECT * FROM mentions WHERE id=?', (row['right_id'],)).fetchone()
            if left['rejected'] or right['rejected']:
                raise ValueError('Related evidence was rejected; refresh the queue')
            if decision == 'same':
                db.execute('UPDATE mentions SET incident_id=? WHERE incident_id=?', (right['incident_id'], left['incident_id']))
                db.execute('DELETE FROM incidents WHERE id NOT IN (SELECT incident_id FROM mentions WHERE incident_id IS NOT NULL)')
            elif decision == 'new' and left['incident_id'] == right['incident_id']:
                raise ValueError('Mentions already consolidated by another decision; refresh evidence')
            elif decision == 'reject':
                db.execute('UPDATE mentions SET rejected=1 WHERE id=?', (left['id'],))
            db.execute('UPDATE relations SET state=?,version=version+1 WHERE id=?', (decision, relation_id))
            db.execute('INSERT INTO reviews VALUES (?,?,?,?,?,?)', (uid(), relation_id, decision, note, now(), version))
            return {'id': relation_id, 'state': decision, 'version': version+1}

    def incidents(self, limit=100, offset=0):
        with self.connection() as db:
            incidents = []
            for row in db.execute('SELECT * FROM incidents WHERE EXISTS (SELECT 1 FROM mentions WHERE mentions.incident_id=incidents.id AND rejected=0) ORDER BY rowid DESC LIMIT ? OFFSET ?', (limit, offset)):
                item = dict(row)
                mentions = [self._mention(r) for r in db.execute('SELECT m.*,d.source_namespace,d.source_id,d.language FROM mentions m JOIN documents d ON d.id=m.document_id WHERE incident_id=? AND rejected=0', (row['id'],))]
                if not mentions:
                    continue
                item['mentions'] = mentions
                item['claims'] = [{'mention_id': m['id'], 'document_id': m['document_id'], **c} for m in mentions for c in m['data']['claims']]
                quantities = {}
                for claim in item['claims']:
                    if claim['kind'] == 'quantity':
                        quantities.setdefault(claim['value']['unit'], set()).add(claim['value']['quantity'])
                item['conflicts'] = [{'unit': key, 'values': sorted(values), 'interpretation': 'Conflicting observations or possible update; never summed'} for key, values in quantities.items() if len(values) > 1]
                incidents.append(item)
            return incidents

    def incident_page(self, page=1, limit=50):
        with self.connection() as db:
            total = db.execute('SELECT count(DISTINCT incident_id) FROM mentions WHERE rejected=0').fetchone()[0]
        offset = (page-1)*limit
        return {'items':self.incidents(limit, offset), 'page':page, 'limit':limit, 'total':total, 'has_next':offset+limit < total}

    def create_job(self, kind, provider, total):
        identifier = uid()
        with self.connection() as db:
            db.execute('INSERT INTO jobs (id,kind,provider,status,total,created_at,updated_at) VALUES (?,?,?,?,?,?,?)', (identifier, kind, provider, 'pending', total, now(), now()))
        return identifier

    def update_job(self, identifier, **values):
        allowed = {'status','processed','succeeded','failed','duplicates','error'}
        if not set(values) <= allowed:
            raise ValueError('Unsupported job fields')
        values['updated_at'] = now()
        with self.connection() as db:
            db.execute('UPDATE jobs SET '+','.join(f'{k}=?' for k in values)+' WHERE id=?', [*values.values(), identifier])

    def jobs(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT * FROM jobs ORDER BY created_at DESC LIMIT 30')]

    def trace(self, document_id, provider, model, status, error_code=None, duration_ms=None, evidence=None):
        with self.connection() as db:
            db.execute('INSERT INTO traces (id,document_id,provider,model,status,error_code,duration_ms,created_at,evidence) VALUES (?,?,?,?,?,?,?,?,?)', (uid(), document_id, provider, model, status, error_code, duration_ms, now(), json.dumps(evidence or {}, allow_nan=False)))

    def fail_document(self, identifier, status='failed'):
        if status not in ('failed','unsupported'):
            raise ValueError('Invalid failed document status')
        with self.connection() as db:
            db.execute('UPDATE documents SET analysis_status=? WHERE id=?', (status,identifier))

    def overview(self):
        with self.connection() as db:
            counts = {name: db.execute(f'SELECT count(*) FROM {name}').fetchone()[0] for name in ['documents','mentions','incidents','reviews']}
            counts['incidents'] = db.execute('SELECT count(DISTINCT incident_id) FROM mentions WHERE rejected=0').fetchone()[0]
            counts['uncertain'] = db.execute("SELECT count(*) FROM relations r JOIN mentions l ON l.id=r.left_id JOIN mentions rh ON rh.id=r.right_id WHERE r.state='uncertain' AND l.rejected=0 AND rh.rejected=0").fetchone()[0]
            counts['pending'] = db.execute("SELECT count(*) FROM documents WHERE analysis_status='pending'").fetchone()[0]
            kinds = [dict(r) for r in db.execute('SELECT event_type,count(*) AS count FROM mentions WHERE rejected=0 GROUP BY event_type ORDER BY count DESC')]
            languages = [dict(r) for r in db.execute('SELECT language,count(*) AS count FROM documents GROUP BY language')]
            points = [dict(r) for r in db.execute('''
                SELECT id, lat, lon, source_id, country, event_time, substr(text,1,145) AS preview,
                       json_extract(metadata,'$.synthetic') IS 1 AS synthetic
                FROM documents WHERE lat IS NOT NULL AND lon IS NOT NULL
                  AND rowid IN (SELECT max(rowid) FROM documents GROUP BY source_namespace, source_id)
                ORDER BY rowid DESC LIMIT 250''')]
            return {'counts': counts, 'event_types': kinds, 'languages': languages, 'updated_at': now(),
                    'points': points, 'mapped': db.execute('SELECT count(*) FROM documents WHERE lat IS NOT NULL').fetchone()[0]}

    def save_evaluation(self, data):
        identifier = uid()
        with self.connection() as db:
            db.execute('INSERT INTO evaluations VALUES (?,?,?)', (identifier, json.dumps(data), now()))
        return identifier

    def evaluations(self):
        with self.connection() as db:
            return [{'id': r['id'], 'created_at': r['created_at'], **json.loads(r['data'])} for r in db.execute('SELECT * FROM evaluations ORDER BY rowid DESC LIMIT 20')]

    def export(self):
        with self.connection() as db:
            result = {table: [dict(r) for r in db.execute(f'SELECT * FROM {table}')] for table in ['documents','mentions','claims','relations','reviews','traces','jobs','evaluations']}
        for row in result['documents']:
            row['metadata'] = json.loads(row['metadata'])
        for trace in result['traces']:
            trace['evidence'] = json.loads(trace['evidence'])
        for table in ('mentions','claims','evaluations'):
            for row in result[table]:
                row['data'] = json.loads(row['data'])
        result['incidents'] = self.incidents(limit=1000000)
        result['schema_version'] = 1
        result['exported_at'] = now()
        return result
