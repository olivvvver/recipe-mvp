"""接口冒烟测试：覆盖健康检查、广场、详情、收藏、搜索、推荐、库存和管理后台。"""

from fastapi.testclient import TestClient

from app.config import settings

ADMIN_HEADERS = {"X-Admin-Token": settings.admin_token}


def test_health(client: TestClient):
    """健康检查应返回 ok。"""
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_config_and_seed(client: TestClient):
    """配置接口应返回菜谱数量，且投稿开关默认关闭。"""
    res = client.get("/api/v1/config")
    assert res.status_code == 200
    body = res.json()
    assert body["recipe_count"] >= 50
    assert body["ugc_submission_enabled"] is False


def test_plaza_feed(client: TestClient):
    """广场应返回指定数量的菜单，并带下一页游标。"""
    res = client.get("/api/v1/feed/recipes?limit=5")
    assert res.status_code == 200
    body = res.json()
    assert len(body["items"]) == 5
    assert body["next_cursor"] is not None
    assert all(item["title"] for item in body["items"])


def test_recipe_detail_and_favorite(client: TestClient, demo_auth):
    """详情应包含食材/步骤；收藏和取消收藏应幂等返回状态。"""
    headers, _ = demo_auth
    feed = client.get("/api/v1/feed/recipes?limit=1").json()
    recipe_id = feed["items"][0]["id"]

    detail = client.get(f"/api/v1/recipes/{recipe_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["ingredients"]
    assert body["steps"]

    fav = client.post(f"/api/v1/recipes/{recipe_id}/favorite", headers=headers)
    assert fav.status_code == 200
    assert fav.json()["favorited"] is True

    unfav = client.delete(f"/api/v1/recipes/{recipe_id}/favorite", headers=headers)
    assert unfav.status_code == 200
    assert unfav.json()["favorited"] is False


def test_search_by_ingredient_tags(client: TestClient):
    """搜“番茄 鸡蛋”应命中西红柿炒鸡蛋，并带食材标签。"""
    res = client.get("/api/v1/recipes/search", params={"q": "番茄 鸡蛋", "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert body
    titles = [item["title"] for item in body]
    assert "西红柿炒鸡蛋" in titles
    first = body[0]
    assert "番茄" in first["ingredient_tags"]
    assert "鸡蛋" in first["ingredient_tags"]


def test_search_by_category_tag(client: TestClient):
    """搜“主食”应只返回主食分类的菜谱。"""
    res = client.get("/api/v1/recipes/search", params={"q": "主食", "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert body
    assert all(item["category"] == "主食" for item in body)


def test_recommendations_and_inventory(client: TestClient, demo_auth):
    """演示库存应能产生推荐，并且库存/临期接口可用。"""
    headers, _ = demo_auth

    recs = client.get("/api/v1/recipes/recommendations?limit=5", headers=headers)
    assert recs.status_code == 200
    assert isinstance(recs.json(), list)

    inventory = client.get("/api/v1/inventory", headers=headers)
    assert inventory.status_code == 200
    assert len(inventory.json()) >= 1

    expiring = client.get("/api/v1/inventory/expiring?days=7", headers=headers)
    assert expiring.status_code == 200
    assert isinstance(expiring.json(), list)


def test_auth_login_refresh_and_logout(client: TestClient, demo_auth):
    """登录后 /me 可用；刷新会轮换 refresh token，旧 token 失效。"""
    headers, body = demo_auth
    me = client.get("/api/v1/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "demo@example.com"

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": body["refresh_token"]},
    )
    assert refreshed.status_code == 200
    new_body = refreshed.json()
    assert new_body["refresh_token"] != body["refresh_token"]

    reused = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": body["refresh_token"]},
    )
    assert reused.status_code == 401

    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_body["refresh_token"]},
    )
    assert logout.status_code == 200


def test_auth_register_new_user(client: TestClient):
    """新邮箱注册后自动建家庭，并能访问 /me。"""
    import uuid

    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "test123456", "nickname": "测试用户"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["household"]["name"] == "我的家"

    me = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email

    inventory = client.get(
        "/api/v1/inventory",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert inventory.status_code == 200
    assert inventory.json() == []


def test_auth_wechat_mock(client: TestClient, monkeypatch):
    """模拟微信 code2Session：第一次创建用户，第二次复用同一用户。"""
    from app.routers import auth as auth_router

    monkeypatch.setattr(
        auth_router,
        "exchange_wechat_code",
        lambda code: {"openid": "openid-test-001", "unionid": "unionid-test-001"},
    )
    first = client.post("/api/v1/auth/wechat/mp", json={"code": "fake-code"})
    assert first.status_code == 200
    first_body = first.json()

    second = client.post("/api/v1/auth/wechat/mp", json={"code": "fake-code-2"})
    assert second.status_code == 200
    assert second.json()["user"]["id"] == first_body["user"]["id"]


def test_admin_requires_token(client: TestClient):
    """管理接口没有令牌时必须拒绝。"""
    assert client.get("/api/v1/admin/stats").status_code == 401
    assert client.get("/api/v1/admin/stats", headers=ADMIN_HEADERS).status_code == 200


def test_admin_static_page(client: TestClient):
    """管理后台静态页面应能打开。"""
    res = client.get("/admin/")
    assert res.status_code == 200
    assert "管理后台" in res.text


def test_admin_users_and_ban(client: TestClient):
    """用户列表应带注册/登录时间，拉黑后状态变为 banned，再恢复。"""
    users = client.get("/api/v1/admin/users", headers=ADMIN_HEADERS).json()
    assert users
    target = next(user for user in users if user["email"] == "demo@example.com")
    assert "created_at" in target and "last_login_at" in target

    banned = client.patch(
        f"/api/v1/admin/users/{target['id']}/status",
        headers=ADMIN_HEADERS,
        json={"status": "banned"},
    )
    assert banned.status_code == 200
    assert banned.json()["status"] == "banned"

    restored = client.patch(
        f"/api/v1/admin/users/{target['id']}/status",
        headers=ADMIN_HEADERS,
        json={"status": "active"},
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"


def test_admin_feature_flags(client: TestClient):
    """管理后台改开关后，公开 /config 应立即反映。"""
    original = client.get("/api/v1/admin/config", headers=ADMIN_HEADERS).json()
    try:
        changed = client.patch(
            "/api/v1/admin/config",
            headers=ADMIN_HEADERS,
            json={"plaza_enabled": False},
        )
        assert changed.status_code == 200
        assert changed.json()["plaza_enabled"] is False
        assert client.get("/api/v1/config").json()["plaza_enabled"] is False
        assert client.get("/api/v1/feed/recipes").status_code == 404
    finally:
        client.patch(
            "/api/v1/admin/config",
            headers=ADMIN_HEADERS,
            json={"plaza_enabled": original["plaza_enabled"]},
        )


def test_admin_create_and_review_recipe(client: TestClient):
    """新增待审核菜谱 -> 审核通过 -> 公开详情可访问。"""
    created = client.post(
        "/api/v1/admin/recipes",
        headers=ADMIN_HEADERS,
        json={
            "title": "测试番茄炒蛋",
            "description": "后台新增测试菜谱",
            "category": "素菜",
            "ingredients": [
                {"name": "番茄", "amount": 2, "unit": "个", "role": "main"},
                {"name": "鸡蛋", "amount": 3, "unit": "个", "role": "main"},
            ],
            "steps": [{"content": "番茄切块"}, {"content": "炒熟鸡蛋后下番茄"}],
            "publish": False,
        },
    )
    assert created.status_code == 201
    recipe = created.json()
    assert recipe["audit_status"] == "pending"
    assert recipe["status"] == "draft"

    pending = client.get("/api/v1/admin/reviews", headers=ADMIN_HEADERS).json()
    assert any(item["id"] == recipe["id"] for item in pending)

    approved = client.post(
        f"/api/v1/admin/recipes/{recipe['id']}/review",
        headers=ADMIN_HEADERS,
        json={"action": "approve", "note": "测试通过"},
    )
    assert approved.status_code == 200
    assert approved.json()["audit_status"] == "approved"

    detail = client.get(f"/api/v1/recipes/{recipe['id']}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "测试番茄炒蛋"
