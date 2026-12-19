"""公共依赖与序列化工具。

``current_user`` / ``current_household`` 从 Authorization: Bearer <access_token>
解析当前用户和家庭；所有用户数据接口都必须依赖它们。
"""

from __future__ import annotations

from datetime import date

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .auth_service import find_household
from .db import get_db
from .models import AppUser, Household, InventoryBatch, Recipe
from .security import decode_access_token


def current_user(
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> AppUser:
    """从 Bearer access token 解析当前用户；未登录/过期/被拉黑返回 401/403。"""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="请先登录")
    token = authorization.split(" ", 1)[1].strip()
    user_id = decode_access_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    user = db.get(AppUser, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    if user.status != "active":
        raise HTTPException(status_code=403, detail="账号已被停用")
    return user


def current_household(
    db: Session = Depends(get_db),
    user: AppUser = Depends(current_user),
) -> Household:
    """获取当前用户的默认家庭；没有家庭时返回 404。"""
    household = find_household(db, user)
    if household is None:
        raise HTTPException(status_code=404, detail="当前用户还没有家庭")
    return household


def recipe_card(recipe: Recipe) -> dict:
    """把菜谱 ORM 对象转换成列表卡片需要的字典。"""
    return {
        "id": recipe.id,
        "title": recipe.title,
        "description": recipe.description,
        "cover_image": recipe.cover_image,
        "category": recipe.category,
        "cuisine": recipe.cuisine,
        "difficulty": recipe.difficulty,
        "prep_min": recipe.prep_min,
        "cook_min": recipe.cook_min,
        "total_min": recipe.total_min,
        "servings": recipe.servings,
        "calories": recipe.calories,
        "tags": recipe.tags or [],
        "ingredient_tags": recipe.ingredient_tags or [],
        "is_featured": recipe.is_featured,
        "favorite_count": recipe.favorite_count,
    }


def recipe_detail(recipe: Recipe) -> dict:
    """把菜谱 ORM 对象转换成详情页需要的字典（含食材和步骤）。"""
    data = recipe_card(recipe)
    data.update(
        {
            "ingredients": [
                {
                    "ingredient_id": ri.ingredient_id,
                    "name": ri.ingredient.name if ri.ingredient else ri.raw_name,
                    "raw_name": ri.raw_name,
                    "amount": ri.amount,
                    "unit": ri.unit,
                    "role": ri.role,
                    "is_staple": bool(ri.ingredient and ri.ingredient.is_staple),
                }
                for ri in recipe.ingredients
            ],
            "steps": [
                {
                    "step_no": s.step_no,
                    "content": s.content,
                    "duration_min": s.duration_min,
                }
                for s in recipe.steps
            ],
            "source_type": recipe.source_type,
            "source_url": recipe.source_url,
            "source_author": recipe.source_author,
            "license": recipe.license,
            "published_at": recipe.published_at,
            "view_count": recipe.view_count,
            "cook_count": recipe.cook_count,
        }
    )
    return data


def inventory_item(batch: InventoryBatch) -> dict:
    """把库存批次转换成前端展示结构，并计算剩余天数。"""
    days_left = None
    if batch.expiry_date:
        days_left = (batch.expiry_date - date.today()).days
    return {
        "id": batch.id,
        "ingredient_id": batch.ingredient_id,
        "ingredient_name": batch.ingredient.name if batch.ingredient else "",
        "category": batch.ingredient.category if batch.ingredient else "其他",
        "quantity": batch.quantity,
        "unit": batch.unit,
        "location_id": batch.location_id,
        "location_name": batch.location.name if batch.location else None,
        "expiry_date": batch.expiry_date,
        "days_left": days_left,
        "status": batch.status,
        "note": batch.note,
        "production_date": batch.production_date,
        "purchase_date": batch.purchase_date,
        "shelf_life_days": batch.shelf_life_days,
        "opened_at": batch.opened_at,
        "after_opening_days": batch.after_opening_days,
        "expiry_source": batch.expiry_source,
    }
