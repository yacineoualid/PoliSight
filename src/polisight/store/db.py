"""SQLAlchemy models and session helpers (SQLite on one machine, PostgreSQL on a server)."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import DDL, ForeignKey, String, Text, create_engine, event, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

ROLES = ("administrator", "analyst", "reviewer", "decision_maker")
# One person on their own computer (docs/SPEC_PHASE3.md, section 5.1). Exists in personal mode only: on a
# server, an account that analyses never reviews.
EVALUATOR = "evaluator"
_HOLDS = {EVALUATOR: frozenset({EVALUATOR, "analyst", "reviewer", "administrator"})}


def holds(role: str, wanted: str) -> bool:
    """Whether an account of this role may do what `wanted` may do."""
    return wanted in _HOLDS.get(role, frozenset({role}))


def roles_of(role: str) -> list[str]:
    return sorted(_HOLDS.get(role, frozenset({role})))
SESSION_HOURS = 8
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    password: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Login(Base):
    """A browser session. Only the hash of its token is stored."""

    __tablename__ = "logins"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column()


class Study(Base):
    __tablename__ = "studies"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    pack_path: Mapped[str] = mapped_column(Text)
    pack_id: Mapped[str] = mapped_column(String(100))
    data_dir: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    study_id: Mapped[int] = mapped_column(ForeignKey("studies.id"))
    run_id: Mapped[str] = mapped_column(String(32), default="")   # identifier of the run registry
    directory: Mapped[str] = mapped_column(Text)
    vault: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued")   # queued running done failed
    summary: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))            # run | draft
    run_pk: Mapped[int] = mapped_column(ForeignKey("runs.id"))
    params: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    step: Mapped[str] = mapped_column(String(40), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class AuditEvent(Base):
    """Append-only: who, when, what, on which study and run. Never row-level content."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(default=now)
    actor: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(40))
    study_id: Mapped[int | None] = mapped_column(default=None)
    run_pk: Mapped[int | None] = mapped_column(default=None)
    detail: Mapped[str] = mapped_column(Text, default="{}")


class StudyDraft(Base):
    """A study being declared in the browser: declarations only, never a value of its files."""

    __tablename__ = "study_drafts"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(default=now)
    study_id: Mapped[int | None] = mapped_column(ForeignKey("studies.id"), default=None)   # once created


class Recommendation(Base):
    """A recommendation that is followed up. Its text never changes: what changes is in its history."""

    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    study_id: Mapped[int] = mapped_column(ForeignKey("studies.id"))
    run_pk: Mapped[int] = mapped_column(ForeignKey("runs.id"))
    draft_id: Mapped[str] = mapped_column(String(80), default="")   # empty when a person wrote it
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(5))
    rests_on: Mapped[str] = mapped_column(Text)                     # identifiers of findings (JSON list)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class RecommendationEvent(Base):
    """Append-only: owner, due date and status as they stood after each change, with its author."""

    __tablename__ = "recommendation_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    recommendation_id: Mapped[int] = mapped_column(ForeignKey("recommendations.id"))
    at: Mapped[datetime] = mapped_column(default=now)
    actor: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    owner: Mapped[str] = mapped_column(String(200), default="")
    due: Mapped[str] = mapped_column(String(10), default="")        # ISO date
    note: Mapped[str] = mapped_column(Text, default="")


class Protocol(Base):
    """A sealed protocol of a study that was planned before its data. An amendment is another row."""

    __tablename__ = "protocols"
    id: Mapped[int] = mapped_column(primary_key=True)
    draft_id: Mapped[int] = mapped_column()                 # of a study draft; kept if the draft is deleted
    number: Mapped[int] = mapped_column()
    hash: Mapped[str] = mapped_column(String(64))
    sealed: Mapped[str] = mapped_column(Text)               # content and seal (JSON)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Received(Base):
    """A study opened from a review file: where it comes from. It holds released results, and no data."""

    __tablename__ = "received_studies"
    id: Mapped[int] = mapped_column(primary_key=True)
    study_id: Mapped[int] = mapped_column(ForeignKey("studies.id"))
    run_pk: Mapped[int] = mapped_column(ForeignKey("runs.id"))
    request: Mapped[str] = mapped_column(String(64))        # hash of the list of parts of the file
    thread: Mapped[str] = mapped_column(String(64))         # the same for every round of one analysis
    round: Mapped[int] = mapped_column()
    sender: Mapped[str] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Colleague(Base):
    """The key of a computer whose answer was recorded, after its code was compared with its owner."""

    __tablename__ = "colleagues"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(64))
    run_pk: Mapped[int] = mapped_column(ForeignKey("runs.id"))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


