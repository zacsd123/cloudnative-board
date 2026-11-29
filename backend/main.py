"""게시판 REST API (FastAPI + PostgreSQL)."""
import os
import socket
import time

import psycopg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

APP_VERSION = os.getenv("APP_VERSION", "dev")
POD_NAME = os.getenv("POD_NAME", socket.gethostname())

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id         SERIAL PRIMARY KEY,
    title      TEXT NOT NULL,
    content    TEXT NOT NULL,
    author     TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

REQUESTS = Counter("http_requests_total", "HTTP 요청 수", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "HTTP 응답 시간(초)", ["method", "path"])
POSTS_CREATED = Counter("board_posts_created_total", "작성된 게시글 수")
# 쿠버네티스 probe와 Prometheus 수집 요청은 통계에서 제외한다.
SKIP_PATHS = {"/healthz", "/readyz", "/metrics"}

app = FastAPI(title="board-api", docs_url="/api/docs", openapi_url="/api/openapi.json")


def connect():
    """with 블록을 정상 종료하면 commit, 예외가 나면 rollback 된다."""
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "board"),
        user=os.getenv("DB_USER", "board"),
        password=os.getenv("DB_PASSWORD", ""),
        connect_timeout=3,
        row_factory=dict_row,
    )


def init_schema():
    with connect() as conn:
        # replica 2개가 동시에 테이블을 만들지 않도록 잠금
        conn.execute("SELECT pg_advisory_xact_lock(1)")
        conn.execute(SCHEMA)


class PostIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=5000)
    author: str = Field(default="익명", min_length=1, max_length=30)


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        if request.url.path not in SKIP_PATHS:
            # /api/posts/1 이 아니라 /api/posts/{post_id} 로 묶어서 집계
            path = getattr(request.scope.get("route"), "path", "unmatched")
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(time.perf_counter() - start)


@app.exception_handler(psycopg.OperationalError)
def database_unavailable(request: Request, exc: psycopg.OperationalError):
    return JSONResponse(status_code=503, content={"detail": "데이터베이스에 연결할 수 없습니다"})


# ---------- 상태 확인 ----------
@app.get("/healthz")
def healthz():
    """liveness: 프로세스가 살아 있는지만 확인 (DB 장애로 재시작되지 않게)."""
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    """readiness: DB를 쓸 수 있을 때만 Service 트래픽을 받는다."""
    try:
        try:
            with connect() as conn:
                conn.execute("SELECT 1 FROM posts LIMIT 1")
        except psycopg.errors.UndefinedTable:
            init_schema()
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="database not ready")
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/info")
def info():
    return {"version": APP_VERSION, "pod": POD_NAME}


# ---------- 게시판 CRUD ----------
@app.get("/api/posts")
def list_posts():
    with connect() as conn:
        return conn.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()


@app.get("/api/posts/{post_id}")
def get_post(post_id: int):
    with connect() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = %s", (post_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="게시글이 없습니다")
    return row


@app.post("/api/posts", status_code=201)
def create_post(post: PostIn):
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO posts (title, content, author) VALUES (%s, %s, %s) RETURNING *",
            (post.title, post.content, post.author),
        ).fetchone()
    POSTS_CREATED.inc()
    return row


@app.put("/api/posts/{post_id}")
def update_post(post_id: int, post: PostIn):
    with connect() as conn:
        row = conn.execute(
            "UPDATE posts SET title = %s, content = %s, author = %s, updated_at = now() "
            "WHERE id = %s RETURNING *",
            (post.title, post.content, post.author, post_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="게시글이 없습니다")
    return row


@app.delete("/api/posts/{post_id}", status_code=204)
def delete_post(post_id: int):
    with connect() as conn:
        deleted = conn.execute("DELETE FROM posts WHERE id = %s", (post_id,)).rowcount
    if not deleted:
        raise HTTPException(status_code=404, detail="게시글이 없습니다")
    return Response(status_code=204)
