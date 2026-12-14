"""API веб-интерфейса и найденные при тестировании ошибки (хранилище в памяти)."""
import asyncio
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from gamification import progression
from services.gamification_api import catalog
from services.gamification_api.app import MemoryStore, app

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def c():
    app.state.store = MemoryStore()
    app.state.clock = lambda: T0
    app.state.explore_rate = 0.0
    yield TestClient(app)
    app.state.clock = lambda: datetime.now(timezone.utc)


def answer(c, tid, text, user="st"):
    return c.post(f"/api/tasks/{tid}/answer", json={"user_id": user, "answer": text})


# ---------- регрессии найденных ошибок ----------

def test_unknown_task_is_404_not_500(c):
    r = c.post("/events/submission", json={"user_id": "u", "task_id": "q99", "solved": True, "attempts": 1})
    assert r.status_code == 404
    assert answer(c, "nope", "1").status_code == 404
    assert c.get("/api/tasks/nope?user=u").status_code == 404


@pytest.mark.parametrize("n", [0, -5, 101])
def test_leaderboard_size_is_bounded(c, n):
    assert c.get(f"/leaderboard?n={n}").status_code == 422


@pytest.mark.parametrize("uid", ["", "   ", "a b", "x" * 65, "user:1"])
def test_bad_user_id_rejected(c, uid):
    r = c.post("/events/submission", json={"user_id": uid, "task_id": "q10", "solved": True, "attempts": 1})
    assert r.status_code == 422


def test_unicode_user_id_allowed(c):
    r = c.post("/events/submission", json={"user_id": "Айгерим", "task_id": "q10", "solved": True, "attempts": 1})
    assert r.status_code == 200


def test_concurrent_events_do_not_lose_xp(c):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as ac:
            ev = {"user_id": "race", "task_id": "q30", "solved": True, "attempts": 1}
            res = await asyncio.gather(*[ac.post("/events/submission", json=ev) for _ in range(100)])
            return sum(r.json()["xp_gained"] for r in res)
    gained = asyncio.run(run())
    assert c.get("/leaderboard?n=1").json()[0]["xp"] == gained


# ---------- каталог ----------

def test_catalog_is_complete_and_ordered():
    py = catalog.course_tasks(catalog.BUILTIN_COURSE)
    assert len(py) == 50
    ds = [t.difficulty for t in py.values()]
    assert ds == sorted(ds) and ds[0] == -2.5 and ds[-1] == 2.4
    assert all(t.answer for t in catalog.CATALOG.values())


@pytest.mark.parametrize("tid,text,ok", [
    ("q14", '["a","b"]', True), ("q10", " 0  1 2 ", True), ("q10", "012", False),
    ("q24", "0 1 2", False), ("q33", "(1,'a') (2,'b')", True), ("q00", "15", False),
])
def test_answer_check_is_lenient_to_format_only(tid, text, ok):
    assert catalog.check(tid, text) is ok


# ---------- задачи и ответы ----------

def test_wrong_then_right_answer_penalises_xp(c):
    r = answer(c, "q05", "1 2").json()
    assert r["correct"] is False and r["attempts"] == 1 and r["xp_next_try"] > 0
    r = answer(c, "q05", "2 1").json()
    assert r["correct"] and r["attempts"] == 2
    d = catalog.CATALOG["q05"].difficulty
    assert r["result"]["xp_gained"] == progression.xp_for_solution(max(0.5, 1 + d / 2), 2, 1)
    assert [b["id"] for b in r["result"]["new_badges"]] == ["first_blood"]


def test_solved_task_gives_no_more_xp(c):
    first = answer(c, "q00", "14").json()["result"]["xp_total"]
    again = answer(c, "q00", "14").json()
    assert again["practice"] is True and again["result"] is None
    assert c.get("/api/users/st").json()["xp"] == first


def test_give_up_reveals_answer_and_closes_task(c):
    r = c.post("/api/tasks/q30/give-up", json={"user_id": "st"})
    assert r.status_code == 200 and r.json()["answer"] == "120"
    assert r.json()["result"]["xp_gained"] == 0 and r.json()["result"]["theta"] < 0
    assert c.post("/api/tasks/q30/give-up", json={"user_id": "st"}).status_code == 409
    assert answer(c, "q30", "120").json()["practice"] is True
    t = c.get("/api/tasks/q30?user=st").json()
    assert t["status"] == "revealed" and t["answer"] == "120" and t["xp"] == 0


