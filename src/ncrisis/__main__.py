"""Run: python -m ncrisis serve | seed | evaluate."""
import argparse
import json
import os
from .store import Store
from .providers import Providers
from .evaluation import evaluate, FIXTURES
from .ingestion import normalize


def main():
    parser = argparse.ArgumentParser(description='NCrisis local evidence workbench')
    parser.add_argument('command',choices=['serve','seed','evaluate'])
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--db',default=os.getenv('NCRISIS_DB','runtime/ncrisis.sqlite'))
    parser.add_argument('--provider',choices=['baseline','minilm','ollama','jev'],default='baseline')
    parser.add_argument('--gold', help='Annotated JSON for the evaluate command')
    args = parser.parse_args()
    if args.command == 'serve':
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(args.db),host='127.0.0.1',port=args.port,log_level='warning',access_log=False)
    elif args.command == 'evaluate':
        gold = None
        if args.gold:
            with open(args.gold, encoding='utf8') as source:
                gold = json.load(source)
        print(json.dumps(evaluate(Providers(),args.provider,gold),indent=2))
    else:
        store = Store(args.db)
        ids, duplicates = store.import_records(normalize({'text':r['text'],'source_namespace':'synthetic-demo','source_id':r['id'],'event_time':r['event_time'],'metadata':{'synthetic':True}}) for r in FIXTURES)
        for identifier in ids:
            store.analyze(identifier,'baseline')
        print(json.dumps({'inserted':len(ids),'duplicates':duplicates,'synthetic':True}))


if __name__ == '__main__':
    main()
