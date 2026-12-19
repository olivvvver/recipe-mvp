"""种子数据脚本。

负责：
1. 导入 ``data/seed`` 下的 50 道菜和食材字典；
2. 创建演示用户、家庭、位置和一批演示库存；
3. 支持 ``--reset`` 重建本地数据库。

运行：``python -m app.seed`` 或 ``python -m app.seed --reset``。
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, init_db
from .models import (
    AppUser,
    Household,
    HouseholdMember,
    Ingredient,
    IngredientPackage,
    IngredientShelfLife,
    InventoryBatch,
    Location,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    UserIdentity,
)
from .security import hash_password

ROOT = Path(__file__).resolve().parents[3]
SEED_DIR = ROOT / "data" / "seed"


def _load(name: str) -> list[dict]:
    """读取 ``data/seed`` 下的 JSON 文件。"""
    return json.loads((SEED_DIR / name).read_text(encoding="utf-8"))


def _ingredient_id(name: str) -> str:
    """根据食材名生成稳定的 UUID，保证多次导入 ID 一致。"""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ingredient:{name}"))


def _utcnow() -> datetime:
    """返回当前 UTC 时间。"""
    return datetime.now(timezone.utc)


def seed_recipes(db: Session) -> tuple[int, int]:
    """导入食材字典和菜谱，返回（新增菜谱数，新增食材数）。

    幂等：已存在的食材/菜谱会跳过，不会重复插入。
    """
    ingredients = _load("ingredients.json")
    recipes = _load("recipes.json")

    by_name: dict[str, Ingredient] = {i.name: i for i in db.query(Ingredient).all()}
    added_ingredients = 0
    for item in ingredients:
        if item["name"] in by_name:
            continue
        ing = Ingredient(
            id=item["id"],
            name=item["name"],
            category=item.get("category") or "其他",
            aliases=item.get("aliases") or [],
            default_unit=item.get("default_unit"),
            is_staple=bool(item.get("is_staple")),
            is_public=True,
        )
        db.add(ing)
        by_name[ing.name] = ing
        added_ingredients += 1
    db.flush()

    existing_recipe_ids = {row[0] for row in db.query(Recipe.id).all()}
    added_recipes = 0
    now = _utcnow()
    for idx, item in enumerate(recipes):
        if item["id"] in existing_recipe_ids:
            continue
        published_at = now - timedelta(days=idx % 30, hours=idx % 12)
        tags = list(dict.fromkeys(item.get("tags") or []))
        if item.get("calories") and item["calories"] <= 300 and "减脂餐" not in tags:
            tags.append("减脂餐")
        ingredient_tags: list[str] = []
        seen_tags: set[str] = set()
        for ing in item.get("ingredients") or []:
            name = ing["name"]
            ing_obj = by_name.get(name)
            if ing.get("role") not in {"main", "secondary"}:
                continue
            if ing_obj is not None and ing_obj.is_staple:
                continue
            if name not in seen_tags:
                seen_tags.add(name)
                ingredient_tags.append(name)
        ingredient_tags = ingredient_tags[:8]
        recipe = Recipe(
            id=item["id"],
            title=item["title"],
            description=item.get("description"),
            cover_image=item.get("cover_image"),
            category=item.get("category") or "其他",
            cuisine=item.get("cuisine") or "家常菜",
            difficulty=item.get("difficulty") or "中等",
            prep_min=item.get("prep_min") or 5,
            cook_min=item.get("cook_min") or 15,
            total_min=item.get("total_min") or 20,
            servings=float(item.get("servings") or 1),
            calories=item.get("calories"),
            tags=tags,
            ingredient_tags=ingredient_tags,
            source_type=item.get("source_type") or "builtin",
            source_url=item.get("source_url"),
            source_author=item.get("source_author"),
            license=item.get("license"),
            visibility="public",
            status="published",
            audit_status="approved",
            is_official=True,
            is_featured=(idx % 11 == 0) or idx < 6,
            featured_weight=1.5 if (idx % 11 == 0 or idx < 6) else 1.0,
            season_tags=item.get("season_tags") or [],
            published_at=published_at,
            view_count=(idx * 13) % 240,
            favorite_count=(idx * 7) % 45,
            cook_count=(idx * 3) % 25,
        )
        db.add(recipe)
        for i, ing in enumerate(item.get("ingredients") or []):
            name = ing["name"]
            ingredient_id = by_name[name].id if name in by_name else None
            if ingredient_id is None:
                # 正常情况下 seed 里都有映射；兜底创建，保证菜谱仍然可用。
                new_ing = Ingredient(
                    id=_ingredient_id(name),
                    name=name,
                    category="其他",
                    aliases=[],
                    default_unit=ing.get("unit"),
                    is_staple=False,
                    is_public=True,
                )
                db.add(new_ing)
                db.flush()
                by_name[name] = new_ing
                ingredient_id = new_ing.id
            db.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_id=ingredient_id,
                    raw_name=ing.get("raw_name") or name,
                    amount=ing.get("amount"),
                    unit=ing.get("unit"),
                    role=ing.get("role") or "main",
                    sort_order=ing.get("sort_order", i),
                )
            )
        for step_no, content in enumerate(item.get("steps") or [], start=1):
            db.add(RecipeStep(recipe_id=recipe.id, step_no=step_no, content=content))
        added_recipes += 1
    db.flush()
    return added_recipes, added_ingredients


def seed_templates(db: Session) -> tuple[int, int]:
    """导入常见食材的保质期模板和数量/包装模板，幂等。"""
    data = _load("templates.json")
    by_name = {i.name: i for i in db.query(Ingredient).all()}
    shelf_rows = {
        (row.ingredient_id, row.storage_type, row.opened_state)
        for row in db.query(IngredientShelfLife).all()
    }
    package_rows = {
        (row.ingredient_id, row.label)
        for row in db.query(IngredientPackage).all()
    }
    added_shelf = 0
    added_package = 0

    for item in data.get("shelf_life", []):
        ingredient = by_name.get(item["ingredient"])
        if ingredient is None:
            continue
        key = (ingredient.id, item["storage_type"], item.get("opened_state", "unopened"))
        if key in shelf_rows:
            continue
        db.add(
            IngredientShelfLife(
                ingredient_id=ingredient.id,
                storage_type=item["storage_type"],
                opened_state=item.get("opened_state", "unopened"),
                days=int(item["days"]),
            )
        )
        shelf_rows.add(key)
        added_shelf += 1

    for item in data.get("packages", []):
        ingredient = by_name.get(item["ingredient"])
        if ingredient is None:
            continue
        key = (ingredient.id, item["label"])
        if key in package_rows:
            continue
        db.add(
            IngredientPackage(
                ingredient_id=ingredient.id,
                label=item["label"],
                quantity=float(item["quantity"]),
                unit=item["unit"],
                is_default=bool(item.get("is_default")),
                sort_order=added_package + 1,
            )
        )
        package_rows.add(key)
        added_package += 1

    db.flush()
    return added_shelf, added_package


def ensure_demo_data(db: Session) -> None:
    """确保演示用户、家庭、位置和库存存在；已存在时不重复创建。"""
    user = db.query(AppUser).filter(AppUser.email == "demo@example.com").first()
    if user is None:
        user = AppUser(nickname="演示用户", email="demo@example.com")
        db.add(user)
        db.flush()

    # 开发环境给演示账号一个可登录密码，方便 H5 联调；生产环境不设置。
    if settings.environment == "dev":
        if not user.password_hash:
            user.password_hash = hash_password("demo123456")
        identity = (
            db.query(UserIdentity)
            .filter(
                UserIdentity.provider == "email",
                UserIdentity.external_id == "demo@example.com",
            )
            .first()
        )
        if identity is None:
            db.add(
                UserIdentity(
                    user_id=user.id,
                    provider="email",
                    external_id="demo@example.com",
                )
            )

    household = db.query(Household).filter(Household.owner_user_id == user.id).first()
    if household is None:
        household = Household(
            name="我的家",
            owner_user_id=user.id,
            invite_code="DEMO01",
        )
        db.add(household)
        db.flush()
        db.add(
            HouseholdMember(
                household_id=household.id,
                user_id=user.id,
                role="owner",
            )
        )
        user.default_household_id = household.id

    location_specs = [
        ("冷藏室", "fridge", 10),
        ("冷冻室", "freezer", 20),
        ("常温橱柜", "pantry", 30),
        ("调料架", "seasoning", 40),
        ("未指定", "unspecified", 999),
    ]
    existing_locations = {
        loc.name: loc for loc in db.query(Location).filter(Location.household_id == household.id).all()
    }
    for name, type_, order in location_specs:
        if name not in existing_locations:
            loc = Location(
                household_id=household.id,
                name=name,
                type=type_,
                sort_order=order,
                is_system=(name == "未指定"),
            )
            db.add(loc)
            existing_locations[name] = loc
    db.flush()

    if db.query(InventoryBatch).filter(InventoryBatch.household_id == household.id).count() > 0:
        db.commit()
        return

    by_name = {i.name: i for i in db.query(Ingredient).all()}
    today = date.today()
    demos = [
        ("番茄", "冷藏室", 2, "个", today + timedelta(days=1)),
        ("鸡蛋", "冷藏室", 6, "个", today + timedelta(days=5)),
        ("菠菜", "冷藏室", 1, "把", today),
        ("土豆", "常温橱柜", 2, "个", today + timedelta(days=14)),
        ("五花肉", "冷冻室", 300, "g", today + timedelta(days=60)),
        ("食用油", "调料架", 1, "瓶", today + timedelta(days=180)),
        ("盐", "调料架", 1, "袋", today + timedelta(days=365)),
        ("生抽", "调料架", 1, "瓶", today + timedelta(days=180)),
        ("蒜", "调料架", 1, "头", today + timedelta(days=30)),
    ]
    for name, loc_name, qty, unit, expiry in demos:
        ing = by_name.get(name)
        loc = existing_locations.get(loc_name)
        if ing is None or loc is None:
            continue
        db.add(
            InventoryBatch(
                household_id=household.id,
                ingredient_id=ing.id,
                location_id=loc.id,
                quantity=qty,
                unit=unit,
                expiry_date=expiry,
                status="active",
                expiry_source="manual",
                note="演示数据",
            )
        )
    db.commit()


def seed_database(db: Session) -> None:
    """执行完整种子流程：菜谱 + 模板 + 演示家庭/库存。"""
    added_recipes, added_ingredients = seed_recipes(db)
    added_shelf, added_package = seed_templates(db)
    ensure_demo_data(db)
    db.commit()
    print(
        f"Seeded {added_recipes} recipes, {added_ingredients} ingredients, "
        f"{added_shelf} shelf-life templates, {added_package} package templates."
    )


def seed_if_empty() -> None:
    """应用启动时调用：数据库没有菜谱才导入；模板每次启动补齐缺失项。"""
    with SessionLocal() as db:
        count = db.query(func.count(Recipe.id)).scalar() or 0
        if count == 0:
            seed_database(db)
        else:
            seed_templates(db)
            ensure_demo_data(db)
            db.commit()


def main() -> None:
    """命令行入口：``--reset`` 会先删表再重建，仅用于本地开发。"""
    if "--reset" in sys.argv:
        from .db import Base, engine

        Base.metadata.drop_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        seed_database(db)


if __name__ == "__main__":
    main()
