"""Протокол эксперимента (согласие → входной тест → задания → итоговый тест → IMI → SUS)
и закрытие начисления опыта без входа."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from services.gamification_api import catalog, experiment
from services.gamification_api.app import MemoryStore, app

T0 = datetime(2027, 2, 10, 10, 0, tzinfo=timezone.utc)
EV = {"user_id": "u1", "task_id": "q10", "solved": True, "attempts": 1}


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.delenv("TEACHER_TOKEN", raising=False)
    monkeypatch.delenv("EVENTS_TOKEN", raising=False)
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")
    monkeypatch.setenv("NIRM_EXPERIMENT", "1")
    app.state.store = MemoryStore()
    app.state.clock = lambda: T0
    app.state.explore_rate = 0.0
    yield TestClient(app)
    app.state.clock = lambda: datetime.now(timezone.utc)


# ---------- начисление опыта без входа ----------

def test_events_need_service_token(c, monkeypatch):
    monkeypatch.setenv("EVENTS_TOKEN", "s3cret")
    assert c.post("/events/submission", json=EV).status_code == 401
    assert c.post("/events/submission", json=EV, headers={"X-Service-Token": "wrong"}).status_code == 401
    r = c.post("/events/submission", json=EV, headers={"X-Service-Token": "s3cret"})
    assert r.status_code == 200 and r.json()["xp_gained"] > 0


def test_events_closed_without_token_outside_dev(c, monkeypatch):
    monkeypatch.delenv("NIRM_DEV_NO_AUTH")
    assert c.post("/events/submission", json=EV).status_code == 403
    monkeypatch.setenv("OIDC_ISSUER", "http://kc.test/realms/nirm")    # Keycloak включён, токена нет
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")                        # флаг разработки при Keycloak не действует
    assert c.post("/events/submission", json=EV).status_code == 403


def test_api_refuses_anonymous_without_dev_flag(c, monkeypatch):
    monkeypatch.delenv("NIRM_DEV_NO_AUTH")
    r = c.post("/api/tasks/q00/answer", json={"user_id": "u1", "answer": catalog.CATALOG["q00"].answer})
    assert r.status_code == 401
    assert c.get("/api/me?user=u1").status_code == 401
    assert c.get("/api/config").json()["auth"] == "off"
    assert c.get("/leaderboard").json() == []       # опыт никому не начислен


# ---------- эксперимент ----------

def answers(kind, right):
    return {it["id"]: (it["answer"] if i < right else next(o for o in it["options"] if o != it["answer"]))
            for i, it in enumerate(experiment.TESTS[kind]["items"])}


def test_consent_and_pretest_gate_tasks(c):
    st = c.get("/api/experiment/state?user=s1").json()
    assert st["stage"] == "consent" and st["consent_text"]["paragraphs"]
    assert c.get("/api/tasks?user=s1").status_code == 403
    assert c.post("/api/experiment/consent", json={"user_id": "s1", "agree": True}).json()["stage"] == "pretest"
    assert c.post("/api/tasks/q00/answer", json={"user_id": "s1", "answer": "x"}).status_code == 403
    t = c.get("/api/experiment/test/pre?user=s1").json()
    assert len(t["items"]) == 10 and "answer" not in t["items"][0]
    assert c.post("/api/experiment/test/pre", json={"user_id": "s1", "answers": {"A1": "13"}}).status_code == 422
    r = c.post("/api/experiment/test/pre", json={"user_id": "s1", "answers": answers("pre", 9)}).json()
    assert r["score"] == 9 and r["theta_init"] > 1                     # холодный старт: сильный студент
    me = c.get("/api/me?user=s1").json()
    assert me["experiment"] == "ready" and me["theta"] == r["theta_init"]
    assert me["condition"] in experiment.CONDITIONS
    assert c.get("/api/tasks?user=s1").status_code == 200
    # повторно тест не сдаётся
    assert c.post("/api/experiment/test/pre", json={"user_id": "s1", "answers": answers("pre", 10)}).status_code == 409


def test_declined_student_studies_but_is_excluded(c):
    assert c.post("/api/experiment/consent", json={"user_id": "no", "agree": False}).json()["stage"] == "excluded"
    assert c.get("/api/tasks?user=no").status_code == 200
    assert c.get("/api/users/no").json()["condition"] == "adaptive"
    rows = c.get("/api/teacher/experiment/export.csv").text.strip().splitlines()
    assert len(rows) == 1                                              # только заголовок
    assert c.get("/api/teacher/experiment").json()["declined"] == 1


def test_minimization_balances_conditions_within_stratum(c):
    for i in range(9):
        u = f"m{i}"
        c.post("/api/experiment/consent", json={"user_id": u, "agree": True})
        c.post("/api/experiment/test/pre", json={"user_id": u, "answers": answers("pre", 5)})
    by = c.get("/api/teacher/experiment").json()["by_condition"]
    assert [by[k]["n"] for k in experiment.CONDITIONS] == [3, 3, 3]
    assert all(by[k]["strata"] == [0, 3, 0] for k in experiment.CONDITIONS)


def test_post_phase_test_and_surveys(c):
    u = "p1"
    c.post("/api/experiment/consent", json={"user_id": u, "agree": True})
    c.post("/api/experiment/test/pre", json={"user_id": u, "answers": answers("pre", 4)})
    assert c.get(f"/api/experiment/test/post?user={u}").status_code == 409   # итоговый этап закрыт
    assert c.put("/api/teacher/experiment/phase", json={"post_open": True}).json()["post_open"]
    assert c.get(f"/api/experiment/state?user={u}").json()["stage"] == "post"
    r = c.post("/api/experiment/test/post", json={"user_id": u, "answers": answers("post", 8)}).json()
    assert r == {"score": 8, "max": 10}
    imi = experiment.SURVEYS["imi"]["items"]
    bad = {it["id"]: 9 for it in imi}
    assert c.post("/api/experiment/survey/imi", json={"user_id": u, "answers": bad}).status_code == 422
    s = c.post("/api/experiment/survey/imi", json={"user_id": u, "answers": {it["id"]: 6 for it in imi}}).json()
    assert s["interest"] == pytest.approx((6 + 6 + 2 + 6) / 4)          # обратный пункт ie3: 8 − 6
    sus = {f"sus{k}": (5 if k % 2 else 1) for k in range(1, 11)}
    assert c.post("/api/experiment/survey/sus", json={"user_id": u, "answers": sus}).json()["sus"] == 100
    assert c.get(f"/api/experiment/state?user={u}").json()["stage"] == "done"
    lines = c.get("/api/teacher/experiment/export.csv").text.lstrip("﻿").strip().splitlines()
    head, row = lines[0].split(","), dict(zip(lines[0].split(","), lines[1].split(",")))
    assert "norm_gain" in head and row["pre"] == "4" and row["post"] == "8"
    assert float(row["gain"]) == pytest.approx(0.4) and float(row["norm_gain"]) == pytest.approx(0.4 / 0.6, abs=1e-3)
    assert row["sus"] == "100.0"


def test_theta_formula_and_strata():
    assert experiment.theta_from_score(5, 10) == 0
    assert experiment.theta_from_score(0, 10) == -2.5
    assert experiment.theta_from_score(10, 10) == 2.5
    assert [experiment.stratum_of(k, 10) for k in (0, 3, 4, 6, 7, 10)] == [0, 0, 1, 1, 2, 2]


def test_experiment_off_does_not_gate(c, monkeypatch):
    monkeypatch.delenv("NIRM_EXPERIMENT")
    assert c.get("/api/experiment/state?user=z").json()["stage"] == "off"
    assert c.get("/api/tasks?user=z").status_code == 200
