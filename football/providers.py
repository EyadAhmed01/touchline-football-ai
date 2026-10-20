"""Free-only football providers. Fixed hosts, durable caching and hard request budgets."""
import hashlib
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from .data import ROOT

LEAGUES = {
    'germany': {'name':'Bundesliga','country':'Germany','api':78,'sportsdb':'4331','sportsdb_name':'German Bundesliga','openliga':'bl1'},
    'england': {'name':'Premier League','country':'England','api':39,'sportsdb':'4328','sportsdb_name':'English Premier League'},
    'spain': {'name':'La Liga','country':'Spain','api':140,'sportsdb':'4335','sportsdb_name':'Spanish La Liga'},
    'italy': {'name':'Serie A','country':'Italy','api':135,'sportsdb':'4332','sportsdb_name':'Italian Serie A'},
    'france': {'name':'Ligue 1','country':'France','api':61,'sportsdb':'4334','sportsdb_name':'French Ligue 1'},
    'egypt': {'name':'Egyptian Premier League','country':'Egypt','api':233,'sportsdb':'4829','sportsdb_name':'Egyptian Premier League'},
}
SOURCES = {
    'openligadb': {'name':'OpenLigaDB','url':'https://www.openligadb.de/','terms':'https://www.openligadb.de/lizenz','limitations':['Community-maintained results; updates can lag.','In-progress state is inferred from kickoff and finish flag, not a provider live-status field.','Player season statistics and coordinate event data are not supplied.']},
    'sportsdb': {'name':'TheSportsDB free API','url':'https://www.thesportsdb.com/docs/api','terms':'https://www.thesportsdb.com/terms_of_use','limitations':['Free responses are truncated and may contain only one upcoming fixture or five table rows.','Live scores are a paid provider feature; free fixtures/results refresh here but are not guaranteed live.','No season player performance statistics or coordinate events on this integration.']},
    'api-football': {'name':'API-Football free plan','url':'https://www.api-football.com/documentation-v3','terms':'https://www.api-football.com/terms','limitations':['Free plan: 100 provider requests/day; this app caps its usage at 90/day.','Current-season entitlement varies; provider errors are shown without substituting other seasons.','Coverage varies by league/season; player statistics can lag live match updates.','Coordinate pass/pressure event streams are not provided by this integration.']},
}

class ProviderError(Exception):
    def __init__(self,message,code='provider_unavailable',status=503):
        super().__init__(message);self.code=code;self.status=status


def utc(ts=None):
    return datetime.fromtimestamp(time.time() if ts is None else ts,timezone.utc).isoformat()


def context(scope='world',league='germany'):
    if scope not in ('world','egypt'):raise ValueError('Scope must be world or egypt')
    if scope=='egypt':
        if league!='egypt':raise ValueError('Egypt mode permits Egyptian Premier League only')
    elif league=='egypt' or league not in LEAGUES:raise ValueError('Choose a supported World league')
    return LEAGUES[league]


def read_env():
    values={}
    path=ROOT/'.env'
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith('APIFOOTBALL_KEY='):values['APIFOOTBALL_KEY']=line.split('=',1)[1].strip()
    return os.environ.get('APIFOOTBALL_KEY',values.get('APIFOOTBALL_KEY','')).strip()


