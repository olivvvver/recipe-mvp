"""接口出入参模型（Pydantic）。

这里的类只负责 API 序列化/校验，不直接对应数据库表；
数据库表结构见 ``models.py``。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    """所有 ORM 出参模型的基类，允许直接从 SQLAlchemy 对象读取字段。"""

    model_config = ConfigDict(from_attributes=True)


class IngredientOut(ORMModel):
    """食材字典出参：名称、分类、别名、默认单位和是否常备。"""

    id: str
    name: str
    category: str
    aliases: list[str] = Field(default_factory=list)
    default_unit: str | None = None
    is_staple: bool = False
    is_public: bool = True


class IngredientPrivateCreate(BaseModel):
    """创建家庭私有食材入参。"""

    name: str = Field(min_length=1, max_length=64)
    category: str = "其他"
    default_unit: str | None = None


class ShelfLifeTemplateOut(BaseModel):
    """保质期模板行。"""

    storage_type: str
    opened_state: str
    days: int


class PackageTemplateOut(BaseModel):
    """数量/包装模板行。"""

    label: str
    quantity: float
    unit: str
    is_default: bool = False
    sort_order: int = 100


class IngredientTemplatesOut(BaseModel):
    """食材模板出参：保质期模板 + 数量模板。"""

    ingredient: IngredientOut
    shelf_life: list[ShelfLifeTemplateOut] = Field(default_factory=list)
    packages: list[PackageTemplateOut] = Field(default_factory=list)


class RecipeIngredientOut(BaseModel):
    """菜谱食材出参：展示名、标准食材、用量和角色。"""

    ingredient_id: str | None = None
    name: str
    raw_name: str
    amount: float | None = None
    unit: str | None = None
    role: str
    is_staple: bool = False


class RecipeStepOut(ORMModel):
    """菜谱步骤出参。"""

    step_no: int
    content: str
    duration_min: int | None = None


class RecipeCardOut(ORMModel):
    """菜谱卡片出参：用于广场、搜索、收藏等列表页。"""

    id: str
    title: str
    description: str | None = None
    cover_image: str | None = None
    category: str
    cuisine: str
    difficulty: str
    prep_min: int
    cook_min: int
    total_min: int
    servings: float
    calories: int | None = None
    tags: list[str] = Field(default_factory=list)
    ingredient_tags: list[str] = Field(default_factory=list)
    is_featured: bool = False
    favorite_count: int = 0


class RecipeDetailOut(RecipeCardOut):
    """菜谱详情出参：在卡片基础上增加食材、步骤和来源信息。"""

    ingredients: list[RecipeIngredientOut] = Field(default_factory=list)
    steps: list[RecipeStepOut] = Field(default_factory=list)
    source_type: str
    source_url: str | None = None
    source_author: str | None = None
    license: str | None = None
    published_at: datetime | None = None
    view_count: int = 0
    cook_count: int = 0


class FeedResponse(BaseModel):
    """广场分页出参：当前页菜谱 + 下一页游标。"""

    items: list[RecipeCardOut]
    next_cursor: str | None = None
    scene: str = "plaza"


class RecommendationOut(RecipeCardOut):
    """库存推荐出参：额外返回主料匹配数、缺料和临期食材。"""

    matched_main: int = 0
    total_main: int = 0
    missing_ingredients: list[str] = Field(default_factory=list)
    expiring_ingredients: list[str] = Field(default_factory=list)


class FavoriteStatusOut(BaseModel):
    """收藏操作结果。"""

    favorited: bool
    favorite_count: int


class InventoryItemOut(BaseModel):
    """库存批次出参：已展开食材名、位置名和剩余天数，方便前端直接展示。"""

    id: str
    ingredient_id: str
    ingredient_name: str
    category: str
    quantity: float
    unit: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    expiry_date: date | None = None
    days_left: int | None = None
    status: str
    note: str | None = None
    production_date: date | None = None
    purchase_date: date | None = None
    shelf_life_days: int | None = None
    opened_at: datetime | None = None
    after_opening_days: int | None = None
    expiry_source: str | None = None


class InventoryCreate(BaseModel):
    """新增库存批次的入参。"""

    ingredient_id: str
    location_id: str | None = None
    quantity: float = 1
    unit: str | None = None
    expiry_date: date | None = None
    production_date: date | None = None
    shelf_life_days: int | None = None
    purchase_date: date | None = None
    note: str | None = None


class InventoryUpdate(BaseModel):
    """修改库存批次的入参；字段为空表示不修改。"""

    quantity: float | None = None
    unit: str | None = None
    location_id: str | None = None
    expiry_date: date | None = None
    status: str | None = None
    note: str | None = None


class LocationOut(ORMModel):
    """存放位置出参。"""

    id: str
    name: str
    type: str
    sort_order: int
    is_system: bool = False


class LocationCreate(BaseModel):
    """新增位置入参。"""

    name: str = Field(min_length=1, max_length=32)
    type: str = "other"
    sort_order: int | None = None


class LocationUpdate(BaseModel):
    """修改位置入参；为空表示不修改。"""

    name: str | None = Field(default=None, min_length=1, max_length=32)
    type: str | None = None
    sort_order: int | None = None


class BatchOpenIn(BaseModel):
    """开封入参：开封日期和开封后可保存天数均可选。"""

    opened_at: date | None = None
    after_opening_days: int | None = Field(default=None, ge=0, le=3650)


class HouseholdOut(BaseModel):
    """家庭信息出参：成员数 + 位置列表。"""

    id: str
    name: str
    invite_code: str
    member_count: int
    locations: list[LocationOut] = Field(default_factory=list)


class UserOut(ORMModel):
    """当前用户出参。"""

    id: str
    nickname: str
    email: str | None = None


class RegisterIn(BaseModel):
    """邮箱注册入参。"""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)


class LoginIn(BaseModel):
    """邮箱登录入参。"""

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    """刷新 token 入参。"""

    refresh_token: str = Field(min_length=10)


class LogoutIn(BaseModel):
    """退出登录入参。"""

    refresh_token: str = Field(min_length=10)


class WechatLoginIn(BaseModel):
    """微信小程序登录入参：wx.login 拿到的临时 code。"""

    code: str = Field(min_length=1, max_length=256)


class AuthHouseholdOut(BaseModel):
    """登录返回的家庭摘要。"""

    id: str
    name: str
    invite_code: str


class AuthResponse(BaseModel):
    """登录/注册/刷新成功后的 token 与用户信息。"""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    household: AuthHouseholdOut | None = None


class ConfigOut(BaseModel):
    """客户端配置出参：功能开关和菜谱数量。"""

    plaza_enabled: bool
    plaza_ads_enabled: bool
    ugc_submission_enabled: bool
    min_client_version: str = "0.1.0"
    recipe_count: int = 0


class HealthOut(BaseModel):
    """健康检查出参。"""

    status: str
    app: str
    database: str


# ---------------------------------------------------------------------------
# 管理后台
# ---------------------------------------------------------------------------


class AdminStatsOut(BaseModel):
    """管理后台概览统计。"""

    users: int
    active_users: int
    banned_users: int
    recipes: int
    pending_reviews: int
    favorites: int
    inventory_batches: int
    households: int


class AdminUserOut(BaseModel):
    """管理后台用户列表行：注册时间、登录时间、状态和家庭/收藏数量。"""

    id: str
    nickname: str
    email: str | None = None
    phone: str | None = None
    status: str
    created_at: datetime
    last_login_at: datetime | None = None
    household_count: int = 0
    favorite_count: int = 0


class AdminUserStatusUpdate(BaseModel):
    """拉黑/恢复用户的入参。"""

    status: Literal["active", "banned"]


class AdminConfigOut(BaseModel):
    """管理后台功能开关出参。"""

    plaza_enabled: bool
    plaza_ads_enabled: bool
    ugc_submission_enabled: bool


class AdminConfigUpdate(BaseModel):
    """修改功能开关的入参；只传需要修改的字段。"""

    plaza_enabled: bool | None = None
    plaza_ads_enabled: bool | None = None
    ugc_submission_enabled: bool | None = None


class AdminIngredientInput(BaseModel):
    """管理后台新增菜谱时的单个食材。"""

    name: str = Field(min_length=1, max_length=64)
    amount: float | None = None
    unit: str | None = None
    role: Literal["main", "secondary", "seasoning", "optional"] = "main"


class AdminStepInput(BaseModel):
    """管理后台新增菜谱时的单个步骤。"""

    content: str = Field(min_length=1)
    duration_min: int | None = None


class AdminRecipeCreate(BaseModel):
    """管理后台新增菜谱入参。

    ``publish=true`` 直接发布；``false`` 进入待审核列表，演示审核流程。
    """

    title: str = Field(min_length=1, max_length=120)
    description: str | None = None
    category: str = "其他"
    cuisine: str = "家常菜"
    difficulty: str = "中等"
    prep_min: int = 5
    cook_min: int = 15
    total_min: int | None = None
    servings: float = 1
    calories: int | None = None
    tags: list[str] = Field(default_factory=list)
    ingredients: list[AdminIngredientInput] = Field(default_factory=list)
    steps: list[AdminStepInput] = Field(default_factory=list)
    publish: bool = True


class AdminRecipeRow(BaseModel):
    """管理后台菜谱列表行：包含状态、审核状态和食材/步骤数量。"""

    id: str
    title: str
    description: str | None = None
    category: str
    status: str
    audit_status: str
    visibility: str
    is_official: bool
    is_featured: bool
    owner_user_id: str | None = None
    favorite_count: int = 0
    ingredient_count: int = 0
    step_count: int = 0
    tags: list[str] = Field(default_factory=list)
    ingredient_tags: list[str] = Field(default_factory=list)
    created_at: datetime
    published_at: datetime | None = None


class AdminReviewUpdate(BaseModel):
    """审核菜谱入参：通过或驳回，驳回时写原因。"""

    action: Literal["approve", "reject"]
    note: str | None = None
