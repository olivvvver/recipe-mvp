"""库存与位置接口。

库存按“批次”管理：同一食材可以有多批，分别放在不同位置、不同到期日。
所有接口都依赖当前登录用户和当前家庭。
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_household, current_user, inventory_item
from ..models import AppUser, ConsumptionLog, Household, Ingredient, InventoryBatch, Location
from ..schemas import InventoryCreate, InventoryItemOut, InventoryUpdate, LocationOut

router = APIRouter(tags=["inventory"])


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
    if ingredient is None:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    location = _get_location(db, household.id, payload.location_id)

    expiry = payload.expiry_date
    if expiry is None and payload.production_date and payload.shelf_life_days:
        expiry = payload.production_date + timedelta(days=payload.shelf_life_days)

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
        expiry_source="manual" if payload.expiry_date else ("production" if expiry else "none"),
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


@router.patch("/inventory/batches/{batch_id}", response_model=InventoryItemOut)
def update_batch(
    batch_id: str,
    payload: InventoryUpdate,
    household: Household = Depends(current_household),
    user: AppUser = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """修改批次：数量变化写 adjust 流水；数量归零自动标记为 finished。"""
    batch = (
        db.query(InventoryBatch)
        .filter(InventoryBatch.id == batch_id, InventoryBatch.household_id == household.id)
        .first()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")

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
        batch.status = payload.status
    elif batch.quantity <= 0:
        batch.status = "finished"
    if payload.note is not None:
        batch.note = payload.note

    db.commit()
    db.refresh(batch)
    return inventory_item(batch)
