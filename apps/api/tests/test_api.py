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


def test_recipe_detail_and_favorite(client: TestClient):
    """详情应包含食材/步骤；收藏和取消收藏应幂等返回状态。"""
    feed = client.get("/api/v1/feed/recipes?limit=1").json()
    recipe_id = feed["items"][0]["id"]

    detail = client.get(f"/api/v1/recipes/{recipe_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["ingredients"]
    assert body["steps"]

    fav = client.post(f"/api/v1/recipes/{recipe_id}/favorite")
    assert fav.status_code == 200
    assert fav.json()["favorited"] is True

    unfav = client.delete(f"/api/v1/recipes/{recipe_id}/favorite")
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


def test_recommendations_and_inventory(client: TestClient):
    """演示库存应能产生推荐，并且库存/临期接口可用。"""
    recs = client.get("/api/v1/recipes/recommendations?limit=5")
    assert recs.status_code == 200
    assert isinstance(recs.json(), list)

    inventory = client.get("/api/v1/inventory")
    assert inventory.status_code == 200
    assert len(inventory.json()) >= 1

    expiring = client.get("/api/v1/inventory/expiring?days=7")
    assert expiring.status_code == 200
    assert isinstance(expiring.json(), list)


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
