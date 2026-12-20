"""A private workspace with one owner, initialized once using the deployment secret."""

import hashlib
import os
import secrets
from getpass import getpass
from pathlib import Path
from threading import BoundedSemaphore

from db import LoginSession, Session, User, now
from dotenv import dotenv_values
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

PRODUCTION = os.getenv("APP_ENV") == "production"
SETUP_CODE = os.getenv("APP_TOKEN")
if SETUP_CODE is None and not PRODUCTION:
    SETUP_CODE = dotenv_values(
        Path(__file__).resolve().parents[1] / ".env", interpolate=False
    ).get("APP_TOKEN")
if len(SETUP_CODE or "") < 24:
    raise RuntimeError("Configure APP_TOKEN in .env with python init_env.py")

OWNER = 1
COOKIE = "mb_session" if PRODUCTION else "mb_dev_session"
TTL = 12 * 60 * 60
_hash_slots = BoundedSemaphore(2)
router = APIRouter(prefix="/api/auth")


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_\-\u4e00-\u9fff]{2,32}$")
    password: SecretStr = Field(min_length=12, max_length=128)


class Setup(Credentials):
    setup_code: SecretStr = Field(min_length=1, max_length=256)


def password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    with _hash_slots:
        hashed = hashlib.scrypt(
            password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=64 << 20, dklen=32
        )
    return f"scrypt-v1${salt.hex()}${hashed.hex()}"


def token_hash(request):
    return hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()


def current(s, request):
    if not request.cookies.get(COOKIE):
        return None
    return s.execute(
        select(User.username, LoginSession.expires_at)
        .join(LoginSession)
        .where(
            LoginSession.token_hash == token_hash(request),
            LoginSession.expires_at > now(),
        )
    ).first()


def require_user(request: Request):
    with Session() as s:
        if not current(s, request):
            raise HTTPException(401, "请先登录")


def issue(s, request, response, user):
    raw = secrets.token_urlsafe(32)
    expiry = now() + TTL * 1000
    s.execute(
        delete(LoginSession).where(
            (LoginSession.expires_at <= now())
            | (LoginSession.token_hash == token_hash(request))
        )
    )
    s.add(
        LoginSession(
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            user_id=user.id,
            expires_at=expiry,
        )
    )
    response.set_cookie(
        COOKIE,
        raw,
        path="/api",
        max_age=TTL,
        httponly=True,
        secure=request.state.https,
        samesite="strict",
    )
    return {"username": user.username, "needs_setup": False, "expires_at": expiry}


@router.get("/session")
def session(request: Request):
    with Session() as s:
        found = current(s, request)
        if found:
            return {
                "username": found.username,
                "needs_setup": False,
                "expires_at": found.expires_at,
            }
        return {
            "username": None,
            "needs_setup": s.get(User, OWNER) is None,
            "expires_at": None,
        }


@router.post("/setup", status_code=201)
def setup(data: Setup, request: Request, response: Response):
    code = data.setup_code.get_secret_value()
    secret = data.password.get_secret_value()
    # A fixed primary key makes simultaneous first-run attempts mutually exclusive.
    try:
        with Session.begin() as s:
            if s.get(User, OWNER):
                raise HTTPException(409, "工作区已初始化，请直接登录")
            if not secrets.compare_digest(code.encode(), SETUP_CODE.encode()):
                raise HTTPException(403, "初始化口令不正确，请检查 APP_TOKEN")
            if not secret.strip() or secret == code or secret == data.username:
                raise HTTPException(
                    400, "请设置独立密码，不能使用空白、用户名或初始化口令"
                )
            user = User(
                id=OWNER, username=data.username, password_hash=password_hash(secret)
            )
            s.add(user)
            s.flush()
            return issue(s, request, response, user)
    except IntegrityError:
        raise HTTPException(409, "工作区已初始化，请直接登录") from None


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    with Session.begin() as s:
        user = s.get(User, OWNER, with_for_update=True)
        if not user:
            raise HTTPException(409, "请先初始化工作区")
        salt = bytes.fromhex(user.password_hash.split("$")[1])
        candidate = password_hash(data.password.get_secret_value(), salt)
        if (
            not secrets.compare_digest(candidate, user.password_hash)
            or data.username != user.username
        ):
            raise HTTPException(401, "用户名或密码不正确")
        return issue(s, request, response, user)


@router.post("/logout")
def logout(request: Request, response: Response):
    with Session.begin() as s:
        s.execute(
            delete(LoginSession).where(LoginSession.token_hash == token_hash(request))
        )
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        secure=request.state.https,
        samesite="strict",
    )
    return {"ok": True}


def reset_password():
    """Only available in a trusted terminal on the host or in the backend container."""
    new = getpass("New password (12-128 characters): ")
    if not 12 <= len(new) <= 128 or not new.strip() or new == SETUP_CODE:
        raise SystemExit("Choose an independent password of 12-128 characters.")
    if new != getpass("Confirm new password: "):
        raise SystemExit("Passwords do not match.")
    with Session.begin() as s:
        user = s.get(User, OWNER, with_for_update=True)
        if not user:
            raise SystemExit("Finish setup in the browser first.")
        if new == user.username:
            raise SystemExit("Choose a password different from the username.")
        user.password_hash = password_hash(new)
        s.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    print(f"Password updated for {user.username}. All sessions revoked.")


if __name__ == "__main__":
    reset_password()
