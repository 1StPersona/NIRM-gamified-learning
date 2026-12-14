"""Вход через Keycloak (подписанные токены с подменой JWKS), админ-панель курсов, типы задач, импорт силлабуса."""
import io
import time
import zipfile
from datetime import datetime, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from services.gamification_api import auth, catalog, courses
from services.gamification_api.app import MemoryStore, app

ISS = "http://kc.test/realms/nirm"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeJwks:
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": KEY.public_key()})()


def token(user="student1", roles=("student",), key=KEY, azp="nirm-web", exp=300, **extra):
    now = int(time.time())
    claims = {"iss": ISS, "sub": "id-" + user, "preferred_username": user, "azp": azp, "iat": now, "exp": now + exp,
              "realm_access": {"roles": list(roles) + ["offline_access"]}, "name": user.title(),
              "email": f"{user}@nirm.local", **extra}
    return jwt.encode(claims, key, algorithm="RS256")


def H(*a, **k):
    return {"Authorization": "Bearer " + token(*a, **k)}


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.delenv("TEACHER_TOKEN", raising=False)
    app.state.store = MemoryStore()
    app.state.explore_rate = 0.0
    yield TestClient(app)
    for cid in {t.course for t in catalog.CATALOG.values()} - {catalog.BUILTIN_COURSE, "arena"}:   # встроенные курсы не трогаем
        catalog.unregister_course(cid)


@pytest.fixture
def kc(c, monkeypatch):
    monkeypatch.setenv("OIDC_ISSUER", ISS)
    monkeypatch.setattr(auth, "_jwks_client", lambda url: _FakeJwks())
    return c


# ---------- Keycloak ----------

def test_config_tells_ui_how_to_login(c, kc):
    assert kc.get("/api/config").json() == {"auth": "keycloak", "issuer": ISS, "client_id": "nirm-web"}


def test_api_requires_token_in_keycloak_mode(kc):
    assert kc.get("/api/tasks").status_code == 401
    assert kc.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert kc.get("/api/me", headers=H(key=OTHER_KEY)).status_code == 401      # чужая подпись
    assert kc.get("/api/me", headers=H(exp=-10)).status_code == 401            # истёк
    assert kc.get("/api/me", headers=H(azp="other-app")).status_code == 401    # выдан другому клиенту
    assert kc.get("/health").status_code == 200                               # служебные адреса открыты


def test_user_comes_from_token_not_from_request(kc):
    me = kc.get("/api/me?user=someone_else", headers=H("aru")).json()
    assert (me["user_id"], me["role"], me["email"], me["name"]) == ("aru", "student", "aru@nirm.local", "Aru")
    r = kc.post("/api/tasks/q00/answer", json={"user_id": "victim", "answer": catalog.CATALOG["q00"].answer}, headers=H("aru"))
    assert r.status_code == 200
    assert kc.get("/api/me", headers=H("aru")).json()["solved"] == 1
    assert kc.get("/api/me", headers=H("victim")).json()["solved"] == 0


def test_student_cannot_open_staff_sections(kc):
    assert kc.get("/api/admin/courses", headers=H()).status_code == 403
    assert kc.get("/api/teacher/summary", headers=H()).status_code == 403
    assert kc.get("/api/users/other", headers=H("me1")).status_code == 403
    assert kc.get("/api/users/me1", headers=H("me1")).status_code == 200
    t = H("t1", roles=("student", "teacher"))
    assert kc.get("/api/admin/courses", headers=t).status_code == 200
    assert kc.get("/api/teacher/summary", headers=t).status_code == 200
    assert kc.get("/api/users/other", headers=t).status_code == 200
    assert kc.get("/api/me", headers=H("a1", roles=("admin",))).json()["role"] == "admin"


# ---------- курсы ----------

CHOICE = {"kind": "choice", "title": "Бинпоиск", "topic": "Поиск", "question": "Сложность бинарного поиска?",
          "options": ["O(n)", "O(log n)", "O(1)"], "answer": "O(log n)", "explanation": "Отрезок делится пополам"}
SHORT = {"kind": "short", "title": "LIFO", "topic": "Стек", "question": "Как называется структура LIFO?",
         "answer": "стек", "accept": ["stack"], "difficulty": -1}
OUTPUT = {"kind": "output", "title": "sorted", "topic": "Сортировки", "code": "print(sorted([3, 1, 2]))", "difficulty": 1}


