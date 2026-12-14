"""Семестр: регистрация на предметы, неделя замены после неё, затем набор зафиксирован."""
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from services.gamification_api import semesters
from services.gamification_api.app import MemoryStore, app

SEM = {"name": "Весна 2027", "reg_from": "2027-01-04", "reg_to": "2027-01-17",
       "starts": "2027-01-18", "ends": "2027-05-30"}


def at(day: str):
    return lambda: datetime.fromisoformat(day + "T06:00:00+00:00")   # 11:00 по Алматы


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")
    app.state.store = MemoryStore()
    app.state.clock = at("2027-01-10")
    client = TestClient(app)
    s = client.post("/api/campus/semesters", json=SEM)
    assert s.status_code == 201, s.text
    g = client.post("/api/campus/groups", json={"name": "ИС-31", "semester": "Весна 2027"}).json()
    client.post(f"/api/campus/groups/{g['id']}/members", json={"user_ids": ["st"]})
    yield client
    app.state.clock = lambda: datetime.now(timezone.utc)


def enroll(c, course):
    return c.post("/api/enrollment", json={"user_id": "st", "course": course})


def drop(c, course):
    return c.delete(f"/api/enrollment/{course}?user=st")


def test_phases_by_date():
    s = {"reg_from": "2027-01-04", "reg_to": "2027-01-17", "ends": "2027-05-30"}
    codes = {d: semesters.phase(s, date.fromisoformat(d))["code"] for d in
             ("2027-01-03", "2027-01-04", "2027-01-17", "2027-01-18", "2027-01-24", "2027-01-25", "2027-06-01")}
    assert codes == {"2027-01-03": "soon", "2027-01-04": "registration", "2027-01-17": "registration",
                     "2027-01-18": "change", "2027-01-24": "change", "2027-01-25": "locked", "2027-06-01": "finished"}
    assert semesters.phase(None)["can_add"] is True          # сроки не заданы: как раньше, запись открыта


def test_change_week_defaults_to_seven_days(c):
    s = c.get("/api/campus/semesters").json()[0]
    assert s["change_to"] == "2027-01-24" and s["groups"] == ["ИС-31"]


def test_registration_then_change_week_then_locked(c):
    assert enroll(c, "python").status_code == 200
    e = c.get("/api/enrollment?user=st").json()
    assert e["semester"]["phase"]["code"] == "registration" and e["enrolled"] == ["python"]

    app.state.clock = at("2027-01-20")                       # неделя замены: заменить предмет можно
    assert drop(c, "python").status_code == 200
    assert enroll(c, "arena").status_code == 200

    app.state.clock = at("2027-01-25")                       # набор зафиксирован
    r = enroll(c, "python")
    assert r.status_code == 409 and "Идёт обучение" in r.json()["detail"]
    assert drop(c, "arena").status_code == 409
    assert c.get("/api/enrollment?user=st").json()["enrolled"] == ["arena"]


def test_before_registration_opens(c):
    app.state.clock = at("2027-01-01")
    r = enroll(c, "python")
    assert r.status_code == 409 and "откроется 4 января" in r.json()["detail"]


def test_new_semester_keeps_past_courses(c):
    assert enroll(c, "python").status_code == 200
    c.post("/api/campus/semesters", json={"name": "Осень 2027", "reg_from": "2027-08-01", "reg_to": "2027-08-31"})
    gid = c.get("/api/campus/groups").json()[0]["id"]
    c.put(f"/api/campus/groups/{gid}", json={"semester": "Осень 2027"})
    app.state.clock = at("2027-08-10")
    e = c.get("/api/enrollment?user=st").json()
    assert e["enrolled"] == [] and e["past"] == ["python"] and e["used"] == 0   # кредиты нового семестра свободны
    assert enroll(c, "python").status_code == 409                             # повторно на тот же курс нельзя
    assert drop(c, "python").status_code == 409
    sems = c.get("/api/semesters?user=st").json()
    assert [(s["name"], s["current"], [x["id"] for x in s["courses"]]) for s in sems["items"]] == [
        ("Весна 2027", False, ["python"]), ("Осень 2027", True, [])]


def test_rename_semester_moves_groups(c):
    sid = c.get("/api/campus/semesters").json()[0]["id"]
    r = c.put(f"/api/campus/semesters/{sid}", json=SEM | {"name": "Весна-2027"})
    assert r.status_code == 200
    assert c.get("/api/campus/groups").json()[0]["semester"] == "Весна-2027"


def test_dates_must_be_in_order(c):
    r = c.post("/api/campus/semesters", json={"name": "X", "reg_from": "2027-02-10", "reg_to": "2027-02-01"})
    assert r.status_code == 422
