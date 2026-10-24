"""Local read-only HTTP JSON API and static UI. Bind loopback by default."""
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from .data import ROOT
from .providers import ProviderError
from .scouting import ScoutService
from . import ai

class Handler(BaseHTTPRequestHandler):
    scout_service = None
    service_lock = threading.Lock()

    @classmethod
    def scout(cls):
        with cls.service_lock:
            if cls.scout_service is None: cls.scout_service=ScoutService()
            return cls.scout_service

    def do_POST(self):
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<=0 or length>32768:return self.send(413,{'error':'Invalid request size'})
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict):raise ValueError('JSON object required')
            players=self.scout().players()['data']
            path=urlparse(self.path).path
            role=body.get('role','Central midfielder (8)')
            minutes=max(0,int(body.get('min_minutes',270)))
            if path=='/api/ai/similarity':result=ai.similarity(players,str(body.get('target_id','')),role,minutes,body.get('limit',8))
            elif path=='/api/ai/transfers':result=ai.transfers(players,role,minutes,float(body.get('max_price',30)),str(body.get('exclude_team','')),body.get('limit',12))
            elif path=='/api/ai/report':result=ai.report(players,str(body.get('player_id','')),role,minutes)
            else:return self.send(404,{'error':'Endpoint not found'})
            return self.send(200,result)
        except ProviderError as exc:return self.send(exc.status,{'error':str(exc),'code':exc.code})
        except (ValueError,TypeError,json.JSONDecodeError) as exc:return self.send(400,{'error':str(exc)})
        except Exception:
            import traceback;traceback.print_exc()
            return self.send(500,{'error':'Internal error; inspect server log'})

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
        try:
            if path.path.startswith('/api/'):
                if path.path=='/api/health': return self.send(200,{'status':'ok'})
                if path.path=='/api/scout/players':return self.send(200,self.scout().players())
                if path.path=='/api/ai/model-card':return self.send(200,ai.model_card())
                raise KeyError('Endpoint not found')
            relative=path.path.lstrip('/') or 'index.html'
            f=(ROOT/'public'/relative).resolve()
            if not f.is_relative_to((ROOT/'public').resolve()) or not f.is_file(): return self.send(404,{'error':'Not found'})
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
    from .webapp import create_app
    create_app().run(host=host,port=port,debug=False,threaded=True)
