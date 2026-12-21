import os
import time
import uuid
from pathlib import Path

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def uid():
    return uuid.uuid4().hex


def primary():
    return Column(String(32), primary_key=True, default=uid)


def ref(table, nullable=False):
    return Column(String(32), ForeignKey(table + ".id"), index=True, nullable=nullable)


def stamp():
    # Store Unix epoch milliseconds as a 64-bit integer on both databases.
    return Column(BigInteger, default=now, nullable=False, index=True)


def now():
    return time.time_ns() // 1_000_000


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=False)
    username = Column(String(32), nullable=False, unique=True)
    password_hash = Column(String(180), nullable=False)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(BigInteger, nullable=False, index=True)


class Conversation(Base):
    __tablename__ = "conversations"
    id = primary()
    title = Column(String(80), nullable=False)
    updated = stamp()
    version = Column(Integer, default=0, nullable=False)


class Trace(Base):
    __tablename__ = "agent_traces"
    id = primary()
    conversation_id = ref("conversations")
    created = stamp()
    status = Column(String(16), default="running")
    route = Column(String(40))
    ms = Column(Integer)
    events = Column(JSON, default=list)


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    trace_id = ref("agent_traces")
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    sources = Column(JSON, default=list)


class Summary(Base):
    __tablename__ = "memory_summaries"
    conversation_id = Column(
        String(32), ForeignKey("conversations.id"), primary_key=True
    )
    content = Column(Text, nullable=False)


class Task(Base):
    __tablename__ = "agent_tasks"
    id = primary()
    trace_id = ref("agent_traces")
    agent = Column(String(40), index=True)
    status = Column(String(16))
    created = stamp()
    ms = Column(Integer)


class Artifact(Base):
    __tablename__ = "agent_artifacts"
    task_id = Column(String(32), ForeignKey("agent_tasks.id"), primary_key=True)
    result = Column(JSON)


class Call(Base):
    __tablename__ = "tool_calls"
    id = primary()
    trace_id = ref("agent_traces")
    name = Column(String(40))
    status = Column(String(16))
    ms = Column(Integer)


class Document(Base):
    __tablename__ = "documents"
    id = primary()
    name = Column(String(150))
    body = Column(Text, nullable=False)
    chunks = Column(Integer)
    created = stamp()


class Job(Base):
    __tablename__ = "async_tasks"
    id = primary()
    key_hash = Column(String(64), unique=True)
    kind = Column(String(32), default="chat")
    prompt = Column(Text)
    status = Column(String(16), index=True, default="queued")
    attempts = Column(Integer, default=0)
    created = stamp()
    due = stamp()
    trace_id = ref("agent_traces", True)
    error = Column(String(80))


class JobAttempt(Base):
    __tablename__ = "job_attempts"
    __table_args__ = (Index("ix_attempt_expiry", "outcome", "deadline"),)
    job_id = Column(String(32), ForeignKey("async_tasks.id"), primary_key=True)
    number = Column(Integer, primary_key=True, autoincrement=False)
    trace_id = Column(String(32), ForeignKey("agent_traces.id"), unique=True)
    started = Column(BigInteger, nullable=False)
    deadline = Column(BigInteger, nullable=False)
    finished = Column(BigInteger)
    outcome = Column(String(24), nullable=False)


class Setting(Base):
    __tablename__ = "settings"
    name = Column(String(64), primary_key=True)
    value = Column(String(64))


Path("data").mkdir(exist_ok=True)
engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///data/app.db"), pool_pre_ping=True
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def enable_fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")


Session = sessionmaker(engine, expire_on_commit=False)


def rows(model, limit=100, **filters):
    with Session() as s:
        order = getattr(model, "created", None)
        if order is None:
            order = model.updated
        return (
            s.query(model)
            .filter_by(**filters)
            .order_by(order.desc())
            .limit(limit)
            .all()
        )
