"""功能开关读写。

优先级：``app_setting`` 表 > 环境变量默认值。
管理后台修改开关后写入表，API 下一次请求立即生效，不需要重启。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .config import settings
from .models import AppSetting

# 当前支持在管理后台修改的开关。
FLAG_KEYS = ("plaza_enabled", "plaza_ads_enabled", "ugc_submission_enabled")


def _default(key: str) -> bool:
    """从环境变量配置里取开关默认值。"""
    return bool(getattr(settings, key))


def _as_bool(value: str) -> bool:
    """把数据库里的字符串值转成布尔值。"""
    return value.strip().lower() in {"1", "true", "yes", "on"}


def ensure_default_settings(db: Session) -> None:
    """首次启动时把默认开关写入数据库；已有记录不覆盖。"""
    existing = {
        row.key
        for row in db.query(AppSetting).filter(AppSetting.key.in_(FLAG_KEYS)).all()
    }
    for key in FLAG_KEYS:
        if key in existing:
            continue
        db.add(
            AppSetting(
                key=key,
                value=str(_default(key)).lower(),
                updated_by="system",
            )
        )
    db.commit()


def get_flags(db: Session) -> dict[str, bool]:
    """读取全部功能开关；数据库没有的键回退到环境变量默认值。"""
    flags = {key: _default(key) for key in FLAG_KEYS}
    for row in db.query(AppSetting).filter(AppSetting.key.in_(FLAG_KEYS)).all():
        flags[row.key] = _as_bool(row.value)
    return flags


def set_flags(
    db: Session,
    values: dict[str, bool | None],
    updated_by: str = "admin",
) -> dict[str, bool]:
    """更新功能开关；值为 None 的键跳过。"""
    for key, value in values.items():
        if key not in FLAG_KEYS or value is None:
            continue
        row = db.get(AppSetting, key)
        if row is None:
            db.add(
                AppSetting(
                    key=key,
                    value=str(bool(value)).lower(),
                    updated_by=updated_by,
                )
            )
        else:
            row.value = str(bool(value)).lower()
            row.updated_by = updated_by
    db.commit()
    return get_flags(db)
