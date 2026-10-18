import argparse
from .data import ROOT, ingest, load, write_json
from .ml import train
from .server import serve

def main():
    parser=argparse.ArgumentParser(description='Touchline football intelligence')
    sub=parser.add_subparsers(dest='command',required=True)
    s=sub.add_parser('serve'); s.add_argument('--port',type=int,default=8000); s.add_argument('--host',default='127.0.0.1')
    i=sub.add_parser('ingest'); i.add_argument('--competition',type=int,default=43); i.add_argument('--season',type=int,default=106); i.add_argument('--limit',type=int,default=8)
    t=sub.add_parser('train'); t.add_argument('--dataset',choices=['demo','real'],default='demo')
    sub.add_parser('demo')
    a=sub.add_parser('audit'); a.add_argument('--dataset',choices=['demo','real'],default='demo')
    args=parser.parse_args()
    if args.command=='serve': serve(args.port,args.host)
    elif args.command=='ingest': ingest(args.competition,args.season,args.limit)
    elif args.command=='demo': write_json(ROOT/'data/demo.json',load('demo')); print('Synthetic demo generated (seed 42).')
    elif args.command=='audit':
        from .audit import audit
        result=audit(load(args.dataset))
        print(__import__('json').dumps(result,indent=2))
        if not result['passed']: raise SystemExit(1)
    elif args.command=='train':
        model=train(load(args.dataset),ROOT/f'data/model-{args.dataset}.json')
        print(__import__('json').dumps(model['evaluation'],indent=2))
if __name__=='__main__': main()
