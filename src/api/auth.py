"""API-key gated local accounts. Identity always comes from a verified token."""

import hmac
import os
import time
from contextlib import closing
from secrets import token_urlsafe
from sqlite3 import IntegrityError, connect
from typing import Annotated, Literal
from uuid import uuid4

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, SecretStr

from src.tracevouch import storage

SECRET = os.getenv("JWT_SECRET") or token_urlsafe(48)
if len(SECRET.encode()) < 32:
    raise RuntimeError("Set JWT_SECRET to at least 32 random bytes or leave it unset")
bearer = HTTPBearer(auto_error=False)
DUMMY = bcrypt.hashpw(os.urandom(24), bcrypt.gensalt(rounds=12))


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr
    website: str = ""


class User(BaseModel):
    id: str
    email: str


def accounts():
    db = storage.get_connection(shared=True)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE COLLATE NOCASE,
      hashed_password BLOB NOT NULL,is_active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS sessions(
      id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS security_events(
      at INTEGER NOT NULL, event TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS attempts(
      ip TEXT, action TEXT, started INTEGER, hits INTEGER, PRIMARY KEY(ip,action));
    """)
    return db


def record_event(event):
    now = int(time.time())
    with closing(accounts()) as db, db:
        db.execute("DELETE FROM security_events WHERE at < ?", (now - 30 * 86400,))
        db.execute("INSERT INTO security_events VALUES(?,?)", (now, event))


def workload_db():
    # Validation must never create a workspace or a trace database.
    storage.DB.parent.mkdir(exist_ok=True, parents=True)
    db = connect(storage.DB.with_suffix(".limits"))
    db.execute("""CREATE TABLE IF NOT EXISTS attempts(
        ip TEXT, action TEXT, started INTEGER, hits INTEGER, PRIMARY KEY(ip,action))""")
    return db


def count_attempt(subject, action, limit):
    now = int(time.time())
    with (
        closing(workload_db() if action in ("reads", "writes") else accounts()) as db,
        db,
    ):
        db.execute("DELETE FROM attempts WHERE started<=?", (now - 60,))
        hits, start = db.execute(
            """INSERT INTO attempts VALUES(?,?,?,1) ON CONFLICT(ip,action)
               DO UPDATE SET hits=hits+1 RETURNING hits,started""",
            (subject, action, now),
        ).fetchone()
    headers = {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(max(0, limit - hits)),
    }
    if hits > limit:
        raise HTTPException(
            429,
            "Try again later",
            headers={**headers, "Retry-After": str(start + 60 - now)},
        )
    return headers


def throttle(request: Request, response: Response):
    limit = 10 if request.scope["endpoint"] is login else 5
    ip = request.client.host if request.client else "local"
    response.headers.update(count_attempt(ip, request.scope["path"], limit))


def issue(db, uid):
    now = int(time.time())
    sid = uuid4().hex
    db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (sid, uid, now + 3600))
    token = jwt.encode(
        {"sub": uid, "iat": now, "exp": now + 3600, "jti": sid},
        SECRET,
        algorithm="HS256",
    )
    return {"access_token": token, "token_type": bearer.model.scheme}


def registration_password(password: SecretStr) -> bytes:
    raw = password.get_secret_value()
    if len(raw) < 8 or len(raw.encode()) > 72 or any(c.isspace() for c in raw):
        raise HTTPException(
            422, "Use at least 8 characters, no whitespace and at most 72 UTF-8 bytes"
        )
    return raw.encode()


def register(data: Credentials):
    if data.website:
        raise HTTPException(422, "Invalid registration")
    hashed = bcrypt.hashpw(
        registration_password(data.password), bcrypt.gensalt(rounds=12)
    )
    uid = str(uuid4())
    with closing(accounts()) as db, db:
        try:
            db.execute(
                "INSERT INTO users(id,email,hashed_password) VALUES(?,?,?)",
                (uid, data.email.casefold(), hashed),
            )
        except IntegrityError:
            raise HTTPException(409, "Account unavailable") from None
        return issue(db, uid)


def login_bucket(email):
    return (
        "login:"
        + hmac.digest(SECRET.encode(), email.casefold().encode(), "sha256").hex()
    )


def login(data: Credentials):
    count_attempt(login_bucket(data.email), "email", 10)
    raw = data.password.get_secret_value().encode()
    with closing(accounts()) as db, db:
        row = db.execute(
            "SELECT id,hashed_password,is_active FROM users WHERE email=?",
            (data.email.casefold(),),
        ).fetchone()
        if (
            len(raw) > 72
            or not bcrypt.checkpw(raw, row[1] if row else DUMMY)
            or not row
            or not row[2]
        ):
            record_event("login_failed")
            raise HTTPException(401, "Invalid credentials")
        return issue(db, row[0])


def identity(
    request: Request,
    token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if "authorization" not in request.headers:
        return None
    if not token:
        raise HTTPException(401, "Invalid session")
    try:
        claims = jwt.decode(
            token.credentials,
            SECRET,
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid session") from None
    with closing(accounts()) as db:
        row = db.execute(
            """SELECT users.id,email FROM users JOIN sessions ON users.id=user_id
           WHERE users.id=? AND sessions.id=? AND is_active=1 AND expires>?""",
            (claims["sub"], claims["jti"], time.time()),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Invalid session")
    request.state.sid = claims["jti"]
    return User(id=row[0], email=row[1])


async def workspace(user: Annotated[User | None, Depends(identity)]):
    marker = storage.owner.set(user.id if user else None)
    try:
        yield
    finally:
        storage.owner.reset(marker)


def get_current_user(user: Annotated[User | None, Depends(identity)]) -> User:
    if user is None:
        raise HTTPException(401, "Login required")
    return user


def logout(request: Request, user: Annotated[User, Depends(get_current_user)]):
    with closing(accounts()) as db, db:
        db.execute(
            "DELETE FROM sessions WHERE id=? AND user_id=?",
            (request.state.sid, user.id),
        )


def workload(request: Request, user: Annotated[User | None, Depends(identity)]):
    path = request.url.path
    if path.startswith("/auth/") or path == "/dashboard":
        return
    group = "reads" if request.method == "GET" else "writes"
    limit = 600 if group == "reads" else 240
    ip = request.client.host if request.client else "local"
    count_attempt(ip, group, limit * 2)
    count_attempt("account:" + (user.id if user else "shared"), group, limit)


class Erasure(BaseModel):
    password: SecretStr
    confirm: Literal["DELETE"]


def erase_account(body: Erasure, user: Annotated[User, Depends(get_current_user)]):
    raw = body.password.get_secret_value().encode()
    with closing(accounts()) as db:
        row = db.execute(
            "SELECT hashed_password FROM users WHERE id=?", (user.id,)
        ).fetchone()
        if not row or len(raw) > 72 or not bcrypt.checkpw(raw, row[0]):
            record_event("erasure_denied")
            raise HTTPException(403, "Password confirmation failed")
        # Initialize even a never-used workspace. Keep the empty file so a
        # concurrent connection cannot be redirected to a different database.
        with closing(storage.get_connection()):
            pass
        db.execute(
            "ATTACH DATABASE ? AS personal", (str(storage.workspace_path(user.id)),)
        )
        with closing(workload_db()):
            pass
        db.execute(
            "ATTACH DATABASE ? AS counters", (str(storage.DB.with_suffix(".limits")),)
        )
        db.execute("PRAGMA secure_delete=ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM personal.traces")
            db.execute("DELETE FROM personal.scenarios")
            db.execute("DELETE FROM personal.usage_budgets")
            # A previously authorized in-flight request must not repopulate
            # a retired workspace. New accounts always receive fresh UUIDs.
            db.execute("""CREATE TRIGGER IF NOT EXISTS personal.closed_traces
                BEFORE INSERT ON traces BEGIN
                SELECT RAISE(ABORT, 'Workspace retired'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS personal.closed_scenarios
                BEFORE INSERT ON scenarios BEGIN
                SELECT RAISE(ABORT, 'Workspace retired'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS personal.closed_usage_budgets
                BEFORE INSERT ON usage_budgets BEGIN
                SELECT RAISE(ABORT, 'Workspace retired'); END""")
            db.execute("DELETE FROM sessions WHERE user_id=?", (user.id,))
            db.execute(
                "DELETE FROM counters.attempts WHERE ip=?", ("account:" + user.id,)
            )
            db.execute("DELETE FROM attempts WHERE ip=?", (login_bucket(user.email),))
            db.execute("DELETE FROM users WHERE id=?", (user.id,))
            db.execute(
                "INSERT INTO security_events VALUES(?,?)",
                (int(time.time()), "account_deleted"),
            )
