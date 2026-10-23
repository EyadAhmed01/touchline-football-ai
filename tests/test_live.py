"""Contract fixtures are synthetic and never shipped as live records."""
import copy
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from football.live import LiveService, current_season
from football.providers import Client, ProviderError, context
from football.server import Handler


TODAY_DAY=datetime.now(ZoneInfo('Africa/Cairo')).date()
TODAY=TODAY_DAY.isoformat();YESTERDAY=(TODAY_DAY-timedelta(days=1)).isoformat();TOMORROW=(TODAY_DAY+timedelta(days=1)).isoformat();OUTSIDE=(TODAY_DAY-timedelta(days=2)).isoformat();SEASON=current_season()


def fixture(league=39,id=10,date=TODAY):
    return {'fixture':{'id':id,'date':date+'T17:00:00Z','status':{'short':'1H','long':'First half','elapsed':31},'venue':{'name':'Fixture stadium'}},'league':{'id':league,'season':SEASON,'round':'Fixture round'},'teams':{'home':{'id':1,'name':'Fixture England A'},'away':{'id':2,'name':'Fixture England B'}},'goals':{'home':1,'away':None}}


def player(id=1,league=39):
    return {'player':{'id':id,'name':f'Fixture player {id}','age':24,'nationality':'Fixture'},'statistics':[{'league':{'id':league,'season':SEASON},'team':{'id':1,'name':'Fixture England A'},'games':{'minutes':180,'appearences':2,'position':'Midfielder','rating':'7.10'},'goals':{'total':id,'assists':0},'shots':{'total':3},'passes':{'key':None},'tackles':{'total':2,'interceptions':1},'dribbles':{'success':2}}]}


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.now=[1800000000.0];self.calls=[];self.response={'ok':True,'response':[]};self.error=None
        def transport(url,headers):
            self.calls.append((url,headers))
            if self.error:raise self.error
            return self.response,{}
        self.client=Client(Path(self.tmp.name)/'cache.sqlite',transport=transport,clock=lambda:self.now[0]);self.client.key='fixture-free-key'
    def tearDown(self):self.client.close();self.tmp.cleanup()
    def test_ttl_cache_coalesces_requests(self):
        a=self.client.fetch('sportsdb','test',ttl=60);b=self.client.fetch('sportsdb','test',ttl=60)
        self.assertEqual(len(self.calls),1);self.assertFalse(a[1]['cached']);self.assertTrue(b[1]['cached'])
    def test_expired_cache_is_explicitly_stale_on_failure(self):
        original=self.client.fetch('sportsdb','test',ttl=1);self.now[0]+=2;self.error=ProviderError('Fixture outage')
        data,meta=self.client.fetch('sportsdb','test',ttl=1)
        self.assertEqual(data,original[0]);self.assertTrue(meta['stale']);self.assertEqual(meta['error']['message'],'Fixture outage')
    def test_no_cache_error_not_fabricated(self):
        self.error=ProviderError('Fixture outage')
        with self.assertRaises(ProviderError):self.client.fetch('sportsdb','test')
    def test_daily_budget_persists(self):
        day=__import__('datetime').datetime.fromtimestamp(self.now[0],__import__('datetime').timezone.utc).date().isoformat()
        self.client._db.execute('INSERT INTO quota VALUES (?,90)',(day,));self.client._db.commit()
        with self.assertRaises(ProviderError) as exc:self.client.fetch('api-football','fixtures')
        self.assertEqual(exc.exception.code,'daily_budget');self.assertFalse(self.calls)
    def test_budget_reset_at_utc_midnight(self):
        self.client.fetch('api-football','one');self.assertEqual(self.client.used(),1)
        self.now[0]+=86400;self.assertEqual(self.client.used(),0)
    def test_key_is_header_only(self):
        self.client.fetch('api-football','fixtures',{'league':233})
        self.assertNotIn(self.client.key,self.calls[0][0]);self.assertEqual(self.calls[0][1]['x-apisports-key'],self.client.key)
        self.assertNotIn(self.client.key,json.dumps(self.client.status()))
    def test_paid_or_unknown_plan_rejected(self):
        self.response={'response':{'subscription':{'plan':'Pro','active':True}}}
        with self.assertRaises(ProviderError) as exc:self.client.verify_free()
        self.assertEqual(exc.exception.code,'free_plan_required')
    def test_free_plan_accepted(self):
        self.response={'response':{'subscription':{'plan':'Free','active':True}}};self.client.verify_free();self.assertTrue(self.client.status()['free_plan_verified'])
    def test_body_error_is_not_empty_success(self):
        self.response={'errors':{'plan':'Season not available'},'response':[]}
        with self.assertRaises(ProviderError) as exc:self.client.fetch('api-football','fixtures')
        self.assertEqual(exc.exception.code,'provider_restriction')
    def test_malformed_api_schema_is_explicit(self):
        self.response={'unexpected':'shape'}
        with self.assertRaises(ProviderError) as exc:self.client.fetch('api-football','fixtures')
        self.assertEqual(exc.exception.code,'schema_error')
    def test_account_identity_is_not_cached(self):
        self.response={'response':{'account':{'email':'private-fixture@example.invalid'},'subscription':{'plan':'Free','active':True}}}
        self.client.verify_free()
        payload=self.client._db.execute('SELECT payload FROM cache').fetchone()[0]
        self.assertNotIn('private-fixture',payload);self.assertNotIn('account',payload)
    def test_only_premier_league_and_champions_league_are_supported(self):
        with self.assertRaises(ValueError):context('egypt','england')
        with self.assertRaises(ValueError):context('world','germany')
        self.assertEqual(context('world','england')['api'],39)
        self.assertEqual(context('world','champions')['api'],2)


class LiveServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.requests=[]
        self.responses={
            'status':{'response':{'subscription':{'plan':'Free','active':True}}},
            'fixtures':{'response':[fixture(),fixture(2,11)]},
            'leagues':{'response':[{'league':{'id':39},'country':{'name':'England'},'seasons':[{'year':SEASON,'coverage':{'fixtures':{'events':False,'statistics_fixtures':False,'lineups':False}}}]}]},
            'players':{'response':[player(1),player(2),player(3,2)],'paging':{'current':1,'total':2}},
            'teams':{'response':[{'team':{'id':1,'name':'Fixture England A','country':'England'},'venue':{}},{'team':{'id':9,'name':'Foreign fixture','country':'Egypt'},'venue':{}}]},
            'transfers':{'response':[{'player':{'name':'Fixture player'},'transfers':[{'date':'2026-08-01','type':'N/A','teams':{'in':{'id':1,'name':'Fixture Egypt A'},'out':{'id':8,'name':'Fixture outside counterpart'}}}]}]},
        }
        def transport(url,headers):
            self.requests.append(url);path=urllib.parse.urlparse(url).path.rsplit('/',1)[-1]
            return copy.deepcopy(self.responses.get(path,{'response':[]})),{}
        self.client=Client(Path(self.tmp.name)/'cache.sqlite',transport=transport);self.client.key='fixture-free-key';self.service=LiveService(self.client)
        self.common={'scope':'world','league':'england','season':SEASON}
    def tearDown(self):self.client.close();self.tmp.cleanup()
    def test_fixture_filter_and_missing_score(self):
        result=self.service.fixtures(**self.common,date=TODAY)
        self.assertEqual(len(result['data']),1);r=result['data'][0]
        self.assertIsNone(r['away_score']);self.assertTrue(r['is_live']);self.assertEqual(r['elapsed'],31)
        query=urllib.parse.parse_qs(urllib.parse.urlparse(self.requests[-1]).query)
        self.assertIn('date',query);self.assertNotIn('season',query);self.assertNotIn('league',query)
        self.assertTrue(result['date_feed_connected']);self.assertEqual(result['selected_date'],query['date'][0])
    def test_wrong_league_detail_rejected(self):
        with self.assertRaises(KeyError):self.service.detail('11',**self.common)
        self.assertFalse(any('/statistics' in u for u in self.requests))
    def test_detail_coverage_flags_prevent_useless_calls(self):
        result=self.service.detail('10',**self.common)
        self.assertEqual(len(result['data']['unavailable']),4)
        self.assertFalse(any('/fixtures/events' in u for u in self.requests))
    def test_player_pagination_and_league_filter(self):
        result=self.service.players(**self.common)
        self.assertEqual(len(result['data']),2);self.assertEqual(result['pagination']['total_pages'],2)
        self.assertFalse(result['cohort']['complete']);self.assertEqual(result['cohort']['loaded_league_pages'],[1])
        self.service.players(**self.common,page=2);self.assertTrue(self.service.cohort_info('england',2026)['complete'])
    def test_player_missing_stats_stay_null(self):
        row=self.service.players(**self.common)['data'][0]
        self.assertIsNone(row['metrics']['key_passes']);self.assertIsNone(row['rates']['key_passes']);self.assertEqual(row['rates']['goals'],.5)
    def test_live_similarity_excludes_self_and_missing_features(self):
        self.service.players(**self.common)
        result=self.service.rank(**self.common,target='1',profile='Balanced')
        self.assertEqual([r['id'] for r in result['data']],['2']);self.assertNotIn('key_passes',result['features']);self.assertIn('key_passes',result['excluded_missing_features'])
        self.assertGreater(result['data'][0]['similarity'],0)
    def test_live_report_is_grounded_and_scoped(self):
        self.service.players(**self.common);r=self.service.report('1',**self.common)
        self.assertEqual(r['dataset'],'real-api');self.assertTrue(r['claims'])
        self.assertTrue(all(c['evidence']['league']=='england' for c in r['claims']))
        self.assertTrue(all(c['evidence']['source_url'].startswith('https://v3.football.api-sports.io/players') for c in r['claims']))
        self.assertFalse(any(c['evidence'].get('metric')=='key_passes' for c in r['claims']))
        with self.assertRaises(KeyError):self.service.report('1',scope='world',league='champions',season=2026)
    def test_team_scope_and_transfers(self):
        self.assertEqual(len(self.service.teams(**self.common)['data']),1)
        with self.assertRaises(ValueError):self.service.transfers('9',**self.common)
        result=self.service.transfers('1',**self.common);self.assertEqual(result['data'][0]['type'],'N/A')
    def test_truncated_fixture_fallbacks_are_rejected(self):
        with self.assertRaises(ValueError):self.service.fixtures(**self.common,provider='sportsdb')
    def test_live_feed_is_independent_of_season_permissions(self):
        self.responses['players']={'errors':{'plan':'Free plans do not have access to this season, try from 2022 to 2024.'},'response':[]}
        with self.assertRaises(ProviderError):self.service.players(**self.common)
        self.assertTrue(self.client.restriction(2026))
        result=self.service.live_scores(**self.common)
        self.assertEqual(len(result['data']),1);self.assertTrue(result['data'][0]['is_live'])
        self.assertTrue(all(r['league']=='england' for r in result['data']))
        fixtures=self.service.fixtures(**self.common,date=TODAY)
        self.assertEqual(len(fixtures['data']),1)
        query=urllib.parse.parse_qs(urllib.parse.urlparse(self.requests[-1]).query)
        self.assertIn('date',query);self.assertNotIn('season',query)
    def test_exact_calendar_day_and_duplicate_filter(self):
        duplicate=fixture();wrong_day=fixture(id=12,date=TOMORROW)
        self.responses['fixtures']={'response':[fixture(),duplicate,wrong_day,fixture(2,11)]}
        result=self.service.fixtures(**self.common,date=TODAY)
        self.assertEqual([r['id'] for r in result['data']],['10'])
    def test_historical_snapshot_is_not_presented_as_live(self):
        self.responses['fixtures']={'response':[fixture(date=YESTERDAY)]}
        result=self.service.fixtures(**self.common,date=YESTERDAY)
        self.assertFalse(result['data'][0]['is_live'])
    def test_date_outside_free_window_is_rejected_before_provider_call(self):
        before=len(self.requests)
        with self.assertRaises(ValueError):self.service.fixtures(**self.common,date=OUTSIDE)
        self.assertEqual(len(self.requests),before)
    def test_current_fixture_snapshots_replace_instead_of_double_count(self):
        p=player(1);stats=p['statistics'][0];stats['games']['minutes']=90
        body=[{'team':stats['team'],'players':[{'player':p['player'],'statistics':[stats]}]}]
        meta={'source_url':'https://v3.football.api-sports.io/fixtures/players?fixture=10','fetched_at':'2026-10-18T12:00:00Z'}
        self.service.store_match(fixture(),body,meta,'england',2026)
        self.service.store_match(fixture(),body,meta,'england',2026)
        rows,_=self.service.pool('england',2026)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['minutes'],90)
        self.assertEqual(self.service.cohort_info('england',2026)['basis'],'observed_matches')
        self.assertEqual(rows[0]['fixture_ids'],['10'])
        report=self.service.report('1',**self.common)
        self.assertTrue(any('observed-match' in c['text'] for c in report['claims']))
        self.assertTrue(all(c['evidence']['fixture_ids']==['10'] for c in report['claims']))
    def test_missing_provider_ids_do_not_merge_different_players(self):
        first=player(1);second=player(2)
        first['player'].update(id=0,name='Fixture Missing One');second['player'].update(id=None,name='Fixture Missing Two')
        body=[{'team':first['statistics'][0]['team'],'players':[first,second]}]
        self.service.store_match(fixture(),body,{'source_url':'https://example.invalid/fixture','fetched_at':'2026-10-18T12:00:00Z'},'england',2026)
        rows,_=self.service.pool('england',2026)
        self.assertEqual(len(rows),2)
        self.assertEqual({r['name'] for r in rows},{'Fixture Missing One','Fixture Missing Two'})
        self.assertTrue(all(r['id'].startswith('name:1:fixture-missing-') for r in rows))
    def test_season_and_match_statistics_are_not_combined(self):
        p=player(1);stats=p['statistics'][0]
        self.service.store_match(fixture(),[{'team':stats['team'],'players':[{'player':p['player'],'statistics':[stats]}]}],{'source_url':'https://example.invalid/fixture','fetched_at':'2026-10-18T12:00:00Z'},'england',2026)
        self.service.players(**self.common)
        rows,_=self.service.pool('england',2026)
        self.assertEqual(rows[0]['minutes'],180);self.assertEqual(rows[0]['basis'],'season')
        self.assertEqual(self.service.cohort_info('england',2026)['basis'],'season')
    def test_player_feed_never_replaced_with_demo(self):
        with self.assertRaises(ProviderError) as exc:self.service.players(**self.common,provider='sportsdb')
        self.assertEqual(exc.exception.code,'player_data_unavailable')


class LiveAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.base=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def test_scope_enforced_over_http(self):
        for path in ['/api/live/fixtures?scope=egypt&league=england','/api/live/fixtures?scope=world&league=egypt']:
            with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(self.base+path)
            self.assertEqual(exc.exception.code,400)
    def test_settings_write_rejects_cross_origin(self):
        request=urllib.request.Request(self.base+'/api/settings',data=b'{"key":"fixture-free-key"}',headers={'Origin':'https://example.invalid','Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(request)
        self.assertEqual(exc.exception.code,405)
    def test_options_have_only_requested_competitions(self):
        with urllib.request.urlopen(self.base+'/api/live/options') as r:data=json.load(r)
        self.assertEqual([l['id'] for l in data['competitions']],['england','champions'])
    def test_removed_live_features_are_not_exposed(self):
        for route in ('standings','teams','coverage','match','players','rank','report','transfers','cohort','sync-matches','scores'):
            with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(self.base+'/api/live/'+route)
            self.assertEqual(exc.exception.code,404)

class CacheConcurrencyTests(unittest.TestCase):
    def test_concurrent_same_url_makes_one_upstream_call(self):
        from concurrent.futures import ThreadPoolExecutor
        calls=[]
        with tempfile.TemporaryDirectory() as tmp:
            def transport(url,headers):calls.append(url);return {'fixture':True},{}
            client=Client(Path(tmp)/'cache.sqlite',transport=transport)
            with ThreadPoolExecutor(max_workers=6) as pool:results=list(pool.map(lambda _:client.fetch('sportsdb','same'),range(6)))
            self.assertEqual(len(calls),1);self.assertEqual(len(results),6);client.close()

class SettingsFlowTests(unittest.TestCase):
    def test_internal_connection_never_returns_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            client=Client(Path(tmp)/'cache.sqlite',transport=lambda u,h:({'response':{'subscription':{'plan':'Free','active':True}}},{}))
            try:
                result=client.connect('fixture-free-key',persist=False)
                self.assertTrue(result['api_football_configured']);self.assertTrue(result['free_plan_verified'])
                self.assertNotIn('fixture-free-key',json.dumps(result))
            finally:client.close()
    def test_website_contains_no_credential_entry(self):
        from football.data import ROOT
        html=(ROOT/'web/index.html').read_text();script=(ROOT/'web/live.js').read_text()
        self.assertNotIn('data-page="settings"',html)
        self.assertNotIn('type="password"',html+script)
        self.assertNotIn('id="api-key"',html+script)
        self.assertNotIn('/api/settings',script)
        self.assertIn('data-league="england"',html);self.assertIn('data-league="champions"',html)
        for removed in ('Egypt','Bundesliga','La Liga','Serie A','Ligue 1','Recruitment lab','Scout reports','Model evaluation','Clubs & transfers','League table'):
            self.assertNotIn(removed,html)
