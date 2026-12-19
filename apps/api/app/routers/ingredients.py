"""食材字典接口：搜索、模板查询、创建家庭私有食材。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_household, current_user
from ..models import (
    AppUser,
    Household,
    Ingredient,
    IngredientPackage,
    IngredientShelfLife,
)
from ..schemas import (
    IngredientOut,
    IngredientPrivateCreate,
    IngredientTemplatesOut,
    PackageTemplateOut,
    ShelfLifeTemplateOut,
)

router = APIRouter(prefix="/ingredients", tags=["ingredients"])


def _visible_filter(household: Household):
    """只返回公共食材和当前家庭的私有食材。"""
    return or_(
        Ingredient.is_public.is_(True),
        and_(
            Ingredient.is_public.is_(False),
            Ingredient.household_id == household.id,
        ),
    )


def _get_visible_ingredient(db: Session, ingredient_id: str, household: Household) -> Ingredient:
    """取食材并校验可见性；不存在或不可见返回 404。"""
    ingredient = (
        db.query(Ingredient)
        .filter(
            Ingredient.id == ingredient_id,
            Ingredient.status == "active",
            _visible_filter(household),
        )
        .first()
    )
    if ingredient is None:
        raise HTTPException(status_code=404, detail="食材不存在")
    return ingredient


def _names_match(ingredient: Ingredient, keyword: str) -> bool:
    """名称或别名包含关键词（忽略大小写）。"""
    needle = keyword.strip().lower()
    if not needle:
        return True
    if needle in ingredient.name.lower():
        return True
    return any(needle in str(alias).lower() for alias in (ingredient.aliases or []))


@router.get("", response_model=list[IngredientOut])
def list_ingredients(
    q: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> list[Ingredient]:
    """搜索食材：公共 + 当前家庭私有，按名称/别名包含匹配。"""
    rows = (
        db.query(Ingredient)
        .filter(Ingredient.status == "active", _visible_filter(household))
        .order_by(Ingredient.is_public.desc(), Ingredient.name)
        .all()
    )
    if q and q.strip():
        rows = [row for row in rows if _names_match(row, q)]
    return rows[:limit]


@router.get("/{ingredient_id}/templates", response_model=IngredientTemplatesOut)
def get_ingredient_templates(
    ingredient_id: str,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> IngredientTemplatesOut:
    """返回某食材的保质期模板和数量/包装模板。"""
    ingredient = _get_visible_ingredient(db, ingredient_id, household)
    shelf_life = (
        db.query(IngredientShelfLife)
        .filter(IngredientShelfLife.ingredient_id == ingredient.id)
        .order_by(IngredientShelfLife.storage_type, IngredientShelfLife.opened_state)
        .all()
    )
    packages = (
        db.query(IngredientPackage)
        .filter(IngredientPackage.ingredient_id == ingredient.id)
        .order_by(IngredientPackage.sort_order, IngredientPackage.id)
        .all()
    )
    return IngredientTemplatesOut(
        ingredient=IngredientOut.model_validate(ingredient),
        shelf_life=[
            ShelfLifeTemplateOut(
                storage_type=row.storage_type,
                opened_state=row.opened_state,
                days=row.days,
            )
            for row in shelf_life
        ],
        packages=[
            PackageTemplateOut(
                label=row.label,
                quantity=row.quantity,
                unit=row.unit,
                is_default=row.is_default,
                sort_order=row.sort_order,
            )
            for row in packages
        ],
    )


@router.post("/private", response_model=IngredientOut, status_code=201)
def create_private_ingredient(
    payload: IngredientPrivateCreate,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> Ingredient:
    """创建家庭私有食材。

    - 如果名称/别名已存在于公共字典，直接返回公共食材；
    - 同一家庭内私有食材重名返回 409；
    - 不同家庭可以各自创建同名私有食材。
    """
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="食材名称不能为空")

    # 先匹配公共食材（名称或别名），避免同一食材出现两个结果。
    public_rows = db.query(Ingredient).filter(Ingredient.is_public.is_(True)).all()
    for row in public_rows:
        if row.name.lower() == name.lower() or any(
            str(alias).lower() == name.lower() for alias in (row.aliases or [])
        ):
            return row

    existing = (
        db.query(Ingredient)
        .filter(
            Ingredient.is_public.is_(False),
            Ingredient.household_id == household.id,
            Ingredient.name == name,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="家庭里已经有同名食材")

    ingredient = Ingredient(
        name=name,
        category=(payload.category or "其他").strip() or "其他",
        aliases=[],
        default_unit=payload.default_unit,
        is_staple=False,
        is_public=False,
        household_id=household.id,
        status="active",
    )
    db.add(ingredient)
    db.commit()
    db.refresh(ingredient)
    return ingredient
