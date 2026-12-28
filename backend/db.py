"""VIRALMIND AI — database layer (SQLAlchemy 2.x + SQLite by default)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, event,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from .config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
    future=True,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record):
    try:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()
    except Exception:
        pass


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


def _j(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def _uj(s, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(120), default="")
    password_hash = Column(String(255), nullable=False)
    timezone = Column(String(64), default="Asia/Kolkata")
    created_at = Column(DateTime, default=utcnow)
    is_demo = Column(Boolean, default=False)

    # v3 profile / onboarding
    language = Column(String(16), default="hinglish")
    niche = Column(String(120), default="")
    brand_name = Column(String(120), default="")
    default_duration = Column(Integer, default=30)
    default_aspect = Column(String(16), default="9:16")
    caption_style = Column(String(64), default="bold_center")
    voice_pref = Column(String(64), default="natural")
    onboarding_done = Column(Boolean, default=False)
    theme = Column(String(16), default="dark")

    accounts = relationship("Account", back_populates="user", cascade="all, delete-orphan")


class Account(Base):
    """A connected social account (YouTube channel / IG account / FB page)."""
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    platform = Column(String(32), nullable=False)      # youtube | instagram | facebook
    external_id = Column(String(128), default="")
    handle = Column(String(128), default="")
    display_name = Column(String(255), default="")
    access_token = Column(Text, default="")
    refresh_token = Column(Text, default="")
    token_expiry = Column(DateTime, nullable=True)
    scopes = Column(Text, default="")
    status = Column(String(32), default="connected")    # connected | needs_reauth | error
    is_demo = Column(Boolean, default=False)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    meta_json = Column(Text, default="{}")

    user = relationship("User", back_populates="accounts")
    videos = relationship("Video", back_populates="account", cascade="all, delete-orphan")

    @property
    def meta(self):
        return _uj(self.meta_json, {})


class Video(Base):
    """A published video/post pulled from a platform (for analysis)."""
    __tablename__ = "videos"
    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    platform = Column(String(32), default="")
    external_id = Column(String(128), default="")
    title = Column(Text, default="")
    description = Column(Text, default="")
    url = Column(Text, default="")
    thumbnail = Column(Text, default="")
    published_at = Column(DateTime, nullable=True)
    duration_sec = Column(Float, default=0)
    is_demo = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)

    account = relationship("Account", back_populates="videos")
    snapshots = relationship("MetricSnapshot", back_populates="video", cascade="all, delete-orphan")


class MetricSnapshot(Base):
    """One point-in-time reading of a video's metrics."""
    __tablename__ = "metric_snapshots"
    id = Column(Integer, primary_key=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    captured_at = Column(DateTime, default=utcnow)
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    saves = Column(Integer, default=0)
    impressions = Column(Integer, default=0)
    reach = Column(Integer, default=0)
    watch_time_sec = Column(Float, default=0)
    avg_view_duration = Column(Float, default=0)
    completion_rate = Column(Float, default=0)   # 0..1 (avg view % when the platform reports it)
    retention_json = Column(Text, default="[]")   # [[0,1.0],[25,0.8],...] 0..1 fraction
    source = Column(String(32), default="api")    # api | demo
    is_demo = Column(Boolean, default=False)

    video = relationship("Video", back_populates="snapshots")

    @property
    def retention(self):
        return _uj(self.retention_json, [])


class FollowerSnapshot(Base):
    __tablename__ = "follower_snapshots"
    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    captured_at = Column(DateTime, default=utcnow)
    followers = Column(Integer, default=0)
    is_demo = Column(Boolean, default=False)


class ViralReport(Base):
    __tablename__ = "viral_reports"
    id = Column(Integer, primary_key=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow)
    overall_score = Column(Float, default=0)
    report_json = Column(Text, default="{}")   # evidence + hypotheses, see engines/viral.py
    is_demo = Column(Boolean, default=False)


class TrendItem(Base):
    __tablename__ = "trend_items"
    id = Column(Integer, primary_key=True)
    platform = Column(String(32), default="all")
    kind = Column(String(32), default="topic")   # topic | audio | format | challenge
    topic = Column(Text, default="")
    audio_title = Column(Text, default="")
    audio_artist = Column(Text, default="")
    license = Column(String(64), default="unknown")  # platform_licensed | royalty_free | copyrighted | unknown
    momentum = Column(Float, default=0)          # 0..100 heuristic score
    score = Column(Float, default=0)
    source = Column(String(64), default="")
    url = Column(Text, default="")
    notes = Column(Text, default="")
    is_demo = Column(Boolean, default=False)
    fetched_at = Column(DateTime, default=utcnow)


class ContentIdea(Base):
    __tablename__ = "content_ideas"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    topic = Column(Text, default="")
    target_audience = Column(Text, default="")
    reason = Column(Text, default="")
    trend_relevance = Column(Text, default="")
    viral_potential = Column(Float, default=0)   # 0..100
    duration_sec = Column(Integer, default=35)
    hook = Column(Text, default="")
    hook_variants_json = Column(Text, default="[]")
    script_json = Column(Text, default="[]")     # [{scene, text, visual, sfx, on_screen}]
    voiceover_notes = Column(Text, default="")
    music_json = Column(Text, default="{}")
    editing_instructions = Column(Text, default="")
    caption = Column(Text, default="")
    hashtags_json = Column(Text, default="[]")
    thumbnail_concept = Column(Text, default="")
    score = Column(Float, default=0)
    chosen = Column(Boolean, default=False)
    generated_by = Column(String(32), default="template")  # llm | template
    is_demo = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)


