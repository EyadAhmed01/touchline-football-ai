import tempfile
import unittest
import hashlib
from datetime import timedelta
from pathlib import Path

from sqlalchemy import insert, inspect

from football.webapp import create_app
from football.database import auth_sessions, users, utcnow


class FakeScout:
    def players(self):
        base={"short_name":"A","starts":10,"status":"a","chance_next_round":100,"price":8,"form":5,"points_per_game":4}
        rates={"goals":.2,"assists":.2,"xg":.25,"xa":.2,"xgi":.45,"points":5,"creativity":20,"threat":25,"influence":20,"defensive":3,"cbi":1,"recoveries":4,"tackles":1,"clean_sheets":.2,"xgc":1,"saves":0,"bps":18}
        rows=[]
        for i in range(3):rows.append(dict(base,id=str(i+1),name=f"Player {i+1}",team=chr(65+i),position="Midfielder",minutes=900+i*90,rates={k:v+i*.1 for k,v in rates.items()}))
        return {"data":rows,"provider":"fpl","provider_name":"Fixture","fetched_at":"2026-10-24T00:00:00+00:00","stale":False,"sources":[],"coverage":"Fixture","limitations":[]}


class ProductionWebAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();db=Path(self.tmp.name)/"app.sqlite"
        self.app=create_app({"TESTING":True,"DATABASE_URL":f"sqlite:///{db}","AUTH_REQUIRED":False,"SCOUT_SERVICE":FakeScout(),"SECRET_KEY":"test-secret-not-for-production"})
        self.client=self.app.test_client()
    def tearDown(self):
        self.app.extensions["touchline_engine"].dispose();self.tmp.cleanup()
    def test_schema_contains_identity_and_manager_data(self):
        names=set(inspect(self.app.extensions["touchline_engine"]).get_table_names())
        self.assertEqual({"users","oauth_identities","auth_sessions","saved_players","tactical_scenarios","audit_events"},names)
    def test_security_headers_and_auth_state(self):
        response=self.client.get("/api/auth/me")
        self.assertEqual(response.status_code,200);self.assertFalse(response.json["authenticated"])
        self.assertEqual(response.headers["X-Frame-Options"],"DENY")
        self.assertIn("frame-ancestors 'none'",response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["Cache-Control"],"no-store")
    def test_ai_endpoint_uses_server_model(self):
        response=self.client.post("/api/ai/similarity",json={"target_id":"1","role":"Attacking midfielder (10)","min_minutes":270})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json["target"]["id"],"1")
        self.assertNotIn("1",[r["player"]["id"] for r in response.json["results"]])
    def test_auth_required_blocks_private_data(self):
        locked=create_app({"TESTING":True,"DATABASE_URL":"sqlite:///:memory:","AUTH_REQUIRED":True,"SCOUT_SERVICE":FakeScout(),"SECRET_KEY":"test-secret-not-for-production"})
        client=locked.test_client()
        self.assertEqual(client.get("/api/scout/players").status_code,401)
        self.assertEqual(client.post("/api/ai/transfers",json={}).status_code,401)
        self.assertTrue(client.get("/api/auth/me").json["required"])
        locked.extensions["touchline_engine"].dispose()
    def test_oversized_json_is_rejected(self):
        response=self.client.post("/api/ai/transfers",data=b"x"*40000,headers={"Content-Type":"application/json"})
        self.assertEqual(response.status_code,413)
    def test_authenticated_shortlist_requires_csrf_and_persists(self):
        now=utcnow();engine=self.app.extensions["touchline_engine"]
        with engine.begin() as conn:
            conn.execute(insert(users).values(id="user-1",email="manager@example.com",display_name="Manager",avatar_url=None,is_active=True,created_at=now,updated_at=now,last_login_at=now))
            conn.execute(insert(auth_sessions).values(id="session-1",user_id="user-1",token_hash=hashlib.sha256(b"raw-session").hexdigest(),csrf_hash=hashlib.sha256(b"raw-csrf").hexdigest(),created_at=now,last_seen_at=now,expires_at=now+timedelta(days=1),revoked_at=None,ip_hash=None,user_agent_hash=None))
        self.client.set_cookie("touchline_session","raw-session")
        self.client.set_cookie("touchline_csrf","raw-csrf")
        self.assertEqual(self.client.post("/api/shortlist",json={"player_id":"1","role":"Central midfielder (8)"}).status_code,403)
        saved=self.client.post("/api/shortlist",json={"player_id":"1","role":"Central midfielder (8)"},headers={"X-CSRF-Token":"raw-csrf"})
        self.assertEqual(saved.status_code,200)
        rows=self.client.get("/api/shortlist").json["data"]
        self.assertEqual(rows[0]["provider_player_id"],"1")
        me=self.client.get("/api/auth/me").json
        self.assertTrue(me["authenticated"]);self.assertEqual(me["user"]["email"],"manager@example.com")


if __name__=="__main__":unittest.main()
