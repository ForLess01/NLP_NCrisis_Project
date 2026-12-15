"""Run: python -m ncrisis serve | evaluate --gold FILE | evaluate-linking --db FILE."""
import argparse
import json
import os
from .providers import Providers
from .evaluation import evaluate, evaluate_linking, load_linking_documents


def main():
    parser = argparse.ArgumentParser(description='NCrisis local evidence workbench')
    parser.add_argument('command',choices=['serve','evaluate','evaluate-linking'],
                        help='serve the workbench; evaluate against annotated gold; evaluate-linking scores USGS-GDACS linking against labels from source metadata')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--db',default=os.getenv('NCRISIS_DB','runtime/ncrisis.sqlite'))
    parser.add_argument('--provider',choices=['baseline','minilm','ollama','jev'],default='baseline')
    parser.add_argument('--gold', help='Annotated JSON for the evaluate command')
    parser.add_argument('--max-records', type=int, default=500,
                        help='largest gold the evaluate command accepts (default 500, the upload cap)')
    args = parser.parse_args()
    if args.command == 'serve':
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(args.db),host='127.0.0.1',port=args.port,log_level='warning',access_log=False)
    elif args.command == 'evaluate-linking':
        try:
            documents = load_linking_documents(args.db)
        except FileNotFoundError as exc:
            parser.error(str(exc))
        print(json.dumps(evaluate_linking(documents), indent=2))
    else:
        if not args.gold:
            parser.error('evaluate requires --gold with annotated JSON')
        with open(args.gold, encoding='utf8') as source:
            gold = json.load(source)
        print(json.dumps(evaluate(Providers(),args.provider,gold,max_records=args.max_records),indent=2))

if __name__ == '__main__':
    main()
