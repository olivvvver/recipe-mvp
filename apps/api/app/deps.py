"""公共依赖与序列化工具。

当前骨架版没有真实登录，统一使用演示用户/家庭；
接入微信登录后，把 ``demo_user`` 替换成从 JWT 解析当前用户即可。
"""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AppUser, Household, InventoryBatch, Recipe


def demo_user(db: Session) -> AppUser:
    """获取演示用户；未执行 seed 时返回 404，提示先跑种子脚本。"""
    user = db.query(AppUser).filter(AppUser.email == "demo@example.com").first()
    if user is None:
        raise HTTPException(status_code=404, detail="Demo data not seeded. Run: python -m app.seed")
    return user


def demo_household(db: Session) -> Household:
    """获取演示用户的默认家庭；后续替换为当前登录用户的家庭。"""
    user = demo_user(db)
    household = None
    if user.default_household_id:
        household = db.get(Household, user.default_household_id)
    if household is None:
        household = db.query(Household).filter(Household.owner_user_id == user.id).first()
    if household is None:
        raise HTTPException(status_code=404, detail="Demo household not found. Run: python -m app.seed")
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
    }