def make_course(c, tasks=(CHOICE, SHORT, OUTPUT), publish=True, headers=None):
    cid = c.post("/api/admin/courses", json={"title": "Алгоритмы"}, headers=headers).json()["id"]
    for t in tasks:
        assert c.post(f"/api/admin/courses/{cid}/tasks", json=t, headers=headers).status_code == 201
    if publish:
        assert c.put(f"/api/admin/courses/{cid}", json={"status": "published"}, headers=headers).status_code == 200
    return cid


def test_course_lifecycle_and_task_kinds(c):
    cid = make_course(c, publish=False)
    assert [x["id"] for x in c.get("/api/courses").json()] == ["python", "arena"]   # черновик не виден
    assert c.get(f"/api/tasks?user=s&course={cid}").status_code == 404
    c.put(f"/api/admin/courses/{cid}", json={"status": "published"})
    assert [x["id"] for x in c.get("/api/courses").json()] == ["python", "arena", cid]

    rows = c.get(f"/api/tasks?user=s&course={cid}").json()
    assert [r["kind"] for r in rows["items"]] == ["choice", "short", "output"]
    assert rows["topics"] == ["Поиск", "Стек", "Сортировки"]
    assert rows["recommended"] in {r["id"] for r in rows["items"]}
    ids = [r["id"] for r in rows["items"]]

    t = c.get(f"/api/tasks/{ids[0]}?user=s").json()
    assert t["options"] == CHOICE["options"] and "answer" not in t
    assert not c.post(f"/api/tasks/{ids[0]}/answer", json={"user_id": "s", "answer": "O(n)"}).json()["correct"]
    r = c.post(f"/api/tasks/{ids[0]}/answer", json={"user_id": "s", "answer": "O(log n)"}).json()
    assert r["correct"] and r["result"]["next_task"] in ids[1:]                 # следующая из того же курса
    assert c.get(f"/api/tasks/{ids[0]}?user=s").json()["explanation"] == CHOICE["explanation"]
    assert c.post(f"/api/tasks/{ids[1]}/answer", json={"user_id": "s", "answer": " STACK "}).json()["correct"]
    out = c.get(f"/api/admin/courses/{cid}").json()["tasks"][2]
    assert out["answer"] == "[1, 2, 3]" and out["question"] == catalog.QUESTION   # ответ взят из запуска кода
    assert c.post(f"/api/tasks/{ids[2]}/answer", json={"user_id": "s", "answer": "[1,2,3]"}).json()["correct"]

    me = c.get("/api/me?user=s").json()
    assert {x["id"]: x["solved"] for x in me["courses"]} == {"python": 0, "arena": 0, cid: 3}
    assert c.get(f"/api/recommend?user=s&course={cid}").json()["task_id"] in ids

    c.put(f"/api/admin/courses/{cid}", json={"status": "draft"})                 # снят с публикации
    assert c.get(f"/api/tasks/{ids[0]}?user=s").status_code == 404
    assert c.delete(f"/api/admin/courses/{cid}").status_code == 204
    assert c.get(f"/api/admin/courses/{cid}").status_code == 404


def test_course_validation(c):
    cid = make_course(c, tasks=(), publish=False)
    assert c.put(f"/api/admin/courses/{cid}", json={"status": "published"}).status_code == 422   # пустой курс
    bad = [CHOICE | {"answer": "O(n^2)"}, CHOICE | {"options": ["один"]}, SHORT | {"answer": ""},
           OUTPUT | {"code": "1/0"}, OUTPUT | {"code": "while True: pass"}, OUTPUT | {"code": "x = 1"}]
    for t in bad:
        assert c.post(f"/api/admin/courses/{cid}/tasks", json=t).status_code == 422, t
    assert c.put("/api/admin/courses/python", json={"title": "x"}).status_code == 409        # встроенный
    assert len(c.get("/api/admin/courses/python").json()["tasks"]) == 50
    r = c.post("/api/admin/run", json={"code": "print('привет')"}).json()
    assert r == {"output": "привет"}


def test_edit_and_delete_task_last_task_makes_draft(c):
    cid = make_course(c, tasks=(SHORT,))
    tid = c.get(f"/api/admin/courses/{cid}").json()["tasks"][0]["id"]
    assert c.put(f"/api/admin/courses/{cid}/tasks/{tid}", json=SHORT | {"answer": "очередь"}).json()["id"] == tid
    assert catalog.CATALOG[tid].answer == "очередь"
    assert c.delete(f"/api/admin/courses/{cid}/tasks/{tid}").status_code == 204
    assert c.get(f"/api/admin/courses/{cid}").json()["status"] == "draft"


