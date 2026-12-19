# 食橱有方 · MVP

家庭食材库存 + 菜单广场。微信小程序 / H5 共用一套 uni-app 代码，后端 FastAPI + PostgreSQL（本地默认 SQLite，方便先跑起来）。

需求基线见 [`docs/需求文档.md`](docs/需求文档.md)。

## 当前进度

- [x] 从 HowToCook（Unlicense）导入 50 道菜、140+ 个去重食材
- [x] 食材标签 + 分类标签：番茄/鸡蛋/玉米/瘦肉、主食/减脂餐/快手菜
- [x] 多词 AND 搜索：`番茄 鸡蛋` → 西红柿炒鸡蛋；支持别名、连续中文拆分
- [x] FastAPI 骨架：健康检查、配置、菜单广场、菜谱详情、收藏、库存、位置、家庭
- [x] 首页推荐：按库存匹配主料 + 临期加权 + 缺料提示
- [x] 菜单广场：官方内容、加权随机、分类筛选、标签搜索、下拉刷新、收藏
- [x] uni-app H5 / 微信小程序骨架，H5 已编译通过
- [x] 本地 SQLite 自动建表 + seed；`DATABASE_URL` 可切云 PostgreSQL
- [x] Docker Compose（PostgreSQL + API）
- [x] 投稿/审核字段与开关已预留，`ugc_submission_enabled=false`
- [x] 管理后台：概览、用户注册/登录时间、拉黑/恢复、功能开关、新增菜谱、审核菜谱
- [x] 功能开关改为数据库存储（`app_setting`），后台修改立即生效
- [x] 真实登录：微信小程序 `code2Session`、H5 邮箱注册/登录
- [x] JWT access 30 分钟 + refresh 30 天，refresh 轮换、退出撤销、拉黑拦截
- [x] 新用户自动创建家庭和预设位置；演示账号 `demo@example.com / demo123456`（仅 dev）
- [x] 库存写入闭环：食材搜索、私有食材、保质期/数量模板、新增/编辑/开封/用完/报废、位置管理
- [ ] 微信真机联调：需要填 `WECHAT_APPID` / `WECHAT_SECRET`
- [ ] 做菜扣库存、购物清单、临期订阅消息、扫码
- [ ] 用户投稿入口、广告 SDK

## 开发约定

- **数据库注释**：所有表注释、字段注释都写在 `apps/api/app/models.py` 的 `comment` 里。PostgreSQL 建表时会自动生成 `COMMENT ON TABLE` / `COMMENT ON COLUMN`；SQLite 会忽略注释，但不影响本地开发。
- **后端注释**：每个类、函数、接口都写中文 docstring，说明“这个类是干嘛的、这个方法做什么”。
- **前端注释**：每个接口定义、工具函数、页面核心逻辑都写中文注释，避免只靠命名猜意图。
- **数据变更**：修改表结构后本地执行 `python -m app.seed --reset` 重建 SQLite；生产环境后续接 Alembic 迁移。

## 目录

```text
recipe-mvp/
├── apps/
│   ├── api/                 # FastAPI + SQLAlchemy
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── models.py
│   │   │   ├── schemas.py
│   │   │   ├── seed.py
│   │   │   └── routers/
│   │   └── tests/
│   └── mobile/              # uni-app（Vue3 + TS）
│       └── src/
│           ├── pages/
│           ├── components/
│           └── api/
├── data/
│   ├── raw/                 # 原始 Markdown（本地生成，不入库）
│   └── seed/                # recipes.json / ingredients.json
├── scripts/
│   ├── fetch_howtocook.py   # 抓取 + 解析 + 生成 seed
│   └── recipe_sources.json  # 50 道菜清单
├── infra/
│   └── docker-compose.yml
└── docs/
    └── 需求文档.md
```

## 快速开始

### 1. 后端（本地 SQLite）

```bash
cd apps/api

# 首次：创建虚拟环境并安装依赖
uv venv .venv --python 3.11
uv pip install --python .venv/Scripts/python.exe \
  fastapi "uvicorn[standard]" sqlalchemy pydantic pydantic-settings \
  "psycopg[binary]" pytest httpx

# 导入 50 道菜 + 演示家庭/库存
.venv/Scripts/python.exe -m app.seed

# 启动
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

打开 <http://127.0.0.1:8000/docs> 看接口文档。

默认数据库：`apps/api/data/dev.db`。首次启动时 `AUTO_SEED=true` 会自动建表并导入 seed。

### 2. 切到云服务器 PostgreSQL

先在 `apps/api/.env` 写连接串：

```env
DATABASE_URL=postgresql+psycopg://user:password@your-host:5432/recipe?sslmode=require
AUTO_SEED=true
```

> 密码里如果有 `@`、`#`、`/` 等字符，需要先 URL 编码；也可以改用 `PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE` 环境变量，让脚本自动拼连接串。

