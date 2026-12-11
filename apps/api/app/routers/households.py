"""当前用户与家庭信息接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_household as current_household_dep
from ..deps import current_user
from ..models import AppUser, Household, HouseholdMember
from ..schemas import HouseholdOut, LocationOut, UserOut

router = APIRouter(tags=["household"])


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(current_user)) -> UserOut:
    """返回当前登录用户。"""
    return user


@router.get("/households/current", response_model=HouseholdOut)
def current_household(
    household: Household = Depends(current_household_dep),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    """返回当前家庭信息、邀请码、成员数和位置列表。"""
    member_count = (
        db.query(HouseholdMember)
        .filter(HouseholdMember.household_id == household.id, HouseholdMember.status == "active")
        .count()
    )
    return HouseholdOut(
        id=household.id,
        name=household.name,
        invite_code=household.invite_code,
        member_count=member_count,
        locations=[LocationOut.model_validate(loc) for loc in household.locations],
    )
