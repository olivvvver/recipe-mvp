"""数据库模型定义。

所有表、字段都带中文注释：
- 表注释放在 ``__table_args__`` 的 ``comment`` 中；
- 字段注释放在 ``mapped_column(..., comment="...")`` 中。

SQLite 不会物理保存注释，但 PostgreSQL 建表时会生成
``COMMENT ON TABLE`` / ``COMMENT ON COLUMN``，方便 DBA 和后台查看。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def new_id() -> str:
    """生成 UUID 字符串主键。"""
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """返回当前 UTC 时间，作为创建/更新时间默认值。"""
    return datetime.now(timezone.utc)


class AppSetting(Base):
    """系统设置表：保存管理后台可修改的功能开关等键值配置。

    功能开关优先读本表，没有记录时回退到环境变量默认值。
    """

    __tablename__ = "app_setting"
    __table_args__ = {"comment": "系统设置表：管理后台功能开关"}

    key: Mapped[str] = mapped_column(
        String(64), primary_key=True, comment="设置键，如 plaza_enabled"
    )
    value: Mapped[str] = mapped_column(
        String(255), comment="设置值，统一存字符串（布尔值存 true/false）"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        comment="更新时间",
    )
    updated_by: Mapped[str | None] = mapped_column(
        String(64), comment="最后修改人（管理员标识）"
    )


class UserIdentity(Base):
    """登录身份表：一个用户可以有微信、邮箱、手机号等多个身份。

    ``provider`` 例如 wechat_mp / email / phone；
    ``external_id`` 对微信是 openid，对邮箱是邮箱地址。
    """

    __tablename__ = "user_identity"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_user_identity"),
        {"comment": "登录身份表：微信/邮箱/手机号等登录方式"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="身份 ID"
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_user.id"), index=True, comment="所属用户 ID"
    )
    provider: Mapped[str] = mapped_column(
        String(32), comment="登录方式：wechat_mp/email/phone"
    )
    external_id: Mapped[str] = mapped_column(
        String(255), comment="外部身份：微信 openid / 邮箱 / 手机号"
    )
    union_id: Mapped[str | None] = mapped_column(
        String(64), comment="微信 unionid（绑定开放平台后才有）"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="绑定时间"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="该身份最近登录时间"
    )


class AuthSession(Base):
    """登录会话表：保存 refresh token 哈希、过期时间和撤销状态。

    只存哈希，不存明文 refresh token；支持 refresh 轮换和主动退出。
    """

    __tablename__ = "auth_session"
    __table_args__ = (
        UniqueConstraint("refresh_token_hash", name="uq_auth_session_refresh"),
        {"comment": "登录会话表：refresh token 哈希与撤销"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="会话 ID（jti）"
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_user.id"), index=True, comment="用户 ID"
    )
    refresh_token_hash: Mapped[str] = mapped_column(
        String(64), index=True, comment="refresh token 的 SHA-256 哈希"
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, comment="refresh token 过期时间"
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="撤销时间；为空表示有效"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="最近使用时间"
    )
    user_agent: Mapped[str | None] = mapped_column(
        String(255), comment="登录设备/客户端标识"
    )
    ip: Mapped[str | None] = mapped_column(
        String(64), comment="登录 IP"
    )


class AppUser(Base):
    """用户表：一个自然人在系统里的主账号。

    微信 openid、邮箱、手机号等登录身份放在 ``user_identity``（后续实现），
    这里只保存账号主体和展示信息。
    """

    __tablename__ = "app_user"
    __table_args__ = {"comment": "用户表：系统账号主体"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="用户 ID（UUID）"
    )
    nickname: Mapped[str] = mapped_column(
        String(64), default="微信用户", comment="昵称"
    )
    avatar_url: Mapped[str | None] = mapped_column(
        String(500), comment="头像地址"
    )
    email: Mapped[str | None] = mapped_column(
        String(255), unique=True, comment="邮箱（H5 登录用）"
    )
    phone: Mapped[str | None] = mapped_column(
        String(32), unique=True, comment="手机号（后续登录/绑定用）"
    )
    password_hash: Mapped[str | None] = mapped_column(
        String(255), comment="密码哈希（邮箱登录用，禁止存明文）"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="active", comment="账号状态：active/disabled"
    )
    default_household_id: Mapped[str | None] = mapped_column(
        String(36), comment="默认家庭 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="最近登录时间"
    )


class Household(Base):
    """家庭表：一个共享库存的用户组。"""

    __tablename__ = "household"
    __table_args__ = {"comment": "家庭表：共享一份食材库存的用户组"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="家庭 ID（UUID）"
    )
    name: Mapped[str] = mapped_column(
        String(64), default="我的家", comment="家庭名称"
    )
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_user.id"), comment="创建者/所有者用户 ID"
    )
    invite_code: Mapped[str] = mapped_column(
        String(12), unique=True, comment="6 位邀请码"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )

    # 家庭下的存放位置，按排序号展示。
    locations: Mapped[list["Location"]] = relationship(
        back_populates="household",
        cascade="all, delete-orphan",
        order_by="Location.sort_order",
        lazy="selectin",
    )


class HouseholdMember(Base):
    """家庭成员表：记录用户属于哪个家庭，以及角色。"""

    __tablename__ = "household_member"
    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_member"),
        {"comment": "家庭成员表：用户与家庭的归属关系"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="成员记录 ID"
    )
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("household.id"), index=True, comment="家庭 ID"
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_user.id"), index=True, comment="用户 ID"
    )
    role: Mapped[str] = mapped_column(
        String(16), default="member", comment="角色：owner/member"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="active", comment="状态：active/left/removed"
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="加入时间"
    )


class Location(Base):
    """存放位置表：如冷藏室、冷冻室、常温橱柜、调料架。"""

    __tablename__ = "location"
    __table_args__ = (
        UniqueConstraint("household_id", "name", name="uq_location_name"),
        {"comment": "存放位置表：家庭内的冰箱/橱柜等位置"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="位置 ID"
    )
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("household.id"), index=True, comment="所属家庭 ID"
    )
    name: Mapped[str] = mapped_column(String(32), comment="位置名称")
    type: Mapped[str] = mapped_column(
        String(16),
        default="other",
        comment="位置类型：fridge/freezer/pantry/seasoning/other/unspecified",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, default=100, comment="排序号，越小越靠前"
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean, default=False, comment="是否系统预设位置（如「未指定」不可删除）"
    )

    household: Mapped[Household] = relationship(back_populates="locations")


class Ingredient(Base):
    """食材字典表：标准食材 SKU，以及别名、分类、默认单位。

    公共食材 ``is_public=true``；家庭自建食材 ``is_public=false`` 且带 household_id。
    """

    __tablename__ = "ingredient"
    __table_args__ = (
        # 公共食材名称全局唯一；家庭私有食材在同一家庭内唯一。
        Index(
            "uq_ingredient_public_name",
            "name",
            unique=True,
            sqlite_where=text("is_public = 1"),
            postgresql_where=text("is_public"),
        ),
        Index(
            "uq_ingredient_private_name",
            "household_id",
            "name",
            unique=True,
            sqlite_where=text("is_public = 0"),
            postgresql_where=text("NOT is_public"),
        ),
        {"comment": "食材字典表：标准食材与别名"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="食材 ID"
    )
    name: Mapped[str] = mapped_column(
        String(64), index=True, comment="标准食材名，如番茄"
    )
    category: Mapped[str] = mapped_column(
        String(16), default="其他", comment="食材分类：蔬菜/肉禽/水产/蛋奶/主食/调料等"
    )
    aliases: Mapped[list] = mapped_column(
        JSON, default=list, comment="别名列表，如番茄的别名：西红柿、洋柿子"
    )
    default_unit: Mapped[str | None] = mapped_column(
        String(16), comment="默认单位，如个/g/ml"
    )
    is_staple: Mapped[bool] = mapped_column(
        Boolean, default=False, comment="是否常备调料/基础食材，推荐时默认家里有"
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否公共食材（false 为家庭私有）"
    )
    household_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="家庭私有食材所属家庭 ID"
    )
    image_url: Mapped[str | None] = mapped_column(
        String(500), comment="食材图片地址"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="active", comment="状态：active/disabled"
    )


class IngredientShelfLife(Base):
    """食材保质期模板表：按食材、存放类型、是否开封给默认天数。"""

    __tablename__ = "ingredient_shelf_life"
    __table_args__ = (
        UniqueConstraint(
            "ingredient_id", "storage_type", "opened_state", name="uq_ingredient_shelf_life"
        ),
        {"comment": "食材保质期模板表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="模板 ID"
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ingredient.id"), index=True, comment="食材 ID"
    )
    storage_type: Mapped[str] = mapped_column(
        String(16), comment="存放类型：fridge/freezer/pantry/seasoning/other"
    )
    opened_state: Mapped[str] = mapped_column(
        String(16), default="unopened", comment="状态：unopened 未开封/opened 已开封"
    )
    days: Mapped[int] = mapped_column(Integer, comment="默认保质期天数")
    note: Mapped[str | None] = mapped_column(String(255), comment="备注")


class IngredientPackage(Base):
    """食材数量模板表：常见包装或份量，如 1 盒鸡蛋=10 个、1 袋米=5kg。"""

    __tablename__ = "ingredient_package"
    __table_args__ = (
        UniqueConstraint("ingredient_id", "label", name="uq_ingredient_package"),
        {"comment": "食材数量/包装模板表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="模板 ID"
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ingredient.id"), index=True, comment="食材 ID"
    )
    label: Mapped[str] = mapped_column(
        String(64), comment="模板名称，如 1 盒、1 袋"
    )
    quantity: Mapped[float] = mapped_column(Float, comment="数量")
    unit: Mapped[str] = mapped_column(String(16), comment="单位")
    is_default: Mapped[bool] = mapped_column(
        Boolean, default=False, comment="是否默认模板"
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=100, comment="排序号")


class Recipe(Base):
    """菜谱/菜单表：一道菜的做法、食材、步骤和运营字段。

    本产品的「菜单广场」直接复用本表，不单独建 menu 表。
    """

    __tablename__ = "recipe"
    __table_args__ = {"comment": "菜谱表：单道菜的做法与运营信息，菜单广场复用"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="菜谱 ID"
    )
    title: Mapped[str] = mapped_column(
        String(120), index=True, comment="菜名，如西红柿炒鸡蛋"
    )
    description: Mapped[str | None] = mapped_column(
        Text, comment="菜谱简介/卖点"
    )
    cover_image: Mapped[str | None] = mapped_column(
        String(500), comment="封面图地址；为空时前端用分类渐变占位"
    )
    category: Mapped[str] = mapped_column(
        String(16), index=True, comment="分类：素菜/荤菜/主食/汤羹/早餐/水产等"
    )
    cuisine: Mapped[str] = mapped_column(
        String(32), default="家常菜", comment="菜系，如家常菜/川菜/粤菜"
    )
    difficulty: Mapped[str] = mapped_column(
        String(16), default="中等", comment="难度：简单/中等/困难"
    )
    prep_min: Mapped[int] = mapped_column(
        Integer, default=5, comment="准备时间（分钟）"
    )
    cook_min: Mapped[int] = mapped_column(
        Integer, default=15, comment="烹饪时间（分钟）"
    )
    total_min: Mapped[int] = mapped_column(
        Integer, default=20, comment="总时间（分钟）"
    )
    servings: Mapped[float] = mapped_column(
        Float, default=1, comment="默认份数/人份"
    )
    calories: Mapped[int | None] = mapped_column(
        Integer, comment="热量（大卡/份）"
    )
    tags: Mapped[list] = mapped_column(
        JSON, default=list, comment="场景标签列表：快手菜/下饭菜/减脂餐等"
    )
    ingredient_tags: Mapped[list] = mapped_column(
        JSON, default=list, comment="食材标签列表：番茄/鸡蛋/玉米等，用于搜索"
    )

    source_type: Mapped[str] = mapped_column(
        String(16), default="builtin", comment="来源类型：builtin/user/link_import"
    )
    source_url: Mapped[str | None] = mapped_column(
        String(500), comment="来源链接"
    )
    source_author: Mapped[str | None] = mapped_column(
        String(120), comment="来源作者/贡献者"
    )
    license: Mapped[str | None] = mapped_column(
        String(32), comment="内容许可，如 Unlicense"
    )
    visibility: Mapped[str] = mapped_column(
        String(16),
        default="public",
        index=True,
        comment="可见性：public/household/private",
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="published",
        index=True,
        comment="状态：draft/published/archived",
    )
    audit_status: Mapped[str] = mapped_column(
        String(16),
        default="approved",
        index=True,
        comment="审核状态：none/pending/approved/rejected",
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="用户自定义菜谱的作者 ID"
    )
    household_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="家庭可见菜谱所属家庭 ID"
    )

    is_official: Mapped[bool] = mapped_column(
        Boolean, default=True, index=True, comment="是否官方内容"
    )
    is_featured: Mapped[bool] = mapped_column(
        Boolean, default=False, index=True, comment="是否精选"
    )
    featured_weight: Mapped[float] = mapped_column(
        Float, default=1.0, comment="精选权重，用于广场加权随机"
    )
    season_tags: Mapped[list] = mapped_column(
        JSON, default=list, comment="季节标签，如春季/夏季"
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, comment="发布时间"
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="用户投稿时间"
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        String(36), comment="审核人用户 ID"
    )
    review_note: Mapped[str | None] = mapped_column(
        Text, comment="审核备注/驳回原因"
    )

    view_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="浏览次数"
    )
    favorite_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="收藏次数"
    )
    cook_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="被做菜次数"
    )
    report_count: Mapped[int] = mapped_column(
        Integer, default=0, comment="被举报次数"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        comment="更新时间",
    )

    # 菜谱食材和步骤，读取详情时一次性加载。
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.sort_order",
        lazy="selectin",
    )
    steps: Mapped[list["RecipeStep"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeStep.step_no",
        lazy="selectin",
    )


class RecipeIngredient(Base):
    """菜谱食材明细表：一道菜需要哪些食材、用量和角色。"""

    __tablename__ = "recipe_ingredient"
    __table_args__ = {"comment": "菜谱食材明细表"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="明细 ID"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="所属菜谱 ID"
    )
    ingredient_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("ingredient.id"),
        index=True,
        comment="标准食材 ID；允许为空以兼容无法映射的调料",
    )
    raw_name: Mapped[str] = mapped_column(
        String(120), comment="原始展示名，如「西红柿」"
    )
    amount: Mapped[float | None] = mapped_column(
        Float, comment="用量；为空表示适量/少许"
    )
    unit: Mapped[str | None] = mapped_column(
        String(16), comment="单位，如个/g/ml"
    )
    role: Mapped[str] = mapped_column(
        String(16),
        default="main",
        comment="角色：main 主料/secondary 辅料/seasoning 调料/optional 可选",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, default=100, comment="展示排序号"
    )

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient | None] = relationship(lazy="joined")


class RecipeStep(Base):
    """菜谱步骤表：按顺序保存做法。"""

    __tablename__ = "recipe_step"
    __table_args__ = {"comment": "菜谱步骤表"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="步骤 ID"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="所属菜谱 ID"
    )
    step_no: Mapped[int] = mapped_column(Integer, comment="步骤序号，从 1 开始")
    content: Mapped[str] = mapped_column(Text, comment="步骤文字")
    image_url: Mapped[str | None] = mapped_column(
        String(500), comment="步骤图地址"
    )
    duration_min: Mapped[int | None] = mapped_column(
        Integer, comment="该步骤预计耗时（分钟）"
    )

    recipe: Mapped[Recipe] = relationship(back_populates="steps")


class InventoryBatch(Base):
    """库存批次表：同一食材可以有多批，分别记录位置、数量和到期日。"""

    __tablename__ = "inventory_batch"
    __table_args__ = (
        Index(
            "ix_inventory_household_status_expiry",
            "household_id",
            "status",
            "expiry_date",
        ),
        Index("ix_inventory_household_ingredient", "household_id", "ingredient_id"),
        {"comment": "库存批次表：同一食材的多批次库存"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="批次 ID"
    )
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("household.id"), index=True, comment="所属家庭 ID"
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("ingredient.id"),
        index=True,
        comment="食材 ID",
    )
    location_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("location.id"), index=True, comment="存放位置 ID"
    )
    quantity: Mapped[float] = mapped_column(
        Float, default=0, comment="当前剩余数量"
    )
    unit: Mapped[str | None] = mapped_column(String(16), comment="数量单位")
    production_date: Mapped[date | None] = mapped_column(
        Date, comment="生产日期"
    )
    shelf_life_days: Mapped[int | None] = mapped_column(
        Integer, comment="保质期天数"
    )
    expiry_date: Mapped[date | None] = mapped_column(
        Date, index=True, comment="到期日（计算/手填后的实际到期日）"
    )
    purchase_date: Mapped[date | None] = mapped_column(
        Date, comment="购买日期"
    )
    opened_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="开封时间"
    )
    after_opening_days: Mapped[int | None] = mapped_column(
        Integer, comment="开封后可保存天数"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        index=True,
        comment="状态：active 在库/finished 用完/discarded 报废",
    )
    expiry_source: Mapped[str] = mapped_column(
        String(16),
        default="manual",
        comment="到期日来源：manual/production/purchase/opened/none",
    )
    note: Mapped[str | None] = mapped_column(
        String(255), comment="备注"
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), comment="创建人用户 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        comment="更新时间",
    )

    ingredient: Mapped[Ingredient] = relationship(lazy="joined")
    location: Mapped[Location | None] = relationship(lazy="joined")


class ConsumptionLog(Base):
    """库存流水表：记录入库、使用、报废、开封、调整等数量变化。"""

    __tablename__ = "consumption_log"
    __table_args__ = {"comment": "库存流水表：所有数量变化留痕"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="流水 ID"
    )
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("household.id"), index=True, comment="家庭 ID"
    )
    batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("inventory_batch.id"),
        index=True,
        comment="关联批次 ID",
    )
    ingredient_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="食材 ID"
    )
    action: Mapped[str] = mapped_column(
        String(16), comment="动作：add/use/discard/open/adjust/restore"
    )
    delta_quantity: Mapped[float | None] = mapped_column(
        Float, comment="数量变化量，正数增加、负数减少"
    )
    unit: Mapped[str | None] = mapped_column(String(16), comment="单位")
    recipe_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="关联菜谱 ID（做菜扣库存时记录）"
    )
    note: Mapped[str | None] = mapped_column(
        String(255), comment="备注"
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), comment="操作人用户 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, comment="操作时间"
    )


class RecipeFavorite(Base):
    """菜谱收藏表：用户与菜谱的收藏关系。"""

    __tablename__ = "recipe_favorite"
    __table_args__ = (
        UniqueConstraint("user_id", "recipe_id", name="uq_recipe_favorite"),
        {"comment": "菜谱收藏表"},
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="收藏记录 ID"
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("app_user.id"), index=True, comment="用户 ID"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="菜谱 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="收藏时间"
    )


class ShoppingListItem(Base):
    """购物清单表：缺料、手动添加、低库存生成的待买条目。"""

    __tablename__ = "shopping_list_item"
    __table_args__ = {"comment": "购物清单表"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="清单项 ID"
    )
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("household.id"), index=True, comment="家庭 ID"
    )
    ingredient_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="食材 ID"
    )
    raw_name: Mapped[str] = mapped_column(
        String(120), comment="展示名称"
    )
    quantity: Mapped[float | None] = mapped_column(
        Float, comment="数量"
    )
    unit: Mapped[str | None] = mapped_column(String(16), comment="单位")
    note: Mapped[str | None] = mapped_column(
        String(255), comment="备注"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="todo", comment="状态：todo 待买/done 已买"
    )
    source: Mapped[str] = mapped_column(
        String(16), default="manual", comment="来源：manual/recipe/low_stock"
    )
    recipe_id: Mapped[str | None] = mapped_column(
        String(36), comment="来源菜谱 ID"
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), comment="创建人用户 ID"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="创建时间"
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="完成时间"
    )


class RecipeSubmission(Base):
    """用户投稿表：预留的用户公开投稿与审核记录。

    功能开关 ``UGC_SUBMISSION_ENABLED`` 默认关闭；主体升级后再启用。
    """

    __tablename__ = "recipe_submission"
    __table_args__ = {"comment": "用户投稿审核表（预留）"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="投稿 ID"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="菜谱 ID"
    )
    submitted_by: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_user.id"),
        index=True,
        comment="投稿用户 ID",
    )
    snapshot: Mapped[dict | None] = mapped_column(
        JSON, comment="提交时的菜谱快照，便于回滚和申诉"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        index=True,
        comment="状态：pending/approved/rejected/withdrawn",
    )
    reviewed_by: Mapped[str | None] = mapped_column(
        String(36), comment="审核人用户 ID"
    )
    review_note: Mapped[str | None] = mapped_column(
        Text, comment="审核备注/驳回原因"
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="提交时间"
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="审核时间"
    )


class FeedExposure(Base):
    """广场曝光表：记录每次推荐曝光，用于去重和计算点击/收藏率。"""

    __tablename__ = "feed_exposure"
    __table_args__ = {"comment": "菜单广场曝光日志表"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="曝光 ID"
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="用户 ID；未登录为空"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="菜谱 ID"
    )
    scene: Mapped[str] = mapped_column(
        String(16), default="plaza", comment="场景：plaza 广场/home 首页"
    )
    request_id: Mapped[str] = mapped_column(
        String(36), index=True, comment="单次请求 ID，用于串联曝光"
    )
    position: Mapped[int] = mapped_column(
        Integer, default=0, comment="在列表中的位置，从 0 开始"
    )
    exposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True, comment="曝光时间"
    )


class RecipeReport(Base):
    """菜谱举报表：用户举报侵权、违规或低质内容。"""

    __tablename__ = "recipe_report"
    __table_args__ = {"comment": "菜谱举报表（投稿开启后启用）"}

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_id, comment="举报 ID"
    )
    recipe_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("recipe.id"), index=True, comment="被举报菜谱 ID"
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), index=True, comment="举报人用户 ID"
    )
    reason: Mapped[str] = mapped_column(
        String(64), comment="举报原因：侵权/违规/低质/其他"
    )
    detail: Mapped[str | None] = mapped_column(
        Text, comment="举报补充说明"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        index=True,
        comment="处理状态：pending/resolved/dismissed",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, comment="举报时间"
    )
    handled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="处理时间"
    )
