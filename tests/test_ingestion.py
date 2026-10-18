import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from football.data import ingest, demo
from football.audit import audit

class IngestionTests(unittest.TestCase):
    def test_pinned_import_and_position_intervals(self):
        match={'match_id':1,'match_date':'2020-01-01','home_team':{'home_team_name':'A'},'away_team':{'away_team_name':'B'},'competition':{'competition_name':'Fixture'}}
        events=[{'id':'e','type':{'name':'Pass'},'period':1,'minute':10,'player':{'id':7,'name':'Fixture player'},'team':{'name':'A'},'location':[20,40],'pass':{'end_location':[40,40]}}]
        lineup=[{'team_name':'A','lineup':[{'player_id':7,'player_name':'Fixture player','positions':[{'from':'0:00','to':'45:00','position':'Centre Back'},{'from':'45:00','to':'90:00','position':'Centre Midfield'}]}]}]
        def fake_fetch(path,cache):
            value=[match] if '/matches/' in path else events if '/events/' in path else lineup
            return value,{'url':'https://example.invalid/'+path,'sha256':'fixture'}
        with tempfile.TemporaryDirectory() as tmp,patch('football.data.fetch',side_effect=fake_fetch):
            dest=Path(tmp)/'result.json';ds=ingest(limit=1,output=dest)
            self.assertEqual(ds['kind'],'real');self.assertTrue(dest.exists())
            self.assertEqual(ds['matches'][0]['players'][0]['minutes'],90)
            self.assertEqual(len(ds['sources']),3)
            self.assertTrue(audit(ds)['passed'])
    def test_audit_flags_invalid_probability(self):
        ds=demo();shot=next(e for e in ds['matches'][0]['events'] if e['type']=='Shot');shot['xg']=1.5
        self.assertFalse(audit(ds)['passed'])
    def test_missing_exposure_is_visible(self):
        ds=demo();ds['matches'][0]['players']=[]
        result=audit(ds);self.assertGreater(result['orphan_player_events'],0);self.assertTrue(result['warnings'])
