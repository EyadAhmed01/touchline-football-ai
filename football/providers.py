"""Keyless current-player provider with durable caching and honest stale state."""
import gzip
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .data import ROOT


SOURCES = {
    'fpl': {
        'name':'Fantasy Premier League public API',
        'url':'https://fantasy.premierleague.com/',
        'terms':'https://www.premierleague.com/terms-and-conditions',
        'limitations':[
            'Premier League players only; no Champions League player dataset.',
            'Values are Fantasy Premier League records and may differ from independent scouting definitions.',
            'Availability news and current-season totals can change between refreshes.'
        ]
    }
}


class ProviderError(Exception):
    def __init__(self,message,code='provider_unavailable',status=503):
        super().__init__(message);self.code=code;self.status=status


def utc(timestamp):
    return datetime.fromtimestamp(timestamp,timezone.utc).isoformat()


class Client:
    def __init__(self,path=None,transport=None,clock=time.time):
        configured_path=os.getenv("PLAYER_CACHE_PATH")
        if path:self.path=Path(path)
        elif configured_path:self.path=Path(configured_path)
        elif os.getenv("VERCEL"):self.path=Path(tempfile.mkdtemp(prefix="touchline-cache-"))/"players.sqlite3"
        else:self.path=ROOT/'data/player-cache.sqlite3'
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.clock=clock;self.transport=transport or self._transport
        self._db=sqlite3.connect(self.path,check_same_thread=False)
        self._db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, payload TEXT, fetched REAL, expires REAL, url TEXT)')
        self._db.commit();self.failures={};self.minute_calls=[]

    def close(self):self._db.close()

    def _transport(self,url,headers):
        request=urllib.request.Request(url,headers={'User-Agent':'TouchlineResearch/3.0 (local football scouting)','Accept':'application/json','Accept-Encoding':'gzip',**headers})
        try:
            with urllib.request.urlopen(request,timeout=30) as response:  # nosec B310
                body=response.read()
                if response.headers.get('Content-Encoding','').lower()=='gzip':body=gzip.decompress(body)
                return json.loads(body),dict(response.headers)
        except urllib.error.HTTPError as exc:
            if exc.code==429:raise ProviderError('The player provider rate limit was reached. Cached records remain available.','rate_limited',429) from None
            raise ProviderError(f'The player provider returned HTTP {exc.code}.','upstream_error') from None
        except (OSError,ValueError,gzip.BadGzipFile):
            raise ProviderError('The player provider could not be reached or returned invalid data.','network_error') from None

    def fetch(self,provider,path,params=None,ttl=300,allow_stale=True):
        if provider!='fpl':raise ValueError('Only the Fantasy Premier League player provider is supported')
        url='https://fantasy.premierleague.com/api/'+path+('?' + urllib.parse.urlencode(sorted((params or {}).items())) if params else '')
        cache_key=hashlib.sha256(url.encode()).hexdigest()
        with self.lock:
            now=self.clock();row=self._db.execute('SELECT payload,fetched,expires FROM cache WHERE key=?',(cache_key,)).fetchone()
            def result(payload,fetched,cached,stale=False,error=None):
                return payload,{'provider':'fpl','source_url':url,'fetched_at':utc(fetched),'age_seconds':round(max(0,now-fetched)),'cached':cached,'stale':stale,'refresh_seconds':ttl,'error':error}
            if row and row[2]>now:return result(json.loads(row[0]),row[1],True)
            try:
                failed=self.failures.get(cache_key)
                if failed and failed[0]>now:raise failed[1]
                self.minute_calls=[timestamp for timestamp in self.minute_calls if now-timestamp<60]
                if len(self.minute_calls)>=25:raise ProviderError('Please wait a minute before refreshing player data.','minute_budget',429)
                self.minute_calls.append(now)
                payload,_=self.transport(url,{})
                if not isinstance(payload,dict) or not isinstance(payload.get('elements'),list):
                    raise ProviderError('Unexpected Fantasy Premier League response schema.','schema_error')
                encoded=json.dumps(payload,allow_nan=False)
                self._db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?)',(cache_key,encoded,now,now+ttl,url));self._db.commit()
                return result(payload,now,False)
            except ProviderError as exc:
                self.failures[cache_key]=(now+60,exc)
                if row and allow_stale:return result(json.loads(row[0]),row[1],True,True,{'code':exc.code,'message':str(exc)})
                raise