用建表脚本创建数据库、表、中文注释，并导入 50 道菜：

```bash
# 在仓库根目录执行；使用 apps/api 的虚拟环境
apps/api/.venv/Scripts/python.exe scripts/init_postgres.py --create-db --seed
```

如果当前数据库用户没有 `CREATEDB` 权限，先在云数据库控制台创建 `recipe` 库，然后去掉 `--create-db`：

```bash
apps/api/.venv/Scripts/python.exe scripts/init_postgres.py --seed
```

脚本会：

1. 检查/创建目标数据库；
2. 按模型建 15 张表；
3. 同步 173 条表/字段中文注释；
4. 可选导入 50 道菜和演示家庭/库存。

启动后端：

```bash
cd apps/api
.venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

云服务器上也可以直接用 Docker Compose：

```bash
cd infra
docker compose up -d --build
```

生产环境务必改掉 `docker-compose.yml` 里的数据库密码，并把 `CORS_ORIGINS` 收窄到你的域名。

**网络建议**：不要把 PostgreSQL 的 5432 端口直接暴露到公网。优先用 SSH 隧道：

```bash
ssh -L 5432:127.0.0.1:5432 user@your-server
```

然后本机连接 `127.0.0.1:5432` 即可；或者在云安全组里只放行你当前的公网 IP。

### 3. H5

```bash
cd apps/mobile
npm install
npm run dev:h5
```

默认请求 `http://127.0.0.1:8000/api/v1`。如需修改，复制 `.env.example` 为 `.env`，改 `VITE_API_BASE`。

H5 打开后可以用演示账号登录：

```text
邮箱：demo@example.com
密码：demo123456
```

演示密码只在 `APP_ENV=dev` 时由 seed 写入；生产环境请改成 `APP_ENV=prod`，不要让演示账号带默认密码。

### 4. 微信小程序

```bash
cd apps/mobile
npm run dev:mp-weixin
```

用微信开发者工具打开 `apps/mobile/dist/dev/mp-weixin`：

- 填自己的 AppID（`src/manifest.json` 的 `mp-weixin.appid`）；
- 开发阶段勾选「不校验合法域名」；
- 正式发布前把后端域名加入 `request` 合法域名，并完成 ICP 备案 / 小程序备案。

## 核心接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/auth/register` | 邮箱注册并返回 token |
| POST | `/api/v1/auth/login` | 邮箱登录 |
| POST | `/api/v1/auth/wechat/mp` | 微信小程序 code 登录 |
| POST | `/api/v1/auth/refresh` | 刷新 token（轮换） |
| POST | `/api/v1/auth/logout` | 撤销 refresh token |
| GET | `/api/v1/health` | 健康检查 |
| GET | `/api/v1/config` | 功能开关 + 菜谱数量 |
| GET | `/api/v1/feed/recipes?limit=12&category=素菜&cursor=1` | 菜单广场加权随机 |
| GET | `/api/v1/recipes/{id}` | 菜谱详情（含食材标签） |
| GET | `/api/v1/recipes/search?q=番茄 鸡蛋&limit=20` | 食材/标签多词 AND 搜索 |
| GET | `/api/v1/recipes/recommendations?limit=6` | 按库存推荐 |
| GET | `/api/v1/recipes/favorites` | 我的收藏 |
| POST/DELETE | `/api/v1/recipes/{id}/favorite` | 收藏/取消 |
| GET | `/api/v1/inventory` | 库存列表 |
| GET | `/api/v1/inventory/expiring?days=7` | 临期列表 |
| GET | `/api/v1/inventory/batches/{id}` | 批次详情 |
| POST | `/api/v1/inventory/batches` | 新增批次 |
| PATCH | `/api/v1/inventory/batches/{id}` | 修改数量/位置/到期日/备注 |
| POST | `/api/v1/inventory/batches/{id}/open` | 开封并重算到期日 |
| POST | `/api/v1/inventory/batches/{id}/finish` | 用完 |
| POST | `/api/v1/inventory/batches/{id}/discard` | 报废 |
| GET | `/api/v1/ingredients?q=牛奶` | 食材搜索（公共 + 家庭私有） |
| GET | `/api/v1/ingredients/{id}/templates` | 保质期/数量模板 |
| POST | `/api/v1/ingredients/private` | 创建家庭私有食材 |
| GET/POST | `/api/v1/locations` | 位置列表/新增 |
| PATCH/DELETE | `/api/v1/locations/{id}` | 修改/删除位置 |
| GET | `/api/v1/households/current` | 当前家庭 |
| GET | `/api/v1/me` | 当前用户（演示账号） |

## 管理后台

浏览器打开 <http://127.0.0.1:8000/admin/>，输入 `apps/api/.env` 里的 `ADMIN_TOKEN`。

后台功能：

