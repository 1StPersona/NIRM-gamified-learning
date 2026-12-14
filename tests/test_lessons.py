"""Теоретические главы курса: по главе на тему, перед задачами."""
import pytest
from fastapi.testclient import TestClient

from services.gamification_api import catalog, lessons
from services.gamification_api.app import MemoryStore, app

TASK = {"kind": "short", "title": "PK", "topic": "Ключи", "question": "Что однозначно определяет строку?",
        "answer": "первичный ключ"}


@pytest.fixture
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.setenv("NIRM_DEV_NO_AUTH", "1")
    app.state.store = MemoryStore()
    yield TestClient(app)


def test_builtin_python_has_theory_for_every_topic(c):
    r = c.get("/api/courses/python/lessons").json()
    assert r["with_theory"] == len(r["chapters"]) == len(catalog.course_topics("python"))
    first = r["chapters"][0]
    assert first["topic"] == "Основы" and first["minutes"] >= 1 and first["tasks"]


def test_teacher_writes_chapter_before_tasks(c):
    cid = c.post("/api/admin/courses", json={"title": "БД"}).json()["id"]
    c.post(f"/api/admin/courses/{cid}/tasks", json=TASK)
    r = c.put(f"/api/admin/courses/{cid}/lessons/Введение", json={"title": "Зачем нужны БД", "body": "Текст " * 10})
    assert r.status_code == 200 and r.json()["has_theory"]
    c.put(f"/api/admin/courses/{cid}/lessons/Ключи", json={"title": "Ключи", "body": "## PK\nПервичный ключ."})
    ch = c.get(f"/api/admin/courses/{cid}/lessons").json()["chapters"]
    assert [(x["topic"], x["has_theory"], len(x["tasks"])) for x in ch] == [("Ключи", True, 1), ("Введение", True, 0)]
    assert c.get(f"/api/courses/{cid}/lessons").status_code == 404           # черновик студентам не виден
    c.put(f"/api/admin/courses/{cid}", json={"status": "published"})
    assert c.get(f"/api/courses/{cid}/lessons").json()["with_theory"] == 2
    assert c.delete(f"/api/admin/courses/{cid}/lessons/Введение").status_code == 204
    assert [x["topic"] for x in c.get(f"/api/courses/{cid}/lessons").json()["chapters"]] == ["Ключи"]


def test_ai_draft_is_not_saved(c, monkeypatch):
    cid = c.post("/api/admin/courses", json={"title": "БД"}).json()["id"]

    async def fake(course, topic):
        return lessons.GenLesson(title=f"Глава: {topic}", body="Черновик")
    monkeypatch.setattr(lessons, "ai_lesson", fake)
    r = c.post(f"/api/admin/courses/{cid}/lessons/Ключи/draft").json()
    assert r == {"topic": "Ключи", "title": "Глава: Ключи", "body": "Черновик"}
    assert not any(x["has_theory"] for x in c.get(f"/api/admin/courses/{cid}/lessons").json()["chapters"])


def test_ai_draft_without_key_explains(c, monkeypatch):
    cid = c.post("/api/admin/courses", json={"title": "БД"}).json()["id"]

    async def boom(course, topic):
        raise RuntimeError("Could not resolve authentication method")
    monkeypatch.setattr(lessons, "ai_lesson", boom)
    r = c.post(f"/api/admin/courses/{cid}/lessons/Ключи/draft")
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
