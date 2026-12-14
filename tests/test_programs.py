"""Классификация предметов: программы, направления, пререквизиты, согласование, учебный план."""
import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from services.gamification_api import programs
from services.gamification_api.app import MemoryStore, app
from services.gamification_api.seed import seed_campus
from services.gamification_api.store import Change

SEM = {"name": "Весна 2027", "reg_from": "2027-01-04", "reg_to": "2027-01-17",
       "starts": "2027-01-18", "ends": "2027-05-30"}


def at(day: str):
    return lambda: datetime.fromisoformat(day + "T06:00:00+00:00")


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")
    store = MemoryStore()
    app.state.store = store
    app.state.clock = at("2027-01-10")
    asyncio.run(seed_campus(store, with_students=False))
    asyncio.run(programs.seed_classification(store))
    client = TestClient(app)
    assert client.put("/api/campus/semesters/s-весна-2027", json=SEM).status_code == 200
    yield client
    app.state.clock = lambda: datetime.now(timezone.utc)


def solve(store, uid, task_ids):
    async def go():
        for t in task_ids:
            await store.apply(uid, Change(task_id=t, solved_task=t, xp_delta=10))
    asyncio.run(go())


def test_classifier_and_catalog_decoration(c):
    k = c.get("/api/classifier").json()
    assert [x["short"] for x in k["components"]] == ["ОК", "ВК", "КВ"]
    assert {p["code"] for p in k["programs"]} == {"6B06101", "6B06102"}
    rows = {r["id"]: r for r in c.get("/api/enrollment?user=student").json()["courses"]}
    assert rows["cdemo2"]["category"]["name"] == "Базы данных" and rows["cdemo2"]["level"] == "beginner"
    assert rows["cdemo5"]["prereqs"][0] == rows["cdemo5"]["prereqs"][0] | {"course": "python", "strict": True}
    assert {p["code"] for p in rows["python"]["programs"]} == {"6B06101", "6B06102"}


def test_student_sees_kind_by_own_program(c):
    e = c.get("/api/enrollment?user=student").json()
    assert e["program"]["code"] == "6B06102" and e["term_no"] == 2
    rows = {r["id"]: r for r in e["courses"]}
    assert rows["cdemo1"]["kind"] == "required" and rows["cdemo1"]["this_term"]
    assert rows["cdemo3"]["kind"] == "elective"
    assert rows["cdemo5"]["blocked_by"] == ["Python: что выведет программа"]


