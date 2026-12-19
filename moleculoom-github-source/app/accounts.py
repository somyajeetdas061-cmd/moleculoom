from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import ssl
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

import httpx
import pymysql
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from pymysql.cursors import DictCursor

router = APIRouter()
COOKIE_NAME = "webdev_app_session"
STATE_COOKIE = "moleculoom_oauth_nonce"
MAX_WORKSPACE_BYTES = 400_000


def database_connection():
    dsn = os.getenv("DATABASE_URL", "")
    parsed = urlsplit(dsn)
    if parsed.scheme not in {"mysql", "mysql+pymysql"} or not parsed.hostname:
        raise HTTPException(status_code=503, detail="Account storage is not configured.")
    query = parse_qs(parsed.query)
    ssl_value = (query.get("ssl", ["false"])[0] or "").lower()
    use_tls = ssl_value not in {"", "0", "false", "off", "disable"}
    try:
        return pymysql.connect(
            host=parsed.hostname,
            port=parsed.port or 3306,
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            database=unquote(parsed.path.lstrip("/")),
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=True,
            connect_timeout=8,
            read_timeout=15,
            write_timeout=15,
            ssl=ssl.create_default_context() if use_tls else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Account storage is temporarily unavailable.") from exc


def _project_id() -> str:
    value = os.getenv("MANUS_PROJECT_ID", "")
    if not value:
        raise HTTPException(status_code=503, detail="Sign-in is not configured.")
    return value


def _jwt_secret() -> bytes:
    value = os.getenv("MANUS_JWT_SECRET", "")
    if not value:
        raise HTTPException(status_code=503, detail="Sign-in is not configured.")
    return value.encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_session_token(open_id: str, name: str) -> str:
    now = int(time.time())
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64(json.dumps({
        "appId": _project_id(), "openId": open_id, "sub": open_id,
        "name": name, "iat": now, "exp": now + 30 * 24 * 60 * 60,
    }, separators=(",", ":")).encode("utf-8"))
    unsigned = f"{header}.{payload}"
    signature = _b64(hmac.new(_jwt_secret(), unsigned.encode("ascii"), hashlib.sha256).digest())
    return f"{unsigned}.{signature}"


def validate_session_token(token: str) -> dict[str, Any]:
    try:
        header, payload, signature = token.split(".")
        signing_input = f"{header}.{payload}"
        expected = _b64(hmac.new(_jwt_secret(), signing_input.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, signature):
            raise ValueError("signature")
        header_data = json.loads(_unb64(header))
        claims = json.loads(_unb64(payload))
        if header_data.get("alg") != "HS256":
            raise ValueError("algorithm")
        open_id = claims.get("openId")
        if claims.get("appId") != _project_id() or not isinstance(open_id, str) or not 1 <= len(open_id) <= 191:
            raise ValueError("project or identity")
        if int(claims.get("exp", 0)) <= int(time.time()):
            raise ValueError("expired")
        return claims
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Please sign in to continue.") from exc


def _user_row(open_id: str) -> dict[str, Any] | None:
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT open_id, display_name, login_provider FROM mm_users WHERE open_id=%s", (open_id,))
            return cursor.fetchone()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Account storage is temporarily unavailable.") from exc
    finally:
        connection.close()


def _upsert_user(open_id: str, name: str, provider: str = "manus") -> None:
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO mm_users (open_id, display_name, login_provider) VALUES (%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE display_name=VALUES(display_name), login_provider=VALUES(login_provider)",
                (open_id, name[:255] or "Learner", provider[:32] or "manus"),
            )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Account storage is temporarily unavailable.") from exc
    finally:
        connection.close()


async def _platform_user_info(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    base = os.getenv("MANUS_OAUTH_API_URL", "").rstrip("/")
    if not base:
        raise HTTPException(status_code=503, detail="Sign-in is not configured.")
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.post(f"{base}/webdev.v1.WebDevAuthPublicService/{method}", json=payload)
        if response.is_error:
            raise HTTPException(status_code=401, detail="Your sign-in could not be verified. Please sign in again.")
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError("invalid response")
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The sign-in service is temporarily unavailable.") from exc


async def get_current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    claims = validate_session_token(token)
    open_id = claims["openId"]
    user = _user_row(open_id)
    if user:
        return {"openId": open_id, "name": user["display_name"], "loginProvider": user["login_provider"]}

    # Gateway-issued project sessions can arrive without traversing the app OAuth callback.
    info = await _platform_user_info("GetUserInfoWithJwt", {"jwtToken": token, "projectId": _project_id()})
    if info.get("openId") != open_id:
        raise HTTPException(status_code=401, detail="Your sign-in could not be verified. Please sign in again.")
    _upsert_user(open_id, str(info.get("name") or claims.get("name") or "Learner"), "manus")
    user = _user_row(open_id)
    if not user:
        raise HTTPException(status_code=503, detail="Account storage is temporarily unavailable.")
    return {"openId": open_id, "name": user["display_name"], "loginProvider": user["login_provider"]}


def _same_origin(value: str | None) -> str:
    if not value:
        raise HTTPException(status_code=400, detail="Open the sign-in page from the Moleculoom website.")
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in {"https", "http"} or not parts.netloc or parts.username or parts.password or parts.path or parts.query or parts.fragment:
        raise HTTPException(status_code=400, detail="The sign-in origin is invalid.")
    if scheme != "https" and parts.hostname not in {"localhost", "127.0.0.1"}:
        raise HTTPException(status_code=400, detail="Sign-in requires a secure website connection.")
    return f"{scheme}://{parts.netloc}"


def _origin_identity(value: str) -> tuple[str, str, int | None]:
    parts = urlsplit(value)
    try:
        port = parts.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="The sign-in origin is invalid.") from exc
    if port == (443 if parts.scheme == "https" else 80):
        port = None
    return parts.scheme.lower(), (parts.hostname or "").lower(), port


def _request_public_origin(request: Request) -> str:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    original_host = request.headers.get("x-original-host")
    forwarded_host = request.headers.get("x-forwarded-host")
    if original_host is not None:
        host = original_host.strip()
        if not host or "," in host:
            raise HTTPException(status_code=400, detail="The public sign-in host is invalid.")
        scheme = forwarded_proto or "https"
    elif forwarded_host is not None:
        host = forwarded_host.split(",", 1)[0].strip()
        if not host or not forwarded_proto:
            raise HTTPException(status_code=400, detail="The public sign-in origin is unavailable.")
        scheme = forwarded_proto
    else:
        host = request.headers.get("host", "").strip()
        scheme = forwarded_proto or request.url.scheme
    return _same_origin(f"{scheme}://{host}")


@router.post("/auth/start")
def start_login(request: Request, response: Response) -> dict[str, str]:
    origin = _same_origin(request.headers.get("origin"))
    if _origin_identity(origin) != _origin_identity(_request_public_origin(request)):
        raise HTTPException(status_code=400, detail="Start sign-in from the current Moleculoom website.")
    callback = f"{origin}/api/auth/callback"
    nonce = secrets.token_urlsafe(32)
    state = _b64(json.dumps({"redirectUri": callback, "nonce": nonce}, separators=(",", ":")).encode("utf-8"))
    secure = origin.startswith("https://")
    response.set_cookie(STATE_COOKIE, nonce, max_age=600, httponly=True, secure=secure,
                        samesite="none" if secure else "lax", path="/")
    portal = os.getenv("MANUS_OAUTH_PORTAL_URL", "").rstrip("/")
    if not portal:
        raise HTTPException(status_code=503, detail="Sign-in is not configured.")
    query = urlencode({"appId": _project_id(), "redirectUri": callback, "state": state,
                       "responseType": "code", "provider": "manus"})
    return {"redirectUrl": f"{portal}/app-auth?{query}"}


@router.get("/auth/callback")
async def finish_login(request: Request, code: str | None = None, state: str | None = None,
                       error: str | None = None) -> Response:
    origin = "/"
    response: Response
    try:
        if error or not code or not state:
            raise ValueError("authorization was not completed")
        state_payload = json.loads(_unb64(state))
        callback = str(state_payload.get("redirectUri", ""))
        parts = urlsplit(callback)
        if parts.path != "/api/auth/callback" or parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("callback path mismatch")
        origin = _same_origin(f"{parts.scheme}://{parts.netloc}")
        nonce = request.cookies.get(STATE_COOKIE, "")
        if not nonce or not hmac.compare_digest(nonce, str(state_payload.get("nonce", ""))):
            raise ValueError("state mismatch")
        exchange = await _platform_user_info("ExchangeToken", {
            "clientId": _project_id(), "grantType": "authorization_code", "code": code,
            "redirectUri": callback,
        })
        access_token = exchange.get("accessToken")
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("missing access token")
        info = await _platform_user_info("GetUserInfo", {"accessToken": access_token})
        open_id = info.get("openId")
        if not isinstance(open_id, str) or not open_id or len(open_id) > 191:
            raise ValueError("invalid identity")
        name = str(info.get("name") or "Learner")[:255]
        provider = str(info.get("loginProvider") or "manus")[:32]
        _upsert_user(open_id, name, provider)
        session = create_session_token(open_id, name)
        response = Response(status_code=303, headers={"Location": f"{origin}/"})
        secure = origin.startswith("https://")
        response.set_cookie(COOKIE_NAME, session, max_age=30 * 24 * 60 * 60, httponly=True,
                            secure=secure, samesite="none" if secure else "lax", path="/")
    except Exception:
        # Do not expose upstream errors, codes, JWTs, user details or SQL parameters.
        response = Response(status_code=303, headers={"Location": f"{origin}/?login=failed"})
    response.delete_cookie(STATE_COOKIE, path="/", httponly=True, secure=origin.startswith("https://"),
                           samesite="none" if origin.startswith("https://") else "lax")
    return response


@router.get("/auth/me")
async def auth_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"user": user}


@router.post("/auth/logout")
def logout() -> Response:
    response = Response(status_code=200, content='{"ok":true}', media_type="application/json")
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=True, samesite="none")
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=False, samesite="lax")
    return response


