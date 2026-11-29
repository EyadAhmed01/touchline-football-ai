"""Production Flask application with Google OIDC and database sessions."""
import base64
import hashlib
import hmac
import http.client
import json
import math
import os
import re
import secrets
import time
from datetime import timedelta
from functools import wraps
from urllib.parse import quote, urlencode, urlsplit

from flask import Flask, abort, jsonify, make_response, redirect, request, send_from_directory, session
from sqlalchemy import and_, delete, func, insert, select, update
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import ai
from .data import ROOT
from .database import (audit_events, auth_sessions, initialize, make_engine, new_id,
                       oauth_identities, saved_players, tactical_scenarios, users, utcnow)
from .providers import ProviderError
from .scouting import ScoutService


SESSION_DAYS=30
LOGIN_WINDOW_SECONDS=60
LOGIN_WINDOW_LIMIT=12
SESSION_LIMIT_PER_USER=10
PLAYER_ID_RE=re.compile(r"^[0-9]{1,12}$")


def _google_json(host,path,form=None):
    """Call a fixed Google HTTPS endpoint and return a bounded JSON object."""
    connection=http.client.HTTPSConnection(host,timeout=10)
    try:
        headers={"Accept":"application/json"}
        body=None
        method="GET"
        if form is not None:
            method="POST";body=urlencode(form).encode("utf-8")
            headers["Content-Type"]="application/x-www-form-urlencoded"
        connection.request(method,path,body=body,headers=headers)
        response=connection.getresponse()
        raw=response.read(65537)
        if response.status!=200 or len(raw)>65536:raise ValueError("Google identity request failed")
        result=json.loads(raw.decode("utf-8"))
        if not isinstance(result,dict):raise ValueError("Invalid Google identity response")
        return result
    finally:
        connection.close()


