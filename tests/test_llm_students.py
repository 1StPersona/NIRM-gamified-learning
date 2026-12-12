"""Проверка механики прогона ИИ-студентов на подставном клиенте (без API и без затрат).

Подставной клиент — не результат исследования: он нужен только чтобы убедиться, что калибровка,
правила выбора, журнал и пересчёт --offline работают."""
import json
import random
from types import SimpleNamespace

from services.gamification_api import catalog
from simulation import llm_students as ls

SKILL = {"weak": 15, "medium": 30, "strong": 45}   # «знает» задачи с номером меньше порога


class FakeMessages:
    def __init__(self):
        self.rng = random.Random(0)

    def create(self, model, max_tokens, system, messages, **kw):
        level = next(lv for lv in ls.LEVELS if ls.PERSONAS[lv] in system)
        code = messages[0]["content"].rsplit("\n\n", 1)[-1]
        task = next(t for t in catalog.CATALOG.values() if t.code.endswith(code) or code.endswith(t.code))
        know = int(task.id[1:]) < SKILL[level] or self.rng.random() < 0.2
        text = task.answer if know else "не знаю"
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=2))


def test_pipeline_and_offline_replay(tmp_path):
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE)
    log = tmp_path / "log.jsonl"
    ans = ls.Answerer("fake", log, offline=True)
    ans.offline, ans.client = False, SimpleNamespace(messages=FakeMessages())
    p = ls.calibrate(ans, tasks, reps=2, workers=4)
    assert p["strong", "q40"] == 1.0 and p["weak", "q00"] == 1.0
    st = ls.run_policies(ans, tasks, p, n_students=2, attempts=8, memory_size=3, seed=1, workers=4)
    rows = [ls.summarize(st, pol, None) for pol in ls.POLICIES]
    assert all(r["attempts"] == 3 * 2 * 8 for r in rows)
    lin = next(s for s in st if s.policy == "linear" and s.level == "strong")
    assert lin.log[0]["task"] == "q00"            # линейный порядок начинается с самой лёгкой
    calls = ans.calls
    # журнал позволяет пересчитать всё без вызовов модели
    off = ls.Answerer("fake", log, offline=True)
    st2 = ls.run_policies(off, tasks, ls.calibrate(off, tasks, 2, 4), 2, 8, 3, 1, 4)
    assert off.calls == 0 and calls > 0
    assert [r["ok"] for s in st2 for r in s.log] == [r["ok"] for s in st for r in s.log]
    assert all(json.loads(line)["answer"] is not None for line in log.read_text().splitlines())


class FakeTopicMessages:
    """Знает задачу, если её тема помечена как пройденная; отвечает в тегах."""

    def create(self, model, max_tokens, system, messages, **kw):
        content = messages[0]["content"]
        code = content.rsplit("\n\n", 1)[-1]
        task = next(t for t in catalog.CATALOG.values() if t.code.endswith(code) or code.endswith(t.code))
        text = f"думаю...\n<answer>{task.answer if '(пройдена)' in content else 'не знаю'}</answer>"
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=10, output_tokens=2))


def test_topics_profile_follows_platform_rules(tmp_path):
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE)
    ans = ls.Answerer("fake", tmp_path / "log.jsonl", offline=True)
    ans.offline, ans.client = False, SimpleNamespace(messages=FakeTopicMessages())
    p = ls.calibrate(ans, tasks, reps=1, workers=4, profile="topics")
    assert p["weak", "q00"] == 1.0 and p["weak", "q42"] == 0.0 and p["strong", "q36"] == 1.0
    st = ls.run_policies(ans, tasks, p, n_students=1, attempts=20, memory_size=3, seed=1, workers=4,
                         profile="topics")
    for s in st:
        solved = [r["task"] for r in s.log if r["ok"]]
        assert len(solved) == len(set(solved))                        # решённая задача не выдаётся снова
        assert all(a["task"] != b["task"] for a, b in zip(s.log, s.log[1:]))   # и только что показанная тоже
    weak = next(s for s in st if s.policy == "adaptive" and s.level == "weak")
    assert len(weak.known) > len(ls.KNOWN_TOPICS["weak"])             # темы осваиваются по разборам


def test_cohort_run_end_to_end(tmp_path):
    from simulation import cohort as co

    co.save(co.generate(10, 1), tmp_path / "cohort.csv")
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE)
    ans = ls.Answerer("fake", tmp_path / "log.jsonl", offline=True)
    ans.offline, ans.client = False, SimpleNamespace(messages=FakeTopicMessages())
    args = SimpleNamespace(cohort=str(tmp_path / "cohort.csv"), reps=1, workers=4, attempts=10, memory=3, seed=1,
                           model="fake")
    ls.run_cohort(args, ans, tasks, tmp_path)
    for name in ("llm_students.csv", "llm_students_paired.csv", "llm_students_by_education.png",
                 "llm_students_attempts.csv", "llm_students_calibration.csv"):
        assert (tmp_path / name).exists()
    assert ls.sign_test([1] * 10) < 0.01 and ls.sign_test([1, -1]) == 1.0
