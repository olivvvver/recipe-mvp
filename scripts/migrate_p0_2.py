"""P0-2 一次性迁移脚本（不使用 Alembic）。

做三件事：
1. 建新表：ingredient_shelf_life、ingredient_package；
2. PostgreSQL：把 ingredient.name 的全局唯一索引改成
   “公共食材名唯一 + 同家庭私有食材名唯一”；
3. 导入常见食材的保质期/数量模板。

只针对 PostgreSQL 的唯一索引调整；本地 SQLite 请用 ``python -m app.seed --reset`` 重建。
"""

from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(API_DIR / ".env")

from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine, init_db  # noqa: E402
from app.seed import seed_templates  # noqa: E402


def migrate_constraints() -> None:
    """调整 ingredient 的唯一索引；幂等，可重复执行。"""
    if engine.dialect.name != "postgresql":
        print("当前不是 PostgreSQL，跳过唯一索引迁移；本地 SQLite 请执行 seed --reset。")
        return
    with engine.begin() as conn:
        # 旧模型是 name 全局唯一索引 ix_ingredient_name。
        conn.execute(text("DROP INDEX IF EXISTS ix_ingredient_name"))
        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_ingredient_name ON ingredient (name)")
        )
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_ingredient_public_name "
                "ON ingredient (name) WHERE is_public"
            )
        )
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_ingredient_private_name "
                "ON ingredient (household_id, name) WHERE NOT is_public"
            )
        )
    print("ingredient 唯一索引迁移完成。")


def main() -> None:
    """执行建表 + 约束迁移 + 模板 seed。"""
    init_db()
    migrate_constraints()
    with SessionLocal() as db:
        shelf_count, package_count = seed_templates(db)
        db.commit()
    print(f"模板导入完成：{shelf_count} 条保质期模板，{package_count} 条数量模板。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
