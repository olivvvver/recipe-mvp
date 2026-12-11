"""测试夹具：每个测试会话使用独立的临时 SQLite 数据库。"""

import os
import tempfile
from pathlib import Path

import pytest

# 在导入应用前配置独立的临时 SQLite 数据库。
DB_PATH = Path(tempfile.mkdtemp(prefix="recipe-mvp-test-")) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ["AUTO_SEED"] = "true"
os.environ["CORS_ORIGINS"] = "*"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    """创建 FastAPI 测试客户端，并在启动时自动建表/导入种子数据。"""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def demo_auth(client):
    """登录演示账号，返回 Authorization 头和登录响应。"""
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "demo@example.com", "password": "demo123456"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body
