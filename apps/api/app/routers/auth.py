"""登录接口：微信小程序、邮箱注册/登录、刷新和退出。

令牌策略：
- access token：JWT，默认 30 分钟；
- refresh token：随机字符串，数据库只存哈希，默认 30 天；
- 刷新时轮换 refresh token，旧 token 立即撤销。
"""

from __future__ import annotations

import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..auth_service import (
    authenticate_email,
    find_household,
    get_or_create_wechat_user,
    issue_tokens,
    register_email_user,
    revoke_refresh_token,
    rotate_refresh_token,
)
from ..config import settings
from ..db import get_db
from ..models import AppUser
from ..schemas import (
    AuthHouseholdOut,
    AuthResponse,
    LoginIn,
    LogoutIn,
    RefreshIn,
    RegisterIn,
    UserOut,
    WechatLoginIn,
)
from ..security import decode_access_token

router = APIRouter(prefix="/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    """取客户端 User-Agent 和 IP，写入登录会话。"""
    user_agent = request.headers.get("user-agent")
    ip = request.client.host if request.client else None
    return user_agent, ip


def _auth_response(db: Session, user: AppUser, tokens: dict) -> AuthResponse:
    """组装登录返回：token + 用户 + 家庭摘要。"""
    household = find_household(db, user)
    return AuthResponse(
        **tokens,
        user=UserOut.model_validate(user),
        household=(
            AuthHouseholdOut(
                id=household.id,
                name=household.name,
                invite_code=household.invite_code,
            )
            if household
            else None
        ),
    )


def exchange_wechat_code(code: str) -> dict:
    """调用微信 code2Session，返回 openid/unionid。

    单独抽成函数，测试时可以 monkeypatch，不需要真实 AppID。
    """
    if not settings.wechat_appid or not settings.wechat_secret:
        raise HTTPException(status_code=503, detail="微信登录未配置 WECHAT_APPID/SECRET")
    try:
        response = httpx.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": settings.wechat_appid,
                "secret": settings.wechat_secret,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="微信登录服务暂时不可用") from exc

    if data.get("errcode"):
        raise HTTPException(
            status_code=400,
            detail=data.get("errmsg") or "微信登录失败",
        )
    if not data.get("openid"):
        raise HTTPException(status_code=502, detail="微信登录返回缺少 openid")
    return data


@router.post("/register", response_model=AuthResponse)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    """邮箱注册：创建用户、默认家庭，并直接返回登录 token。"""
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="邮箱格式不正确")
    try:
        user = register_email_user(db, email, payload.password, payload.nickname)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    user_agent, ip = _client_meta(request)
    tokens = issue_tokens(db, user, user_agent=user_agent, ip=ip)
    return _auth_response(db, user, tokens)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    """邮箱密码登录。"""
    user = authenticate_email(db, payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    if user.status != "active":
        raise HTTPException(status_code=403, detail="账号已被停用")

    user_agent, ip = _client_meta(request)
    tokens = issue_tokens(db, user, user_agent=user_agent, ip=ip)
    return _auth_response(db, user, tokens)


@router.post("/refresh", response_model=AuthResponse)
def refresh(payload: RefreshIn, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    """刷新 token；成功后会撤销旧 refresh token 并返回新的一对。"""
    user_agent, ip = _client_meta(request)
    tokens = rotate_refresh_token(
        db,
        payload.refresh_token,
        user_agent=user_agent,
        ip=ip,
    )
    if tokens is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    user_id = decode_access_token(tokens["access_token"])
    user = db.get(AppUser, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return _auth_response(db, user, tokens)


@router.post("/logout")
def logout(payload: LogoutIn, db: Session = Depends(get_db)) -> dict:
    """退出登录：撤销 refresh token。access token 仍会在短有效期内自然过期。"""
    revoke_refresh_token(db, payload.refresh_token)
    return {"ok": True}


@router.post("/wechat/mp", response_model=AuthResponse)
def wechat_mp_login(
    payload: WechatLoginIn,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """微信小程序登录：code 换 openid，找不到用户就自动注册。"""
    data = exchange_wechat_code(payload.code)
    user = get_or_create_wechat_user(
        db,
        openid=data["openid"],
        unionid=data.get("unionid"),
    )
    if user.status != "active":
        raise HTTPException(status_code=403, detail="账号已被停用")

    user_agent, ip = _client_meta(request)
    tokens = issue_tokens(db, user, user_agent=user_agent, ip=ip)
    return _auth_response(db, user, tokens)