class Reel(Base):
    __tablename__ = "reels"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    idea_id = Column(Integer, ForeignKey("content_ideas.id"), nullable=True)
    title = Column(Text, default="")
    status = Column(String(32), default="draft")  # draft | rendering | ready | failed | approved | publishing | published | rejected
    video_path = Column(Text, default="")
    thumb_path = Column(Text, default="")
    duration_sec = Column(Float, default=0)
    aspect = Column(String(16), default="9:16")
    style = Column(String(64), default="faceless")   # talking_head | faceless | cinematic | educational | motivational | news | ai_visual | viral | custom
    voice_json = Column(Text, default="{}")
    caption = Column(Text, default="")
    hashtags_json = Column(Text, default="[]")
    music_json = Column(Text, default="{}")
    script_json = Column(Text, default="[]")
    platforms_json = Column(Text, default="[]")
    quality_json = Column(Text, default="{}")
    content_hash = Column(String(64), default="")   # hash of (video + caption + platforms) for approval binding
    render_log = Column(Text, default="")
    is_demo = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow)


class Approval(Base):
    __tablename__ = "approvals"
    id = Column(Integer, primary_key=True)
    reel_id = Column(Integer, ForeignKey("reels.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    decision = Column(String(32), default="pending")  # pending | approve | reject | regenerate | edit | schedule
    content_hash = Column(String(64), default="")     # must match the reel's hash to be valid
    platforms_json = Column(Text, default="[]")
    scheduled_for = Column(DateTime, nullable=True)
    note = Column(Text, default="")
    channel = Column(String(32), default="web")       # web | voice(blocked)
    created_at = Column(DateTime, default=utcnow)
    decided_at = Column(DateTime, nullable=True)


class PublishJob(Base):
    __tablename__ = "publish_jobs"
    id = Column(Integer, primary_key=True)
    reel_id = Column(Integer, ForeignKey("reels.id"), nullable=False, index=True)
    platform = Column(String(32), default="")
    status = Column(String(32), default="queued")   # queued | uploading | published | failed
    external_post_id = Column(Text, default="")
    external_url = Column(Text, default="")
    error = Column(Text, default="")
    attempts = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow)


class JobRun(Base):
    """One run of a scheduled/automated workflow (e.g. the 7 AM daily run)."""
    __tablename__ = "job_runs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    kind = Column(String(48), default="daily_workflow")
    status = Column(String(32), default="running")  # running | success | failed | partial
    stage = Column(String(64), default="")
    log = Column(Text, default="")
    error = Column(Text, default="")
    attempt = Column(Integer, default=1)
    started_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime, nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind = Column(String(48), default="info")   # reel_ready | error | report | info
    title = Column(Text, default="")
    body = Column(Text, default="")
    reel_id = Column(Integer, nullable=True)
    read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utcnow)


class VoiceLog(Base):
    __tablename__ = "voice_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    transcript = Column(Text, default="")
    intent = Column(String(64), default="")
    response = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    key = Column(String(64), nullable=False)
    value_json = Column(Text, default="{}")


class ViralDNA(Base):
    """Learned per-account pattern profile, updated after each published reel."""
    __tablename__ = "viral_dna"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    account_id = Column(Integer, nullable=True)
    profile_json = Column(Text, default="{}")
    updated_at = Column(DateTime, default=utcnow)


class RenderJob(Base):
    """A background render with stage-by-stage progress."""
    __tablename__ = "render_jobs"
    id = Column(Integer, primary_key=True)
    reel_id = Column(Integer, ForeignKey("reels.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(24), default="queued")   # queued | processing | completed | failed | cancelled
    progress = Column(Integer, default=0)           # 0..100
    stage = Column(String(80), default="queued")
    stages_json = Column(Text, default="[]")        # [{name, status}]
    error = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)
    finished_at = Column(DateTime, nullable=True)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(16), default="user")       # user | assistant
    text = Column(Text, default="")
    card_json = Column(Text, default="")            # optional embedded card (reel / trends / report)
    created_at = Column(DateTime, default=utcnow)


# v3: lightweight column migrations for existing SQLite DBs
def _ensure_columns() -> None:
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    wanted = {
        "users": {
            "language": "VARCHAR(16) DEFAULT 'hinglish'",
            "niche": "VARCHAR(120) DEFAULT ''",
            "brand_name": "VARCHAR(120) DEFAULT ''",
            "default_duration": "INTEGER DEFAULT 30",
            "default_aspect": "VARCHAR(16) DEFAULT '9:16'",
            "caption_style": "VARCHAR(64) DEFAULT 'bold_center'",
            "voice_pref": "VARCHAR(64) DEFAULT 'natural'",
            "onboarding_done": "BOOLEAN DEFAULT 0",
            "theme": "VARCHAR(16) DEFAULT 'dark'",
        },
        "reels": {
            "style": "VARCHAR(64) DEFAULT 'faceless'",
            "voice_json": "TEXT DEFAULT '{}'",
        },
    }
    for table, cols in wanted.items():
        try:
            existing = {c["name"] for c in insp.get_columns(table)}
        except Exception:
            continue
        for col, ddl in cols.items():
            if col not in existing:
                try:
                    with engine.begin() as conn:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
                except Exception:
                    pass


def init_db() -> None:
    Base.metadata.create_all(engine)
    _ensure_columns()


def get_session() -> Session:
    return SessionLocal()
