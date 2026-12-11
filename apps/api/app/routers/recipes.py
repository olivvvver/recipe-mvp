"""菜谱相关接口：列表、详情、收藏、库存推荐和标签搜索。

搜索规则见 ``docs/需求文档.md`` 的 5.12：
多词 AND、别名归一、连续中文拆分、按标题/食材/标签排序。
"""

from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_household, current_user, recipe_card, recipe_detail
from ..models import AppUser, Household, Ingredient, InventoryBatch, Recipe, RecipeFavorite
from ..schemas import (
    FavoriteStatusOut,
    RecipeCardOut,
    RecipeDetailOut,
    RecommendationOut,
)

router = APIRouter(prefix="/recipes", tags=["recipes"])

PUBLIC_FILTER = (
    Recipe.visibility == "public",
    Recipe.status == "published",
    Recipe.audit_status == "approved",
)


def _public_query(db: Session):
    """返回“公开、已发布、审核通过”的菜谱查询，广场/搜索/详情共用。"""
    return db.query(Recipe).filter(*PUBLIC_FILTER)


@router.get("/favorites", response_model=list[RecipeCardOut])
def list_favorites(
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """返回当前用户的收藏列表，按收藏时间倒序。"""
    rows = (
        db.query(Recipe)
        .join(RecipeFavorite, RecipeFavorite.recipe_id == Recipe.id)
        .filter(RecipeFavorite.user_id == user.id, *PUBLIC_FILTER)
        .order_by(RecipeFavorite.created_at.desc())
        .all()
    )
    return [recipe_card(r) for r in rows]


@router.get("/recommendations", response_model=list[RecommendationOut])
def recommendations(
    limit: int = Query(default=10, ge=1, le=30),
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> list[dict]:
    """按当前家庭库存推荐菜谱。

    先算主料覆盖率，再给临期食材加权，最后减去缺料惩罚；
    当前只判断“有没有”，数量是否足够留给后续版本。
    """
    batches = (
        db.query(InventoryBatch)
        .filter(InventoryBatch.household_id == household.id, InventoryBatch.status == "active")
        .all()
    )
    if not batches:
        return []

    available_ids = {b.ingredient_id for b in batches}
    today = date.today()
    expiring_ids = {
        b.ingredient_id
        for b in batches
        if b.expiry_date and (b.expiry_date - today).days <= 3
    }

    recipes = _public_query(db).all()
    scored: list[tuple[float, dict]] = []
    for recipe in recipes:
        main = [ri for ri in recipe.ingredients if ri.role == "main"]
        if not main:
            continue
        matched = [ri for ri in main if ri.ingredient_id in available_ids]
        missing = [ri for ri in main if ri.ingredient_id not in available_ids]
        expiring = [
            ri.ingredient.name if ri.ingredient else ri.raw_name
            for ri in matched
            if ri.ingredient_id in expiring_ids
        ]
        coverage = len(matched) / len(main)
        expiring_rate = len(expiring) / len(main)
        missing_rate = len(missing) / len(main)
        score = 0.7 * coverage + 0.2 * expiring_rate - 0.1 * missing_rate
        card = recipe_card(recipe)
        card.update(
            {
                "matched_main": len(matched),
                "total_main": len(main),
                "missing_ingredients": [
                    ri.ingredient.name if ri.ingredient else ri.raw_name for ri in missing
                ],
                "expiring_ingredients": expiring,
            }
        )
        scored.append((score, card))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [card for _, card in scored[:limit]]


def _split_search_terms(q: str, ingredients: list[Ingredient]) -> list[str]:
    """把用户输入拆成搜索词。

    先按空格/逗号/“和”“与”拆分；如果得到的是一个长词（如“番茄鸡蛋”），
    再用食材名/别名做贪心切分，得到“番茄”“鸡蛋”。
    """
    raw = [x for x in re.split(r"[\s,，、+＋/和与]+", q.strip()) if x]
    tokens: set[str] = set()
    for ing in ingredients:
        if len(ing.name) >= 2:
            tokens.add(ing.name)
        for alias in ing.aliases or []:
            if len(alias) >= 2:
                tokens.add(alias)
    ordered = sorted(tokens, key=len, reverse=True)
    result: list[str] = []
    for term in raw:
        if term in tokens:
            result.append(term)
            continue
        rest = term
        parts: list[str] = []
        while rest:
            match = next((token for token in ordered if rest.startswith(token)), None)
            if match is None:
                parts = []
                break
            parts.append(match)
            rest = rest[len(match):]
        result.extend(parts if len(parts) > 1 else [term])
    return result


@router.get("/search", response_model=list[RecipeCardOut])
def search_recipes(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[dict]:
    """按食材/食材标签/分类标签搜索菜谱。

    所有词都要命中（AND）；排序优先级：
    命中词数 > 标题命中 > 食材命中 > 食材标签命中 > 精选/收藏。
    """
    ingredients = db.query(Ingredient).all()
    terms = _split_search_terms(q, ingredients)
    if not terms:
        return []

    variants: dict[str, set[str]] = {}
    for term in terms:
        found = {term}
        for ing in ingredients:
            names = [ing.name, *(ing.aliases or [])]
            if term in names:
                found.update(names)
        variants[term] = {v.lower() for v in found}

    scored: list[tuple[float, Recipe]] = []
    for recipe in _public_query(db).all():
        ing_names: list[str] = []
        for ri in recipe.ingredients:
            ing_names.append(ri.raw_name)
            if ri.ingredient:
                ing_names.append(ri.ingredient.name)
                ing_names.extend(ri.ingredient.aliases or [])
        title = recipe.title.lower()
        ing_blob = " ".join(ing_names).lower()
        haystack = " ".join(
            [
                title,
                (recipe.description or "").lower(),
                recipe.category.lower(),
                " ".join(recipe.tags or []).lower(),
                " ".join(recipe.ingredient_tags or []).lower(),
                ing_blob,
            ]
        )

        matched = 0
        title_hits = 0
        ingredient_hits = 0
        tag_hits = 0
        for term in terms:
            term_variants = variants[term]
            if any(v in haystack for v in term_variants):
                matched += 1
            if any(v in title for v in term_variants):
                title_hits += 1
            if any(v in ing_blob for v in term_variants):
                ingredient_hits += 1
            if any(v in " ".join(recipe.ingredient_tags or []).lower() for v in term_variants):
                tag_hits += 1

        if matched < len(terms):
            continue
        score = (
            matched * 10
            + title_hits * 6
            + ingredient_hits * 4
            + tag_hits * 3
            + (15 if recipe.is_featured else 0)
            + min(recipe.favorite_count or 0, 50) * 0.01
        )
        scored.append((score, recipe))

    scored.sort(key=lambda item: (-item[0], len(item[1].title), item[1].title))
    return [recipe_card(recipe) for _, recipe in scored[:limit]]


@router.get("", response_model=list[RecipeCardOut])
def list_recipes(
    q: str | None = None,
    category: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    """普通菜谱列表：支持关键词、分类和分页。"""
    query = _public_query(db)
    if category:
        query = query.filter(Recipe.category == category)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Recipe.title.ilike(like), Recipe.description.ilike(like)))
    rows = query.order_by(Recipe.published_at.desc()).offset(offset).limit(limit).all()
    return [recipe_card(r) for r in rows]


@router.get("/{recipe_id}", response_model=RecipeDetailOut)
def recipe_by_id(recipe_id: str, db: Session = Depends(get_db)) -> dict:
    """菜谱详情：返回食材、步骤和来源信息，并累加浏览次数。"""
    recipe = _public_query(db).filter(Recipe.id == recipe_id).first()
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    recipe.view_count = (recipe.view_count or 0) + 1
    db.commit()
    return recipe_detail(recipe)


@router.post("/{recipe_id}/favorite", response_model=FavoriteStatusOut)
def favorite(
    recipe_id: str,
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> FavoriteStatusOut:
    """收藏菜谱；重复收藏保持幂等。"""
    recipe = _public_query(db).filter(Recipe.id == recipe_id).first()
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    existing = (
        db.query(RecipeFavorite)
        .filter(RecipeFavorite.user_id == user.id, RecipeFavorite.recipe_id == recipe.id)
        .first()
    )
    if existing is None:
        db.add(RecipeFavorite(user_id=user.id, recipe_id=recipe.id))
        recipe.favorite_count = (recipe.favorite_count or 0) + 1
        db.commit()
    return FavoriteStatusOut(favorited=True, favorite_count=recipe.favorite_count or 0)


@router.delete("/{recipe_id}/favorite", response_model=FavoriteStatusOut)
def unfavorite(
    recipe_id: str,
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> FavoriteStatusOut:
    """取消收藏；未收藏时也返回成功，方便前端重复点击。"""
    recipe = _public_query(db).filter(Recipe.id == recipe_id).first()
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    existing = (
        db.query(RecipeFavorite)
        .filter(RecipeFavorite.user_id == user.id, RecipeFavorite.recipe_id == recipe.id)
        .first()
    )
    if existing is not None:
        db.delete(existing)
        recipe.favorite_count = max(0, (recipe.favorite_count or 0) - 1)
        db.commit()
    return FavoriteStatusOut(favorited=False, favorite_count=recipe.favorite_count or 0)
