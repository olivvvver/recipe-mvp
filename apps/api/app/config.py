"""应用配置。

配置优先从环境变量 / ``.env`` 读取；本地默认使用 SQLite，
生产环境通过 ``DATABASE_URL`` 指向云服务器 PostgreSQL。
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = API_DIR / "data" / "dev.db"


class Settings(BaseSettings):
    """全局配置项：数据库、跨域、自动 seed 和功能开关。"""

    app_name: str = "食橱有方 API"
    api_prefix: str = "/api/v1"
    environment: str = "dev"

    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    cors_origins: str = "*"
    auto_seed: bool = True

    # 登录相关配置
    jwt_secret: str = "dev-jwt-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    wechat_appid: str = ""
    wechat_secret: str = ""

    plaza_enabled: bool = True
    plaza_ads_enabled: bool = False
    ugc_submission_enabled: bool = False

    # 管理后台访问令牌：请求头 X-Admin-Token 必须与它一致。
    # 生产环境务必在 .env 里改成强随机字符串。
    admin_token: str = "dev-admin-token"

    model_config = SettingsConfigDict(
        env_file=API_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """把逗号分隔的 CORS 配置解析成列表；``*`` 表示开发环境放开。"""
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()
