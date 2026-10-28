"""Persistent application schema and small repository helpers."""
import os
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, JSON, MetaData, String, Table, Text, UniqueConstraint, create_engine, event
from sqlalchemy.pool import NullPool, StaticPool


metadata = MetaData()

users = Table("users", metadata,
    Column("id", String(36), primary_key=True),
    Column("email", String(320), nullable=False, unique=True),
    Column("display_name", String(160), nullable=False),
    Column("avatar_url", Text),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("last_login_at", DateTime(timezone=True), nullable=False),
)

oauth_identities = Table("oauth_identities", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("provider", String(40), nullable=False),
    Column("provider_subject", String(255), nullable=False),
    Column("email_at_link", String(320), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("provider", "provider_subject", name="uq_oauth_provider_subject"),
    UniqueConstraint("user_id", "provider", name="uq_user_oauth_provider"),
)

auth_sessions = Table("auth_sessions", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("csrf_hash", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
    Column("ip_hash", String(64)),
    Column("user_agent_hash", String(64)),
)
Index("ix_auth_sessions_user", auth_sessions.c.user_id)
Index("ix_auth_sessions_expiry", auth_sessions.c.expires_at)

saved_players = Table("saved_players", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("provider", String(40), nullable=False),
    Column("provider_player_id", String(100), nullable=False),
    Column("role_lens", String(120), nullable=False),
    Column("note", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("user_id", "provider", "provider_player_id", "role_lens", name="uq_saved_player_role"),
)
Index("ix_saved_players_user", saved_players.c.user_id)

tactical_scenarios = Table("tactical_scenarios", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(160), nullable=False),
    Column("configuration", JSON, nullable=False),
    Column("model_version", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
Index("ix_tactical_scenarios_user_updated", tactical_scenarios.c.user_id, tactical_scenarios.c.updated_at)

audit_events = Table("audit_events", metadata,
    Column("id", String(36), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="SET NULL")),
    Column("action", String(100), nullable=False),
    Column("metadata_json", JSON, nullable=False),
    Column("ip_hash", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
Index("ix_audit_events_created", audit_events.c.created_at)
Index("ix_audit_events_user", audit_events.c.user_id)
Index("ix_audit_events_rate_limit", audit_events.c.action, audit_events.c.ip_hash, audit_events.c.created_at)


def utcnow():
    return datetime.now(timezone.utc)


def new_id():
    return str(uuid.uuid4())


def database_url():
    url=os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or os.getenv("NEON_DATABASE_URL")
    if url and url.startswith("postgres://"):
        url="postgresql+psycopg://"+url[len("postgres://"):]
    if url and url.startswith("postgresql://"):
        url="postgresql+psycopg://"+url[len("postgresql://"):]
    return url or "sqlite:///data/touchline.sqlite3"


def make_engine(url=None):
    url=url or database_url()
    options={"pool_pre_ping":True}
    if os.getenv("VERCEL"):options["poolclass"]=NullPool
    if url.startswith("sqlite"):
        options["connect_args"]={"check_same_thread":False}
        if url in ("sqlite:///:memory:","sqlite://"):
            options["poolclass"]=StaticPool
    else:
        # Supabase and other hosted PostgreSQL providers require TLS. Short
        # connection and statement timeouts keep serverless workers from
        # hanging when the database or network is unhealthy.
        options["connect_args"]={
            "connect_timeout":10,
            "sslmode":"require",
            "options":"-c statement_timeout=15000 -c idle_in_transaction_session_timeout=15000",
        }
        # Supabase's transaction pooler (PgBouncer) can hand consecutive
        # requests to different backend sessions. Psycopg's automatic named
        # prepared statements are therefore unsafe in serverless deployments
        # and can collide with names already present on a pooled connection.
        if "pooler.supabase.com" in url:
            options["connect_args"]["prepare_threshold"]=None
        if "poolclass" not in options:
            options.update(pool_size=5,max_overflow=5,pool_timeout=10,pool_recycle=300)
    engine=create_engine(url, **options)
    if url.startswith("sqlite"):
        @event.listens_for(engine,"connect")
        def enable_foreign_keys(connection, _):
            cursor=connection.cursor();cursor.execute("PRAGMA foreign_keys=ON");cursor.close()
    return engine


def initialize(engine):
    metadata.create_all(engine)
