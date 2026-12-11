# 后端镜像：Python 3.11 + FastAPI。
# 构建上下文是 recipe-mvp 根目录，因此需要同时拷贝 apps/api 和 data/seed。
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

# 只安装运行必需依赖，不装测试工具。
COPY apps/api/pyproject.toml /app/pyproject.toml
RUN pip install --no-cache-dir \
    fastapi "uvicorn[standard]" sqlalchemy pydantic pydantic-settings \
    "psycopg[binary]" "argon2-cffi" "PyJWT" "httpx"

# 应用代码和种子数据。
COPY apps/api/app /app/app
COPY data/seed /data/seed

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
