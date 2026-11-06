import tempfile
import unittest
import hashlib
import hmac
import os
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import insert, inspect

from football.webapp import create_app
from football.database import auth_sessions, saved_players, users, utcnow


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
        columns={c["name"] for c in inspect(self.app.extensions["touchline_engine"]).get_columns("users")}
        self.assertNotIn("password",columns);self.assertNotIn("password_hash",columns)
    def test_security_headers_and_auth_state(self):
        response=self.client.get("/api/auth/me")
        self.assertEqual(response.status_code,200);self.assertFalse(response.json["authenticated"])
        self.assertEqual(response.headers["X-Frame-Options"],"DENY")
        self.assertIn("frame-ancestors 'none'",response.headers["Content-Security-Policy"])
        self.assertIn("object-src 'none'",response.headers["Content-Security-Policy"])
        self.assertIn("no-store",response.headers["Cache-Control"])
        self.assertNotIn("Access-Control-Allow-Origin",response.headers)
        self.assertFalse(self.app.debug)
    def test_ai_endpoint_uses_server_model(self):
        response=self.client.post("/api/ai/similarity",json={"target_id":"1","role":"Attacking midfielder (10)","min_minutes":270})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json["target"]["id"],"1")
        self.assertNotIn("1",[r["player"]["id"] for r in response.json["results"]])
    def test_recruitment_brief_is_single_request_with_provenance(self):
        response=self.client.post("/api/ai/brief",json={"formation":"4-3-3","style":"High press","role":"Central midfielder (8)","min_minutes":270,"max_fpl_price":30,"availability":"all","limit":5})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json["model_version"],"recruitment-brief-v1")
        self.assertEqual(response.json["provenance"]["provider"],"fpl")
        self.assertEqual(response.json["provenance"]["fetched_at"],"2026-10-24T00:00:00+00:00")
        self.assertLessEqual(len(response.json["results"]),5)

    def test_recruitment_brief_rejects_unknown_or_extra_context(self):
        valid={"formation":"4-3-3","style":"Balanced","role":"Central midfielder (8)"}
        self.assertEqual(self.client.post("/api/ai/brief",json={**valid,"style":"Invented"}).status_code,400)
        self.assertEqual(self.client.post("/api/ai/brief",json={**valid,"budget":10}).status_code,400)
    def test_auth_required_blocks_private_data(self):
        locked=create_app({"TESTING":True,"DATABASE_URL":"sqlite:///:memory:","AUTH_REQUIRED":True,"SCOUT_SERVICE":FakeScout(),"SECRET_KEY":"test-secret-not-for-production"})
        client=locked.test_client()
        self.assertEqual(client.get("/api/scout/players").status_code,401)
        self.assertEqual(client.post("/api/ai/transfers",json={}).status_code,401)
        self.assertTrue(client.get("/api/auth/me").json["required"])
        locked.extensions["touchline_engine"].dispose()
    def test_google_oidc_uses_state_nonce_pkce_and_verified_claims(self):
        env={"GOOGLE_CLIENT_ID":"client-id","GOOGLE_CLIENT_SECRET":"client-secret","PUBLIC_BASE_URL":"https://touchline.example","TRUSTED_HOSTS":"localhost"}
        with patch.dict(os.environ,env,clear=False):
            app=create_app({"TESTING":True,"DATABASE_URL":"sqlite:///:memory:","AUTH_REQUIRED":True,"SCOUT_SERVICE":FakeScout(),"SECRET_KEY":"oidc-test-secret"})
        client=app.test_client()
        login=client.get("/auth/google")
        self.assertEqual(login.status_code,302)
        query=parse_qs(urlsplit(login.location).query)
        self.assertEqual(query["client_id"],["client-id"])
        self.assertEqual(query["code_challenge_method"],["S256"])
        self.assertTrue(query["code_challenge"][0])
        with client.session_transaction() as oauth_session:
            self.assertEqual(query["state"][0],oauth_session["oauth_state"])
            self.assertEqual(query["nonce"][0],oauth_session["oauth_nonce"])
            nonce=oauth_session["oauth_nonce"]
        replies=[{"id_token":"signed-id-token"},{"sub":"google-subject","email":"manager@example.com","email_verified":"true",
            "aud":"client-id","iss":"https://accounts.google.com","exp":str(int(__import__("time").time())+300),"nonce":nonce,"name":"Manager"}]
        with patch("football.webapp._google_json",side_effect=replies) as google:
            callback=client.get("/auth/callback",query_string={"state":query["state"][0],"code":"authorization-code"})
        self.assertEqual(callback.status_code,302)
        self.assertEqual(callback.location,"/")
        token_form=google.call_args_list[0].args[2]
        self.assertEqual(token_form["code_verifier"],token_form["code_verifier"].strip())
        self.assertEqual(token_form["redirect_uri"],"https://touchline.example/auth/callback")
        self.assertEqual(client.get("/api/auth/me").json["user"]["email"],"manager@example.com")
        app.extensions["touchline_engine"].dispose()
    def test_google_oidc_rejects_state_mismatch_before_network(self):
        env={"GOOGLE_CLIENT_ID":"client-id","GOOGLE_CLIENT_SECRET":"client-secret","PUBLIC_BASE_URL":"https://touchline.example","TRUSTED_HOSTS":"localhost"}
        with patch.dict(os.environ,env,clear=False):
            app=create_app({"TESTING":True,"DATABASE_URL":"sqlite:///:memory:","AUTH_REQUIRED":True,"SCOUT_SERVICE":FakeScout(),"SECRET_KEY":"oidc-test-secret"})
        client=app.test_client();client.get("/auth/google")
        with patch("football.webapp._google_json") as google:
            response=client.get("/auth/callback",query_string={"state":"wrong-state","code":"authorization-code"})
        self.assertEqual(response.status_code,403);google.assert_not_called()
        app.extensions["touchline_engine"].dispose()
    def test_oversized_json_is_rejected(self):
        response=self.client.post("/api/ai/transfers",data=b"x"*40000,headers={"Content-Type":"application/json"})
        self.assertEqual(response.status_code,413)
    def test_api_rejects_unknown_fields_invalid_content_and_xss_role(self):
        self.assertEqual(self.client.post("/api/ai/transfers",data="x",content_type="text/plain").status_code,415)
        self.assertEqual(self.client.post("/api/ai/transfers",json={"unexpected":True}).status_code,400)
        self.assertEqual(self.client.post("/api/ai/transfers",json={"role":"<img src=x onerror=alert(1)>"}).status_code,400)
    def test_api_rate_limit_is_shared_in_database(self):
        for _ in range(30):self.assertEqual(self.client.get("/api/scout/players").status_code,200)
        response=self.client.get("/api/scout/players")
        self.assertEqual(response.status_code,429);self.assertEqual(response.headers["Retry-After"],"60")
    def test_sensitive_and_admin_paths_are_not_exposed(self):
        for path in ("/.env","/.git/config","/data/touchline.sqlite3","/admin","/api/admin/users"):
            self.assertEqual(self.client.get(path).status_code,404,path)
    def test_authenticated_shortlist_requires_csrf_and_persists(self):
        now=utcnow();engine=self.app.extensions["touchline_engine"]
        with engine.begin() as conn:
            conn.execute(insert(users).values(id="user-1",email="manager@example.com",display_name="Manager",avatar_url=None,is_active=True,created_at=now,updated_at=now,last_login_at=now))
            key=self.app.config["SECRET_KEY"].encode()
            conn.execute(insert(auth_sessions).values(id="session-1",user_id="user-1",token_hash=hmac.new(key,b"raw-session",hashlib.sha256).hexdigest(),csrf_hash=hmac.new(key,b"raw-csrf",hashlib.sha256).hexdigest(),created_at=now,last_seen_at=now,expires_at=now+timedelta(days=1),revoked_at=None,ip_hash=None,user_agent_hash=None))
        self.client.set_cookie("touchline_session","raw-session")
        self.client.set_cookie("touchline_csrf","raw-csrf")
        self.assertEqual(self.client.post("/api/shortlist",json={"player_id":"1","role":"Central midfielder (8)"}).status_code,403)
        saved=self.client.post("/api/shortlist",json={"player_id":"1","role":"Central midfielder (8)"},headers={"X-CSRF-Token":"raw-csrf"})
        self.assertEqual(saved.status_code,200)
        rows=self.client.get("/api/shortlist").json["data"]
        self.assertEqual(rows[0]["provider_player_id"],"1")
        me=self.client.get("/api/auth/me").json
        self.assertTrue(me["authenticated"]);self.assertEqual(me["user"]["email"],"manager@example.com")
    def test_users_cannot_read_another_users_shortlist(self):
        now=utcnow();engine=self.app.extensions["touchline_engine"];key=self.app.config["SECRET_KEY"].encode()
        with engine.begin() as conn:
            for uid,email in (("user-a","a@example.com"),("user-b","b@example.com")):
                conn.execute(insert(users).values(id=uid,email=email,display_name=uid,avatar_url=None,is_active=True,created_at=now,updated_at=now,last_login_at=now))
            conn.execute(insert(auth_sessions).values(id="session-a",user_id="user-a",token_hash=hmac.new(key,b"token-a",hashlib.sha256).hexdigest(),csrf_hash=hmac.new(key,b"csrf-a",hashlib.sha256).hexdigest(),created_at=now,last_seen_at=now,expires_at=now+timedelta(days=1),revoked_at=None,ip_hash=None,user_agent_hash=None))
            conn.execute(insert(saved_players).values(id="saved-b",user_id="user-b",provider="fpl",provider_player_id="2",role_lens="Central midfielder (8)",note="private",created_at=now,updated_at=now))
        self.client.set_cookie("touchline_session","token-a")
        self.assertEqual(self.client.get("/api/shortlist").json["data"],[])


if __name__=="__main__":unittest.main()
