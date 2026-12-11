"""登录领域服务：建家庭、签发/轮换 token、邮箱和微信用户。

这里不直接处理 HTTP，路由层负责把异常翻译成状态码。
"""

from __future__ import annotations

import secrets
import string
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import (
    AppUser,
    AuthSession,
    Household,
    HouseholdMember,
    Location,
    UserIdentity,
)
from .security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_expires_at,
    verify_password,
)

PRESET_LOCATIONS = [
    ("冷藏室", "fridge", 10),
    ("冷冻室", "freezer", 20),
    ("常温橱柜", "pantry", 30),
    ("调料架", "seasoning", 40),
    ("未指定", "unspecified", 999),
]


def _new_invite_code(db: Session) -> str:
    """生成 6 位唯一邀请码。"""
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(30):
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        exists = db.query(Household.id).filter(Household.invite_code == code).first()
        if not exists:
            return code
    raise RuntimeError("无法生成唯一邀请码")


def create_household_for_user(db: Session, user: AppUser, name: str = "我的家") -> Household:
    """为新用户创建默认家庭、位置和 owner 成员关系。"""
    household = Household(
        name=name,
        owner_user_id=user.id,
        invite_code=_new_invite_code(db),
    )
    db.add(household)
    db.flush()
    db.add(
        HouseholdMember(
            household_id=household.id,
            user_id=user.id,
            role="owner",
        )
    )
    for loc_name, loc_type, sort_order in PRESET_LOCATIONS:
        db.add(
            Location(
                household_id=household.id,
                name=loc_name,
                type=loc_type,
                sort_order=sort_order,
                is_system=(loc_name == "未指定"),
            )
        )
    user.default_household_id = household.id
    db.flush()
    return household


def find_household(db: Session, user: AppUser) -> Household | None:
    """取用户默认家庭；没有默认值时回退到成员关系里的第一个家庭。"""
    household = None
    if user.default_household_id:
        household = db.get(Household, user.default_household_id)
    if household is None:
        member = (
            db.query(HouseholdMember)
            .filter(HouseholdMember.user_id == user.id, HouseholdMember.status == "active")
            .first()
        )
        if member:
            household = db.get(Household, member.household_id)
    return household


def issue_tokens(
    db: Session,
    user: AppUser,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
    commit: bool = True,
) -> dict:
    """签发 access + refresh token，并把 refresh 哈希写入会话表。"""
    access_token = create_access_token(user.id)
    raw_refresh, refresh_hash = generate_refresh_token()
    now = datetime.now(timezone.utc)
    db.add(
        AuthSession(
            user_id=user.id,
            refresh_token_hash=refresh_hash,
            expires_at=refresh_expires_at(),
            user_agent=(user_agent or "")[:255] or None,
            ip=(ip or "")[:64] or None,
            last_used_at=now,
        )
    )
    user.last_login_at = now
    if commit:
        db.commit()
    else:
        db.flush()
    from .config import settings

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_minutes * 60,
    }


def rotate_refresh_token(
    db: Session,
    raw_refresh: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> dict | None:
    """用 refresh token 换新 token；旧会话立即撤销（轮换）。"""
    token_hash = hash_refresh_token(raw_refresh)
    session = (
        db.query(AuthSession)
        .filter(AuthSession.refresh_token_hash == token_hash)
        .first()
    )
    if session is None:
        return None
    now = datetime.now(timezone.utc)
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if session.revoked_at is not None or expires <= now:
        return None
    user = db.get(AppUser, session.user_id)
    if user is None or user.status != "active":
        return None

    session.revoked_at = now
    session.last_used_at = now
    tokens = issue_tokens(db, user, user_agent=user_agent, ip=ip, commit=False)
    db.commit()
    return tokens


def revoke_refresh_token(db: Session, raw_refresh: str) -> bool:
    """退出登录：撤销对应 refresh 会话。"""
    token_hash = hash_refresh_token(raw_refresh)
    session = (
        db.query(AuthSession)
        .filter(AuthSession.refresh_token_hash == token_hash)
        .first()
    )
    if session is None or session.revoked_at is not None:
        return False
    session.revoked_at = datetime.now(timezone.utc)
    session.last_used_at = session.revoked_at
    db.commit()
    return True


def register_email_user(
    db: Session,
    email: str,
    password: str,
    nickname: str | None = None,
) -> AppUser:
    """注册邮箱用户；邮箱已存在时抛 ValueError。"""
    normalized = email.strip().lower()
    exists = (
        db.query(AppUser.id)
        .filter(AppUser.email == normalized)
        .first()
        or db.query(UserIdentity.id)
        .filter(
            UserIdentity.provider == "email",
            UserIdentity.external_id == normalized,
        )
        .first()
    )
    if exists:
        raise ValueError("邮箱已注册")

    user = AppUser(
        nickname=(nickname or normalized.split("@")[0])[:64],
        email=normalized,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()
    db.add(
        UserIdentity(
            user_id=user.id,
            provider="email",
            external_id=normalized,
        )
    )
    create_household_for_user(db, user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_email(db: Session, email: str, password: str) -> AppUser | None:
    """校验邮箱密码；失败返回 None，成功更新最近登录时间。"""
    normalized = email.strip().lower()
    user = db.query(AppUser).filter(AppUser.email == normalized).first()
    if user is None or not verify_password(user.password_hash, password):
        return None
    identity = (
        db.query(UserIdentity)
        .filter(
            UserIdentity.user_id == user.id,
            UserIdentity.provider == "email",
            UserIdentity.external_id == normalized,
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if identity:
        identity.last_login_at = now
    user.last_login_at = now
    db.commit()
    return user


def get_or_create_wechat_user(
    db: Session,
    openid: str,
    unionid: str | None = None,
) -> AppUser:
    """按 openid 查微信用户；不存在则创建用户、身份和默认家庭。"""
    identity = (
        db.query(UserIdentity)
        .filter(
            UserIdentity.provider == "wechat_mp",
            UserIdentity.external_id == openid,
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if identity is not None:
        identity.last_login_at = now
        if unionid and not identity.union_id:
            identity.union_id = unionid
        user = db.get(AppUser, identity.user_id)
        if user is None:
            raise RuntimeError("身份对应的用户不存在")
        return user

    user = AppUser(nickname="微信用户")
    db.add(user)
    db.flush()
    db.add(
        UserIdentity(
            user_id=user.id,
            provider="wechat_mp",
            external_id=openid,
            union_id=unionid,
            last_login_at=now,
        )
    )
    create_household_for_user(db, user)
    db.commit()
    db.refresh(user)
    return user
