"""密码哈希、JWT 和 refresh token 工具。

- 密码：Argon2id，只存哈希；
- access token：短有效期 JWT，不落库；
- refresh token：随机字符串，只把 SHA-256 哈希存进数据库，支持轮换和撤销。
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerificationError, VerifyMismatchError

from .config import settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """生成 Argon2id 密码哈希。"""
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """校验密码；哈希为空或格式错误时返回 False。"""
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHash):
        return False


def create_access_token(user_id: str) -> str:
    """签发 access token，默认 30 分钟有效。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str | None:
    """解析 access token，返回用户 ID；无效/过期返回 None。"""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    subject = payload.get("sub")
    return str(subject) if subject else None


def generate_refresh_token() -> tuple[str, str]:
    """生成 refresh token，返回（明文, SHA-256 哈希）。明文只返回给客户端。"""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    """计算 refresh token 的 SHA-256 哈希。"""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def refresh_expires_at() -> datetime:
    """返回 refresh token 的过期时间。"""
    return datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)
