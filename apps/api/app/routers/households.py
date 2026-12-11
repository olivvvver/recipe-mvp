"""当前用户与家庭信息接口。

骨架版返回演示账号/家庭；接入微信登录后，从 JWT 解析当前用户。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import demo_household, demo_user

from ..models import HouseholdMember
from ..schemas import HouseholdOut, LocationOut, UserOut

router = APIRouter(tags=["household"])


@router.get("/me", response_model=UserOut)
def me(db: Session = Depends(get_db)):
    """返回当前登录用户；骨架版固定返回演示用户。"""
    return demo_user(db)


@router.get("/households/current", response_model=HouseholdOut)
def current_household(db: Session = Depends(get_db)) -> HouseholdOut:
    """返回当前家庭信息、邀请码、成员数和位置列表。"""
    household = demo_household(db)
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
