"""数据库连接与会话管理。

本地默认 SQLite，生产环境通过 ``DATABASE_URL`` 切换到 PostgreSQL。
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    """所有 SQLAlchemy 模型的声明式基类。"""


def _engine_kwargs() -> dict:
    """根据数据库类型返回连接参数：SQLite 需要关闭线程检查，PG 需要连接探活。"""
    if settings.database_url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_pre_ping": True}


engine = create_engine(settings.database_url, **_engine_kwargs())
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    """创建数据库目录并建表；重复执行不会删除已有数据。"""
    if settings.database_url.startswith("sqlite"):
        # 确保本地 SQLite 文件的父目录存在。
        raw = settings.database_url.removeprefix("sqlite:///")
        if raw and raw != ":memory:":
            Path(raw).parent.mkdir(parents=True, exist_ok=True)
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求创建一个数据库会话，请求结束后自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