def create_app(test_config=None):
    production=os.getenv("APP_ENV")=="production" or bool(os.getenv("VERCEL"))
    configured_database=os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or os.getenv("NEON_DATABASE_URL")
    inferred_url=os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
    configured_public_base=(os.getenv("PUBLIC_BASE_URL") or (f"https://{inferred_url}" if inferred_url else "")).rstrip("/")
    if production and not configured_database:raise RuntimeError("A PostgreSQL DATABASE_URL is required in production")
    if production and (not os.getenv("GOOGLE_CLIENT_ID") or not os.getenv("GOOGLE_CLIENT_SECRET")):raise RuntimeError("Google OAuth credentials are required in production")
    if production and not configured_public_base:raise RuntimeError("PUBLIC_BASE_URL is required in production")
    if production and urlsplit(configured_public_base).scheme!="https":raise RuntimeError("PUBLIC_BASE_URL must use HTTPS in production")
    app=Flask(__name__,static_folder=None)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or (secrets.token_hex(32) if not production else None),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(minutes=10),
        SESSION_COOKIE_NAME="__Host-touchline_oidc" if production else "touchline_oidc",
        SESSION_COOKIE_DOMAIN=None,
        MAX_CONTENT_LENGTH=32768, DEBUG=False,
    )
    if test_config:app.config.update(test_config)
    trusted=os.getenv("TRUSTED_HOSTS","").strip()
    trusted_values=[x.strip() for x in trusted.split(",") if x.strip()]
    public_host=urlsplit(configured_public_base).hostname if configured_public_base else None
    for host in (public_host,inferred_url,os.getenv("VERCEL_URL")):
        if host and host not in trusted_values:trusted_values.append(host)
    if trusted_values:app.config["TRUSTED_HOSTS"]=trusted_values
    if production and not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is required in production")
    if production:
        app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1,x_host=1)
    engine=make_engine(app.config.get("DATABASE_URL"))
    # Schema creation is a deployment/migration step in production. Running
    # DDL during every serverless cold start adds latency and can race across
    # concurrent workers. Local and test instances remain self-initializing.
    if not production or os.getenv("AUTO_INITIALIZE_DATABASE")=="1":
        initialize(engine)
    app.extensions["touchline_engine"]=engine
    scout=app.config.get("SCOUT_SERVICE") or ScoutService()
    auth_required=bool(app.config.get("AUTH_REQUIRED",production or os.getenv("AUTH_REQUIRED")=="1"))
    public_base=configured_public_base
    google_id=os.getenv("GOOGLE_CLIENT_ID")
    google_secret=os.getenv("GOOGLE_CLIENT_SECRET")
    session_cookie="__Host-touchline_session" if production else "touchline_session"
    csrf_cookie="__Host-touchline_csrf" if production else "touchline_csrf"
    def digest(value):
        return hmac.new(str(app.config["SECRET_KEY"]).encode("utf-8"),value.encode("utf-8"),hashlib.sha256).hexdigest()

    def client_fingerprint():
        return digest(f"ip:{request.remote_addr or ''}"),digest(f"ua:{request.headers.get('User-Agent','')[:500]}")

    def current_identity():
        token=request.cookies.get(session_cookie)
        if not token:return None
        now=utcnow()
        with engine.begin() as conn:
            row=conn.execute(select(auth_sessions,users).join(users,auth_sessions.c.user_id==users.c.id).where(
                and_(auth_sessions.c.token_hash==digest(token),auth_sessions.c.revoked_at.is_(None),auth_sessions.c.expires_at>now,users.c.is_active.is_(True)))).mappings().first()
            if row:
                conn.execute(update(auth_sessions).where(auth_sessions.c.id==row["id"]).values(last_seen_at=now))
                return dict(row)
        return None

    def require_user(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            identity=current_identity()
            if auth_required and not identity:return jsonify(error="Authentication required"),401
            request.touchline_user=identity
            return fn(*args,**kwargs)
        return wrapped

    def csrf(identity):
        if not identity:return
        supplied=request.headers.get("X-CSRF-Token","")
        if not supplied or not hmac.compare_digest(digest(supplied),identity["csrf_hash"]):abort(403)

    def audit(action,user_id=None,extra=None):
        ip_hash,_=client_fingerprint()
        with engine.begin() as conn:conn.execute(insert(audit_events).values(id=new_id(),user_id=user_id,action=action,metadata_json=extra or {},ip_hash=ip_hash,created_at=utcnow()))

    def throttle(bucket="login",limit=LOGIN_WINDOW_LIMIT,seconds=LOGIN_WINDOW_SECONDS):
        now=utcnow();ip_hash,_=client_fingerprint();window=now-timedelta(seconds=seconds);action=f"rate:{bucket}"
        with engine.begin() as conn:
            attempts=conn.scalar(select(func.count()).select_from(audit_events).where(and_(audit_events.c.action==action,audit_events.c.ip_hash==ip_hash,audit_events.c.created_at>window))) or 0
            if attempts>=limit:abort(429)
            conn.execute(insert(audit_events).values(id=new_id(),user_id=None,action=action,metadata_json={},ip_hash=ip_hash,created_at=now))

    @app.before_request
    def protect_api_surface():
        if request.path.startswith("/api/ai/"):throttle("ai",40,60)
        elif request.path=="/api/scout/players":throttle("scout",30,60)
        elif request.path=="/api/shortlist":throttle("shortlist",60,60)
        elif request.path=="/api/tactics/scenarios":throttle("tactics",30,60)

    @app.after_request
    def security_headers(response):
        response.headers.pop("Access-Control-Allow-Origin",None)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=(), payment=()"
        response.headers["Cross-Origin-Opener-Policy"]="same-origin"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https://lh3.googleusercontent.com; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        response.headers["Cross-Origin-Resource-Policy"]="same-origin"
        if production:response.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
        if request.path.startswith(("/api/","/auth/")):response.headers["Cache-Control"]="no-store, max-age=0"
        return response

    @app.errorhandler(413)
    def too_large(_):return jsonify(error="Request is too large"),413
    @app.errorhandler(429)
    def rate_limited(_):return jsonify(error="Rate limit exceeded; try again shortly"),429,{"Retry-After":"60"}
    @app.errorhandler(403)
    def forbidden(_):return jsonify(error="CSRF validation failed"),403
    @app.errorhandler(HTTPException)
    def http_error(exc):
        if request.path.startswith(("/api/","/auth/")):
            messages={400:"Invalid request",401:"Authentication required",404:"Endpoint not found",405:"Method not allowed",415:"JSON content type required"}
            return jsonify(error=messages.get(exc.code,"Request failed")),exc.code
        return exc
    @app.errorhandler(Exception)
    def unexpected_error(exc):
        # Record a useful category without logging SQL, credentials or user data.
        original=getattr(exc,"orig",exc)
        detail=str(original).lower()
        category="application"
        for marker,label in (("tenant or user not found","database_tenant"),("password authentication failed","database_credentials"),("could not translate host","database_dns"),("connection refused","database_unavailable"),("timeout","database_timeout"),("does not exist","database_schema")):
            if marker in detail:
                category=label
                break
        app.logger.error("Request failed: type=%s category=%s",type(exc).__name__,category)
        if request.path.startswith(("/api/","/auth/")):return jsonify(error="Internal server error"),500
        return "Internal server error",500

    @app.get("/auth/google")
    def google_login():
        throttle("login")
        if not google_id or not google_secret:return jsonify(error="Google sign-in is not configured"),503
        callback=f"{public_base}/auth/callback" if public_base else request.url_root.rstrip("/")+"/auth/callback"
        state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        session.clear();session.permanent=False
        session.update(oauth_state=state,oauth_nonce=nonce,oauth_verifier=verifier)
        params={"client_id":google_id,"redirect_uri":callback,"response_type":"code","scope":"openid email profile",
            "state":state,"nonce":nonce,"code_challenge":challenge,"code_challenge_method":"S256","prompt":"select_account"}
        return redirect("https://accounts.google.com/o/oauth2/v2/auth?"+urlencode(params))

    @app.get("/auth/callback")
    def google_callback():
        throttle("callback")
        if not google_id or not google_secret:abort(503)
        expected_state=session.pop("oauth_state","");nonce=session.pop("oauth_nonce","");verifier=session.pop("oauth_verifier","")
        supplied_state=request.args.get("state","");code=request.args.get("code","")
        if request.args.get("error") or not expected_state or not supplied_state or not hmac.compare_digest(expected_state,supplied_state):abort(403)
        if not nonce or not verifier or not code or len(code)>4096:abort(403)
        callback=f"{public_base}/auth/callback" if public_base else request.url_root.rstrip("/")+"/auth/callback"
        try:
            token=_google_json("oauth2.googleapis.com","/token",{"code":code,"client_id":google_id,"client_secret":google_secret,
                "redirect_uri":callback,"grant_type":"authorization_code","code_verifier":verifier})
            id_token=token.get("id_token","")
            if not isinstance(id_token,str) or not id_token or len(id_token)>16384:abort(403)
            info=_google_json("oauth2.googleapis.com","/tokeninfo?id_token="+quote(id_token,safe=""))
        except (OSError,ValueError,json.JSONDecodeError):
            abort(403)
        verified=info.get("email_verified") in (True,"true")
        valid_issuer=info.get("iss") in ("accounts.google.com","https://accounts.google.com")
        try:valid_expiry=int(info.get("exp",0))>int(time.time())
        except (TypeError,ValueError):valid_expiry=False
        if (not info.get("sub") or not info.get("email") or not verified or not valid_issuer or
                info.get("aud")!=google_id or info.get("nonce")!=nonce or not valid_expiry):abort(403)
        now=utcnow();email=info["email"].strip().lower();provider_subject=str(info["sub"])
        with engine.begin() as conn:
            identity=conn.execute(select(oauth_identities).where(and_(oauth_identities.c.provider=="google",oauth_identities.c.provider_subject==provider_subject))).mappings().first()
            user=conn.execute(select(users).where(users.c.id==identity["user_id"])).mappings().first() if identity else conn.execute(select(users).where(users.c.email==email)).mappings().first()
            if not user:
                uid=new_id();conn.execute(insert(users).values(id=uid,email=email,display_name=info.get("name") or email.split("@")[0],avatar_url=info.get("picture"),is_active=True,created_at=now,updated_at=now,last_login_at=now))
            else:
                uid=user["id"];conn.execute(update(users).where(users.c.id==uid).values(display_name=info.get("name") or user["display_name"],avatar_url=info.get("picture"),updated_at=now,last_login_at=now))
            if not identity:conn.execute(insert(oauth_identities).values(id=new_id(),user_id=uid,provider="google",provider_subject=provider_subject,email_at_link=email,created_at=now,updated_at=now))
            raw_token=secrets.token_urlsafe(48);raw_csrf=secrets.token_urlsafe(32);ip_hash,ua_hash=client_fingerprint()
            conn.execute(insert(auth_sessions).values(id=new_id(),user_id=uid,token_hash=digest(raw_token),csrf_hash=digest(raw_csrf),created_at=now,last_seen_at=now,expires_at=now+timedelta(days=SESSION_DAYS),revoked_at=None,ip_hash=ip_hash,user_agent_hash=ua_hash))
            active=list(conn.execute(select(auth_sessions.c.id).where(and_(auth_sessions.c.user_id==uid,auth_sessions.c.revoked_at.is_(None))).order_by(auth_sessions.c.created_at.desc())).scalars())
            if len(active)>SESSION_LIMIT_PER_USER:
                conn.execute(update(auth_sessions).where(auth_sessions.c.id.in_(active[SESSION_LIMIT_PER_USER:])).values(revoked_at=now))
        session.clear();audit("login",uid,{"provider":"google"})
        response=make_response(redirect("/"));response.set_cookie(session_cookie,raw_token,max_age=SESSION_DAYS*86400,httponly=True,secure=production,samesite="Lax",path="/");response.set_cookie(csrf_cookie,raw_csrf,max_age=SESSION_DAYS*86400,httponly=False,secure=production,samesite="Strict",path="/");return response

    @app.post("/auth/logout")
    @require_user
    def logout():
        identity=request.touchline_user
        if identity:
            csrf(identity)
            with engine.begin() as conn:conn.execute(update(auth_sessions).where(auth_sessions.c.id==identity["id"]).values(revoked_at=utcnow()))
            audit("logout",identity["user_id"])
        response=make_response(jsonify(ok=True));response.delete_cookie(session_cookie,path="/",secure=production,samesite="Lax");response.delete_cookie(csrf_cookie,path="/",secure=production,samesite="Strict");return response

    @app.get("/api/auth/me")
    def me():
        identity=current_identity()
        if auth_required and not identity:return jsonify(required=True,configured=bool(google_id and google_secret),authenticated=False),401
        if not identity:return jsonify(required=auth_required,configured=bool(google_id and google_secret),authenticated=False)
        return jsonify(required=auth_required,configured=True,authenticated=True,user={"id":identity["user_id"],"email":identity["email"],"name":identity["display_name"],"avatar_url":identity["avatar_url"]},csrf=request.cookies.get(csrf_cookie))

    @app.get("/api/health")
    def health():
        with engine.connect() as conn:conn.execute(select(1))
        return jsonify(status="ok",database="ok",auth_configured=bool(google_id and google_secret))

    @app.get("/api/scout/players")
    @require_user
    def scout_players():return jsonify(scout.players())
    @app.get("/api/ai/model-card")
    def ai_card():return jsonify(ai.model_card())

    def body(allowed):
        if request.mimetype!="application/json":abort(415)
        value=request.get_json(silent=False)
        if not isinstance(value,dict) or set(value)-set(allowed):abort(400)
        return value

    def integer(value,default,minimum,maximum):
        if value is None:return default
        if isinstance(value,bool):raise ValueError("Invalid integer value")
        try:result=int(value)
        except (TypeError,ValueError):raise ValueError("Invalid integer value") from None
        if result<minimum or result>maximum:raise ValueError(f"Integer must be between {minimum} and {maximum}")
        return result

    def number(value,default,minimum,maximum):
        if value is None:return default
        try:result=float(value)
        except (TypeError,ValueError):raise ValueError("Invalid numeric value") from None
        if not math.isfinite(result) or result<minimum or result>maximum:raise ValueError(f"Number must be between {minimum} and {maximum}")
        return result

    def text(value,maximum,required=False):
        result=str(value or "").strip()
        if any(ord(char)<32 and char not in "\n\t" for char in result):raise ValueError("Text contains invalid control characters")
        if len(result)>maximum:raise ValueError(f"Text is limited to {maximum} characters")
        if required and not result:raise ValueError("A required text value is missing")
        return result
    @app.post("/api/ai/<task>")
    @require_user
    def ai_task(task):
        payload=body({"role","min_minutes","target_id","player_id","limit","max_price","max_fpl_price","exclude_team","formation","style","availability"})
        provider=scout.players();players=provider["data"]
        role=text(payload.get("role","Central midfielder (8)"),120,True)
        if role not in ai.ROLE_SPECS:raise ValueError("Unknown role lens")
        minutes=integer(payload.get("min_minutes"),270,0,10000)
        limit=integer(payload.get("limit"),8 if task=="similarity" else 12,1,50)
        if task=="similarity":
            target=text(payload.get("target_id"),12,True)
            if not PLAYER_ID_RE.fullmatch(target):raise ValueError("Invalid player id")
            result=ai.similarity(players,target,role,minutes,limit)
        elif task=="transfers":result=ai.transfers(players,role,minutes,number(payload.get("max_price"),30,0,100),text(payload.get("exclude_team"),120),limit)
        elif task=="report":
            player=text(payload.get("player_id"),12,True)
            if not PLAYER_ID_RE.fullmatch(player):raise ValueError("Invalid player id")
            result=ai.report(players,player,role,minutes)
        elif task=="brief":
            result=ai.recruitment_brief(players,role,text(payload.get("formation","4-3-3"),40,True),
                text(payload.get("style","Balanced"),80,True),minutes,
                number(payload.get("max_fpl_price"),30,0,100),text(payload.get("exclude_team"),120),
                text(payload.get("availability","all"),20,True),limit)
            result["provenance"]={key:provider.get(key) for key in ("provider","provider_name","fetched_at","stale","sources","coverage","limitations")}
        else:abort(404)
        return jsonify(result)

    @app.route("/api/shortlist",methods=["GET","POST","DELETE"])
    @require_user
    def shortlist():
        identity=request.touchline_user
        if not identity:return jsonify(error="Sign in to sync a shortlist"),401
        uid=identity["user_id"]
        with engine.begin() as conn:
            if request.method=="GET":return jsonify(data=[dict(r) for r in conn.execute(select(saved_players).where(saved_players.c.user_id==uid).order_by(saved_players.c.updated_at.desc())).mappings()])
            csrf(identity);payload=body({"player_id","role","note"});pid=text(payload.get("player_id"),12,True);role=text(payload.get("role"),120,True);note=text(payload.get("note"),2000)
            if not PLAYER_ID_RE.fullmatch(pid) or role not in ai.ROLE_SPECS:abort(400)
            existing=conn.execute(select(saved_players).where(and_(saved_players.c.user_id==uid,saved_players.c.provider=="fpl",saved_players.c.provider_player_id==pid,saved_players.c.role_lens==role))).mappings().first()
            if request.method=="DELETE":
                if existing:conn.execute(delete(saved_players).where(saved_players.c.id==existing["id"]))
                return jsonify(ok=True)
            now=utcnow()
            if existing:conn.execute(update(saved_players).where(saved_players.c.id==existing["id"]).values(note=note or None,updated_at=now));sid=existing["id"]
            else:sid=new_id();conn.execute(insert(saved_players).values(id=sid,user_id=uid,provider="fpl",provider_player_id=pid,role_lens=role,note=note or None,created_at=now,updated_at=now))
        return jsonify(ok=True,id=sid)

    @app.route("/api/tactics/scenarios",methods=["GET","POST"])
    @require_user
    def scenarios():
        identity=request.touchline_user
        if not identity:return jsonify(error="Sign in to save scenarios"),401
        uid=identity["user_id"]
        with engine.begin() as conn:
            if request.method=="GET":return jsonify(data=[dict(r) for r in conn.execute(select(tactical_scenarios).where(tactical_scenarios.c.user_id==uid).order_by(tactical_scenarios.c.updated_at.desc()).limit(100)).mappings()])
            csrf(identity);payload=body({"name","configuration"});name=text(payload.get("name","Untitled plan"),160,True);config=payload.get("configuration")
            if not isinstance(config,dict) or len(config)>30 or any(not isinstance(k,str) or len(k)>80 or not isinstance(v,(str,int,float,bool,type(None))) or (isinstance(v,str) and len(v)>160) for k,v in config.items()):abort(400)
            now=utcnow();sid=new_id();conn.execute(insert(tactical_scenarios).values(id=sid,user_id=uid,name=name,configuration=config,model_version="tactics-v2",created_at=now,updated_at=now))
        return jsonify(ok=True,id=sid),201

    @app.errorhandler(ProviderError)
    def provider_error(exc):return jsonify(error=str(exc),code=exc.code),exc.status
    @app.errorhandler(ValueError)
    def value_error(exc):return jsonify(error=str(exc)),400

    @app.route("/api/<path:_path>",methods=["GET","POST","PUT","PATCH","DELETE","OPTIONS"])
    def unknown_api(_path):abort(404)

    @app.get("/")
    def index():return send_from_directory(ROOT/"public","index.html")
    @app.get("/<path:path>")
    def static_file(path):
        candidate=(ROOT/"public"/path).resolve()
        if not candidate.is_relative_to((ROOT/"public").resolve()) or not candidate.is_file():abort(404)
        return send_from_directory(ROOT/"public",path)
    return app


app=create_app()