def _append_only(table: type[Base], what: str) -> None:
    """The rows of a table cannot be rewritten through the application's own connection."""
    name = table.__tablename__
    for operation in ("UPDATE", "DELETE"):
        event.listen(table.__table__, "after_create", DDL(
            f"CREATE TRIGGER {name}_no_{operation.lower()} BEFORE {operation} ON {name} "
            f"BEGIN SELECT RAISE(ABORT, '{what} is append-only'); END"
        ).execute_if(dialect="sqlite"))
    event.listen(table.__table__, "after_create", DDL(
        f"CREATE FUNCTION {name}_append_only() RETURNS trigger AS $$ BEGIN "
        f"RAISE EXCEPTION '{what} is append-only'; END $$ LANGUAGE plpgsql; "
        f"CREATE TRIGGER {name}_guard BEFORE UPDATE OR DELETE ON {name} "
        f"FOR EACH ROW EXECUTE FUNCTION {name}_append_only()").execute_if(dialect="postgresql"))


_append_only(AuditEvent, "the audit log")
_append_only(Recommendation, "the list of recommendations")
_append_only(RecommendationEvent, "the history of recommendations")
_append_only(Protocol, "the list of protocols")
_append_only(Received, "the list of received studies")
_append_only(Colleague, "the list of colleagues")


# Version of the tables. A change of a table adds an entry to MIGRATIONS (the SQL statements
# that bring version N-1 to version N) and raises SCHEMA_VERSION.
SCHEMA_VERSION = 5
SCHEMA_KEY = "schema_version"
# Version 2 adds the two tables of recommendations, version 3 the drafts of studies, version 4 the protocols,
# version 5 the studies received for review and the keys of colleagues.
# New tables are created when the database is opened, before these statements: a step that only adds tables
# has none.
MIGRATIONS: dict[int, list[str]] = {2: [], 3: [], 4: [], 5: []}


class SchemaError(RuntimeError):
    """The database cannot be used by this version of the code."""


class Database:
    def __init__(self, url: str) -> None:
        connect = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(url, connect_args=connect)
        Base.metadata.create_all(self.engine)
        self._factory = sessionmaker(self.engine, expire_on_commit=False)
        self._migrate()

    def _migrate(self) -> None:
        """Bring the tables to `SCHEMA_VERSION`, one step at a time, or refuse to start.

        A database written by a newer PoliSight is never opened: an older code would not
        know what its tables mean.
        """
        with self.session() as session:
            row = session.get(Setting, SCHEMA_KEY)
            stored = int(row.value) if row else None
            if stored is None:
                session.add(Setting(key=SCHEMA_KEY, value=str(SCHEMA_VERSION)))
                return
            if stored > SCHEMA_VERSION:
                raise SchemaError(f"this database has schema {stored}; this PoliSight knows schema "
                                  f"{SCHEMA_VERSION}. Install the version that wrote it, or a newer one")
            for version in range(stored + 1, SCHEMA_VERSION + 1):
                for statement in MIGRATIONS[version]:
                    session.execute(text(statement))
            assert row is not None
            row.value = str(SCHEMA_VERSION)

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._factory() as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    def audit(self, actor: str, role: str, action: str, *, study_id: int | None = None,
              run_pk: int | None = None, **detail: Any) -> None:
        with self.session() as session:
            session.add(AuditEvent(actor=actor, role=role, action=action, study_id=study_id,
                                   run_pk=run_pk, detail=json.dumps(detail, sort_keys=True, default=str)))


# ---- passwords and sessions ---------------------------------------------------------


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt),
                                   **_SCRYPT)
    except (ValueError, TypeError):
        return False
    return secrets.compare_digest(candidate.hex(), digest)


def check_password_rules(password: str) -> None:
    if len(password) < 12:
        raise ValueError("a password has at least 12 characters")


def create_user(db: Database, username: str, role: str, password: str, *, personal: bool = False) -> User:
    allowed = (*ROLES, EVALUATOR) if personal else ROLES
    if role not in allowed:
        raise ValueError(f"role must be one of {allowed}")
    username = username.strip()
    if not username or len(username) > 64 or not username.replace("-", "").replace("_", "") \
            .replace(".", "").isalnum():
        raise ValueError("a user name is made of letters, digits, dots, hyphens and underscores")
    check_password_rules(password)
    with db.session() as session:
        if session.scalar(select(User).where(User.username == username)):
            raise ValueError(f"user `{username}` exists")
        user = User(username=username, role=role, password=hash_password(password))
        session.add(user)
    return user


def first_start(db: Database) -> bool:
    """Whether nobody has an account yet."""
    with db.session() as session:
        return session.scalar(select(User).limit(1)) is None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()


def open_login(db: Database, user: User) -> str:
    token = secrets.token_urlsafe(32)
    with db.session() as session:
        session.add(Login(token_hash=_token_hash(token), user_id=user.id,
                          expires_at=now() + timedelta(hours=SESSION_HOURS)))
    return token


def user_of_token(db: Database, token: str | None) -> User | None:
    if not token:
        return None
    with db.session() as session:
        login = session.get(Login, _token_hash(token))
        if login is None or login.expires_at < now():
            return None
        user = session.get(User, login.user_id)
        return user if user is not None and user.active else None


def close_login(db: Database, token: str | None) -> None:
    if token:
        with db.session() as session:
            login = session.get(Login, _token_hash(token))
            if login is not None:
                session.delete(login)


def close_logins_of(db: Database, user_id: int) -> None:
    with db.session() as session:
        for login in session.scalars(select(Login).where(Login.user_id == user_id)):
            session.delete(login)
