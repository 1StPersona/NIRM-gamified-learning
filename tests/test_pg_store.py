"""PostgreSQL как основное хранилище: данные лежат в схемах edu / gam / exp и переживают
перезапуск процесса. Запускается, если задан TEST_DATABASE_URL (в CI — сервис postgres)."""
import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from services.gamification_api import catalog, courses, experiment
from services.gamification_api.app import app
from services.gamification_api.pgstore import PostgresStore

PG = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not PG, reason="TEST_DATABASE_URL не задан")


@pytest.fixture
def c(monkeypatch):
    import psycopg
    with psycopg.connect(PG, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS exp CASCADE; DROP SCHEMA IF EXISTS gam CASCADE; DROP SCHEMA IF EXISTS edu CASCADE")
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    app.state.store = PostgresStore(PG)
    app.state.explore_rate = 0.0
    yield TestClient(app)
    for cid in {t.course for t in catalog.CATALOG.values()} - {catalog.BUILTIN_COURSE, "arena"}:   # встроенные курсы не трогаем
        catalog.unregister_course(cid)


def sql(q, *a):
    import psycopg
    with psycopg.connect(PG) as conn:
        return conn.execute(q, a).fetchall()


def test_answers_go_to_gam_schema_and_survive_restart(c):
    tid = "q05"
    r = c.post(f"/api/tasks/{tid}/answer", json={"user_id": "pg1", "answer": "нет", "source": "recommended"}).json()
    assert not r["correct"]
    r = c.post(f"/api/tasks/{tid}/answer", json={"user_id": "pg1", "answer": catalog.CATALOG[tid].answer}).json()
    assert r["correct"] and r["result"]["xp_gained"] > 0
    rows = sql("""SELECT t.task_code, e.is_correct, e.try_number, e.source_code, e.p_success IS NOT NULL
                  FROM gam.answer_event e JOIN edu.task t ON t.id = e.task_id""")
    assert rows == [(tid, True, 2, "list", True)]
    assert sql("SELECT xp FROM gam.learner_profile lp JOIN edu.person p ON p.id = lp.person_id WHERE login = 'pg1'")[0][0] > 0
    # «перезапуск»: новый объект хранилища видит те же данные
    app.state.store = PostgresStore(PG)
    me = c.get("/api/me?user=pg1").json()
    assert me["solved"] == 1 and me["xp"] == r["result"]["xp_total"]
    assert c.get("/api/leaderboard").json()["items"][0]["user_id"] == "pg1"


def test_courses_groups_enrollment_in_edu_schema(c):
    h = {"X-Teacher-Token": ""}
    cid = c.post("/api/admin/courses", json={"title": "Базы данных", "credits": 4}, headers=h).json()["id"]
    c.post(f"/api/admin/courses/{cid}/tasks", json={"kind": "short", "title": "Ключ", "topic": "Ключи",
                                                    "question": "Как называется первичный ключ по-английски?",
                                                    "answer": "primary key", "accept": ["PK"]}, headers=h)
    c.put(f"/api/admin/courses/{cid}", json={"status": "published"}, headers=h)
    assert sql("SELECT name_ru, credits, course_state_id FROM edu.course WHERE code = %s", cid) == [("Базы данных", 4, 2)]
    assert sql("SELECT a.answer_text FROM edu.task_accepted_answer a JOIN edu.task t ON t.id = a.task_id "
               "JOIN edu.course_topic ct ON ct.id = t.course_topic_id JOIN edu.course x ON x.id = ct.course_id "
               "WHERE x.code = %s", cid) == [("PK",)]
    g = c.post("/api/campus/groups", json={"name": "ИС-31", "semester": "Весна 2027"}).json()
    c.post(f"/api/campus/groups/{g['id']}/members", json={"user_ids": ["pg2"]})
    assert c.post("/api/enrollment", json={"user_id": "pg2", "course": cid}).status_code == 200
    assert sql("""SELECT s.name_ru, c.code FROM edu.course_enrollment e JOIN edu.semester s ON s.id = e.semester_id
                  JOIN edu.course c ON c.id = e.course_id JOIN edu.person p ON p.id = e.person_id
                  WHERE p.login = 'pg2'""") == [("Весна 2027", cid)]
    # курс читается из базы после перезапуска
    catalog.unregister_course(cid)
    app.state.store = PostgresStore(PG)
    asyncio.run(courses.load_all(app.state.store))
    assert cid in {t.course for t in catalog.CATALOG.values()}


def test_experiment_data_in_exp_schema(c, monkeypatch):
    monkeypatch.setenv("NIRM_EXPERIMENT", "1")
    c.post("/api/experiment/consent", json={"user_id": "pg3", "agree": True})
    ans = {it["id"]: it["answer"] for it in experiment.TESTS["pre"]["items"]}
    c.post("/api/experiment/test/pre", json={"user_id": "pg3", "answers": ans})
    assert sql("SELECT test_kind, score, max_score, theta_init FROM exp.test_attempt")[0][:3] == ("pre", 10, 10)
    assert sql("SELECT count(*) FROM exp.test_answer WHERE is_correct")[0][0] == 10
    assert sql("SELECT is_consent_given, stratum FROM exp.participant") == [(True, 2)]
    assert sql("SELECT is_condition_fixed FROM gam.learner_profile") == [(True,)]


def test_classification_lives_in_edu_tables(c):
    """Классификация: справочники, программа, курс в программе, пререквизиты и навыки — в таблицах edu."""
    from services.gamification_api import programs
    asyncio.run(programs.seed_classification(app.state.store))
    assert {r[0] for r in sql("SELECT code FROM edu.study_program")} == {"6B06101", "6B06102"}
    assert sql("SELECT count(*) FROM edu.discipline_component_type")[0][0] == 3
    # пререквизит и навыки встроенного курса
    assert c.put("/api/teacher/courses/arena/classification",
                 json={"category": "cat-programming", "level": "intermediate", "skills": ["sk-python"],
                       "prereqs": [{"course": "python", "strict": True}]}).status_code == 200
    assert sql("""SELECT p.code, r.is_strict FROM edu.course_prerequisite_rel r JOIN edu.course c ON c.id = r.course_id
                  JOIN edu.course p ON p.id = r.prerequisite_course_id WHERE c.code = 'arena' AND r.is_active""") == [("python", True)]
    k = c.get("/api/teacher/courses/arena/classification").json()
    assert k["level"] == "intermediate" and k["skills"] == ["sk-python"] and k["prereqs"] == [{"course": "python", "strict": True}]
    # программа, группа, включение курса и решение администратора
    assert c.post("/api/campus/programs", json={"code": "7M06101", "name": "ПИ магистратура", "degree": "master",
                                                "total_credits": 120, "terms": 4}).status_code == 201
    g = c.post("/api/campus/groups", json={"name": "ПИ-11", "program": "7M06101", "term_no": 1}).json()
    assert any(x["program"] == "7M06101" and x["term_no"] == 1 for x in c.get("/api/campus/groups").json())
    asyncio.run(app.state.store.save_doc("program_courses", {
        "program": "7M06101", "course": "python", "cycle": "pd", "component": "ok", "term": 1, "state": "proposed",
        "proposed_by": "teacher"}))
    q = c.get("/api/campus/program-courses").json()
    assert [(x["program"], x["course"], x["proposed_by"]) for x in q] == [("7M06101", "python", "teacher")]
    d = c.put("/api/campus/program-courses/7M06101/python", json={"state": "approved", "term": 2}).json()
    assert d["state"] == "approved"
    assert sql("""SELECT r.term_no, r.program_course_state_id, r.discipline_component_type_id FROM edu.study_program_course_rel r
                  JOIN edu.study_program sp ON sp.id = r.study_program_id WHERE sp.code = '7M06101'""") == [(2, 2, 1)]
    # студент группы видит обязательный предмет
    c.post(f"/api/campus/groups/{g['id']}/members", json={"user_ids": ["pgst"]})
    rows = {r["id"]: r for r in c.get("/api/enrollment?user=pgst").json()["courses"]}
    assert rows["python"]["kind"] == "required" and rows["arena"]["blocked_by"]
    # удалить программу с группой нельзя; после снятия — можно, связи гаснут
    assert c.delete("/api/campus/programs/7M06101").status_code == 409
    c.put(f"/api/campus/groups/{g['id']}", json={"program": ""})
    assert c.delete("/api/campus/programs/7M06101").status_code == 204
    assert sql("SELECT is_active FROM edu.study_program WHERE code = '7M06101'") == [(False,)]
