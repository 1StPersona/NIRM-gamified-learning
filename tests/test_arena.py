"""«Код-арена»: интерактивные задачи, в которых код студента управляет роботом и змейкой."""
import pytest
from fastapi.testclient import TestClient

from services.gamification_api import app as app_mod
from services.gamification_api import arena, catalog
from services.gamification_api import arena_engine as eng


@pytest.fixture()
def c(monkeypatch):
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    app_mod.app.state.store = app_mod.MemoryStore()
    with TestClient(app_mod.app) as client:
        yield client


@pytest.mark.parametrize("lv", arena.LEVELS, ids=lambda lv: lv["id"])
def test_every_level_is_solvable_and_starter_is_not(lv):
    assert arena.run(lv["id"], lv["solution"])["ok"], lv["id"]
    assert not arena.run(lv["id"], lv["starter"])["ok"], lv["id"]


def test_levels_are_registered_as_a_course():
    tasks = catalog.course_tasks(arena.COURSE)
    assert len(tasks) == len(arena.LEVELS) and all(t.kind == "arena" for t in tasks.values())
    ds = [t.difficulty for t in tasks.values()]
    assert ds == sorted(ds)


def test_robot_replay_crash_and_stars():
    lv = arena.BY_ID["a04"]["level"]
    r = eng.replay_robot(lv, ["L", "F"])           # налево стена
    assert not r["ok"] and r["frames"][-1]["crashed"]
    r = eng.replay_robot(lv, ["F"] * 7)
    assert r["score"] == 4 and not r["ok"]          # звёзды верхнего ряда, до флага не дошёл


def test_errors_and_infinite_loops_are_reported():
    r = arena.run("a01", "forward()\nprint('шаг')\n1/0\n")
    assert not r["ok"] and "ZeroDivisionError" in r["error"] and "строка 3" in r["error"]
    assert r["log"].strip() == "шаг" and len(r["frames"]) == 2      # один шаг успел выполниться
    r = arena.run("a01", "while True:\n    left()\n")
    assert not r["ok"] and "бесконечный цикл" in r["error"]
    r = arena.run("a06", "def step(*a):\n    while True:\n        pass\n")
    assert not r["ok"] and r["error"]


def test_result_is_judged_by_server_replay_not_by_sandbox():
    # код подменяет состояние робота в песочнице, но сервис переигрывает действия своим движком
    code = "import gc\nfor o in gc.get_objects():\n    if type(o).__name__ == 'Robot':\n        o.x, o.y = o.flag\n"
    assert not arena.run("a01", code)["ok"]


def test_api_run_and_answer(c):
    t = c.get("/api/tasks/a01?user=s").json()
    assert t["kind"] == "arena" and t["arena"]["game"] == "robot" and "answer" not in t
    r = c.post("/api/tasks/a01/run", json={"code": "forward()"}).json()
    assert not r["ok"] and len(r["frames"]) == 2
    assert c.get("/api/users/s").json()["xp"] == 0          # пробный запуск не меняет прогресс
    a = c.post("/api/tasks/a01/answer", json={"user_id": "s", "answer": arena.BY_ID["a01"]["solution"]}).json()
    assert a["correct"] and a["result"]["xp_gained"] > 0 and a["result"]["next_task"].startswith("a")
    assert c.post("/api/tasks/q00/run", json={"code": "print(1)"}).status_code == 404
    assert [x["id"] for x in c.get("/api/courses").json()][:2] == ["python", "arena"]
