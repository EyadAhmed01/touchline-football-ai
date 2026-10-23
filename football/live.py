"""League-scoped live read models. Missing measures stay missing."""
import math
import inspect
from functools import wraps
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlencode
from .providers import Client, ProviderError, LEAGUES, SOURCES, context


def number(value):
    try:
        n=float(str(value).replace('%',''))
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None


def integer(value):
    n=number(value)
    return int(n) if n is not None else None


def current_season():
    now=datetime.now(ZoneInfo('Africa/Cairo'))
    return now.year if now.month>=7 else now.year-1


def envelope(data,provider,meta,**extra):
    metas=meta if isinstance(meta,list) else [meta]
    return {'data':data,'provider':provider,'provider_name':SOURCES[provider]['name'],'fetched_at':min((m['fetched_at'] for m in metas),default=None),
        'stale':any(m['stale'] for m in metas),'sources':metas,'limitations':SOURCES[provider]['limitations'],**extra}


def free_fallback(method):
    """Use an explicitly labeled free fallback, never a different season or synthetic data."""
    signature=inspect.signature(method)
    @wraps(method)
    def wrapped(self,*args,**kwargs):
        bound=signature.bind(self,*args,**kwargs);bound.apply_defaults()
        values=dict(bound.arguments);values.pop('self')
        requested=values.get('provider','auto');league=values.get('league','england');season=values.get('season') or current_season()
        notice=self.client.restriction(season) if requested=='auto' else None
        try:result=method(self,**values)
        except ProviderError as exc:
            if requested!='auto' or not self.client.key:raise
            if exc.code not in ('provider_restriction','daily_budget','rate_limited','access_denied','minute_budget','network_error','upstream_error'):raise
            notice=str(exc)
            # Retry on the explicit keyless provider. Retrying with ``auto`` can
            # select the same restricted API request again.
            values['provider']='openligadb' if league=='germany' else 'sportsdb'
            result=method(self,**values)
        if notice and isinstance(result,dict):
            result['connection_notice']=('This free account limits season totals to 2022–2024. Live-match data is available separately.' if '2022 to 2024' in notice else notice)+' Fixtures and table coverage are labeled below.'
        return result
    return wrapped


def profile_row(p,s,league,season,source):
    games=s.get('games') or {};goals=s.get('goals') or {};shots=s.get('shots') or {};passes=s.get('passes') or {};tackles=s.get('tackles') or {};dribbles=s.get('dribbles') or {}
    values={'goals':number(goals.get('total')),'assists':number(goals.get('assists')),'shots':number(shots.get('total')),'key_passes':number(passes.get('key')),'tackles':number(tackles.get('total')),'interceptions':number(tackles.get('interceptions')),'dribbles':number(dribbles.get('success'))}
    minutes=number(games.get('minutes'));position=games.get('position') or 'Unknown'
    position={'G':'Goalkeeper','D':'Defender','M':'Midfielder','F':'Attacker'}.get(position,position)
    team_id=str(s['team']['id']);player_id=p.get('id')
    # Some live-match rows omit a provider player ID. Keep those players distinct
    # by club/name instead of collapsing every unknown identity into ID "0".
    if player_id in (None,0,'0',''):
        normalized='-'.join(str(p.get('name') or 'unknown').casefold().split())
        player_id=f'name:{team_id}:{normalized}'
    return {'id':str(player_id),'name':p['name'],'team_id':team_id,'team':s['team']['name'],'position':position,'minutes':minutes,'appearances':integer(games.get('appearences')),'rating':number(games.get('rating')),'age':p.get('age'),'nationality':p.get('nationality'),'league':league,'season':season,'metrics':values,'rates':{k:v*90/minutes if v is not None and minutes and minutes>0 else None for k,v in values.items()},'source':source['source_url'],'fetched_at':source['fetched_at'],'basis':'season'}


