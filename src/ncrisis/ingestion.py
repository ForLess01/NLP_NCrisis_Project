"""Bounded CSV/JSONL parsing. Imports validate fully before any database write."""
import csv
import io
import json
import hashlib
from datetime import datetime

MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 100_000
MAX_TEXT = 30_000
HUMSET_FIELDS = ('entry_id', 'lead_id', 'project_id', 'document', 'lang', 'n_tokens', 'project_title', 'created_at', 'sectors', 'pillars_1d', 'pillars_2d', 'subpillars_1d', 'subpillars_2d')


def normalize(row, schema='generic'):
    if not isinstance(row, dict):
        raise ValueError('Record must be an object')
    text = row.get('excerpt') if schema == 'humset' else row.get('text')
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError(f'Text must be nonempty and at most {MAX_TEXT} characters')
    namespace = row.get('source_namespace', 'humset' if schema == 'humset' else 'upload')
    source_id = row.get('entry_id') if schema == 'humset' else row.get('source_id')
    if schema == 'humset' and (source_id is None or source_id == ''):
        raise ValueError('HumSet entry_id is required')
    if source_id is None or source_id == '':
        source_id = hashlib.sha256(text.encode()).hexdigest()
    if not isinstance(source_id, (str, int)) or isinstance(source_id, bool):
        raise ValueError('Source ID must be a string or integer')
    version = row.get('version', '1')
    language = row.get('lang', row.get('language', 'unknown'))
    for field, value, maximum in [('source_namespace', namespace, 120), ('source_id', str(source_id), 200), ('version', version, 80), ('language', language, 30)]:
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(f'{field} is invalid')
    metadata = {key: row[key] for key in HUMSET_FIELDS if key in row} if schema == 'humset' else row.get('metadata', {})
    if not isinstance(metadata, dict) or len(json.dumps(metadata)) > 20_000:
        raise ValueError('Metadata must be an object below 20,000 characters')
    result = {'text': text, 'source_namespace': namespace, 'source_id': str(source_id), 'version': version, 'language': language, 'metadata': metadata, 'published_at': row.get('published_at'), 'event_time': row.get('event_time'), 'country': row.get('country'), 'lat': row.get('lat'), 'lon': row.get('lon')}
    for name in ('published_at', 'event_time'):
        value = result[name]
        if value in ('', None):
            result[name] = None
        else:
            if not isinstance(value, str):
                raise ValueError(f'{name} must be an ISO timestamp')
            try:
                datetime.fromisoformat(value.replace('Z', '+00:00'))
            except ValueError as exc:
                raise ValueError(f'{name} must be an ISO timestamp') from exc
    for name, bound in [('lat', 90), ('lon', 180)]:
        value = result[name]
        if value in ('', None):
            result[name] = None
        else:
            try:
                value = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{name} must be numeric') from exc
            if not -bound <= value <= bound:
                raise ValueError(f'{name} is outside valid range')
            result[name] = value
    if (result['lat'] is None) != (result['lon'] is None):
        raise ValueError('Latitude and longitude must be supplied together')
    if result['country'] is not None and (not isinstance(result['country'], str) or len(result['country']) > 100):
        raise ValueError('Country must be text below 100 characters')
    return result


def parse_records(data, filename, schema):
    if schema not in ('generic', 'humset'):
        raise ValueError('Unknown import schema')
    if len(data) > MAX_BYTES:
        raise ValueError('Upload exceeds 32 MiB')
    try:
        content = data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('Upload must be UTF-8') from exc
    name = filename.casefold()
    if name.endswith('.csv'):
        csv.field_size_limit(MAX_TEXT + 20_000)
        reader = csv.DictReader(io.StringIO(content))
        if not reader.fieldnames or ('excerpt' if schema == 'humset' else 'text') not in reader.fieldnames:
            raise ValueError('CSV missing required text column')
        source = enumerate(reader, 2)
    elif name.endswith('.jsonl'):
        source = ((line, json.loads(value)) for line, value in enumerate(content.splitlines(), 1) if value.strip())
    else:
        raise ValueError('Only .csv and .jsonl uploads are supported')
    count = 0
    try:
        for line, row in source:
            count += 1
            if count > MAX_ROWS:
                raise ValueError('Upload exceeds 100,000 records')
            try:
                yield normalize(row, schema)
            except ValueError as exc:
                raise ValueError(f'Invalid line {line}: {exc}') from exc
    except json.JSONDecodeError as exc:
        # The generator's line is the failing nonempty JSONL record.
        line_number = next((n for n, v in enumerate(content.splitlines(), 1) if v.strip() and _invalid_json(v)), '?')
        raise ValueError(f'Invalid JSON on line {line_number}') from exc
    except csv.Error as exc:
        raise ValueError(f'Invalid CSV: {exc}') from exc
    if not count:
        raise ValueError('Upload contains no records')


def _invalid_json(value):
    try:
        json.loads(value)
        return False
    except json.JSONDecodeError:
        return True
