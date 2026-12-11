"""Условия эксперимента К / СГ / АГ и раздел преподавателя."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from services.gamification_api import catalog, teacher
from services.gamification_api.app import MemoryStore, app

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("TEACHER_TOKEN", raising=False)
    monkeypatch.delenv("NIRM_EXPERIMENT", raising=False)
    app.state.store = MemoryStore()
    app.state.clock = lambda: T0
    app.state.explore_rate = 0.0
    yield TestClient(app)
    app.state.clock = lambda: datetime.now(timezone.utc)


def solve(c, user, tid, source="list"):
    return c.post(f"/api/tasks/{tid}/answer",
                  json={"user_id": user, "answer": catalog.CATALOG[tid].answer, "source": source}).json()


def set_cond(c, user, cond):
    return c.put(f"/api/teacher/students/{user}/condition", json={"condition": cond})


def test_default_condition_is_adaptive(c):
    p = c.get("/api/users/new").json()
    assert p["condition"] == "adaptive" and p["gamified"] and p["adaptive"]


def test_experiment_mode_spreads_users_over_conditions(c, monkeypatch):
    monkeypatch.setenv("NIRM_EXPERIMENT", "1")
    conds = {c.get(f"/api/users/s{i}").json()["condition"] for i in range(30)}
    assert conds == {"control", "static", "adaptive"}


def test_condition_is_fixed_on_first_event(c, monkeypatch):
    solve(c, "fixed", "q00")
    monkeypatch.setenv("NIRM_EXPERIMENT", "1")
    assert c.get("/api/users/fixed").json()["condition"] == "adaptive"


@pytest.mark.parametrize("cond", ["control", "static"])
def test_linear_order_without_adaptation(c, cond):
    set_cond(c, "lin", cond)
    assert c.get("/api/recommend?user=lin").json()["task_id"] == "q00"
    r = solve(c, "lin", "q00")
    assert r["result"]["next_task"] == "q01"
    assert c.get("/api/tasks?user=lin").json()["recommended"] == "q01"


def test_static_xp_does_not_follow_elo(c):
    # сложность q30 в АГ сдвигается чужими решениями, в СГ опыт фиксирован
    for i in range(30):
        c.post("/events/submission", json={"user_id": f"x{i}", "task_id": "q30", "solved": True, "attempts": 1})
    set_cond(c, "st", "static")
    set_cond(c, "ad", "adaptive")
    xp_static = c.get("/api/tasks/q30?user=st").json()["xp"]
    xp_adapt = c.get("/api/tasks/q30?user=ad").json()["xp"]
    assert xp_static == 125 and xp_adapt < xp_static


def test_explore_picks_random_open_task_and_is_logged(c):
    app.state.explore_rate = 1.0
    r = c.get("/api/recommend?user=ex").json()
    assert r["source"] == "explore"
    solve(c, "ex", r["task_id"], source="explore")
    e = c.get("/api/users/ex/history").json()["items"][0]
    assert e["source"] == "explore" and e["cond"] == "adaptive" and 0 < e["p"] < 1


def test_leaderboard_is_per_condition(c):
    set_cond(c, "a1", "adaptive")
    set_cond(c, "s1", "static")
    solve(c, "a1", "q10")
    solve(c, "s1", "q10")
    solve(c, "s1", "q11")
    assert [r["user_id"] for r in c.get("/api/leaderboard?condition=adaptive").json()["items"]] == ["a1"]
    assert c.get("/api/users/a1").json()["rank"] == 1
    assert c.get("/api/leaderboard").json()["total"] == 2
    # перевод в другое условие переносит строку рейтинга
    set_cond(c, "a1", "static")
    assert {r["user_id"] for r in c.get("/api/leaderboard?condition=static").json()["items"]} == {"a1", "s1"}
    assert c.get("/api/leaderboard?condition=adaptive").json()["total"] == 0


def test_teacher_summary_and_students(c):
    for u, cond in [("k1", "control"), ("g1", "static"), ("a1", "adaptive"), ("a2", "adaptive")]:
        set_cond(c, u, cond)
        for day, tid in enumerate(["q00", "q01"]):
            app.state.clock = lambda d=day: T0 + timedelta(days=d)
            solve(c, u, tid)
    app.state.clock = lambda: T0 + timedelta(days=2)
    s = c.get("/api/teacher/summary").json()
    by = {x["condition"]: x for x in s["conditions"]}
    assert by["adaptive"]["n"] == 2 and by["control"]["n"] == 1
    assert 0 < by["adaptive"]["ei_mean"] <= 1 and by["adaptive"]["active_days_mean"] == 2
    rows = c.get("/api/teacher/students?condition=adaptive").json()
    assert rows["total"] == 2 and {r["user_id"] for r in rows["items"]} == {"a1", "a2"}
    assert c.get("/api/teacher/students?q=K1").json()["items"][0]["condition_label"] == "К"
    assert set_cond(c, "a1", "bogus").status_code == 422


def test_csv_exports(c):
    set_cond(c, "u", "static")
    solve(c, "u", "q00")
    c.post("/api/tasks/q01/give-up", json={"user_id": "u"})
    ev = c.get("/api/teacher/export/events.csv").text.lstrip("﻿").splitlines()
    assert ev[0].startswith("user_id,condition,ts,task_id") and len(ev) == 3
    assert ev[1].split(",")[:2] == ["u", "static"] and ev[1].split(",")[5] == "1"
    st = c.get("/api/teacher/export/students.csv").text.lstrip("﻿").splitlines()
    assert st[1].startswith("u,static,")


def test_teacher_token(c, monkeypatch):
    monkeypatch.setenv("TEACHER_TOKEN", "s3cret")
    assert c.get("/api/teacher/summary").status_code == 403
    assert c.get("/api/teacher/summary", headers={"X-Teacher-Token": "s3cret"}).status_code == 200
    assert c.get("/api/teacher/export/events.csv?token=s3cret").status_code == 200


def test_period_stats_counts_sessions_by_gap():
    ev = [{"ts": (T0 + timedelta(minutes=m)).isoformat(), "task_id": f"q{i:02d}", "solved": i % 2 == 0}
          for i, m in enumerate([0, 10, 20, 120, 130, 60 * 24])]
    s = teacher.period_stats(ev, T0 + timedelta(days=2))
    assert (s.sessions, s.active_days, s.attempted, s.solved) == (3, 2, 6, 3)


def test_auc_and_logloss():
    assert teacher.auc([0.1, 0.4, 0.35, 0.8], [0, 0, 1, 1]) == 0.75
    assert teacher.auc([0.5, 0.5], [1, 1]) is None
    assert teacher.logloss([0.5, 0.5], [1, 0]) == pytest.approx(0.6931, abs=1e-3)
