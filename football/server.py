"""Local read-only HTTP JSON API and static UI. Bind loopback by default."""
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from .data import ROOT, load
from .analytics import players, match_summary, ranking, report
from .providers import ProviderError, context
from .live import LiveService, current_season

class Handler(BaseHTTPRequestHandler):
    datasets = {}
    live_service = None
    service_lock = threading.Lock()

    @classmethod
    def live(cls):
        with cls.service_lock:
            if cls.live_service is None: cls.live_service=LiveService()
            return cls.live_service

    def do_POST(self):
        return self.send(405,{'error':'This website is read-only. API credentials are configured on the server.'})

    def live_route(self,path,q):
        service=self.live()
        if path=="/api/live/options":return service.options()
        if path=="/api/live/status":return service.client.status()
        common={"scope":q.get("scope","world"),"league":q.get("league","germany"),"season":q.get("season",current_season())}
        provider=q.get("provider","auto")
        context(common["scope"],common["league"])
        if path=="/api/live/scores":return service.live_scores(**common)
        if path=="/api/live/fixtures":return service.fixtures(**common,provider=provider,date=q.get("date",""))
        if path=="/api/live/standings":return service.standings(**common,provider=provider)
        if path=="/api/live/teams":return service.teams(**common,provider=provider)
        if path=="/api/live/coverage":return service.coverage(**common,provider=provider)
        if path=="/api/live/match":return service.detail(q.get("id",""),**common,provider=provider)
        if path=="/api/live/sync-matches":return service.sync_matches(**common,limit=q.get("limit",1))
        if path=="/api/live/players":return service.players(**common,provider=provider,page=q.get("page",1),team=q.get("team",""))
        if path=="/api/live/rank":return service.rank(**common,profile=q.get("profile","Balanced"),target=q.get("target",""),min_minutes=q.get("min_minutes",90),position=q.get("position",""),exclude_team=q.get("exclude_team",""))
        if path=="/api/live/report":return service.report(q.get("id",""),**common)
        if path=="/api/live/transfers":return service.transfers(q.get("team",""),**common)
        if path=="/api/live/cohort":
            _,season=service.validate(**common)
            rows,_=service.pool(common["league"],season)
            return {"data":rows,"cohort":service.cohort_info(common["league"],season)}
        raise KeyError("Endpoint not found")

    def send(self,status,body,ctype='application/json; charset=utf-8'):
        if isinstance(body,(dict,list)): body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        if isinstance(body,str): body=body.encode()
        self.send_response(status)
        self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path=urlparse(self.path)
        q={k:v[0] for k,v in parse_qs(path.query).items()}
        try:
            if path.path.startswith('/api/'):
                if path.path.startswith('/api/live/'):return self.send(200,self.live_route(path.path,q))
                if q.get('scope')=='egypt':raise ValueError('Egypt mode uses only current Egyptian Premier League API data')
                if path.path=='/api/health': return self.send(200,{'status':'ok'})
                if path.path=='/api/datasets': return self.send(200,[{'id':'demo','available':True},{'id':'real','available':(ROOT/'data/real.json').exists()}])
                kind=q.get('dataset','demo')
                if kind not in ('real','demo'): raise ValueError('Unknown dataset')
                if kind not in self.datasets: self.datasets[kind]=load(kind)
                ds=self.datasets[kind]
                if path.path=='/api/overview':
                    return self.send(200,{'kind':ds['kind'],'label':ds['label'],'notice':ds['notice'],'revision':ds['revision'],
                        'sources':ds['sources'],'matches':[{k:m[k] for k in ['id','date','home','away','competition']} for m in ds['matches']],
                        'players':len(players(ds)),'events':sum(len(m['events']) for m in ds['matches'])})
                if path.path=='/api/players': return self.send(200,players(ds))
                if path.path=='/api/match':
                    m=next((m for m in ds['matches'] if m['id']==q.get('id')),None)
                    if m is None: raise KeyError('Match not found')
                    return self.send(200,match_summary(m))
                if path.path=='/api/rank':
                    minutes=float(q.get('min_minutes',90))
                    if not 0<=minutes<=100000: raise ValueError('Invalid minutes threshold')
                    return self.send(200,ranking(ds,q.get('target'),q.get('profile','Balanced'),minutes,q.get('position',''),q.get('exclude_team','')))
                if path.path=='/api/report': return self.send(200,report(ds,q.get('id')))
                if path.path=='/api/model':
                    f=ROOT/f'data/model-{kind}.json'
                    if not f.exists(): raise FileNotFoundError(f'Run python3 -m football train --dataset {kind}')
                    result=json.loads(f.read_text())
                    if result['revision']!=ds['revision'] or set(result['train_matches']+result['test_matches'])!={m['id'] for m in ds['matches']}:
                        raise ValueError('Model is stale; retrain on the current dataset')
                    return self.send(200,result)
                raise KeyError('Endpoint not found')
            relative=path.path.lstrip('/') or 'index.html'
            f=(ROOT/'web'/relative).resolve()
            if not f.is_relative_to((ROOT/'web').resolve()) or not f.is_file(): return self.send(404,{'error':'Not found'})
            return self.send(200,f.read_bytes(),mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
        except ProviderError as exc:self.send(exc.status,{"error":str(exc),"code":exc.code})
        except (ValueError,TypeError) as exc: self.send(400,{'error':str(exc)})
        except KeyError as exc: self.send(404,{'error':str(exc)})
        except FileNotFoundError as exc: self.send(409,{'error':str(exc)})
        except Exception:
            self.send(500,{'error':'Internal error; inspect server log'})
            import traceback
            traceback.print_exc()

def serve(port=8000,host='127.0.0.1'):
    print(f'Touchline is running at http://{host}:{port}',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
