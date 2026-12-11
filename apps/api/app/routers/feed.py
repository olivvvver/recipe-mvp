"""菜单广场接口。

广场不依赖库存：从官方公开菜谱中按质量/热度/新鲜度做加权随机，
并记录曝光日志，供后续计算点击率和收藏率。
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import recipe_card
from ..flags import get_flags
from ..models import FeedExposure, Recipe
from ..schemas import FeedResponse

router = APIRouter(prefix="/feed", tags=["feed"])


def _aware(dt: datetime | None) -> datetime:
    """把可能为空的/无时区的时间统一成带 UTC 时区的时间。"""
    if dt is None:
        return datetime.now(timezone.utc) - timedelta(days=365)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _weight(recipe: Recipe, now: datetime) -> float:
    """计算单道菜在广场里的抽样权重：收藏越多、越新、越精选，权重越高。"""
    age_days = max(0, (now - _aware(recipe.published_at)).days)
    recency = max(0.0, 1.0 - age_days / 60.0)
    favorite = min(recipe.favorite_count or 0, 120)
    featured = 3.0 if recipe.is_featured else 0.0
    return max(0.2, 1.0 + 0.08 * favorite + 0.8 * recency + featured * (recipe.featured_weight or 1.0))


def _weighted_sample(items: list[Recipe], k: int, now: datetime) -> list[Recipe]:
    """按权重不放回抽样：每次抽一个，抽完把权重一起移除，避免重复。"""
    pool = list(items)
    weights = [_weight(x, now) for x in pool]
    picked: list[Recipe] = []
    for _ in range(min(k, len(pool))):
        total = sum(weights)
        r = random.uniform(0, total)
        upto = 0.0
        idx = len(pool) - 1
        for i, w in enumerate(weights):
            upto += w
            if r <= upto:
                idx = i
                break
        picked.append(pool.pop(idx))
        weights.pop(idx)
    return picked


@router.get("/recipes", response_model=FeedResponse)
def plaza_recipes(
    scene: str = Query(default="plaza", pattern="^(plaza|home)$"),
    limit: int = Query(default=12, ge=1, le=30),
    cursor: str | None = None,
    category: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
) -> FeedResponse:
    """返回广场菜单列表。

    支持分类、关键词、分页游标；每次请求都重新加权随机，
    因此下拉刷新会换一批，但分类和曝光不重复。
    """
    if not get_flags(db)["plaza_enabled"]:
        raise HTTPException(status_code=404, detail="Plaza is disabled")

    query = db.query(Recipe).filter(
        Recipe.visibility == "public",
        Recipe.status == "published",
        Recipe.audit_status == "approved",
        Recipe.is_official.is_(True),
    )
    if category:
        query = query.filter(Recipe.category == category)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Recipe.title.ilike(like), Recipe.description.ilike(like)))

    candidates = query.all()
    if not candidates:
        return FeedResponse(items=[], next_cursor=None, scene=scene)

    now = datetime.now(timezone.utc)
    picked = _weighted_sample(candidates, min(limit * 3, len(candidates)), now)

    # 多样性控制：同一分类最多 2 张，避免整页都是同一种菜。
    result: list[Recipe] = []
    overflow: list[Recipe] = []
    category_count: dict[str, int] = {}
    for recipe in picked:
        if category_count.get(recipe.category, 0) < 2:
            result.append(recipe)
            category_count[recipe.category] = category_count.get(recipe.category, 0) + 1
        else:
            overflow.append(recipe)
        if len(result) >= limit:
            break
    if len(result) < limit:
        for recipe in overflow:
            result.append(recipe)
            if len(result) >= limit:
                break

    request_id = str(uuid.uuid4())
    for position, recipe in enumerate(result):
        recipe.view_count = (recipe.view_count or 0) + 1
        db.add(
            FeedExposure(
                recipe_id=recipe.id,
                scene=scene,
                request_id=request_id,
                position=position,
            )
        )

    page = int(cursor) if cursor and cursor.isdigit() else 0
    next_cursor = str(page + 1) if len(result) >= limit else None
    db.commit()

    return FeedResponse(items=[recipe_card(r) for r in result], next_cursor=next_cursor, scene=scene)