def test_task_card_hides_answer_until_closed(c):
    t = c.get("/api/tasks/q12?user=st").json()
    assert "answer" not in t and t["status"] == "new" and 0 < t["p_success"] < 1
    answer(c, "q12", "n")
    assert c.get("/api/tasks/q12?user=st").json()["answer"] == "n"


def test_task_list_filters_search_and_pages(c):
    body = c.get("/api/tasks?user=st").json()
    assert body["total"] == 50 and len(body["items"]) == 15 and body["topics"][0] == "Основы"
    assert len(c.get("/api/tasks?user=st&page=4").json()["items"]) == 5
    answer(c, "q02", "6")
    assert [t["id"] for t in c.get("/api/tasks?user=st&status=solved").json()["items"]] == ["q02"]
    assert c.get("/api/tasks?user=st&status=open").json()["total"] == 49
    strings = c.get("/api/tasks?user=st&topic=Строки").json()["items"]
    assert strings and all(t["topic"] == "Строки" for t in strings)
    assert [t["id"] for t in c.get("/api/tasks?user=st&q=факториал").json()["items"]] == ["q30"]
    assert c.get("/api/tasks?user=st&status=bad").status_code == 422


def test_recommendation_skips_closed_tasks(c):
    first = c.get("/api/recommend?user=st").json()["task_id"]
    c.post(f"/api/tasks/{first}/give-up", json={"user_id": "st"})
    assert c.get("/api/recommend?user=st").json()["task_id"] != first
    rec = c.get("/api/tasks?user=st").json()["recommended"]
    assert rec != first


# ---------- серии, значки, профиль, история, рейтинг ----------

def test_streak_grows_on_consecutive_days_and_adds_bonus(c):
    xs = []
    for day, tid in enumerate(["q00", "q01", "q03"]):
        app.state.clock = lambda d=day: T0 + timedelta(days=d)
        xs.append(answer(c, tid, catalog.CATALOG[tid].answer).json()["result"]["xp_gained"])
    assert c.get("/api/users/st").json()["streak"] == 3
    assert xs[0] < xs[2]  # бонус серии
    app.state.clock = lambda: T0 + timedelta(days=5)
    assert c.get("/api/users/st").json()["streak"] == 0  # серия прервалась


def test_ten_distinct_tasks_give_badge(c):
    for tid in list(catalog.CATALOG)[:10]:
        r = answer(c, tid, catalog.CATALOG[tid].answer).json()
    assert "ten_quests" in [b["id"] for b in r["result"]["new_badges"]]
    p = c.get("/api/users/st").json()
    earned = {b["id"] for b in p["badges"] if b["earned"]}
    assert {"first_blood", "ten_quests", "sniper"} <= earned
    assert p["solved"] == 10 and p["first_try"] == 10


def test_profile_level_bounds(c):
    answer(c, "q49", "34")
    p = c.get("/api/users/st").json()
    assert p["level_from"] <= p["xp"] < p["level_to"] and p["rank"] == 1 and p["users_total"] == 1


def test_history_is_newest_first_and_paged(c):
    for tid in list(catalog.CATALOG)[:17]:
        answer(c, tid, catalog.CATALOG[tid].answer)
    h = c.get("/api/users/st/history").json()
    assert h["total"] == 17 and len(h["items"]) == 15 and h["items"][0]["task_id"] == "q16"
    assert len(c.get("/api/users/st/history?page=2").json()["items"]) == 2


def test_paged_leaderboard_has_ranks_and_levels(c):
    for i in range(17):
        c.post("/events/submission", json={"user_id": f"u{i:02d}", "task_id": "q40", "solved": True, "attempts": 1 + i % 3})
    p1 = c.get("/api/leaderboard").json()
    assert p1["total"] == 17 and len(p1["items"]) == 15 and p1["items"][0]["rank"] == 1
    assert [r["xp"] for r in p1["items"]] == sorted((r["xp"] for r in p1["items"]), reverse=True)
    assert c.get("/api/leaderboard?page=2").json()["items"][0]["rank"] == 16


def test_web_app_is_served(c):
    r = c.get("/app/")
    assert r.status_code == 200 and "Questory" in r.text
    assert c.get("/", follow_redirects=False).headers["location"] == "/app/"
    # цвета только из токенов: литералы допустимы лишь в объявлениях палитры бренда (--q-*)
    css = c.get("/app/app.css").text
    css = re.sub(r"--q-[\w-]+:[^;]+;", "", css)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", css)


def test_ui_is_not_cached_by_browser(c):
    for path in ("/app/", "/app/app.js", "/app/app.css"):
        assert c.get(path).headers["cache-control"] == "no-cache", path
