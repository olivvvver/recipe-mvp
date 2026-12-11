"""管理后台接口。

访问方式：
- 页面：``/admin/``
- 接口：``/api/v1/admin/*``
- 认证：请求头 ``X-Admin-Token`` 必须等于 ``ADMIN_TOKEN``

功能：概览统计、用户注册/登录时间、拉黑/恢复、功能开关、菜谱新增、菜谱审核。
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..flags import ensure_default_settings, get_flags, set_flags
from ..models import (
    AppUser,
    Household,
    HouseholdMember,
    Ingredient,
    InventoryBatch,
    Recipe,
    RecipeFavorite,
    RecipeIngredient,
    RecipeStep,
)
from ..schemas import (
    AdminConfigOut,
    AdminConfigUpdate,
    AdminRecipeCreate,
    AdminRecipeRow,
    AdminReviewUpdate,
    AdminStatsOut,
    AdminUserOut,
    AdminUserStatusUpdate,
)


def require_admin(x_admin_token: str | None = Header(default=None, alias="X-Admin-Token")) -> None:
    """校验管理员令牌；令牌错误或未配置时返回 401。"""
    if not settings.admin_token or x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="管理员令牌无效")


router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _user_row(db: Session, user: AppUser) -> AdminUserOut:
    """把用户对象转换成后台列表行，并统计家庭数和收藏数。"""
    household_count = (
        db.query(func.count(HouseholdMember.id))
        .filter(
            HouseholdMember.user_id == user.id,
            HouseholdMember.status == "active",
        )
        .scalar()
        or 0
    )
    favorite_count = (
        db.query(func.count(RecipeFavorite.id))
        .filter(RecipeFavorite.user_id == user.id)
        .scalar()
        or 0
    )
    return AdminUserOut(
        id=user.id,
        nickname=user.nickname,
        email=user.email,
        phone=user.phone,
        status=user.status,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        household_count=household_count,
        favorite_count=favorite_count,
    )


def _recipe_row(
    recipe: Recipe,
    ingredient_count: int | None = None,
    step_count: int | None = None,
) -> AdminRecipeRow:
    """把菜谱对象转换成后台列表行。"""
    return AdminRecipeRow(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        category=recipe.category,
        status=recipe.status,
        audit_status=recipe.audit_status,
        visibility=recipe.visibility,
        is_official=recipe.is_official,
        is_featured=recipe.is_featured,
        owner_user_id=recipe.owner_user_id,
        favorite_count=recipe.favorite_count or 0,
        ingredient_count=ingredient_count if ingredient_count is not None else len(recipe.ingredients),
        step_count=step_count if step_count is not None else len(recipe.steps),
        tags=recipe.tags or [],
        ingredient_tags=recipe.ingredient_tags or [],
        created_at=recipe.created_at,
        published_at=recipe.published_at,
    )


def _ensure_ingredient(db: Session, name: str, unit: str | None) -> Ingredient:
    """按名称查找食材；不存在时创建一个公共食材。"""
    clean_name = name.strip()
    existing = db.query(Ingredient).filter(Ingredient.name == clean_name).first()
    if existing is not None:
        return existing
    ingredient = Ingredient(
        name=clean_name,
        category="其他",
        aliases=[],
        default_unit=unit,
        is_staple=False,
        is_public=True,
    )
    db.add(ingredient)
    db.flush()
    return ingredient


@router.get("/stats", response_model=AdminStatsOut)
def stats(db: Session = Depends(get_db)) -> AdminStatsOut:
    """管理后台概览：用户、菜谱、待审核、收藏、库存和家庭数量。"""
    return AdminStatsOut(
        users=db.query(func.count(AppUser.id)).scalar() or 0,
        active_users=db.query(func.count(AppUser.id)).filter(AppUser.status == "active").scalar() or 0,
        banned_users=db.query(func.count(AppUser.id)).filter(AppUser.status == "banned").scalar() or 0,
        recipes=db.query(func.count(Recipe.id)).scalar() or 0,
        pending_reviews=db.query(func.count(Recipe.id)).filter(Recipe.audit_status == "pending").scalar() or 0,
        favorites=db.query(func.count(RecipeFavorite.id)).scalar() or 0,
        inventory_batches=db.query(func.count(InventoryBatch.id)).scalar() or 0,
        households=db.query(func.count(Household.id)).scalar() or 0,
    )


@router.get("/users", response_model=list[AdminUserOut])
def list_users(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AdminUserOut]:
    """用户列表：支持按昵称/邮箱/手机号搜索，按注册时间倒序。"""
    query = db.query(AppUser)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                AppUser.nickname.ilike(like),
                AppUser.email.ilike(like),
                AppUser.phone.ilike(like),
            )
        )
    users = query.order_by(AppUser.created_at.desc()).offset(offset).limit(limit).all()
    return [_user_row(db, user) for user in users]


@router.patch("/users/{user_id}/status", response_model=AdminUserOut)
def update_user_status(
    user_id: str,
    payload: AdminUserStatusUpdate,
    db: Session = Depends(get_db),
) -> AdminUserOut:
    """拉黑或恢复用户；拉黑后状态为 banned。"""
    user = db.get(AppUser, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    user.status = payload.status
    db.commit()
    db.refresh(user)
    return _user_row(db, user)


@router.get("/config", response_model=AdminConfigOut)
def read_config(db: Session = Depends(get_db)) -> AdminConfigOut:
    """读取当前功能开关。"""
    ensure_default_settings(db)
    return AdminConfigOut(**get_flags(db))


@router.patch("/config", response_model=AdminConfigOut)
def update_config(payload: AdminConfigUpdate, db: Session = Depends(get_db)) -> AdminConfigOut:
    """修改功能开关；只更新传入的字段，立即生效。"""
    ensure_default_settings(db)
    flags = set_flags(db, payload.model_dump(), updated_by="admin")
    return AdminConfigOut(**flags)


@router.get("/recipes", response_model=list[AdminRecipeRow])
def list_admin_recipes(
    q: str | None = None,
    status: str | None = None,
    audit_status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AdminRecipeRow]:
    """后台菜谱列表：包含草稿、待审核、已发布和下架内容。"""
    query = db.query(Recipe)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Recipe.title.ilike(like), Recipe.description.ilike(like)))
    if status:
        query = query.filter(Recipe.status == status)
    if audit_status:
        query = query.filter(Recipe.audit_status == audit_status)
    rows = query.order_by(Recipe.created_at.desc()).offset(offset).limit(limit).all()
    return [_recipe_row(recipe) for recipe in rows]


@router.get("/reviews", response_model=list[AdminRecipeRow])
def pending_reviews(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AdminRecipeRow]:
    """待审核菜谱列表。"""
    rows = (
        db.query(Recipe)
        .filter(Recipe.audit_status == "pending")
        .order_by(Recipe.created_at.asc())
        .limit(limit)
        .all()
    )
    return [_recipe_row(recipe) for recipe in rows]


@router.post("/recipes", response_model=AdminRecipeRow, status_code=201)
def create_recipe(payload: AdminRecipeCreate, db: Session = Depends(get_db)) -> AdminRecipeRow:
    """新增菜谱：可直接发布，也可先进入待审核队列。"""
    if not payload.ingredients:
        raise HTTPException(status_code=400, detail="至少需要一个食材")
    if not payload.steps:
        raise HTTPException(status_code=400, detail="至少需要一个步骤")

    tags = list(dict.fromkeys(payload.tags))
    if payload.category and payload.category not in tags:
        tags.insert(0, payload.category)

    total_min = payload.total_min or (payload.prep_min + payload.cook_min)
    now = datetime.now(timezone.utc)
    recipe = Recipe(
        title=payload.title.strip(),
        description=payload.description,
        category=payload.category,
        cuisine=payload.cuisine,
        difficulty=payload.difficulty,
        prep_min=payload.prep_min,
        cook_min=payload.cook_min,
        total_min=total_min,
        servings=payload.servings,
        calories=payload.calories,
        tags=tags,
        ingredient_tags=[],
        source_type="admin",
        source_author="管理后台",
        visibility="public" if payload.publish else "private",
        status="published" if payload.publish else "draft",
        audit_status="approved" if payload.publish else "pending",
        is_official=True,
        published_at=now if payload.publish else None,
        reviewed_by="admin" if payload.publish else None,
    )
    db.add(recipe)
    db.flush()

    ingredient_tags: list[str] = []
    for index, item in enumerate(payload.ingredients):
        ingredient = _ensure_ingredient(db, item.name, item.unit)
        db.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                ingredient_id=ingredient.id,
                raw_name=item.name,
                amount=item.amount,
                unit=item.unit or ingredient.default_unit,
                role=item.role,
                sort_order=index,
            )
        )
        if item.role in {"main", "secondary"} and not ingredient.is_staple:
            if ingredient.name not in ingredient_tags:
                ingredient_tags.append(ingredient.name)

    recipe.ingredient_tags = ingredient_tags[:8]
    for index, step in enumerate(payload.steps, start=1):
        db.add(
            RecipeStep(
                recipe_id=recipe.id,
                step_no=index,
                content=step.content.strip(),
                duration_min=step.duration_min,
            )
        )
    db.commit()
    saved = db.query(Recipe).filter(Recipe.id == recipe.id).first()
    if saved is None:
        raise HTTPException(status_code=500, detail="菜谱保存失败")
    return _recipe_row(saved, len(payload.ingredients), len(payload.steps))


@router.post("/recipes/{recipe_id}/review", response_model=AdminRecipeRow)
def review_recipe(
    recipe_id: str,
    payload: AdminReviewUpdate,
    db: Session = Depends(get_db),
) -> AdminRecipeRow:
    """审核菜谱：通过后公开，驳回后回到草稿并记录原因。"""
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="菜谱不存在")

    recipe.reviewed_by = "admin"
    recipe.review_note = payload.note
    if payload.action == "approve":
        recipe.audit_status = "approved"
        recipe.visibility = "public"
        recipe.status = "published"
        recipe.published_at = datetime.now(timezone.utc)
    else:
        recipe.audit_status = "rejected"
        recipe.visibility = "private"
        recipe.status = "draft"
    db.commit()
    db.refresh(recipe)
    return _recipe_row(recipe)
