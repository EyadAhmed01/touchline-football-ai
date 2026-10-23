"""Local read-only HTTP JSON API and static UI. Bind loopback by default."""
import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from .data import ROOT
from .providers import ProviderError
from .scouting import ScoutService

class Handler(BaseHTTPRequestHandler):
    scout_service = None
    service_lock = threading.Lock()

    @classmethod
    def scout(cls):
        with cls.service_lock:
            if cls.scout_service is None: cls.scout_service=ScoutService()
            return cls.scout_service

    def do_POST(self):
        return self.send(405,{'error':'This website exposes read-only scouting data.'})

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
