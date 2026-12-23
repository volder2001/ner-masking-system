from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from user_store import user_store

AUTH_USER = os.getenv("NER_AUTH_USER", "ner")
AUTH_PASSWORD = os.getenv("NER_AUTH_PASSWORD", "")
SECRET_KEY = os.getenv("NER_SECRET_KEY", "")
COOKIE_NAME = "ner_session"
COOKIE_SECURE = os.getenv("NER_COOKIE_SECURE", "true").lower() in {
    "1",
    "true",
    "yes",
    "on",
}
SESSION_SECONDS = 30 * 24 * 60 * 60
USERNAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁё0-9_.-]{3,64}$")

if AUTH_USER and AUTH_PASSWORD:
    user_store.ensure_admin(AUTH_USER, AUTH_PASSWORD)

router = APIRouter(prefix="/api/auth", tags=["auth"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str


class AdminUserCreate(BaseModel):
    username: str
    password: str
    role: str = "user"
    is_active: bool = True


class AdminUserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    password: str | None = None


def _signature(payload: str) -> str:
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_session(user_id: str) -> str:
    expires = int(time.time()) + SESSION_SECONDS
    raw = f"{user_id}:{expires}".encode("utf-8")
    payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{payload}.{_signature(payload)}"


def verify_session(token: Optional[str]) -> Optional[dict]:
    if not token or not SECRET_KEY:
        return None
    try:
        payload, signature = token.rsplit(".", 1)
    except ValueError:
        return None
    if not hmac.compare_digest(signature, _signature(payload)):
        return None
    try:
        padded = payload + "=" * (-len(payload) % 4)
        raw = base64.urlsafe_b64decode(padded).decode("utf-8")
        user_id, expires_raw = raw.rsplit(":", 1)
        expires = int(expires_raw)
    except (ValueError, UnicodeDecodeError):
        return None
    if expires < int(time.time()):
        return None
    user = user_store.get_by_id(user_id)
    if user is None or not user["is_active"]:
        return None
    return user


def current_user(request: Request) -> Optional[dict]:
    return verify_session(request.cookies.get(COOKIE_NAME))


def _require_admin(request: Request) -> dict:
    user = current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Требуется вход")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Только для администратора")
    return user


def _validate_credentials(username: str, password: str) -> str:
    username = username.strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(
            status_code=400,
            detail="Логин: 3–64 символа, буквы, цифры, точка, дефис или _",
        )
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Пароль должен быть не короче 6 символов")
    return username


def _set_cookie(response: Response, user: dict) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session(user["id"]),
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


@router.post("/login")
async def login(payload: LoginRequest, response: Response) -> dict:
    if not SECRET_KEY:
        raise HTTPException(status_code=503, detail="Авторизация NER не настроена")
    user = user_store.authenticate(payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    _set_cookie(response, user)
    return {"user": user}


@router.post("/register")
async def register(payload: RegisterRequest, response: Response) -> dict:
    if not SECRET_KEY:
        raise HTTPException(status_code=503, detail="Авторизация NER не настроена")
    username = _validate_credentials(payload.username, payload.password)
    try:
        user = user_store.create_user(username, payload.password, "user", True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    _set_cookie(response, user)
    return {"user": user}


@router.post("/logout")
async def logout(response: Response) -> dict:
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
    )
    return {"ok": True}


@router.get("/me")
async def me(request: Request) -> dict:
    user = current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Требуется вход")
    return {"user": user}


@admin_router.get("/users")
async def list_users(request: Request) -> list[dict]:
    _require_admin(request)
    return user_store.list_users()


@admin_router.post("/users")
async def create_user(payload: AdminUserCreate, request: Request) -> dict:
    _require_admin(request)
    username = _validate_credentials(payload.username, payload.password)
    try:
        return user_store.create_user(
            username,
            payload.password,
            payload.role,
            payload.is_active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@admin_router.patch("/users/{user_id}")
async def update_user(
    user_id: str, payload: AdminUserUpdate, request: Request
) -> dict:
    admin = _require_admin(request)
    target = user_store.get_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if payload.password:
        if len(payload.password) < 6:
            raise HTTPException(status_code=400, detail="Пароль должен быть не короче 6 символов")
    loses_admin = (
        target["role"] == "admin"
        and (payload.role == "user" or payload.is_active is False)
    )
    if loses_admin and user_store.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="Нельзя убрать последнего администратора")
    if target["id"] == admin["id"] and payload.is_active is False:
        raise HTTPException(status_code=400, detail="Нельзя заблокировать себя")
    try:
        return user_store.update_user(
            user_id,
            role=payload.role,
            is_active=payload.is_active,
            password=payload.password or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@admin_router.delete("/users/{user_id}")
async def delete_user(user_id: str, request: Request) -> dict:
    admin = _require_admin(request)
    target = user_store.get_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if target["id"] == admin["id"]:
        raise HTTPException(status_code=400, detail="Нельзя удалить себя")
    if target["role"] == "admin" and user_store.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="Нельзя удалить последнего администратора")
    user_store.delete_user(user_id)
    return {"deleted": True}


def install_auth(app) -> None:
    app.include_router(router)
    app.include_router(admin_router)

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        path = request.url.path
        public = (
            path == "/"
            or path.startswith("/static/")
            or path.startswith("/api/auth/")
            or path in {
                "/favicon.ico",
                "/favicon.svg",
                "/docs",
                "/redoc",
                "/openapi.json",
            }
        )
        protected = path == "/extract" or path.startswith("/api/")
        if protected and not public and not current_user(request):
            return JSONResponse(
                status_code=401,
                content={"detail": "Требуется вход"},
            )
        return await call_next(request)
