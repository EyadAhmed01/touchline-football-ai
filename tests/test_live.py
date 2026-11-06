"""Current scouting provider, cache, and public web contract tests."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from werkzeug.serving import make_server
from pathlib import Path

from football.providers import Client, ProviderError
from football.scouting import ScoutService
from football.webapp import create_app


def fpl_payload():
    return {
        'teams':[{'id':1,'name':'Fixture FC'}],
        'element_types':[{'id':3,'singular_name':'Midfielder'}],
        'elements':[
            {'id':7,'first_name':'Ada','second_name':'Striker','web_name':'Ada','team':1,'element_type':3,
             'minutes':900,'starts':10,'status':'a','news':'','now_cost':75,'form':'6.2','points_per_game':'5.8',
             'selected_by_percent':'12.5','goals_scored':5,'assists':4,'expected_goals':'4.5',
             'expected_assists':'3.2','expected_goal_involvements':'7.7','total_points':58,
             'creativity':'210.5','threat':'355.0','influence':'287.0','defensive_contribution':80,
             'clearances_blocks_interceptions':40,'recoveries':50,'tackles':20,'clean_sheets':4,
             'goals_conceded':8,'expected_goals_conceded':'9.1','saves':0,'bonus':8,'bps':150,
             'yellow_cards':1,'red_cards':0,'chance_of_playing_next_round':100,'penalties_order':2},
            {'id':8,'first_name':'No','second_name':'Minutes','web_name':'No','team':1,'element_type':3,
             'minutes':0,'starts':0,'status':'i','news':'Unavailable','now_cost':50,'form':'0','points_per_game':'0',
             'selected_by_percent':'0.1','goals_scored':0,'assists':0,'expected_goals':None,
             'expected_assists':None,'expected_goal_involvements':None,'total_points':0,
             'creativity':None,'threat':None,'influence':None}
        ]
    }


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.now=[1800000000.0];self.calls=[];self.error=None
        def transport(url,headers):
            self.calls.append((url,headers))
            if self.error:raise self.error
            return fpl_payload(),{}
        self.client=Client(Path(self.tmp.name)/'cache.sqlite',transport=transport,clock=lambda:self.now[0])
    def tearDown(self):self.client.close();self.tmp.cleanup()
    def test_fpl_cache_coalesces_requests(self):
        first=self.client.fetch('fpl','bootstrap-static/',ttl=60);second=self.client.fetch('fpl','bootstrap-static/',ttl=60)
        self.assertEqual(len(self.calls),1);self.assertFalse(first[1]['cached']);self.assertTrue(second[1]['cached'])
    def test_expired_cache_is_labeled_stale_on_failure(self):
        self.client.fetch('fpl','bootstrap-static/',ttl=1);self.now[0]+=2;self.error=ProviderError('Fixture outage')
        _,meta=self.client.fetch('fpl','bootstrap-static/',ttl=1)
        self.assertTrue(meta['stale']);self.assertEqual(meta['error']['message'],'Fixture outage')
    def test_invalid_fpl_schema_is_rejected(self):
        self.client.transport=lambda u,h:({'teams':[]},{})
        with self.assertRaises(ProviderError) as exc:self.client.fetch('fpl','bad',allow_stale=False)
        self.assertEqual(exc.exception.code,'schema_error')
    def test_concurrent_same_url_makes_one_upstream_call(self):
        with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(lambda _:self.client.fetch('fpl','bootstrap-static/'),range(6)))
        self.assertEqual(len(self.calls),1)


class ScoutServiceTests(unittest.TestCase):
    def setUp(self):
        class FakeClient:
            def fetch(_self,*args,**kwargs):
                return fpl_payload(),{'fetched_at':'2026-10-23T10:00:00+00:00','stale':False,'source_url':'https://fantasy.premierleague.com/api/bootstrap-static/'}
        self.result=ScoutService(FakeClient()).players()
    def test_player_identity_and_provenance(self):
        player=self.result['data'][0]
        self.assertEqual(player['name'],'Ada Striker');self.assertEqual(player['team'],'Fixture FC')
        self.assertEqual(self.result['provider'],'fpl');self.assertIn('Premier League',self.result['coverage'])
        self.assertTrue(self.result['sources'][0]['source_url'].startswith('https://fantasy.premierleague.com/'))
    def test_totals_and_per90_are_not_fabricated(self):
        player=self.result['data'][0]
        self.assertEqual(player['totals']['goals'],5);self.assertAlmostEqual(player['rates']['goals'],.5)
        self.assertAlmostEqual(player['rates']['xg'],.45)
        zero=self.result['data'][1]
        self.assertIsNone(zero['rates']['xg']);self.assertIsNone(zero['totals']['xg'])
    def test_manager_fields_preserve_provider_values(self):
        player=self.result['data'][0]
        self.assertEqual(player['totals']['defensive'],80);self.assertEqual(player['rates']['recoveries'],5)
        self.assertEqual(player['chance_next_round'],100);self.assertEqual(player['set_pieces']['penalties'],2)


class PublicWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class FakeScout:
            def players(self):
                class FakeClient:
                    def fetch(_self,*args,**kwargs):return fpl_payload(),{'fetched_at':'2026-10-23T10:00:00+00:00','stale':False,'source_url':'https://fantasy.premierleague.com/api/bootstrap-static/'}
                return ScoutService(FakeClient()).players()
        cls.app=create_app({'TESTING':True,'DATABASE_URL':'sqlite:///:memory:','AUTH_REQUIRED':False,'SCOUT_SERVICE':FakeScout(),'SECRET_KEY':'test-secret-not-for-production'})
        cls.server=make_server('127.0.0.1',0,cls.app,threaded=True);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.base=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.app.extensions['touchline_engine'].dispose()
    def test_health_and_scout_routes(self):
        with urllib.request.urlopen(self.base+'/api/health') as response:self.assertEqual(json.load(response)['status'],'ok')
        with urllib.request.urlopen(self.base+'/api/scout/players') as response:self.assertEqual(json.load(response)['data'][0]['name'],'Ada Striker')
        with urllib.request.urlopen(self.base+'/api/ai/model-card') as response:self.assertIn('player similarity',json.load(response)['tasks'])
    def test_ai_similarity_route(self):
        body=json.dumps({'target_id':'7','role':'Attacking midfielder (10)','min_minutes':0}).encode()
        request=urllib.request.Request(self.base+'/api/ai/similarity',data=body,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request) as response:
            result=json.load(response)
        self.assertEqual(result['target']['name'],'Ada Striker')
        self.assertNotIn('7',[row['player']['id'] for row in result['results']])
    def test_all_match_routes_are_absent(self):
        for path in ('/api/live/options','/api/live/fixtures','/api/match','/api/overview'):
            with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(self.base+path)
            self.assertEqual(exc.exception.code,404)
    def test_site_contains_ai_scout_and_tactics_navigation(self):
        with urllib.request.urlopen(self.base+'/') as response:
            html=response.read().decode();self.assertIn('Recruitment AI',html);self.assertIn('Current Scout',html);self.assertIn('Tactics Optimizer',html)
            self.assertNotIn('Match centre',html);self.assertNotIn('live.js',html)
            self.assertIn("script-src 'self'",response.headers['Content-Security-Policy'])
        with urllib.request.urlopen(self.base+'/labs.js') as response:
            script=response.read().decode();self.assertIn('Vacancy brief',script);self.assertIn('MAXIMUM FPL PRICE PROXY',script)
    def test_pitch_rendering_works_with_strict_content_security_policy(self):
        with urllib.request.urlopen(self.base+'/labs.js') as response:script=response.read().decode()
        self.assertIn('<svg class="mini-pitch"',script);self.assertIn('class="player-dot"',script)
        self.assertNotIn('<span style=',script);self.assertNotIn('<i style=',script)
    def test_unknown_post_route_is_absent(self):
        request=urllib.request.Request(self.base+'/api/unknown',data=b'{}',headers={'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as exc:urllib.request.urlopen(request)
        self.assertEqual(exc.exception.code,404)


if __name__=='__main__':unittest.main()
