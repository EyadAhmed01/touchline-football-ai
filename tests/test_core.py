import copy
import json
import math
import threading
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer
from football.data import demo, normalize
from football.analytics import players, progressive, ranking, report, match_summary
from football.ml import train, metrics, features
from football.server import Handler

class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.ds=demo()
    def test_reproducible_demo(self):
        self.assertEqual(self.ds,demo());self.assertEqual(self.ds['kind'],'demo')
    def test_known_metric_totals(self):
        ds=copy.deepcopy(self.ds);ds['matches']=ds['matches'][:1]
        m=ds['matches'][0];p=m['players'][0];p['minutes']=45
        template=copy.deepcopy(m['events'][0])
        template.update(player_id=p['id'],team=p['team'],type='Pass',complete=True,location=[20,40],end=[35,40],xg=None,goal=False)
        fail=copy.deepcopy(template);fail.update(id='fail',complete=False)
        shot=copy.deepcopy(template);shot.update(id='shot',type='Shot',complete=False,xg=.25,goal=True)
        m['events']=[template,fail,shot]
        r=next(r for r in players(ds) if r['id']==p['id'])
        self.assertEqual(r['passes'],2);self.assertEqual(r['completion'],.5)
        self.assertEqual(r['progressive_p90'],2);self.assertEqual(r['xg_p90'],.5)
        self.assertEqual(match_summary(m)['teams'][0]['shots'],1)
    def test_progression_boundary_and_completion(self):
        e={'type':'Pass','complete':True,'location':[30,40],'end':[45,20]}
        self.assertTrue(progressive(e));e['end'][0]=44.99;self.assertFalse(progressive(e))
        e['end'][0]=60;e['complete']=False;self.assertFalse(progressive(e))
    def test_normalization_missing_xg_not_zero_and_shootout(self):
        raw=[{'id':'one','type':{'name':'Shot'},'shot':{},'period':1}, {'id':'two','type':{'name':'Shot'},'period':5}]
        events=normalize(raw,'m');self.assertEqual(len(events),1);self.assertIsNone(events[0]['xg'])
        with self.assertRaises(ValueError):normalize(raw+raw,'m')
    def test_invalid_coordinates(self):
        with self.assertRaises(ValueError):normalize([{'id':'x','type':{'name':'Pass'},'location':[math.nan,4]}],'m')
    def test_rank_filters_and_self_exclusion(self):
        target=players(self.ds)[0]
        rows=ranking(self.ds,target=target['id'],exclude_team=target['team'])
        self.assertTrue(rows);self.assertNotIn(target['id'],[r['id'] for r in rows])
        self.assertTrue(all(target['team'] not in r['teams'] for r in rows))
        self.assertTrue(all(0<r['similarity']<=1 for r in rows))
        self.assertEqual(rows,sorted(rows,key=lambda r:r['similarity'],reverse=True))
        self.assertEqual(ranking(self.ds,min_minutes=100000),[])
        with self.assertRaises(ValueError):ranking(self.ds,target='unknown')
    def test_claims_have_exact_evidence(self):
        pid=players(self.ds)[0]['id'];r=report(self.ds,pid)
        for claim in r['claims']:
            self.assertTrue(claim['evidence'])
            for key,value in claim['evidence'].items():self.assertEqual(value,r['player'][key])
        ids={e['id'] for m in self.ds['matches'] for e in m['events']}
        self.assertTrue(all(e['event_id'] in ids for e in r['events']))
        self.assertEqual(r['dataset'],'demo')
    def test_model_split_and_metrics(self):
        model=train(self.ds)
        self.assertFalse(set(model['train_matches'])&set(model['test_matches']))
        self.assertEqual(len(model['test_matches']),3)
        self.assertGreaterEqual(model['evaluation']['logistic']['brier'],0)
        self.assertEqual(metrics([0,1],[0,1])['roc_auc'],1)
        self.assertEqual(metrics([0,1],[.5,.5])['roc_auc'],.5)
        self.assertIsNone(metrics([0,0],[.1,.2])['roc_auc'])
        self.assertEqual(metrics([0,1],[0,1])['brier'],0)
    def test_target_outcome_not_in_features(self):
        e={'location':[100,40],'body':'Head','goal':False,'xg':.1}
        before=features(e);e.update(goal=True,xg=.99);self.assertEqual(before,features(e))

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def get(self,path):
        with urllib.request.urlopen(self.base+path) as r:return json.load(r)
    def test_cohesive_workflow(self):
        ov=self.get('/api/overview');self.assertEqual(ov['kind'],'demo')
        match=self.get('/api/match?id='+ov['matches'][0]['id']);self.assertEqual(len(match['teams']),2)
        ranks=self.get('/api/rank?profile=Progressor');self.assertTrue(ranks)
        rep=self.get('/api/report?id='+ranks[0]['id']);self.assertEqual(rep['player']['id'],ranks[0]['id'])
    def test_client_errors(self):
        for path,status in [('/api/match?id=missing',404),('/api/overview?dataset=nope',400),('/api/rank?min_minutes=nan',400),('/api/rank?profile=madeup',400),('/api/nope',404),('/../football/data.py',404)]:
            with self.assertRaises(urllib.error.HTTPError) as caught:self.get(path)
            self.assertEqual(caught.exception.code,status)
    def test_ui_served(self):
        with urllib.request.urlopen(self.base+'/') as r:
            self.assertIn(b'touchline',r.read());self.assertIn("script-src 'self'",r.headers['Content-Security-Policy'])

if __name__=='__main__':unittest.main()