def test_courses_survive_restart(c):
    store = app.state.store
    cid = make_course(c)
    catalog.unregister_course(cid)          # «перезапуск»: реестр пуст, хранилище на месте
    import asyncio
    asyncio.run(courses.load_all(store))
    assert len(catalog.course_tasks(cid)) == 3


def test_admin_in_keycloak_mode_records_author(kc):
    t = H("teach", roles=("teacher",))
    cid = make_course(kc, tasks=(SHORT,), headers=t)
    assert kc.get(f"/api/admin/courses/{cid}", headers=t).json()["created_by"] == "teach"


# ---------- силлабус ----------

def wait_job(c, job_id):
    for _ in range(200):
        j = c.get(f"/api/admin/jobs/{job_id}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("задание не завершилось")


def test_syllabus_with_ai_drops_invalid_tasks(c, monkeypatch):
    seen = {}

    async def fake_ai(text, pdf, filename, n_tasks):
        seen.update(text=text, n=n_tasks)
        G = courses.GenTask
        return courses.GenCourse(title="Алгоритмы и структуры данных", description="Курс", topics=["Сортировки", "Поиск"],
                                 tasks=[G(**CHOICE | {"code": "", "difficulty": -1}),
                                        G(**OUTPUT | {"question": "", "options": [], "answer": "[3, 2, 1]", "explanation": ""}),
                                        G(**OUTPUT | {"code": "print(1/0)", "question": "", "options": [], "answer": "", "explanation": ""}),
                                        G(**CHOICE | {"answer": "нет такого", "code": "", "difficulty": 0})])
    monkeypatch.setattr(courses, "ai_generate", fake_ai)
    with TestClient(app) as cl:
        r = cl.post("/api/admin/syllabus", files={"file": ("s.md", "Неделя 1. Сортировки\nНеделя 2. Поиск".encode())},
                    data={"n_tasks": "12"})
        assert r.status_code == 202
        j = wait_job(cl, r.json()["id"])
        assert j["status"] == "done" and j["ai"] and "отброшено при проверке: 2" in j["message"]
        course = cl.get(f"/api/admin/courses/{j['course_id']}").json()
    assert seen == {"text": "Неделя 1. Сортировки\nНеделя 2. Поиск", "n": 12}
    assert course["status"] == "draft" and course["source"] == "syllabus"
    assert [t["kind"] for t in course["tasks"]] == ["choice", "output"]
    assert course["tasks"][1]["answer"] == "[1, 2, 3]"                 # ответ ИИ заменён фактическим выводом


def test_syllabus_without_ai_makes_draft_with_topics(c, monkeypatch):
    async def no_ai(*a):
        raise TypeError("Could not resolve authentication method")
    monkeypatch.setattr(courses, "ai_generate", no_ai)
    doc = io.BytesIO()
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    paras = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in
                    ["СИЛЛАБУС дисциплины «Базы данных»", "Тема 1. Реляционная модель", "Тема 2. SQL", "Тема 3. Нормализация"])
    with zipfile.ZipFile(doc, "w") as z:
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{paras}</w:body></w:document>")
    with TestClient(app) as cl:
        r = cl.post("/api/admin/syllabus", files={"file": ("db.docx", doc.getvalue())})
        j = wait_job(cl, r.json()["id"])
        course = cl.get(f"/api/admin/courses/{j['course_id']}").json()
    assert j["status"] == "done" and not j["ai"] and "ANTHROPIC_API_KEY" in j["message"]
    assert course["title"] == "Базы данных"
    assert course["topics"] == ["Реляционная модель", "SQL", "Нормализация"] and course["tasks"] == []


def test_syllabus_rejects_bad_files(c):
    assert c.post("/api/admin/syllabus", files={"file": ("x.exe", b"MZ")}).status_code == 415
    big = b"a" * (courses.MAX_UPLOAD + 1)
    assert c.post("/api/admin/syllabus", files={"file": ("x.txt", big)}).status_code == 413


def test_dev_teacher_token_protects_admin(c, monkeypatch):
    monkeypatch.setenv("TEACHER_TOKEN", "s3cret")
    assert c.get("/api/admin/courses").status_code == 403
    assert c.get("/api/admin/courses", headers={"X-Teacher-Token": "s3cret"}).status_code == 200


