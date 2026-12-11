"""在 PostgreSQL 上初始化数据库。

功能：
1. 可选自动创建目标数据库（``--create-db``）；
2. 按 SQLAlchemy 模型建表；
3. 同步所有表/字段的中文注释；
4. 可选导入 50 道菜和演示家庭/库存（``--seed``）。

用法：
    # 方式一：显式传连接串
    python scripts/init_postgres.py --database-url "postgresql+psycopg://user:pass@host:5432/recipe" --create-db --seed

    # 方式二：使用环境变量
    set PGHOST=...
    set PGPORT=5432
    set PGUSER=...
    set PGPASSWORD=...
    set PGDATABASE=recipe
    python scripts/init_postgres.py --create-db --seed

脚本不会打印密码，也不会删除任何已有表。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote, quote_plus

# 保证从仓库根目录执行时也能 import apps/api 下的 app 包。
API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

# 读取 apps/api/.env，让脚本和 API 应用使用同一份连接配置。
from dotenv import load_dotenv  # noqa: E402

load_dotenv(API_DIR / ".env")

from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.schema import SetColumnComment, SetTableComment


def resolve_database_url(explicit: str | None) -> str:
    """按优先级解析连接串：命令行 > DATABASE_URL > PG* 环境变量。"""
    if explicit:
        return explicit
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]

    host = os.getenv("PGHOST")
    user = os.getenv("PGUSER")
    database = os.getenv("PGDATABASE")
    if not host or not user or not database:
        raise SystemExit(
            "缺少数据库连接信息。请传 --database-url，或设置 "
            "PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE。"
        )

    port = os.getenv("PGPORT", "5432")
    password = quote_plus(os.getenv("PGPASSWORD", ""))
    user_q = quote_plus(user)
    db_q = quote(database, safe="")
    url = f"postgresql+psycopg://{user_q}:{password}@{host}:{port}/{db_q}"
    sslmode = os.getenv("PGSSLMODE")
    if sslmode:
        url += f"?sslmode={quote_plus(sslmode)}"
    return url


def mask_url(url: str) -> str:
    """隐藏密码后再展示，避免日志泄露。"""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return "postgresql+psycopg://***"


def create_database_if_needed(url: str) -> None:
    """目标库不存在时，连接到 postgres 库并创建它。

    需要当前用户有 CREATEDB 权限；云数据库也可以先在控制台建库，
    然后不传 ``--create-db`` 直接建表。
    """
    target = make_url(url)
    dbname = target.database
    if not dbname:
        raise SystemExit("连接串里缺少数据库名。")

    probe = create_engine(url, pool_pre_ping=True)
    try:
        with probe.connect():
            print(f"数据库已存在：{dbname}")
            return
    except OperationalError as exc:
        message = str(exc)
        if "does not exist" not in message and "InvalidCatalogName" not in message:
            raise
    finally:
        probe.dispose()

    maintenance_url = target.set(database="postgres")
    maintenance = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    safe_dbname = dbname.replace('"', '""')
    try:
        with maintenance.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{safe_dbname}"'))
        print(f"已创建数据库：{dbname}")
    except OperationalError as exc:
        raise SystemExit(
            f"创建数据库失败：{exc}\n"
            "如果当前用户没有 CREATEDB 权限，请先在云数据库控制台创建目标库，"
            "然后去掉 --create-db 重新执行。"
        ) from exc
    finally:
        maintenance.dispose()


def sync_comments(engine) -> tuple[int, int]:
    """把模型里的表注释/字段注释同步到 PostgreSQL。

    返回（表注释数，字段注释数）。已存在的表也会补注释。
    """
    from app.db import Base
    from app import models  # noqa: F401  确保所有模型已注册

    table_count = 0
    column_count = 0
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.comment:
                conn.execute(SetTableComment(table))
                table_count += 1
            for column in table.columns:
                if column.comment:
                    conn.execute(SetColumnComment(column))
                    column_count += 1
    return table_count, column_count


def comment_stats(engine) -> tuple[int, int]:
    """查询当前 schema 下已有的表注释和字段注释数量。"""
    sql = text(
        """
        SELECT
          count(*) FILTER (WHERE d.objsubid = 0) AS table_comments,
          count(*) FILTER (WHERE d.objsubid > 0) AS column_comments
        FROM pg_description d
        JOIN pg_class c ON c.oid = d.objoid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = current_schema()
        """
    )
    with engine.connect() as conn:
        row = conn.execute(sql).one()
    return int(row[0]), int(row[1])


def main() -> None:
    """脚本入口：建库、建表、同步注释、按需导入 seed。"""
    parser = argparse.ArgumentParser(description="初始化 PostgreSQL 数据库")
    parser.add_argument("--database-url", help="postgresql+psycopg://... 连接串")
    parser.add_argument("--create-db", action="store_true", help="目标库不存在时自动创建")
    parser.add_argument("--seed", action="store_true", help="导入 50 道菜和演示数据")
    args = parser.parse_args()

    url = resolve_database_url(args.database_url)
    # 必须在导入 app.config / app.db 之前写入环境变量。
    os.environ["DATABASE_URL"] = url
    print(f"连接：{mask_url(url)}")

    if args.create_db:
        create_database_if_needed(url)

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            version = conn.execute(text("SELECT version()")).scalar()
        print(f"连接成功：{version}")

        # 导入应用模型并建表。
        from app.db import Base
        from app import models  # noqa: F401

        Base.metadata.create_all(bind=engine)
        tables = inspect(engine).get_table_names()
        print(f"建表完成：{len(tables)} 张表")
        for name in sorted(tables):
            print(f"  - {name}")

        table_comments, column_comments = sync_comments(engine)
        print(f"注释同步：{table_comments} 张表注释，{column_comments} 个字段注释")
        db_table_comments, db_column_comments = comment_stats(engine)
        print(f"数据库现有：{db_table_comments} 张表注释，{db_column_comments} 个字段注释")

        if args.seed:
            from app.seed import seed_database
            from app.db import SessionLocal
            from app.flags import ensure_default_settings

            with SessionLocal() as db:
                seed_database(db)
                ensure_default_settings(db)
            print("种子数据和默认功能开关导入完成。")
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
