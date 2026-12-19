"""库存与位置接口。

库存按“批次”管理：同一食材可以有多批，分别放在不同位置、不同到期日。
所有接口都依赖当前登录用户和当前家庭。
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_household, current_user, inventory_item
from ..models import (
    AppUser,
    ConsumptionLog,
    Household,
    Ingredient,
    IngredientShelfLife,
    InventoryBatch,
    Location,
)
from ..schemas import (
    BatchOpenIn,
    InventoryCreate,
    InventoryItemOut,
    InventoryUpdate,
    LocationCreate,
    LocationOut,
    LocationUpdate,
)

router = APIRouter(tags=["inventory"])

ALLOWED_LOCATION_TYPES = {"fridge", "freezer", "pantry", "seasoning", "other"}


def _get_location(db: Session, household_id: str, location_id: str | None) -> Location | None:
    """校验位置存在且属于当前家庭；不存在时返回 404。"""
    if not location_id:
        return None
    loc = db.get(Location, location_id)
    if loc is None or loc.household_id != household_id:
        raise HTTPException(status_code=404, detail="Location not found")
    return loc


@router.get("/locations", response_model=list[LocationOut])
def list_locations(
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> list[Location]:
    """返回当前家庭的存放位置，按排序号展示。"""
    return (
        db.query(Location)
        .filter(Location.household_id == household.id)
        .order_by(Location.sort_order, Location.name)
        .all()
    )


@router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(
    payload: LocationCreate,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> Location:
    """新增自定义位置；同一家庭内名称不能重复。"""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="位置名称不能为空")
    if payload.type not in ALLOWED_LOCATION_TYPES:
        raise HTTPException(status_code=422, detail="位置类型不正确")
    existing = (
        db.query(Location)
        .filter(Location.household_id == household.id, Location.name == name)
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="已经有同名位置")
    sort_order = payload.sort_order
    if sort_order is None:
        max_order = (
            db.query(func.max(Location.sort_order))
            .filter(Location.household_id == household.id)
            .scalar()
            or 0
        )
        sort_order = int(max_order) + 10
    location = Location(
        household_id=household.id,
        name=name,
        type=payload.type,
        sort_order=sort_order,
        is_system=False,
    )
    db.add(location)
    db.commit()
    db.refresh(location)
    return location


@router.patch("/locations/{location_id}", response_model=LocationOut)
def update_location(
    location_id: str,
    payload: LocationUpdate,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> Location:
    """修改位置名称、类型或排序；系统位置（未指定）不可修改。"""
    location = _get_location(db, household.id, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="位置不存在")
    if location.is_system:
        raise HTTPException(status_code=400, detail="系统位置不可修改")
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="位置名称不能为空")
        duplicate = (
            db.query(Location)
            .filter(
                Location.household_id == household.id,
                Location.name == name,
                Location.id != location.id,
            )
            .first()
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="已经有同名位置")
        location.name = name
    if payload.type is not None:
        if payload.type not in ALLOWED_LOCATION_TYPES:
            raise HTTPException(status_code=422, detail="位置类型不正确")
        location.type = payload.type
    if payload.sort_order is not None:
        location.sort_order = payload.sort_order
    db.commit()
    db.refresh(location)
    return location


@router.delete("/locations/{location_id}")
def delete_location(
    location_id: str,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> dict:
    """删除位置：系统位置不可删；有在库批次时禁止删除。"""
    location = _get_location(db, household.id, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="位置不存在")
    if location.is_system:
        raise HTTPException(status_code=400, detail="系统位置不可删除")
    active_count = (
        db.query(func.count(InventoryBatch.id))
        .filter(
            InventoryBatch.household_id == household.id,
            InventoryBatch.location_id == location.id,
            InventoryBatch.status == "active",
        )
        .scalar()
        or 0
    )
    if active_count > 0:
        raise HTTPException(status_code=409, detail="该位置还有在库食材，请先移动或处理")
    # 已完成/已报废的历史批次解除位置关联，避免外键阻止删除。
    db.query(InventoryBatch).filter(
        InventoryBatch.household_id == household.id,
        InventoryBatch.location_id == location.id,
    ).update({InventoryBatch.location_id: None}, synchronize_session=False)
    db.delete(location)
    db.commit()
    return {"ok": True}


@router.get("/inventory", response_model=list[InventoryItemOut])
def list_inventory(
    location_id: str | None = None,
    status: str = Query(default="active", pattern="^(active|finished|discarded|all)$"),
    q: str | None = None,
    expiring_days: int | None = Query(default=None, ge=0, le=365),
    limit: int = Query(default=200, ge=1, le=500),
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> list[dict]:
    """库存列表：支持按位置、状态、食材名和临期天数筛选。"""
    query = db.query(InventoryBatch).filter(InventoryBatch.household_id == household.id)
    if status != "all":
        query = query.filter(InventoryBatch.status == status)
    if location_id:
        query = query.filter(InventoryBatch.location_id == location_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.join(Ingredient, Ingredient.id == InventoryBatch.ingredient_id).filter(
            Ingredient.name.ilike(like)
        )
    if expiring_days is not None:
        query = query.filter(
            InventoryBatch.expiry_date.isnot(None),
            InventoryBatch.expiry_date <= date.today() + timedelta(days=expiring_days),
        )
    rows = (
        query.order_by(
            InventoryBatch.expiry_date.is_(None),
            InventoryBatch.expiry_date.asc(),
            InventoryBatch.created_at.asc(),
        )
        .limit(limit)
        .all()
    )
    return [inventory_item(b) for b in rows]


@router.get("/inventory/expiring", response_model=list[InventoryItemOut])
def expiring(
    days: int = Query(default=7, ge=0, le=365),
    include_expired: bool = True,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> list[dict]:
    """临期清单：默认返回 7 天内到期（含已过期）的在库批次。"""
    query = db.query(InventoryBatch).filter(
        InventoryBatch.household_id == household.id,
        InventoryBatch.status == "active",
        InventoryBatch.expiry_date.isnot(None),
        InventoryBatch.expiry_date <= date.today() + timedelta(days=days),
    )
    if not include_expired:
        query = query.filter(InventoryBatch.expiry_date >= date.today())
    rows = query.order_by(InventoryBatch.expiry_date.asc()).all()
    return [inventory_item(b) for b in rows]


@router.post("/inventory/batches", response_model=InventoryItemOut, status_code=201)
def create_batch(
    payload: InventoryCreate,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """新增库存批次：写入批次并记录一条 add 流水。"""
    ingredient = db.get(Ingredient, payload.ingredient_id)
    if ingredient is None or (
        not ingredient.is_public and ingredient.household_id != household.id
    ):
        raise HTTPException(status_code=404, detail="Ingredient not found")
    location = _get_location(db, household.id, payload.location_id)

    expiry = payload.expiry_date
    expiry_source = "none"
    if expiry is not None:
        expiry_source = "manual"
    elif payload.shelf_life_days:
        if payload.production_date:
            expiry = payload.production_date + timedelta(days=payload.shelf_life_days)
            expiry_source = "production"
        elif payload.purchase_date:
            expiry = payload.purchase_date + timedelta(days=payload.shelf_life_days)
            expiry_source = "purchase"

    status = "active" if payload.quantity > 0 else "finished"
    batch = InventoryBatch(
        household_id=household.id,
        ingredient_id=ingredient.id,
        location_id=location.id if location else None,
        quantity=payload.quantity,
        unit=payload.unit or ingredient.default_unit,
        production_date=payload.production_date,
        shelf_life_days=payload.shelf_life_days,
        expiry_date=expiry,
        purchase_date=payload.purchase_date,
        status=status,
        expiry_source=expiry_source,
        note=payload.note,
    )
    db.add(batch)
    db.flush()
    db.add(
        ConsumptionLog(
            household_id=household.id,
            batch_id=batch.id,
            ingredient_id=ingredient.id,
            action="add",
            delta_quantity=payload.quantity,
            unit=batch.unit,
            note=payload.note,
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(batch)
    return inventory_item(batch)


def _batch_or_404(db: Session, household_id: str, batch_id: str) -> InventoryBatch:
    """取当前家庭的批次；不存在返回 404。"""
    batch = (
        db.query(InventoryBatch)
        .filter(InventoryBatch.id == batch_id, InventoryBatch.household_id == household_id)
        .first()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="批次不存在")
    return batch


@router.get("/inventory/batches/{batch_id}", response_model=InventoryItemOut)
def get_batch(
    batch_id: str,
    household: Household = Depends(current_household),
    db: Session = Depends(get_db),
) -> dict:
    """返回单个批次详情，供编辑页使用。"""
    batch = _batch_or_404(db, household.id, batch_id)
    return inventory_item(batch)


@router.patch("/inventory/batches/{batch_id}", response_model=InventoryItemOut)
def update_batch(
    batch_id: str,
    payload: InventoryUpdate,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """修改批次：数量变化写 adjust 流水；数量归零自动标记为 finished。"""
    batch = _batch_or_404(db, household.id, batch_id)

    if payload.location_id is not None:
        loc = _get_location(db, household.id, payload.location_id)
        batch.location_id = loc.id if loc else None
    if payload.quantity is not None:
        delta = payload.quantity - batch.quantity
        batch.quantity = payload.quantity
        db.add(
            ConsumptionLog(
                household_id=household.id,
                batch_id=batch.id,
                ingredient_id=batch.ingredient_id,
                action="adjust",
                delta_quantity=delta,
                unit=payload.unit or batch.unit,
                note=payload.note,
                created_by=user.id,
            )
        )
    if payload.unit is not None:
        batch.unit = payload.unit
    if payload.expiry_date is not None:
        batch.expiry_date = payload.expiry_date
        batch.expiry_source = "manual"
    if payload.status is not None:
        if payload.status not in {"active", "finished", "discarded"}:
            raise HTTPException(status_code=422, detail="批次状态不正确")
        batch.status = payload.status
    elif batch.quantity <= 0:
        batch.status = "finished"
    if payload.note is not None:
        batch.note = payload.note

    db.commit()
    db.refresh(batch)
    return inventory_item(batch)


@router.post("/inventory/batches/{batch_id}/open", response_model=InventoryItemOut)
def open_batch(
    batch_id: str,
    payload: BatchOpenIn,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """开封：记录开封时间并按模板/输入天数重算到期日，与原到期日取较早者。"""
    batch = _batch_or_404(db, household.id, batch_id)
    if batch.status != "active":
        raise HTTPException(status_code=400, detail="只有仍在库的批次可以开封")

    days = payload.after_opening_days
    if days is None:
        storage_type = batch.location.type if batch.location else "other"
        template = (
            db.query(IngredientShelfLife)
            .filter(
                IngredientShelfLife.ingredient_id == batch.ingredient_id,
                IngredientShelfLife.opened_state == "opened",
                IngredientShelfLife.storage_type == storage_type,
            )
            .first()
        )
        if template is None:
            template = (
                db.query(IngredientShelfLife)
                .filter(
                    IngredientShelfLife.ingredient_id == batch.ingredient_id,
                    IngredientShelfLife.opened_state == "opened",
                )
                .first()
            )
        days = template.days if template else None
    if days is None:
        raise HTTPException(status_code=400, detail="该食材没有开封模板，请填写开封后可保存天数")

    opened_date = payload.opened_at or date.today()
    opened_dt = datetime.combine(opened_date, time.min, tzinfo=timezone.utc)
    opened_expiry = opened_date + timedelta(days=days)
    if batch.expiry_date is None or opened_expiry < batch.expiry_date:
        batch.expiry_date = opened_expiry
        batch.expiry_source = "opened"
    batch.opened_at = opened_dt
    batch.after_opening_days = days
    db.add(
        ConsumptionLog(
            household_id=household.id,
            batch_id=batch.id,
            ingredient_id=batch.ingredient_id,
            action="open",
            delta_quantity=None,
            unit=batch.unit,
            note=f"开封，开封后可保存 {days} 天",
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(batch)
    return inventory_item(batch)


def _close_batch(
    db: Session,
    household: Household,
    user: AppUser,
    batch_id: str,
    target_status: str,
    action: str,
) -> dict:
    """用完/报废共用逻辑：数量置 0、改状态并写流水。"""
    batch = _batch_or_404(db, household.id, batch_id)
    if batch.status == target_status:
        return inventory_item(batch)
    if batch.status != "active":
        raise HTTPException(status_code=400, detail="批次已经结束，不能再操作")
    old_quantity = batch.quantity
    batch.quantity = 0
    batch.status = target_status
    db.add(
        ConsumptionLog(
            household_id=household.id,
            batch_id=batch.id,
            ingredient_id=batch.ingredient_id,
            action=action,
            delta_quantity=-old_quantity,
            unit=batch.unit,
            note="用完" if target_status == "finished" else "报废",
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(batch)
    return inventory_item(batch)


@router.post("/inventory/batches/{batch_id}/finish", response_model=InventoryItemOut)
def finish_batch(
    batch_id: str,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """用完批次：数量置 0，状态 finished。"""
    return _close_batch(db, household, user, batch_id, "finished", "use")


@router.post("/inventory/batches/{batch_id}/discard", response_model=InventoryItemOut)
def discard_batch(
    batch_id: str,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """报废批次：数量置 0，状态 discarded。"""
    return _close_batch(db, household, user, batch_id, "discarded", "discard")
