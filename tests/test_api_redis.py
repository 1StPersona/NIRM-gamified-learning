"""Тот же сценарий на Redis. Запускается, только если задан REDIS_URL (в CI — сервис redis)."""
import os

import pytest
import redis
from fastapi.testclient import TestClient

from services.gamification_api.app import RedisStore, app

pytestmark = pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="REDIS_URL не задан")


def test_xp_and_leaderboard_persist_in_redis():
    import redis
    redis.from_url(os.environ["REDIS_URL"]).flushdb()
    app.state.store = RedisStore(os.environ["REDIS_URL"])
    with TestClient(app) as c:
        for _ in range(2):
            c.post("/events/submission", json={"user_id": "r1", "task_id": "q20", "solved": True, "attempts": 1})
        board = c.get("/leaderboard").json()
    assert board[0]["user_id"] == "r1" and board[0]["xp"] > 0


def test_concurrent_events_do_not_lose_xp_in_redis():
    """Регрессия: раньше read-modify-write терял опыт (200 запросов → сохранено ~5 % XP)."""
    import asyncio

    import httpx
    import redis
    redis.from_url(os.environ["REDIS_URL"]).flushdb()
    app.state.store = RedisStore(os.environ["REDIS_URL"])

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as ac:
            ev = {"user_id": "race", "task_id": "q30", "solved": True, "attempts": 1}
            res = await asyncio.gather(*[ac.post("/events/submission", json=ev) for _ in range(100)])
            board = (await ac.get("/leaderboard?n=1")).json()
            return sum(r.json()["xp_gained"] for r in res), board

    gained, board = asyncio.run(run())
    assert board[0]["xp"] == gained


def test_answer_flow_in_redis():
    import redis
    redis.from_url(os.environ["REDIS_URL"]).flushdb()
    app.state.store = RedisStore(os.environ["REDIS_URL"])
    with TestClient(app) as c:
        assert c.post("/api/tasks/q05/answer", json={"user_id": "r2", "answer": "1 2"}).json()["attempts"] == 1
        r = c.post("/api/tasks/q05/answer", json={"user_id": "r2", "answer": "2 1"}).json()
        assert r["correct"] and r["result"]["xp_gained"] > 0
        c.post("/api/tasks/q30/give-up", json={"user_id": "r2"})
        p = c.get("/api/users/r2").json()
        assert p["solved"] == 1 and p["revealed"] == 1 and p["rank"] == 1
        assert c.get("/api/users/r2/history").json()["total"] == 2
        assert c.get("/api/tasks?user=r2&status=solved").json()["items"][0]["id"] == "q05"


def test_courses_persist_in_redis():
    import asyncio

    from services.gamification_api import catalog, courses
    redis.from_url(os.environ["REDIS_URL"]).flushdb()
    app.state.store = RedisStore(os.environ["REDIS_URL"])
    with TestClient(app) as c:
        cid = c.post("/api/admin/courses", json={"title": "Сети"}).json()["id"]
        c.post(f"/api/admin/courses/{cid}/tasks", json={"kind": "short", "title": "OSI",
                                                       "question": "Сколько уровней в OSI?", "answer": "7"})
        c.put(f"/api/admin/courses/{cid}", json={"status": "published"})
        tid = f"{cid}-001"
        assert c.post(f"/api/tasks/{tid}/answer", json={"user_id": "r1", "answer": "7"}).json()["correct"]
    catalog.unregister_course(cid)
    asyncio.run(courses.load_all(RedisStore(os.environ["REDIS_URL"])))   # новый процесс читает курсы из Redis
    try:
        assert catalog.CATALOG[tid].answer == "7"
    finally:
        catalog.unregister_course(cid)