def test_strict_prereq_blocks_until_passed(c):
    r = c.post("/api/enrollment", json={"user_id": "student", "course": "cdemo5"})
    assert r.status_code == 409 and "пререквизит" in r.json()["detail"]
    from services.gamification_api import catalog
    ids = list(catalog.course_tasks("python"))
    solve(app.state.store, "student", ids[: len(ids) // 2])
    assert c.post("/api/enrollment", json={"user_id": "student", "course": "cdemo5"}).status_code == 200


def test_required_course_of_this_term_cannot_be_dropped(c):
    assert c.post("/api/enrollment", json={"user_id": "student", "course": "cdemo1"}).status_code == 200
    r = c.delete("/api/enrollment/cdemo1?user=student")
    assert r.status_code == 409 and "обязательный" in r.json()["detail"]
    assert c.post("/api/enrollment", json={"user_id": "student", "course": "cdemo3"}).status_code == 200
    assert c.delete("/api/enrollment/cdemo3?user=student").status_code == 200   # по выбору — можно


def test_enroll_all_required_and_plan(c):
    r = c.post("/api/enrollment/required?user=student").json()
    assert sorted(r["added"]) == ["Базы данных и SQL", "ООП на Python"]
    plan = c.get("/api/study-plan?user=student").json()
    assert plan["program"]["code"] == "6B06102" and [t["term"] for t in plan["terms"]] == [1, 2, 3]
    t2 = next(t for t in plan["terms"] if t["term"] == 2)
    assert t2["current"] and {i["id"]: i["status"] for i in t2["items"]}["cdemo1"] == "enrolled"
    # обязательный Python 1-го семестра не взят: академическая разница
    assert any(w["code"] == "debt" for w in plan["warnings"])
    assert not any(w["code"] == "missing_required" for w in plan["warnings"])


def test_teacher_proposes_admin_approves(c, monkeypatch):
    k = c.get("/api/teacher/courses/cdemo3/classification").json()
    assert k["category"] == "cat-analysis"
    r = c.put("/api/teacher/courses/cdemo3/classification",
              json={"category": "cat-analysis", "level": "intermediate", "skills": [],
                    "prereqs": [{"course": "cdemo2", "strict": False}]})
    assert r.status_code == 200 and r.json()["level"] == "intermediate"
    # без Keycloak действует как админ: включение утверждается сразу; очередь проверим через прямую запись
    asyncio.run(app.state.store.save_doc("program_courses", {
        "id": "p-6b06101:cdemo3", "program": "p-6b06101", "course": "cdemo3", "cycle": "pd", "component": "kv",
        "term": 3, "state": "proposed", "proposed_by": "teacher"}))
    q = c.get("/api/campus/program-courses").json()
    assert [x["course"] for x in q] == ["cdemo3"]
    assert c.put("/api/campus/program-courses/p-6b06101/cdemo3", json={"state": "rejected"}).status_code == 422
    d = c.put("/api/campus/program-courses/p-6b06101/cdemo3", json={"state": "approved", "term": 4}).json()
    assert d["state"] == "approved" and d["term"] == 4
    assert c.get("/api/campus/program-courses").json() == []


def test_prereq_cycle_rejected(c):
    r = c.put("/api/teacher/courses/python/classification",
              json={"category": "cat-programming", "prereqs": [{"course": "cdemo5", "strict": False}]})
    assert r.status_code == 409 and "круг" in r.json()["detail"]
    r = c.put("/api/teacher/courses/python/classification", json={"prereqs": [{"course": "python"}]})
    assert r.status_code == 422


def test_admin_programs_and_groups(c):
    p = c.post("/api/campus/programs", json={"code": "7M06101", "name": "Программная инженерия (магистратура)",
                                              "degree": "master", "total_credits": 120, "terms": 4})
    assert p.status_code == 201
    pid = p.json()["id"]
    assert c.post("/api/campus/programs", json={"code": "7m06101", "name": "Дубль"}).status_code == 409
    g = c.post("/api/campus/groups", json={"name": "ПИ-11", "program": pid, "term_no": 5})
    assert g.status_code == 422                                   # в магистратуре 4 семестра
    g = c.post("/api/campus/groups", json={"name": "ПИ-11", "program": pid, "term_no": 1}).json()
    assert c.delete(f"/api/campus/programs/{pid}").status_code == 409
    assert c.put(f"/api/campus/groups/{g['id']}", json={"program": ""}).json()["program"] is None
    assert c.delete(f"/api/campus/programs/{pid}").status_code == 204
    lst = {x["code"]: x for x in c.get("/api/campus/programs").json()}
    assert lst["6B06102"]["courses"] == 8 and lst["6B06102"]["groups"] == ["ИС-21", "ИС-22"]
    d = c.get("/api/campus/programs/p-6b06102").json()
    assert d["items"][0]["term"] == 1


def test_category_in_use_cannot_be_deleted(c):
    assert c.delete("/api/campus/categories/cat-web").status_code == 409
    n = c.post("/api/campus/categories", json={"name": "Математика", "icon": "➗", "color": "orange"}).json()
    assert c.delete(f"/api/campus/categories/{n['id']}").status_code == 204


def test_group_without_program_keeps_old_behaviour(c):
    g = c.post("/api/campus/groups", json={"name": "Без программы", "semester": "Весна 2027"}).json()
    c.post(f"/api/campus/groups/{g['id']}/members", json={"user_ids": ["solo"]})
    e = c.get("/api/enrollment?user=solo").json()
    assert e["program"] is None and all(r["kind"] == "none" for r in e["courses"])
    assert c.get("/api/study-plan?user=solo").json()["program"] is None