class Client:
    def __init__(self,path=None,transport=None,clock=time.time):
        self.path=Path(path or ROOT/'data/live-cache.sqlite3')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.clock=clock;self.transport=transport or self._transport
        self.key=read_env();self.plan_verified_at=0;self.remaining=None
        self._db=sqlite3.connect(self.path,check_same_thread=False)
        self._db.executescript('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, payload TEXT, fetched REAL, expires REAL, url TEXT); CREATE TABLE IF NOT EXISTS quota (day TEXT PRIMARY KEY, used INTEGER);')
        self._db.execute('CREATE TABLE IF NOT EXISTS restrictions (fingerprint TEXT, season INTEGER, expires REAL, message TEXT, PRIMARY KEY(fingerprint,season))')
        self._db.commit();self.failures={};self.minute_calls={}

    def close(self):self._db.close()

    def _transport(self,url,headers):
        req=urllib.request.Request(url,headers={'User-Agent':'TouchlineResearch/2.0 (local football analytics)','Accept':'application/json',**headers})
        try:
            with urllib.request.urlopen(req,timeout=15) as r:
                return json.load(r),dict(r.headers)
        except urllib.error.HTTPError as exc:
            if exc.code in (401,403):raise ProviderError('Provider rejected access. Check your free key and season permissions.','access_denied',403) from None
            if exc.code==429:raise ProviderError('Provider rate limit reached. Cached records remain available.','rate_limited',429) from None
            raise ProviderError(f'Provider returned HTTP {exc.code}.','upstream_error') from None
        except (OSError,ValueError) as exc:raise ProviderError('Provider could not be reached or returned invalid JSON.','network_error') from None

    def used(self):
        day=datetime.fromtimestamp(self.clock(),timezone.utc).date().isoformat()
        row=self._db.execute('SELECT used FROM quota WHERE day=?',(day,)).fetchone()
        return row[0] if row else 0

    def fetch(self,provider,path,params=None,ttl=300,allow_stale=True,key=None):
        hosts={'sportsdb':'https://www.thesportsdb.com/api/v1/json/123/','openligadb':'https://api.openligadb.de/','api-football':'https://v3.football.api-sports.io/'}
        if provider not in hosts:raise ValueError('Unknown provider')
        url=hosts[provider]+path+('?' + urllib.parse.urlencode(sorted((params or {}).items())) if params else '')
        secret=key if key is not None else self.key
        fingerprint=hashlib.sha256(secret.encode()).hexdigest()[:12] if provider=='api-football' else ''
        cachekey=hashlib.sha256((url+fingerprint).encode()).hexdigest()
        with self.lock:
            now=self.clock()
            row=self._db.execute('SELECT payload,fetched,expires FROM cache WHERE key=?',(cachekey,)).fetchone()
            def result(payload,fetched,cached,stale=False,error=None):
                return payload,{'provider':provider,'source_url':url,'fetched_at':utc(fetched),'age_seconds':round(max(0,now-fetched)), 'cached':cached,'stale':stale,'refresh_seconds':ttl,'error':error}
            if row and row[2]>now:return result(json.loads(row[0]),row[1],True)
            try:
                failed=self.failures.get(cachekey)
                if failed and failed[0]>now:raise failed[1]
                if provider=='api-football':
                    if not secret:raise ProviderError('The server data connection is not configured yet. Current data will become available once the server administrator activates it.','key_required',409)
                    if self.used()>=90 or self.remaining==0:raise ProviderError('Free daily request budget reached. Try tomorrow (UTC); cached data is labeled stale.','daily_budget',429)
                    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
                    self._db.execute('INSERT INTO quota(day,used) VALUES (?,1) ON CONFLICT(day) DO UPDATE SET used=used+1',(day,));self._db.commit()
                # Limit bursts across every endpoint, including requests with different parameters.
                calls=[x for x in self.minute_calls.get(provider,[]) if now-x<60]
                if len(calls)>= (8 if provider=='api-football' else 25):raise ProviderError('Please wait a minute before loading more provider data.','minute_budget',429)
                self.minute_calls[provider]=calls+[now]
                payload,headers=self.transport(url,{'x-apisports-key':secret} if provider=='api-football' else {})
                if not isinstance(payload,(dict,list)):raise ProviderError('Unexpected provider response.','schema_error')
                if provider=='sportsdb' and not isinstance(payload,dict):
                    raise ProviderError('Unexpected TheSportsDB response schema.','schema_error')
                if provider=='openligadb' and not isinstance(payload,list):
                    raise ProviderError('Unexpected OpenLigaDB response schema.','schema_error')
                if provider=='api-football':
                    if not isinstance(payload,dict):raise ProviderError('Unexpected API-Football response schema.','schema_error')
                    remaining={k.lower():v for k,v in headers.items()}.get('x-ratelimit-requests-remaining')
                    if remaining is not None:
                        try:self.remaining=int(remaining)
                        except ValueError:pass
                    if payload.get('errors'):raise ProviderError('API-Football: '+str(payload['errors']).replace(secret,'[redacted]')[:450],'provider_restriction',409)
                    expected=dict if path=='status' else list
                    if not isinstance(payload.get('response'),expected):raise ProviderError('API-Football response is missing its expected data field.','schema_error')
                if provider=='api-football' and path=='status':
                    status=payload.get('response',{})
                    payload={'response':{'subscription':status.get('subscription',{}),'requests':status.get('requests',{})},'errors':[]}
                encoded=json.dumps(payload,allow_nan=False)
                self._db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?)',(cachekey,encoded,now,now+ttl,url));self._db.commit()
                return result(payload,now,False)
            except ProviderError as exc:
                self.failures[cachekey]=(now+60,exc)
                if row and allow_stale:return result(json.loads(row[0]),row[1],True,True,{'code':exc.code,'message':str(exc)})
                raise

    def verify_free(self,key=None):
        if key is None and self.plan_verified_at>self.clock()-86400:return
        payload,_=self.fetch('api-football','status',ttl=86400,key=key,allow_stale=False)
        status=payload.get('response',{})
        subscription=status.get('subscription',{})
        if str(subscription.get('plan','')).lower()!='free' or subscription.get('active') is not True:
            raise ProviderError('Only an active FREE API-Football plan is accepted. Paid plans are disabled in Touchline.','free_plan_required',409)
        self.plan_verified_at=self.clock()

    def connect(self,key,persist=False):
        if not isinstance(key,str) or not 10<=len(key.strip())<=160 or any(c.isspace() for c in key):raise ValueError('Enter a valid API-Football key')
        key=key.strip();self.verify_free(key)
        with self.lock:
            self.key=key;self.remaining=None
            if persist:
                path=ROOT/'.env';fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
                with os.fdopen(fd,'w') as f:f.write('APIFOOTBALL_KEY='+key+'\n')
                path.chmod(0o600)
        return self.status()

    def status(self):
        return {'free_only':True,'api_football_configured':bool(self.key),'free_plan_verified':self.plan_verified_at>self.clock()-86400,
            'local_requests_used_today':self.used(),'local_daily_limit':90,'provider_requests_remaining':self.remaining,
            'providers':SOURCES,'key_storage':'server only; never returned to the browser','research_event_data':'StatsBomb historical imports only'}

    def restriction(self,season):
        if not self.key or season is None:return None
        fingerprint=hashlib.sha256(self.key.encode()).hexdigest()[:12]
        with self.lock:
            row=self._db.execute('SELECT message,expires FROM restrictions WHERE fingerprint=? AND season=?',(fingerprint,int(season))).fetchone()
        return row[0] if row and row[1]>self.clock() else None

    def api(self,path,params,ttl=300):
        self.verify_free()
        season=params.get('season')
        blocked=self.restriction(season)
        if blocked:raise ProviderError(blocked,'provider_restriction',409)
        try:return self.fetch('api-football',path,params,ttl)
        except ProviderError as exc:
            if season is not None and exc.code=='provider_restriction' and 'season' in str(exc).lower():
                fingerprint=hashlib.sha256(self.key.encode()).hexdigest()[:12]
                with self.lock:
                    self._db.execute('INSERT OR REPLACE INTO restrictions VALUES (?,?,?,?)',(fingerprint,int(season),self.clock()+86400,str(exc)));self._db.commit()
            raise

    def choose(self,league,provider='auto',season=None):
        if provider not in ('auto','sportsdb','openligadb','api-football'):raise ValueError('Unknown provider')
        if provider=='auto':return 'api-football' if self.key and not self.restriction(season) else ('openligadb' if league=='germany' else 'sportsdb')
        if provider=='openligadb' and league!='germany':raise ValueError('OpenLigaDB integration covers Bundesliga only')
        return provider
