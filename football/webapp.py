"""Production Flask application with Google OIDC and database sessions."""
import hashlib
import hmac
import os
import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path

from authlib.integrations.flask_client import OAuth
from flask import Flask, abort, jsonify, make_response, redirect, request, send_from_directory, session
from sqlalchemy import and_, delete, func, insert, select, update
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


def create_app(test_config=None):
    production=os.getenv("APP_ENV")=="production" or bool(os.getenv("VERCEL"))
    configured_database=os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or os.getenv("NEON_DATABASE_URL")
    inferred_url=os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
    configured_public_base=(os.getenv("PUBLIC_BASE_URL") or (f"https://{inferred_url}" if inferred_url else "")).rstrip("/")
    if production and not configured_database:raise RuntimeError("A PostgreSQL DATABASE_URL is required in production")
    if production and (not os.getenv("GOOGLE_CLIENT_ID") or not os.getenv("GOOGLE_CLIENT_SECRET")):raise RuntimeError("Google OAuth credentials are required in production")
    if production and not configured_public_base:raise RuntimeError("PUBLIC_BASE_URL is required in production")
    app=Flask(__name__,static_folder=None)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or (secrets.token_hex(32) if not production else None),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(minutes=10),
        MAX_CONTENT_LENGTH=32768,
    )
    if test_config:app.config.update(test_config)
    trusted=os.getenv("TRUSTED_HOSTS","").strip()
    trusted_values=[x.strip() for x in trusted.split(",") if x.strip()]
    for host in (inferred_url,os.getenv("VERCEL_URL")):
        if host and host not in trusted_values:trusted_values.append(host)
    if trusted_values:app.config["TRUSTED_HOSTS"]=trusted_values
    if production and not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is required in production")
    if production:
        app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1,x_host=1)
    engine=make_engine(app.config.get("DATABASE_URL"))
    initialize(engine)
    app.extensions["touchline_engine"]=engine
    scout=app.config.get("SCOUT_SERVICE") or ScoutService()
    auth_required=bool(app.config.get("AUTH_REQUIRED",production or os.getenv("AUTH_REQUIRED")=="1"))
    public_base=configured_public_base
    google_id=os.getenv("GOOGLE_CLIENT_ID")
    google_secret=os.getenv("GOOGLE_CLIENT_SECRET")
    oauth=OAuth(app)
    if google_id and google_secret:
        oauth.register("google",client_id=google_id,client_secret=google_secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope":"openid email profile"})

    def digest(value):
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def client_fingerprint():
        salt=app.config["SECRET_KEY"]
        return digest(f"{salt}:{request.remote_addr or ''}"),digest(f"{salt}:{request.headers.get('User-Agent','')[:500]}")

    def current_identity():
        token=request.cookies.get("touchline_session")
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

    def throttle():
        now=utcnow();ip_hash,_=client_fingerprint();window=now-timedelta(seconds=LOGIN_WINDOW_SECONDS)
        with engine.begin() as conn:
            attempts=conn.scalar(select(func.count()).select_from(audit_events).where(and_(audit_events.c.action=="login_attempt",audit_events.c.ip_hash==ip_hash,audit_events.c.created_at>window))) or 0
            if attempts>=LOGIN_WINDOW_LIMIT:abort(429)
            conn.execute(insert(audit_events).values(id=new_id(),user_id=None,action="login_attempt",metadata_json={},ip_hash=ip_hash,created_at=now))

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=(), payment=()"
        response.headers["Cross-Origin-Opener-Policy"]="same-origin"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: https://lh3.googleusercontent.com; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self' https://accounts.google.com"
        if production:response.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
        if request.path.startswith("/api/"):response.headers["Cache-Control"]="no-store"
        return response

    @app.errorhandler(413)
    def too_large(_):return jsonify(error="Request is too large"),413
    @app.errorhandler(429)
    def rate_limited(_):return jsonify(error="Too many login attempts; try again shortly"),429
    @app.errorhandler(403)
    def forbidden(_):return jsonify(error="CSRF validation failed"),403

    @app.get("/auth/google")
    def google_login():
        throttle()
        if not google_id or not google_secret:return jsonify(error="Google sign-in is not configured"),503
        callback=f"{public_base}/auth/callback" if public_base else request.url_root.rstrip("/")+"/auth/callback"
        session.permanent=False
        return oauth.google.authorize_redirect(callback,prompt="select_account")

    @app.get("/auth/callback")
    def google_callback():
        throttle()
        if not google_id or not google_secret:abort(503)
        token=oauth.google.authorize_access_token()
        info=token.get("userinfo") or {}
        if not info.get("sub") or not info.get("email") or info.get("email_verified") is not True:abort(403)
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
        session.clear();audit("login",uid,{"provider":"google"})
        response=make_response(redirect("/"));response.set_cookie("touchline_session",raw_token,max_age=SESSION_DAYS*86400,httponly=True,secure=production,samesite="Lax",path="/");response.set_cookie("touchline_csrf",raw_csrf,max_age=SESSION_DAYS*86400,httponly=False,secure=production,samesite="Strict",path="/");return response

    @app.post("/auth/logout")
    @require_user
    def logout():
        identity=request.touchline_user
        if identity:
            csrf(identity)
            with engine.begin() as conn:conn.execute(update(auth_sessions).where(auth_sessions.c.id==identity["id"]).values(revoked_at=utcnow()))
            audit("logout",identity["user_id"])
        response=make_response(jsonify(ok=True));response.delete_cookie("touchline_session",path="/");response.delete_cookie("touchline_csrf",path="/");return response

    @app.get("/api/auth/me")
    def me():
        identity=current_identity()
        if auth_required and not identity:return jsonify(required=True,configured=bool(google_id and google_secret),authenticated=False),401
        if not identity:return jsonify(required=auth_required,configured=bool(google_id and google_secret),authenticated=False)
        return jsonify(required=auth_required,configured=True,authenticated=True,user={"id":identity["user_id"],"email":identity["email"],"name":identity["display_name"],"avatar_url":identity["avatar_url"]},csrf=request.cookies.get("touchline_csrf"))

    @app.get("/api/health")
    def health():
        with engine.connect() as conn:conn.execute(select(1))
        return jsonify(status="ok",database="ok",auth_configured=bool(google_id and google_secret))

    @app.get("/api/scout/players")
    @require_user
    def scout_players():return jsonify(scout.players())
    @app.get("/api/ai/model-card")
    def ai_card():return jsonify(ai.model_card())

    def body():
        value=request.get_json(silent=False)
        if not isinstance(value,dict):abort(400)
        return value
    @app.post("/api/ai/<task>")
    @require_user
    def ai_task(task):
        payload=body();players=scout.players()["data"];role=payload.get("role","Central midfielder (8)");minutes=max(0,int(payload.get("min_minutes",270)))
        if task=="similarity":result=ai.similarity(players,str(payload.get("target_id","")),role,minutes,payload.get("limit",8))
        elif task=="transfers":result=ai.transfers(players,role,minutes,float(payload.get("max_price",30)),str(payload.get("exclude_team","")),payload.get("limit",12))
        elif task=="report":result=ai.report(players,str(payload.get("player_id","")),role,minutes)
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
            csrf(identity);payload=body();pid=str(payload.get("player_id",""));role=str(payload.get("role",""))[:120]
            if not pid or not role:abort(400)
            existing=conn.execute(select(saved_players).where(and_(saved_players.c.user_id==uid,saved_players.c.provider=="fpl",saved_players.c.provider_player_id==pid,saved_players.c.role_lens==role))).mappings().first()
            if request.method=="DELETE":
                if existing:conn.execute(delete(saved_players).where(saved_players.c.id==existing["id"]))
                return jsonify(ok=True)
            now=utcnow()
            if existing:conn.execute(update(saved_players).where(saved_players.c.id==existing["id"]).values(note=str(payload.get("note",""))[:2000] or None,updated_at=now));sid=existing["id"]
            else:sid=new_id();conn.execute(insert(saved_players).values(id=sid,user_id=uid,provider="fpl",provider_player_id=pid,role_lens=role,note=str(payload.get("note",""))[:2000] or None,created_at=now,updated_at=now))
        return jsonify(ok=True,id=sid)

    @app.route("/api/tactics/scenarios",methods=["GET","POST"])
    @require_user
    def scenarios():
        identity=request.touchline_user
        if not identity:return jsonify(error="Sign in to save scenarios"),401
        uid=identity["user_id"]
        with engine.begin() as conn:
            if request.method=="GET":return jsonify(data=[dict(r) for r in conn.execute(select(tactical_scenarios).where(tactical_scenarios.c.user_id==uid).order_by(tactical_scenarios.c.updated_at.desc()).limit(100)).mappings()])
            csrf(identity);payload=body();name=str(payload.get("name","Untitled plan")).strip()[:160];config=payload.get("configuration")
            if not isinstance(config,dict) or not name:abort(400)
            now=utcnow();sid=new_id();conn.execute(insert(tactical_scenarios).values(id=sid,user_id=uid,name=name,configuration=config,model_version="tactics-v2",created_at=now,updated_at=now))
        return jsonify(ok=True,id=sid),201

    @app.errorhandler(ProviderError)
    def provider_error(exc):return jsonify(error=str(exc),code=exc.code),exc.status
    @app.errorhandler(ValueError)
    def value_error(exc):return jsonify(error=str(exc)),400

    @app.get("/")
    def index():return send_from_directory(ROOT/"public","index.html")
    @app.get("/<path:path>")
    def static_file(path):
        candidate=(ROOT/"public"/path).resolve()
        if not candidate.is_relative_to((ROOT/"public").resolve()) or not candidate.is_file():abort(404)
        return send_from_directory(ROOT/"public",path)
    return app


app=create_app()