def test_now_is_timezone_aware():
    assert datetime.fromisoformat(courses._now()).tzinfo == timezone.utc


def test_analytics_personal_and_group(c, kc):
    s = H("an1")
    tid = "q00"
    ans = catalog.CATALOG[tid].answer
    assert kc.post(f"/api/tasks/{tid}/answer", json={"answer": "неверно"}, headers=s).status_code == 200
    assert kc.post(f"/api/tasks/{tid}/answer", json={"answer": ans}, headers=s).json()["correct"]
    d = kc.get("/api/analytics?course=python", headers=s).json()
    assert d["kpi"]["solved_7d"] == 1 and d["kpi"]["solved_total"] == 1 and d["kpi"]["avg_attempts"] == 2
    assert len(d["daily"]) == 84 and d["daily"][-1]["solved"] == 1 and d["daily"][-1]["xp"] > 0
    assert next(t for t in d["topics"] if t["topic"] == "Основы")["solved"] == 1
    # чужой user в запросе игнорируется: в режиме Keycloak аналитика всегда своя
    assert kc.get("/api/analytics?user=other&course=python", headers=s).json()["kpi"]["solved_total"] == 1
    # группа: только преподавателю
    assert kc.get("/api/teacher/analytics?course=python", headers=s).status_code == 403
    g = kc.get("/api/teacher/analytics?course=python", headers=H("t1", roles=("teacher",))).json()
    assert g["students"] >= 1 and g["active_7d"] >= 1 and len(g["daily"]) == 28
    row = next(t for t in g["tasks"] if t["id"] == tid)
    assert row["solved"] >= 1 and row["solve_rate"] is not None


def test_enrollment_respects_credit_limit_and_gates_tasks(c, kc):
    s = H("en1")
    admin = H("boss", roles=("admin",))
    # админ создаёт группу с лимитом 8 кредитов и добавляет студента
    g = kc.post("/api/campus/groups", json={"name": "Т-1", "credit_limit": 8}, headers=admin).json()
    kc.post(f"/api/campus/groups/{g['id']}/members", json={"user_ids": ["en1"]}, headers=admin)
    assert kc.get("/api/tasks?course=python", headers=s).status_code == 403          # сначала запись
    e = kc.get("/api/enrollment", headers=s).json()
    assert e["limit"] == 8 and e["used"] == 0 and e["group"]["name"] == "Т-1"
    e = kc.post("/api/enrollment", json={"course": "python"}, headers=s).json()       # 6 кредитов
    assert e["used"] == 6 and e["enrolled"] == ["python"]
    r = kc.post("/api/enrollment", json={"course": "arena"}, headers=s)              # ещё 4 > 8
    assert r.status_code == 409 and "кредит" in r.json()["detail"]
    assert kc.get("/api/tasks?course=python", headers=s).status_code == 200
    assert kc.delete("/api/enrollment/python", headers=s).json()["used"] == 0
    # закрытая запись
    kc.put("/api/campus/courses/arena/open", json={"open": False}, headers=admin)
    assert kc.post("/api/enrollment", json={"course": "arena"}, headers=s).status_code == 409


def test_roles_see_their_own_areas(c, kc):
    t1, t2 = H("t1", roles=("teacher",)), H("t2", roles=("teacher",))
    cid = kc.post("/api/admin/courses", json={"title": "Мой курс", "credits": 7}, headers=t1).json()["id"]
    assert cid in [x["id"] for x in kc.get("/api/admin/courses", headers=t1).json()]
    assert cid not in [x["id"] for x in kc.get("/api/admin/courses", headers=t2).json()]   # чужие не видны
    assert kc.put(f"/api/admin/courses/{cid}", json={"title": "Взлом"}, headers=t2).status_code == 403
    assert kc.put(f"/api/admin/courses/{cid}", json={"credits": 3}, headers=t1).json()["credits"] == 3
    assert kc.get("/api/teacher/overview", headers=t1).json()["courses"][0]["id"] == cid
    # учебная часть только администратору
    assert kc.get("/api/campus/groups", headers=t1).status_code == 403
    assert kc.get("/api/campus/users", headers=H("s9")).status_code == 403
    for h in (t1, t2):
        kc.get("/api/me", headers=h)   # пользователь попадает в справочник при входе
    users = kc.get("/api/campus/users", headers=H("boss", roles=("admin",))).json()
    assert {"t1", "t2"} <= {u["id"] for u in users if u["role"] == "teacher"}