- **概览**：用户数、正常/拉黑用户、菜谱数、待审核、收藏、库存批次、家庭数；
- **用户**：查看注册时间、最近登录时间、家庭数、收藏数，拉黑/恢复用户；
- **菜谱**：搜索全部菜谱（含草稿/待审核/已发布），新增菜谱；
- **审核**：待审核菜谱列表，通过并发布或填写原因驳回；
- **功能开关**：菜单广场、广告位、用户投稿，修改后立即生效，不需要重启。

管理接口统一要求请求头：

```http
X-Admin-Token: <ADMIN_TOKEN>
```

主要接口：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/admin/stats` | 概览统计 |
| GET | `/api/v1/admin/users` | 用户列表（注册/登录时间） |
| PATCH | `/api/v1/admin/users/{id}/status` | 拉黑/恢复 |
| GET/PATCH | `/api/v1/admin/config` | 读取/修改功能开关 |
| GET | `/api/v1/admin/recipes` | 全部菜谱 |
| POST | `/api/v1/admin/recipes` | 新增菜谱 |
| GET | `/api/v1/admin/reviews` | 待审核列表 |
| POST | `/api/v1/admin/recipes/{id}/review` | 通过/驳回 |

> 安全提醒：`/admin/` 页面本身是公开静态页，但所有管理接口都校验令牌。部署到公网前务必修改 `.env` 的 `ADMIN_TOKEN`，并尽量用 IP 白名单或 VPN 限制后台访问。

## 数据来源与许可

- 菜谱来自 [HowToCook](https://github.com/Anduin2017/HowToCook)，**Unlicense（公有领域，可商用）**。
- 每道菜保留 `source_url`、`source_author`、`license` 字段。
- 旧项目里的 CookLikeHOC 数据未声明许可，本 MVP 没有使用，商用前需单独取得授权。
- 菜谱图片暂未使用，前端用分类渐变色 + emoji 占位，避免图片版权问题。

已有 P0-1 的 PostgreSQL 库升级到 P0-2（补模板表、调整食材唯一索引、导入模板）：

```bash
apps/api/.venv/Scripts/python.exe scripts/migrate_p0_2.py
```

重新生成 seed：

```bash
# 优先读取本地镜像（默认 ../.cache/HowToCook-gitee）
python scripts/fetch_howtocook.py

# 或指定镜像目录
HOWTOCOOK_DIR=/path/to/HowToCook python scripts/fetch_howtocook.py
```

## 功能开关

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `PLAZA_ENABLED` | true | 菜单广场，管理后台修改后以数据库值为准 |
| `PLAZA_ADS_ENABLED` | false | 广告位（当前只展示占位提示） |
| `UGC_SUBMISSION_ENABLED` | false | 用户投稿。**主体升级前保持 false** |
| `AUTO_SEED` | true | 数据库为空时自动导入 seed |
| `ADMIN_TOKEN` | dev-admin-token | 管理后台令牌；生产环境务必改成强随机字符串 |
| `APP_ENV` | dev | `dev` 会给演示账号写 `demo123456`；生产设为 `prod` |
| `JWT_SECRET` | dev-jwt-secret-change-me | access token 签名密钥，生产必须换成长随机串 |
| `ACCESS_TOKEN_MINUTES` | 30 | access token 有效期 |
| `REFRESH_TOKEN_DAYS` | 30 | refresh token 有效期 |
| `WECHAT_APPID` / `WECHAT_SECRET` | 空 | 微信小程序登录配置；不填则微信登录返回 503 |

## 已知限制（骨架版）

- 微信小程序登录接口已完成，但需要填 `WECHAT_APPID` / `WECHAT_SECRET` 才能真机联调；未配置时返回 503。
- 管理后台目前是单令牌认证，没有管理员账号体系和操作审计；正式运营前建议补上。
- access token 撤销依赖短有效期；主动退出只撤销 refresh token。
- 做菜扣库存、购物清单、临期订阅消息、扫码、广告 SDK 尚未实现。
- 推荐目前只判断“有没有”，未严格校验数量是否足够；单位换算后续补。
- 食材标签由解析脚本自动生成，个别菜谱可能残留非食材词，后续在管理后台校正。
- 搜索目前是内存打分，适合 50–2000 道菜；规模再大再上 PostgreSQL 全文/向量检索。
- H5 构建产物在 `apps/mobile/dist/build/h5`，微信小程序在 `apps/mobile/dist/dev/mp-weixin`。

## 下一步建议

1. 在云服务器把 PostgreSQL 跑起来，把 `DATABASE_URL` 切过去，确认 seed 正常。
2. 补微信登录 + H5 邮箱登录，替换演示账号。
3. 做 P0-3：做菜扣库存、缺料进购物清单、买回一键入库。
4. 做 P0-4：临期订阅消息提醒。
5. 主体升级后再打开 `UGC_SUBMISSION_ENABLED`，接审核后台。
