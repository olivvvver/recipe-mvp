"""FastAPI 应用入口。

负责：
1. 启动时建表并按需导入 seed；
2. 注册 CORS、健康检查、配置接口和业务路由。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, get_db, init_db
from .flags import ensure_default_settings, get_flags
from .models import Recipe
from .routers import admin, auth, feed, households, ingredients, inventory, recipes
from .schemas import ConfigOut, HealthOut
from .seed import seed_if_empty

ADMIN_DIR = Path(__file__).resolve().parent / "admin"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时建表，数据库为空时自动导入种子数据。"""
    init_db()
    if settings.auto_seed:
        seed_if_empty()
    with SessionLocal() as db:
        ensure_default_settings(db)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="家庭食材库存 + 菜单广场 MVP",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix=settings.api_prefix)
router.include_router(auth.router)
router.include_router(feed.router)
router.include_router(recipes.router)
router.include_router(ingredients.router)
router.include_router(inventory.router)
router.include_router(households.router)
router.include_router(admin.router)


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)) -> HealthOut:
    """健康检查：执行一次简单查询，确认 API 和数据库都可用。"""
    db.execute(text("SELECT 1"))
    db_name = settings.database_url.split(":", 1)[0]
    return HealthOut(status="ok", app=settings.app_name, database=db_name)


@router.get("/config", response_model=ConfigOut)
def config(db: Session = Depends(get_db)) -> ConfigOut:
    """客户端配置：返回数据库里的功能开关和当前菜谱数量。"""
    flags = get_flags(db)
    return ConfigOut(
        plaza_enabled=flags["plaza_enabled"],
        plaza_ads_enabled=flags["plaza_ads_enabled"],
        ugc_submission_enabled=flags["ugc_submission_enabled"],
        recipe_count=db.query(func.count(Recipe.id)).scalar() or 0,
    )


app.include_router(router)

# 管理后台静态页面：/admin/，页面内通过 /api/v1/admin/* 调接口。
app.mount("/admin", StaticFiles(directory=ADMIN_DIR, html=True), name="admin")


@app.get("/")
def root() -> dict:
    """根路径：返回应用名、文档地址和 API 前缀，方便快速确认服务已启动。"""
    return {"app": settings.app_name, "docs": "/docs", "api": settings.api_prefix}