class LiveService:
    def __init__(self,client=None):
        self.client=client or Client()
        with self.client.lock:
            self.client._db.execute('CREATE TABLE IF NOT EXISTS player_pages (league TEXT, season INTEGER, team TEXT, page INTEGER, payload TEXT, fetched TEXT, total INTEGER, PRIMARY KEY(league,season,team,page))')
            self.client._db.execute('CREATE TABLE IF NOT EXISTS match_samples (league TEXT, season INTEGER, fixture TEXT, payload TEXT, fetched TEXT, PRIMARY KEY(league,season,fixture))')
            self.client._db.execute('CREATE TABLE IF NOT EXISTS club_links (league TEXT, season INTEGER, sportsdb_id TEXT, api_id TEXT, name TEXT, PRIMARY KEY(league,season,sportsdb_id))')
            self.client._db.commit()

    def options(self):
        return {'competitions':[{ 'id':k,**v} for k,v in LEAGUES.items()],
            'season':current_season(),'today':datetime.now(ZoneInfo('Africa/Cairo')).date().isoformat(),'timezone':'Africa/Cairo'}

    def validate(self,scope,league,season):
        cfg=context(scope,league)
        season=int(season)
        if not 2000<=season<=datetime.now(timezone.utc).year+1:raise ValueError('Invalid season start year')
        return cfg,season

    def fixtures(self,scope='world',league='england',season=None,provider='auto',date=''):
        requested_provider=provider
        cfg,season=self.validate(scope,league,season or current_season())
        if requested_provider not in ('auto','api-football'):raise ValueError('The match centre uses API-Football only')
        if date:
            try:datetime.strptime(date,'%Y-%m-%d')
            except ValueError:raise ValueError('Date must be YYYY-MM-DD') from None
        today=datetime.now(ZoneInfo('Africa/Cairo')).date().isoformat()
        selected_date=date or today
        selected_day=datetime.strptime(selected_date,'%Y-%m-%d').date()
        today_day=datetime.strptime(today,'%Y-%m-%d').date()
        if not today_day-timedelta(days=1)<=selected_day<=today_day+timedelta(days=1):
            raise ValueError('Free live data is available for yesterday, today and tomorrow only')
        # API-Football Free may permit the calendar endpoint for the current
        # season while rejecting season-wide queries. Request one date without
        # a season/league parameter, then enforce both fields locally.
        date_feed=season==current_season()
        provider='api-football'
        rows=[];meta=[]
        if provider=='api-football':
            params={'date':selected_date,'timezone':'Africa/Cairo'} if date_feed else {'league':cfg['api'],'season':season,'timezone':'Africa/Cairo','date':selected_date}
            raw,m=self.client.api('fixtures',params,ttl=90 if selected_date==today else 3600);meta.append(m)
            seen=set()
            for item in raw.get('response',[]):
                if item.get('league',{}).get('id')!=cfg['api'] or integer(item.get('league',{}).get('season'))!=season:continue
                fixture=item.get('fixture') or {};fixture_id=str(fixture.get('id',''))
                try:fixture_date=datetime.fromisoformat(fixture['date'].replace('Z','+00:00')).astimezone(ZoneInfo('Africa/Cairo')).date().isoformat()
                except (KeyError,TypeError,ValueError):continue
                if fixture_date!=selected_date or not fixture_id or fixture_id in seen:continue
                seen.add(fixture_id);row=self._api_fixture(item,league)
                # A cached provider snapshot can retain an in-play status after
                # its calendar day. Preserve the status text, but never present
                # a historical fixture as currently live.
                if selected_date!=today:row['is_live']=False
                rows.append(row)
            coverage=f'Exact Cairo calendar date ({selected_date}); filtered to the selected league and season.'
        elif provider=='sportsdb':
            if date:
                raw,m=self.client.fetch(provider,'eventsday.php',{'d':date,'l':cfg['sportsdb_name']},ttl=300);meta.append(m)
                items=raw.get('events') or []
            else:
                items=[]
                for endpoint in ('eventsnextleague.php','eventspastleague.php'):
                    raw,m=self.client.fetch(provider,endpoint,{'id':cfg['sportsdb']},ttl=600);meta.append(m);items.extend(raw.get('events') or [])
            seen=set()
            for e in items:
                if str(e.get('idLeague'))!=cfg['sportsdb'] or e.get('strSeason')!=f'{season}-{season+1}' or e['idEvent'] in seen:continue
                if date and e.get('dateEvent')!=date:continue
                seen.add(e['idEvent']);rows.append(self._sports_fixture(e,league))
            coverage='Partial free feed: recent and next fixtures only, or limited matches on selected date. Not a complete schedule or guaranteed live scores.'
        else:
            path=f'getmatchdata/bl1/{season}' if date or season!=current_season() else 'getmatchdata/bl1'
            raw,m=self.client.fetch(provider,path,ttl=60 if not date else 300);meta.append(m)
            for e in raw:
                if e.get('leagueShortcut')!='bl1' or integer(e.get('leagueSeason'))!=season:continue
                if date and datetime.fromisoformat(e['matchDateTimeUTC'].replace('Z','+00:00')).astimezone(ZoneInfo('Africa/Cairo')).date().isoformat()!=date:continue
                rows.append(self._open_fixture(e))
            coverage='Current matchday from the community feed.' if not date else 'Matches on the selected Cairo date.'
        live_available=date_feed and selected_date==today;live_error=None
        if not date_feed and self.client.key and requested_provider in ('auto','api-football') and season==current_season() and selected_date==today:
            try:
                live=self.live_scores(scope,league,season)
                live_available=True;meta.extend(live['sources'])
                api_ids={r['id'] for r in live['data']}
                rows=[r for r in rows if not (r.get('provider')=='api-football' and r['id'] in api_ids) and r.get('api_fixture_id') not in api_ids]
                rows.extend(live['data'])
            except ProviderError as exc:live_error=str(exc)
        refresh=90 if any(r['is_live'] for r in rows) else 900 if live_available else 3600
        result=envelope(sorted(rows,key=lambda r:(not r['is_live'],r['kickoff'] or '')),provider,meta,scope=scope,league=league,season=season,selected_date=selected_date,date_feed_connected=date_feed,coverage=coverage,live_capable=live_available,auto_refresh_seconds=refresh)
        result['live_feed_connected']=live_available
        if live_available:result['provider_name']='API-Football live + '+SOURCES[provider]['name'] if provider!='api-football' else SOURCES[provider]['name']
        if live_error:result['live_feed_error']=live_error
        return result

    def live_scores(self,scope='world',league='germany',season=None):
        cfg,season=self.validate(scope,league,season or current_season())
        raw,m=self.client.api('fixtures',{'live':'all'},ttl=90)
        rows=[self._api_fixture(e,league) for e in raw.get('response',[]) if e.get('league',{}).get('id')==cfg['api'] and integer(e['league'].get('season'))==season]
        return envelope(rows,'api-football',m,scope=scope,league=league,season=season,coverage='Provider-reported in-play matches only. An empty list means no in-play record was returned for this league.',live_capable=True)


    def _api_fixture(self,e,league):
        f=e['fixture'];s=f['status'];teams=e['teams'];g=e.get('goals',{})
        return {'id':str(f['id']),'provider':'api-football','league':league,'home':{'id':str(teams['home']['id']),'name':teams['home']['name']},'away':{'id':str(teams['away']['id']),'name':teams['away']['name']},
            'home_score':integer(g.get('home')),'away_score':integer(g.get('away')),'kickoff':f['date'], 'status':s.get('short','Unknown'),'status_text':s.get('long','Unknown'),
            'elapsed':integer(s.get('elapsed')),'is_live':s.get('short') in ('1H','HT','2H','ET','BT','P','INT','LIVE'),'status_inferred':False,
            'venue':(f.get('venue') or {}).get('name'),'round':e['league'].get('round'),'provider_updated_at':None}

    def _sports_fixture(self,e,league):
        return {'id':str(e['idEvent']),'provider':'sportsdb','api_fixture_id':str(e.get('idAPIfootball') or ''),'league':league,'home':{'id':str(e.get('idHomeTeam','')),'name':e.get('strHomeTeam','Unknown')},'away':{'id':str(e.get('idAwayTeam','')),'name':e.get('strAwayTeam','Unknown')},
            'home_score':integer(e.get('intHomeScore')),'away_score':integer(e.get('intAwayScore')),
            'kickoff':(e.get('strTimestamp') or e.get('dateEvent','')+'T'+(e.get('strTime') or '00:00:00')).rstrip('Z')+'Z',
            'status':e.get('strStatus') or 'Unknown','status_text':e.get('strStatus') or 'Not supplied','elapsed':None,'is_live':False,'status_inferred':False,
            'venue':e.get('strVenue'),'round':e.get('intRound'),'provider_updated_at':None}

    def _open_fixture(self,e):
        result=next((r for r in e.get('matchResults',[]) if r.get('resultTypeID')==2),None)
        kickoff=e['matchDateTimeUTC'];now=datetime.now(timezone.utc);started=datetime.fromisoformat(kickoff.replace('Z','+00:00'))
        inferred=not e['matchIsFinished'] and started<=now<started+timedelta(hours=4)
        return {'id':str(e['matchID']),'provider':'openligadb','league':'germany','home':{'id':str(e['team1']['teamId']),'name':e['team1']['teamName']},'away':{'id':str(e['team2']['teamId']),'name':e['team2']['teamName']},
            'home_score':integer(result['pointsTeam1']) if result else None,'away_score':integer(result['pointsTeam2']) if result else None,
            'kickoff':kickoff,'status':'FT' if e['matchIsFinished'] else 'STARTED' if inferred else 'NS',
            'status_text':'Full time' if e['matchIsFinished'] else 'Started · inferred from kickoff' if inferred else 'Not finished / scheduled',
            'is_live':False,'elapsed':None,'status_inferred':inferred,'venue':(e.get('location') or {}).get('locationStadium'),'round':e.get('group',{}).get('groupName'),
            'provider_updated_at':e.get('lastUpdateDateTime'),'goals':e.get('goals',[])}

    @free_fallback
    def standings(self,scope='world',league='germany',season=None,provider='auto'):
        cfg,season=self.validate(scope,league,season or current_season());provider=self.client.choose(league,provider,season);rows=[]
        if provider=='api-football':
            raw,m=self.client.api('standings',{'league':cfg['api'],'season':season},ttl=3600)
            for block in raw.get('response',[]):
                lg=block.get('league',{})
                if lg.get('id')!=cfg['api'] or integer(lg.get('season'))!=season:continue
                for group in lg.get('standings',[]):
                    for r in group:
                        a=r.get('all',{});g=a.get('goals',{})
                        rows.append({'rank':r['rank'],'team_id':str(r['team']['id']),'team':r['team']['name'],'played':a.get('played'),'won':a.get('win'),'draw':a.get('draw'),'lost':a.get('lose'),'gf':g.get('for'),'ga':g.get('against'),'gd':r.get('goalsDiff'),'points':r.get('points'),'form':r.get('form'),'group':r.get('group'),'updated_at':r.get('update')})
        elif provider=='sportsdb':
            raw,m=self.client.fetch(provider,'lookuptable.php',{'l':cfg['sportsdb'],'s':f'{season}-{season+1}'},ttl=3600)
            mapping={'rank':'intRank','team_id':'idTeam','team':'strTeam','played':'intPlayed','won':'intWin','draw':'intDraw','lost':'intLoss','gf':'intGoalsFor','ga':'intGoalsAgainst','gd':'intGoalDifference','points':'intPoints','form':'strForm','group':'strGroup','updated_at':'dateUpdated'}
            for r in raw.get('table') or []:
                if str(r.get('idLeague'))!=cfg['sportsdb'] or r.get('strSeason')!=f'{season}-{season+1}':continue
                rows.append({k:integer(r.get(v)) if k in ('rank','played','won','draw','lost','gf','ga','gd','points') else r.get(v) for k,v in mapping.items()})
        else:
            raw,m=self.client.fetch(provider,f'getbltable/bl1/{season}',ttl=3600)
            for i,r in enumerate(raw):
                rows.append({'rank':i+1,'team_id':str(r['teamInfoId']),'team':r['teamName'],'played':r.get('matches'),'won':r.get('won'),'draw':r.get('draw'),'lost':r.get('lost'),'gf':r.get('goals'),'ga':r.get('opponentGoals'),'gd':r.get('goalDiff'),'points':r.get('points'),'group':'Bundesliga','form':None,'updated_at':None})
        return envelope(rows,provider,m,scope=scope,league=league,season=season,coverage='Truncated free table; missing clubs are not zero-ranked.' if provider=='sportsdb' else 'Provider-reported table; groups retained.')

    @free_fallback
    def teams(self,scope='world',league='germany',season=None,provider='auto'):
        cfg,season=self.validate(scope,league,season or current_season());provider=self.client.choose(league,provider,season)
        if provider=='api-football':
            raw,m=self.client.api('teams',{'league':cfg['api'],'season':season},ttl=86400)
            rows=[{'id':str(r['team']['id']),'api_id':str(r['team']['id']),'name':r['team']['name'],'venue':(r.get('venue') or {}).get('name'),'founded':r['team'].get('founded')} for r in raw.get('response',[]) if r.get('team',{}).get('country')==cfg['country']]
            return envelope(rows,provider,m,scope=scope,league=league,season=season,coverage='Provider league-season teams.')
        # Do not trust the free all-teams endpoint: it returned an unrelated league in a real probe.
        table=self.standings(scope,league,season,provider);matches=self.fixtures(scope,league,season,provider)
        teams={r['team_id']:{'id':r['team_id'],'name':r['team'],'venue':None,'founded':None} for r in table['data']}
        for r in matches['data']:
            for side in ('home','away'):teams.setdefault(r[side]['id'],dict(r[side],venue=None,founded=None))
        with self.client.lock:
            links=self.client._db.execute('SELECT sportsdb_id,api_id FROM club_links WHERE league=? AND season=?',(league,season)).fetchall()
        for sid,aid in links:
            if sid in teams:teams[sid]['api_id']=aid
        return envelope(sorted(teams.values(),key=lambda r:r['name']),provider,table['sources']+matches['sources'],scope=scope,league=league,season=season,coverage='Clubs observed in the available fixtures/table; free feed may omit clubs.')

    @free_fallback
    def coverage(self,scope='world',league='germany',season=None,provider='auto'):
        cfg,season=self.validate(scope,league,season or current_season());provider=self.client.choose(league,provider,season)
        if provider!='api-football':return {'provider':provider,'live_scores':False,'refreshable_results':True,'player_statistics':False,'coordinate_events':False,'limitations':SOURCES[provider]['limitations']}
        raw,m=self.client.api('leagues',{'id':cfg['api'],'season':season},ttl=86400)
        items=[r for r in raw.get('response',[]) if r.get('league',{}).get('id')==cfg['api'] and r.get('country',{}).get('name')==cfg['country']]
        seasons=[s for r in items for s in r.get('seasons',[]) if integer(s.get('year'))==season]
        return {'provider':provider,'seasons':seasons,'available':bool(seasons),'source':m,'coordinate_events':False,'limitations':SOURCES[provider]['limitations']}

    @free_fallback
    def detail(self,id,scope='world',league='germany',season=None,provider='auto'):
        cfg,season=self.validate(scope,league,season or current_season());provider=self.client.choose(league,provider,season)
        if not str(id).isdigit():raise ValueError('Fixture ID must be numeric')
        if provider=='api-football':
            raw,m=self.client.api('fixtures',{'id':id},ttl=90)
            fixture=next((r for r in raw.get('response',[]) if str(r['fixture']['id'])==str(id) and r.get('league',{}).get('id')==cfg['api'] and integer(r['league'].get('season'))==season),None)
            if fixture is None:raise KeyError('Fixture not in selected league/season')
            meta=[m];output={'fixture':self._api_fixture(fixture,league),'events':[],'statistics':[],'lineups':[],'unavailable':[]}
            try:
                cov=self.coverage(scope,league,season,provider)
                flags=next((s.get('coverage',{}).get('fixtures',{}) for s in cov.get('seasons',[])),{})
            except ProviderError:
                flags=None  # Free may allow fixture-level data while denying season metadata.
            for endpoint,flag in [('events','events'),('statistics','statistics_fixtures'),('lineups','lineups'),('players','statistics_players')]:
                if flags is not None and not flags.get(flag):output['unavailable'].append(endpoint+': not covered by provider');continue
                try:
                    d,source=self.client.api('fixtures/'+endpoint,{'fixture':id},ttl=120 if endpoint!='lineups' else 600)
                    output[endpoint]=d.get('response',[]);meta.append(source)
                except ProviderError as exc:output['unavailable'].append(endpoint+': '+str(exc))
            if output.get('players'):
                player_meta=next(x for x in meta if '/fixtures/players?' in x['source_url'])
                self.store_match(fixture,output['players'],player_meta,league,season)
            return envelope(output,provider,meta,scope=scope,league=league,season=season)
        if provider=='sportsdb':
            raw,m=self.client.fetch(provider,'lookupevent.php',{'id':id},ttl=300)
            fixture=next((r for r in raw.get('events') or [] if str(r.get('idEvent'))==str(id) and str(r.get('idLeague'))==cfg['sportsdb'] and r.get('strSeason')==f'{season}-{season+1}'),None)
            if fixture is None:raise KeyError('Fixture not in selected league/season')
            if self.client.key and fixture.get('idAPIfootball'):
                try:
                    detailed=self.detail(str(fixture['idAPIfootball']),scope,league,season,'api-football')
                    self.link_clubs(self._sports_fixture(fixture,league),detailed['data']['fixture'],league,season)
                    detailed['sources'].append(m)
                    return detailed
                except ProviderError:pass
            output={'fixture':self._sports_fixture(fixture,league),'events':[],'statistics':[],'lineups':[],'unavailable':['Detailed match statistics and lineups are unavailable from this source.']}
            return envelope(output,provider,m,scope=scope,league=league,season=season)
        raw,m=self.client.fetch(provider,f'getmatchdata/bl1/{season}',ttl=60)
        fixture=next((r for r in raw if str(r['matchID'])==str(id) and r.get('leagueShortcut')=='bl1' and integer(r.get('leagueSeason'))==season),None)
        if fixture is None:raise KeyError('Fixture not in selected league/season')
        return envelope({'fixture':self._open_fixture(fixture),'events':[],'statistics':[],'lineups':[],'unavailable':['Detailed player/possession stats are not supplied by OpenLigaDB.']},provider,m,scope=scope,league=league,season=season)

    def players(self,scope='world',league='germany',season=None,provider='auto',page=1,team=''):
        import json
        cfg,season=self.validate(scope,league,season or current_season());provider=self.client.choose(league,provider,season)
        if provider!='api-football':
            blocked=self.client.restriction(season)
            if blocked:raise ProviderError('Full season totals are not included for this year. Use Sync live & recent match players for actual current-match observations. Available older seasons remain labeled with their actual year.','provider_restriction',409)
            raise ProviderError('The current free feed does not provide player statistics. This service is waiting for the server data connection to be activated.','player_data_unavailable',409)
        page=int(page)
        if not 1<=page<=100:raise ValueError('Page must be 1–100')
        params={'league':cfg['api'],'season':season,'page':page}
        if team:
            allowed={t['id'] for t in self.teams(scope,league,season,provider)['data']}
            if str(team) not in allowed:raise ValueError('Team is outside selected league')
            params['team']=team
        raw,m=self.client.api('players',params,ttl=21600)
        rows=[]
        for item in raw.get('response',[]):
            for s in item.get('statistics',[]):
                if s.get('league',{}).get('id')!=cfg['api'] or integer(s['league'].get('season'))!=season:continue
                row=profile_row(item['player'],s,league,season,m)
                if team and row['team_id']!=str(team):continue
                rows.append(row)
        total=integer(raw.get('paging',{}).get('total')) or 1
        # Expired/stale HTTP responses keep their original timestamp in the player index.
        with self.client.lock:
            self.client._db.execute('INSERT OR REPLACE INTO player_pages VALUES (?,?,?,?,?,?,?)',(league,season,str(team),page,json.dumps(rows),m['fetched_at'],total));self.client._db.commit()
        return envelope(rows,provider,m,scope=scope,league=league,season=season,pagination={'page':page,'total_pages':total,'page_size':20},cohort=self.cohort_info(league,season))

    def store_match(self,fixture,teams,source,league,season):
        import json
        cfg=LEAGUES[league]
        if fixture.get('league',{}).get('id')!=cfg['api'] or integer(fixture['league'].get('season'))!=int(season):raise ValueError('Fixture is outside selected league/season')
        allowed={str(fixture['teams'][side]['id']) for side in ('home','away')};rows=[]
        mid=str(fixture['fixture']['id'])
        for team in teams:
            if str(team.get('team',{}).get('id')) not in allowed:continue
            for p in team.get('players',[]):
                stats=p.get('statistics') or []
                if not stats:continue
                row=profile_row(p['player'],dict(stats[0],team=team['team']),league,season,source)
                row.update(basis='observed_matches',appearances=1 if row['minutes'] else 0,fixture_ids=[mid],sources=[{'fixture_id':mid,'source_url':source['source_url'],'fetched_at':source['fetched_at']}])
                rows.append(row)
        with self.client.lock:
            self.client._db.execute('INSERT OR REPLACE INTO match_samples VALUES (?,?,?,?,?)',(league,int(season),mid,json.dumps(rows),source['fetched_at']));self.client._db.commit()
        return rows

    def link_clubs(self,sports,api,league,season):
        with self.client.lock:
            for side in ('home','away'):
                self.client._db.execute('INSERT OR REPLACE INTO club_links VALUES (?,?,?,?,?)',(league,int(season),sports[side]['id'],api[side]['id'],api[side]['name']))
            self.client._db.commit()

    def sync_matches(self,scope='world',league='germany',season=None,limit=1):
        cfg,season=self.validate(scope,league,season or current_season());limit=int(limit)
        if not 1<=limit<=3:raise ValueError('Match sync limit must be 1–3')
        if not self.client.key:raise ProviderError('The server data connection is not configured.','key_required',409)
        window=self.fixtures(scope,league,season)
        candidates=[r for r in window['data'] if (r['is_live'] or r['status'] in ('FT','AET','PEN')) and (r.get('provider')=='api-football' or r.get('api_fixture_id'))]
        completed=[];errors=[]
        for row in sorted(candidates,key=lambda r:r['kickoff'] or '',reverse=True)[:limit]:
            mid=row['id'] if row.get('provider')=='api-football' else row['api_fixture_id']
            try:
                raw,meta=self.client.api('fixtures',{'id':mid},ttl=120)
                fixture=next((r for r in raw.get('response',[]) if str(r['fixture']['id'])==mid and r.get('league',{}).get('id')==cfg['api'] and integer(r['league'].get('season'))==season),None)
                if fixture is None:raise ValueError('Provider fixture does not match league/season')
                players,source=self.client.api('fixtures/players',{'fixture':mid},ttl=120)
                stored=self.store_match(fixture,players.get('response',[]),source,league,season)
                if row.get('provider')=='sportsdb':self.link_clubs(row,self._api_fixture(fixture,league),league,season)
                completed.append({'fixture_id':mid,'player_rows':len(stored),'fetched_at':source['fetched_at']})
            except (ProviderError,ValueError) as exc:errors.append({'fixture_id':mid,'error':str(exc)})
        return {'data':completed,'errors':errors,'cohort':self.cohort_info(league,season),'note':'Actual current-season match observations only; not full-season totals. Re-sync replaces each fixture snapshot rather than adding it twice.'}

    def pool(self,league,season):
        import json
        with self.client.lock:
            pages=self.client._db.execute('SELECT payload,fetched,team,page,total FROM player_pages WHERE league=? AND season=? ORDER BY fetched',(league,int(season))).fetchall()
        rows={}
        for payload,fetched,team,page,total in pages:
            for row in json.loads(payload):rows[(row['id'],row['team_id'])]=row
        if rows:return list(rows.values()),pages
        with self.client.lock:samples=self.client._db.execute('SELECT payload,fetched,fixture FROM match_samples WHERE league=? AND season=? ORDER BY fetched',(league,int(season))).fetchall()
        for payload,fetched,fixture in samples:
            for row in json.loads(payload):
                key=(row['id'],row['team_id'])
                if key not in rows:rows[key]=row;continue
                agg=rows[key]
                agg['minutes']=agg['minutes']+row['minutes'] if agg['minutes'] is not None and row['minutes'] is not None else None
                agg['appearances']=(agg['appearances'] or 0)+(row['appearances'] or 0)
                for k,v in row['metrics'].items():agg['metrics'][k]=agg['metrics'][k]+v if agg['metrics'][k] is not None and v is not None else None
                agg.setdefault('observed_ratings',[agg['rating']] if agg.get('rating') is not None else []).extend([row['rating']] if row.get('rating') is not None else [])
                agg['rating']=sum(agg['observed_ratings'])/len(agg['observed_ratings']) if agg['observed_ratings'] else None
                agg['fixture_ids'].extend(row['fixture_ids']);agg['sources'].extend(row['sources'])
                agg['fetched_at']=min(agg['fetched_at'],row['fetched_at'])
        for row in rows.values():row['rates']={k:v*90/row['minutes'] if v is not None and row['minutes'] and row['minutes']>0 else None for k,v in row['metrics'].items()}
        metadata=[(p,f,'match',i+1,len(samples)) for i,(p,f,_) in enumerate(samples)]
        return list(rows.values()),metadata

    def cohort_info(self,league,season):
        rows,pages=self.pool(league,season)
        basis=rows[0].get('basis','season') if rows else 'season'
        league_pages={p[3] for p in pages if not p[2]};totals=[p[4] for p in pages if not p[2]];total=max(totals,default=None)
        matches=sorted({mid for r in rows for mid in r.get('fixture_ids',[])})
        return {'basis':basis,'sample_match_ids':matches,'loaded_player_team_rows':len(rows),'loaded_league_pages':sorted(league_pages),'total_league_pages':total,'complete':bool(total and set(range(1,total+1)).issubset(league_pages)), 'oldest_fetched_at':min((p[1] for p in pages),default=None),'note':f'Observed-match sample: {len(matches)} loaded matches. These are not full-season totals; rankings compare only this sample.' if basis=='observed_matches' else 'Rankings compare loaded player-team season records only. Load remaining pages for broader coverage; different fetch times can span updates.'}

    def rank(self,scope='world',league='germany',season=None,profile='Balanced',target='',min_minutes=90,position='',exclude_team=''):
        cfg,season=self.validate(scope,league,season or current_season())
        if profile not in ('Balanced','Creator','Goal threat','Ball winner'):raise ValueError('Unknown live profile')
        threshold=float(min_minutes)
        if not 0<=threshold<=100000:raise ValueError('Invalid minutes threshold')
        pool,_=self.pool(league,season)
        rows=[dict(r) for r in pool if r['minutes'] is not None and r['minutes']>=threshold and (not position or r['position']==position)]
        feature_weights={'Balanced':{'goals':1,'assists':1,'shots':1,'key_passes':1,'tackles':1,'interceptions':1,'dribbles':1,'rating':1},'Creator':{'assists':2,'key_passes':3,'dribbles':1},'Goal threat':{'goals':3,'shots':2},'Ball winner':{'tackles':3,'interceptions':2}}[profile]
        if not rows:return {'data':[],'cohort':self.cohort_info(league,season),'features':[],'limitations':['Load player pages from the current league/season first.']}
        # Never turn missing measures into zeros. Compare only fields present for every eligible row.
        if target:feature_weights={'goals':1,'assists':1,'shots':1,'key_passes':1,'tackles':1,'interceptions':1,'dribbles':1,'rating':1}
        value=lambda r,k:r.get('rating') if k=='rating' else r['rates'].get(k)
        features=[k for k in feature_weights if all(value(r,k) is not None for r in rows)]
        if not features:raise ProviderError('No comparable measures are populated for all eligible players. Narrow the cohort or load a better-covered season.','insufficient_metrics',409)
        means={k:sum(value(r,k) for r in rows)/len(rows) for k in features}
        sd={k:math.sqrt(sum((value(r,k)-means[k])**2 for r in rows)/len(rows)) or 1 for k in features}
        vec=lambda r:{k:(value(r,k)-means[k])/sd[k] for k in features}
        base=next((r for r in rows if r['id']==str(target)),None)
        if target and base is None:raise ValueError('Reference player is not in the eligible loaded cohort')
        for r in rows:
            z=vec(r);r['fit']=sum(z[k]*feature_weights[k] for k in features)/sum(feature_weights[k] for k in features)
            r['similarity']=1/(1+math.sqrt(sum((z[k]-vec(base)[k])**2 for k in features)/len(features))) if base else None
            r['reasons']=[{'metric':k,'per90':r['rates'].get(k),'value':value(r,k),'unit':'rating' if k=='rating' else 'per90','cohort_z':z[k]} for k in sorted(features,key=lambda k:z[k]*feature_weights[k],reverse=True)[:3]]
        rows=[r for r in rows if r['id']!=str(target) and (not exclude_team or r['team_id']!=str(exclude_team))]
        rows.sort(key=lambda r:r['similarity'] if target else r['fit'],reverse=True)
        return {'data':rows,'cohort':self.cohort_info(league,season),'features':features,'excluded_missing_features':[k for k in feature_weights if k not in features], 'limitations':['Relative fit in loaded cohort; not a probability or future-performance forecast.','No transfer-fee, wage or availability estimate.','Rates are not adjusted for opposition, competition or team possession.']}

    def report(self,id,scope='world',league='germany',season=None):
        _,season=self.validate(scope,league,season or current_season());rows,_=self.pool(league,season)
        records=[r for r in rows if r['id']==str(id)]
        if not records:raise KeyError('Load this player from the selected league/season first')
        claims=[]
        for r in records:
            evidence={'league':league,'season':season,'team':r['team'],'minutes':r['minutes'],'source_url':r['source'],'fetched_at':r['fetched_at'],'basis':r.get('basis','season'),'fixture_ids':r.get('fixture_ids',[]),'sources':r.get('sources',[])}
            basis_label='observed-match' if r.get('basis')=='observed_matches' else 'league-season'
            if r['minutes'] is not None:claims.append({'text':f'{r["name"]} has {r["minutes"]:g} recorded {basis_label} minutes for {r["team"]} in season {season}/{str(season+1)[2:]}.','evidence':evidence})
            if r.get('rating') is not None:claims.append({'text':f'Provider rating for this labeled sample: {r["rating"]:.2f}.','evidence':{**evidence,'rating':r['rating']}})
            for k,v in r['metrics'].items():
                if v is None:continue
                text=f'Recorded {k.replace("_"," ")}: {v:g}'
                rate=r['rates'][k]
                if rate is not None:text+=f' ({rate:.2f} per 90 minutes)'
                claims.append({'text':text+'.','evidence':{**evidence,'metric':k,'value':v,'per90':rate}})
        return {'title':'Selected-season scouting evidence','player':records[0],'records':records,'scope':scope,'league':league,'season':season,'dataset':'real-api','provider':'api-football','claims':claims,'method':'Grounded narrative from the explicitly labeled season or observed-match sample, with exact metric values and retrieval timestamps.', 'limitations':['Statistics may be delayed; fetched time is not provider observation time.','Unavailable fields are omitted rather than inferred.','No off-ball, injury, temperament or transfer-feasibility claims.','No event-level tactical metrics are inferred from aggregate season stats.']}

    def transfers(self,team,scope='world',league='germany',season=None):
        _,season=self.validate(scope,league,season or current_season())
        if not self.client.key:raise ProviderError('Transfer history is waiting for the server data connection.','key_required',409)
        clubs=self.teams(scope,league,season,'auto')
        allowed={str(r.get('api_id') or r['id']) for r in clubs['data'] if r.get('api_id') or clubs['provider']=='api-football'}
        pool,_=self.pool(league,season)
        allowed.update(r['team_id'] for r in pool)
        if str(team) not in allowed:raise ValueError('Team is outside selected league')
        raw,m=self.client.api('transfers',{'team':team},ttl=21600)
        rows=[]
        for p in raw.get('response',[]):
            for r in p.get('transfers',[]):
                clubs=r.get('teams',{})
                if str(clubs.get('in',{}).get('id'))!=str(team) and str(clubs.get('out',{}).get('id'))!=str(team):continue
                rows.append({'player':p.get('player',{}).get('name'),'date':r.get('date'),'type':r.get('type'),'from':clubs.get('out',{}).get('name'),'to':clubs.get('in',{}).get('name')})
        return envelope(sorted(rows,key=lambda r:r['date'] or '',reverse=True), 'api-football',m,scope=scope,league=league,season=season,coverage='Provider-reported completed transfer history involving this league club; external counterpart names are context, not other-league browsing. Not rumors or current market values.')