class WorkspaceState(BaseModel):
    chat: list[dict[str, Any]] = Field(default_factory=list, max_length=120)
    tasks: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    history: list[dict[str, Any]] = Field(default_factory=list, max_length=300)
    target: int = Field(default=2, ge=1, le=4)
    model: str = Field(default="gemini-3.5-flash-lite", max_length=80)


@router.get("/workspace/state")
def get_workspace(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT payload FROM mm_workspace WHERE open_id=%s", (user["openId"],))
            row = cursor.fetchone()
        return {"state": json.loads(row["payload"]) if row else None}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Study data is temporarily unavailable.") from exc
    finally:
        connection.close()


@router.put("/workspace/state")
def save_workspace(state: WorkspaceState, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    payload = json.dumps(state.model_dump(), ensure_ascii=False, separators=(",", ":"))
    if len(payload.encode("utf-8")) > MAX_WORKSPACE_BYTES:
        raise HTTPException(status_code=413, detail="Your saved workspace is too large. Remove older chat entries and retry.")
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO mm_workspace (open_id, payload) VALUES (%s,%s) "
                "ON DUPLICATE KEY UPDATE payload=VALUES(payload)", (user["openId"], payload),
            )
        return {"saved": True}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Study data could not be saved. Please retry.") from exc
    finally:
        connection.close()
