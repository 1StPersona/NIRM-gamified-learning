"""Вторая проверка правил выбора задач: ИИ-студенты (LLM) решают настоящие задачи платформы.

Первая проверка (simulation/policies.py) использует математическую модель студента: исход попытки
разыгрывается по логистической формуле. Здесь вместо формулы отвечает языковая модель Claude,
которой промтом задан уровень студента («слабый», «средний», «сильный»). Студент получает код
задачи из каталога платформы (50 задач «Что выведет программа?») и пишет ответ; ответ проверяется
тем же кодом, что и на платформе (catalog.check_task). Система по-прежнему видит только исходы и
ведёт рейтинг Эло, как на платформе.

Этапы
  1. Калибровка. Каждый уровень решает каждую задачу R раз без памяти о прошлых задачах.
     Доля верных ответов даёт «истинную» вероятность успеха p(уровень, задача), которую
     сама система не знает. Это аналог p* в первой симуляции.
  2. Прогон. Для каждого правила выбора (linear = СГ, adaptive = АГ, mixed = АГ + 10 % случайных)
     и каждого уровня заводятся N студентов, каждый делает T попыток. Студент помнит последние
     MEMORY разборов (свой ответ, верный ответ), то есть может учиться на ошибках.
     Для каждой попытки берётся p(уровень, задача) из калибровки, по ней считается доля попыток
     в «зоне посильной сложности» 0,5 ≤ p ≤ 0,85 (те же границы, что в policies.py).

Каждый ответ модели пишется в журнал bench/results/llm_students_log.jsonl. Повторный запуск берёт
ответы из журнала, поэтому метрики можно пересчитать без API и без затрат (--offline).

Запуск:  ANTHROPIC_API_KEY=... python -m simulation.llm_students --model claude-haiku-5-5
Пересчёт по журналу:  python -m simulation.llm_students --offline
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from gamification import adaptive
from services.gamification_api import catalog

POLICIES = ("linear", "adaptive", "mixed")
LEVELS = ("weak", "medium", "strong")
LEVEL_RU = {"weak": "слабый", "medium": "средний", "strong": "сильный"}
POLICY_RU = {"linear": "СГ (линейный)", "adaptive": "АГ (Эло)", "mixed": "АГ + 10 % случайных"}
ZONE = (0.5, 0.85)
EPS = 0.1
K = 0.2
RESULTS = Path("bench/results")

COMMON = (
    "Тебе показывают короткую программу на Python и спрашивают, что она выведет. "
    "Ты не можешь запускать код. Отвечай так, как ответил бы этот студент: быстро, по первому впечатлению, "
    "без пошагового разбора. Если в коде есть то, чего студент не знает, напиши его лучшую догадку, "
    "а не правильный ответ. Не изображай ошибки нарочно там, где студент тему знает.\n"
    "Формат ответа: только то, что появится на экране, без пояснений, без кавычек вокруг и без markdown."
)

PERSONAS = {
    "weak": (
        "Ты студент первого курса, изучаешь Python третью неделю. Уверенно знаешь: print, арифметику "
        "(+, -, *, /), переменные, строки в кавычках, len, простой цикл for по range. Слышал, но путаешься: "
        "// и %, списки и их методы, индексы и срезы, while, bool. Не проходил: словари, множества, "
        "генераторы списков, функции с параметрами по умолчанию, lambda, map, классы, исключения, "
        "рекурсию, замыкания, nonlocal, декораторы, yield, itertools, functools."
    ),
    "medium": (
        "Ты студент второго курса, уже сдал вводный курс Python. Уверенно знаешь: основы, строки и срезы, "
        "списки и их методы, циклы, словари и множества, генераторы списков, функции, try/except, "
        "простую рекурсию. Знаешь поверхностно: lambda, map, sorted с key, классы и атрибуты класса. "
        "Не разбирался в тонкостях: изменяемые аргументы по умолчанию, ссылки на один и тот же список, "
        "позднее связывание в замыканиях, nonlocal, генераторы и yield, декораторы, super(), reduce, "
        "точность float."
    ),
    "strong": (
        "Ты сильный студент старшего курса, несколько лет пишешь на Python и участвуешь в олимпиадах. "
        "Знаешь язык глубоко, включая изменяемость, замыкания, генераторы, декораторы, ООП и стандартную "
        "библиотеку. Иногда ошибаешься по невнимательности, потому что отвечаешь быстро."
    ),
}


# ---- вариант «topics» (v2): уровень задаётся явным списком пройденных тем, темы осваиваются по разборам

BASIC = ["Основы", "Строки", "Циклы"]
MIDDLE = ["Списки", "Функции", "Словари", "Генераторы списков", "Множества", "Исключения", "Рекурсия",
          "Области видимости"]
ADVANCED = ["Изменяемость", "ООП"]
KNOWN_TOPICS = {"weak": BASIC, "medium": BASIC + MIDDLE, "strong": BASIC + MIDDLE + ADVANCED}
LEARN_AFTER = 2   # после стольких разборов задач темы студент считает тему пройденной

PERSONAS_V2 = {
    "weak": "Ты студент первого курса, изучаешь Python третью неделю.",
    "medium": "Ты студент второго курса, сдал вводный курс Python.",
    "strong": "Ты сильный студент старшего курса, давно пишешь на Python.",
}
COMMON_V2 = (
    "Тебе показывают короткую программу на Python и спрашивают, что она выведет. Запускать код нельзя.\n"
    "Твои знания ограничены списком пройденных тем, он приходит вместе с задачей. Если тема задачи пройдена, "
    "отвечай как студент, который её знает. Если тема не пройдена, ты видишь эту конструкцию впервые: "
    "не пользуйся знаниями о ней, а прочитай код буквально и дай догадку новичка; верный ответ здесь возможен "
    "только случайно. Разборы прошлых задач ты помнишь и можешь использовать.\n"
    "Отвечай быстро, без длинных рассуждений. В конце обязательно напиши ответ внутри тегов "
    "<answer></answer>: ровно то, что появится на экране."
)


def system_prompt(level: str, profile: str = "prompt") -> str:
    if profile == "topics":
        return f"{PERSONAS_V2[level]}\n\n{COMMON_V2}"
    return f"{PERSONAS[level]}\n\n{COMMON}"


def user_prompt(task: catalog.Task, memory: list[str], known: list[str] | None = None) -> str:
    parts = []
    if known is not None:
        status = "пройдена" if task.topic in known else "НЕ пройдена"
        parts.append(f"Пройденные темы: {', '.join(known)}.\nТема этой задачи: {task.topic} ({status}).")
    if memory:
        parts.append("Разборы твоих последних задач (что ты ответил и как было на самом деле):\n" + "\n".join(memory))
    parts.append(f"{task.question}\n\n{task.code}")
    return "\n\n".join(parts)


def feedback(task: catalog.Task, answer: str, ok: bool, reveal: bool = True) -> str:
    one = lambda s: " / ".join(s.strip().splitlines()) or "(пусто)"
    verdict = "верно" if ok else (f"неверно, правильно: {one(task.answer)}" if reveal else "неверно")
    return f"- «{task.title}»: ты ответил {one(answer)} — {verdict}"


def clean(text: str) -> str:
    tagged = re.findall(r"<answer>(.*?)</answer>", text, re.DOTALL)
    if tagged:
        return tagged[-1].strip("\n")
    text = text.strip()
    m = re.match(r"^```[a-zA-Z]*\n(.*?)\n?```$", text, re.DOTALL)
    return m.group(1) if m else text


# ---------------------------------------------------------------- вызов модели и журнал


class Answerer:
    """Ответы модели с журналом: ключ = (модель, промты, номер повтора). Совпавший ключ берётся из журнала."""

    def __init__(self, model: str, log_path: Path, offline: bool = False):
        self.model, self.log_path, self.offline = model, log_path, offline
        self.cache: dict[str, str] = {}
        self.lock = threading.Lock()
        self.calls = 0
        self.usage = defaultdict(int)
        if log_path.exists():
            for line in log_path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                self.cache[rec["key"]] = rec["answer"]
        self.client = None
        if not offline:
            import anthropic
            self.client = anthropic.Anthropic(max_retries=6)

    def key(self, system: str, user: str, rep: int) -> str:
        return hashlib.sha256(json.dumps([self.model, system, user, rep], ensure_ascii=False).encode()).hexdigest()

    def ask(self, system: str, user: str, rep: int, meta: dict) -> str:
        k = self.key(system, user, rep)
        if k in self.cache:
            return self.cache[k]
        if self.offline:
            raise RuntimeError("ответа нет в журнале, а запуск --offline")
        kwargs = {"output_config": {"effort": "low"}}
        if self.model.startswith("claude-haiku-5"):
            kwargs["thinking"] = {"type": "disabled"}   # «отвечает сразу»; на Opus 5.5 отключить нельзя
        resp = self.client.messages.create(
            model=self.model, max_tokens=2000, system=system,
            messages=[{"role": "user", "content": user}], **kwargs,
        )
        if resp.stop_reason == "refusal":
            text = ""
        else:
            text = "".join(b.text for b in resp.content if b.type == "text")
        answer = clean(text)
        with self.lock:
            self.calls += 1
            self.usage["input"] += resp.usage.input_tokens
            self.usage["output"] += resp.usage.output_tokens
            self.cache[k] = answer
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": k, "model": self.model, **meta, "answer": answer},
                                   ensure_ascii=False) + "\n")
        return answer


# ---------------------------------------------------------------- этап 1: калибровка


def calibrate(ans: Answerer, tasks: dict[str, catalog.Task], reps: int, workers: int,
              profile: str = "prompt") -> dict[tuple[str, str], float]:
    jobs = [(lv, tid, r) for lv in LEVELS for tid in tasks for r in range(reps)]

    def one(job):
        lv, tid, r = job
        known = KNOWN_TOPICS[lv] if profile == "topics" else None
        a = ans.ask(system_prompt(lv, profile), user_prompt(tasks[tid], [], known), r,
                    {"phase": "calibration", "profile": profile, "level": lv, "task": tid, "rep": r})
        return lv, tid, catalog.check_task(tasks[tid], a)

    hits = defaultdict(int)
    with ThreadPoolExecutor(workers) as pool:
        for lv, tid, ok in pool.map(one, jobs):
            hits[lv, tid] += ok
    return {key: hits[key] / reps for key in ((lv, tid) for lv in LEVELS for tid in tasks)}


# ---------------------------------------------------------------- этап 2: прогон правил выбора


@dataclass
class Student:
    policy: str
    level: str
    idx: int
    theta: float = 0.0          # оценка системы
    pos: int = 0                # позиция в линейном порядке
    memory: list[str] = field(default_factory=list)
    log: list[dict] = field(default_factory=list)
    known: list[str] | None = None
    seen: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    learn_after: int = LEARN_AFTER
    persona: str | None = None   # для когорты: описание из bench/results/cohort.csv
    edu: str | None = None
    sid: str | None = None
    known0: int = 0


def cohort_persona(row: dict) -> str:
    return f"Ты {row['education_ru']}, программируешь на Python {row['experience']} мес."


def cohort_students(cohort: list[dict]) -> list[Student]:
    """Каждый профиль когорты проходит все три правила (парный план: один и тот же «студент» в трёх условиях)."""
    return [Student(pol, r["segment"], i, known=list(r["known_topics"]), learn_after=r["learn_after"],
                    persona=cohort_persona(r), edu=r["education"], sid=r["id"], known0=len(r["known_topics"]))
            for pol in POLICIES for i, r in enumerate(cohort)]


def calibrate_cohort(ans: Answerer, tasks: dict[str, catalog.Task], reps: int, workers: int) -> dict:
    """p(задача | тема освоена) и p(задача | тема не освоена) для нейтрального студента."""
    all_topics = list(dict.fromkeys(t.topic for t in tasks.values()))
    jobs = [(state, tid, r) for state in ("known", "unknown") for tid in tasks for r in range(reps)]

    def one(job):
        state, tid, r = job
        known = all_topics if state == "known" else [x for x in all_topics if x != tasks[tid].topic]
        a = ans.ask(f"Ты студент, изучающий Python.\n\n{COMMON_V2}", user_prompt(tasks[tid], [], known), r,
                    {"phase": "calibration", "profile": "cohort", "state": state, "task": tid, "rep": r})
        return state, tid, catalog.check_task(tasks[tid], a)

    hits = defaultdict(int)
    with ThreadPoolExecutor(workers) as pool:
        for state, tid, ok in pool.map(one, jobs):
            hits[state, tid] += ok
    return {(st, tid): hits[st, tid] / reps for st in ("known", "unknown") for tid in tasks}


def run_policies(ans: Answerer, tasks: dict[str, catalog.Task], p_true: dict, n_students: int, attempts: int,
                 memory_size: int, seed: int, workers: int, profile: str = "prompt",
                 students: list[Student] | None = None) -> list[Student]:
    order = sorted(tasks, key=lambda q: (tasks[q].difficulty, q))
    est_d = {pol: {q: tasks[q].difficulty for q in tasks} for pol in POLICIES}   # как на платформе: старт с метки
    if students is None:
        students = [Student(pol, lv, i, known=list(KNOWN_TOPICS[lv]) if profile == "topics" else None)
                    for pol in POLICIES for lv in LEVELS for i in range(n_students)]
        for s in students:
            s.known0 = len(s.known or [])
    rng = random.Random(seed)

    platform = profile in ("topics", "cohort")   # v2 повторяет правила сервиса: решённые задачи закрыты, ответ не показывается

    for t in range(attempts):
        picks = []
        for s in students:
            explore = False
            # как app._pick: закрыты решённые задачи и только что показанная
            solved = ({r["task"] for r in s.log if r["ok"]} | {s.log[-1]["task"]}) if platform and s.log else set()
            open_q = [q for q in order if q not in solved] or order
            if s.policy == "linear":
                q = open_q[0] if platform else order[min(s.pos, len(order) - 1)]
            elif s.policy == "mixed" and rng.random() < EPS:
                q, explore = rng.choice(open_q), True
            else:
                q = adaptive.select_task(s.theta, {k: est_d[s.policy][k] for k in open_q})
            picks.append((s, q, explore, t, user_prompt(tasks[q], s.memory[-memory_size:] if memory_size else [], s.known)))

        def one(item):
            s, q, _, t_, up = item
            # номер повтора различает студентов одного уровня с одинаковым промтом
            rep = 1000 + POLICIES.index(s.policy) * 100 + s.idx
            sp = f"{s.persona}\n\n{COMMON_V2}" if s.persona else system_prompt(s.level, profile)
            return ans.ask(sp, up, rep,
                           {"phase": "run", "profile": profile, "policy": s.policy, "level": s.level, "student": s.idx, "t": t_, "task": q})

        with ThreadPoolExecutor(workers) as pool:
            answers = list(pool.map(one, picks))

        for (s, q, explore, _, _), a in zip(picks, answers):   # обновления в фиксированном порядке
            ok = catalog.check_task(tasks[q], a)
            pe = adaptive.p_success(s.theta, est_d[s.policy][q])
            s.log.append({"t": t, "task": q, "ok": ok, "repeat": any(r["task"] == q for r in s.log),
                          "prev_ok": any(r["task"] == q and r["ok"] for r in s.log), "explore": explore, "p_elo": pe,
                          "p_true": p_true["known" if tasks[q].topic in s.known else "unknown", q]
                          if profile == "cohort" else p_true[s.level, q]})
            s.memory.append(feedback(tasks[q], a, ok, reveal=not platform))
            if s.known is not None:
                s.seen[tasks[q].topic] += 1
                if tasks[q].topic not in s.known and s.seen[tasks[q].topic] >= s.learn_after:
                    s.known.append(tasks[q].topic)
            if s.policy == "linear" and ok:
                s.pos += 1
            s.theta, est_d[s.policy][q] = adaptive.elo_update(s.theta, est_d[s.policy][q], ok,
                                                              k_student=K, k_task=K / 2)
        print(f"попытка {t + 1}/{attempts}: вызовов API {ans.calls}", flush=True)
    return students


# ---------------------------------------------------------------- метрики


def summarize(students: list[Student], policy: str, level: str | None, by: str = "level") -> dict:
    sub = [s for s in students if s.policy == policy and (level is None or getattr(s, by) == level)]
    rows = [r for s in sub for r in s.log]
    n = len(rows)
    p = [r["p_true"] for r in rows]
    y = [r["ok"] for r in rows]
    pe = [min(max(r["p_elo"], 1e-6), 1 - 1e-6) for r in rows]
    t_max = max(r["t"] for r in rows)
    half = [r for r in rows if r["t"] > t_max // 2]
    return {
        "policy": policy, by: level or "all", "students": len(sub), "attempts": n,
        "success_rate": sum(y) / n,
        "zone_share": sum(ZONE[0] <= x <= ZONE[1] for x in p) / n,
        "easy_share": sum(x > ZONE[1] for x in p) / n,
        "hard_share": sum(x < ZONE[0] for x in p) / n,
        "zone_share_2nd_half": sum(ZONE[0] <= r["p_true"] <= ZONE[1] for r in half) / max(len(half), 1),
        "mean_gap": sum(abs(x - adaptive.TARGET_P) for x in p) / n,
        "distinct_tasks": sum(len({r["task"] for r in s.log}) for s in sub) / len(sub),
        "repeat_after_success": sum(r["repeat"] and r["prev_ok"] for r in rows) / n,
        "new_topics": sum(len(s.known or []) - s.known0 for s in sub) / len(sub),
        "logloss_elo": -sum(yi * math.log(q) + (1 - yi) * math.log(1 - q) for yi, q in zip(y, pe)) / n,
    }


def plot(rows: list[dict], path: Path, by: str = "level", groups: tuple = LEVELS, titles: dict | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    titles = titles or {lv: f"{LEVEL_RU[lv].capitalize()} ИИ-студент" for lv in LEVELS}
    fig, axes = plt.subplots(1, len(groups), figsize=(3.7 * len(groups), 3.8), sharey=True)
    colors = {"hard_share": "#c0504d", "zone_share": "#4f81bd", "easy_share": "#bfbfbf"}
    labels = {"hard_share": "слишком трудно (p < 0,5)", "zone_share": "зона 0,5–0,85", "easy_share": "слишком легко (p > 0,85)"}
    for ax, lv in zip(axes, groups):
        sub = {r["policy"]: r for r in rows if r[by] == lv}
        bottom = [0.0] * len(POLICIES)
        for m in ("hard_share", "zone_share", "easy_share"):
            vals = [sub[pol][m] * 100 for pol in POLICIES]
            bars = ax.bar(range(len(POLICIES)), vals, bottom=bottom, color=colors[m], label=labels[m],
                          edgecolor="white", width=0.65)
            if m == "zone_share":
                for b, v, b0 in zip(bars, vals, bottom):
                    if v < 6:
                        ax.text(b.get_x() + b.get_width() / 2, b0 + v + 1.5, f"{v:.0f} %", ha="center",
                                va="bottom", color="#1f3864", fontsize=9)
                        continue
                    ax.text(b.get_x() + b.get_width() / 2, b0 + v / 2, f"{v:.0f} %", ha="center", va="center",
                            color="white", fontsize=10, fontweight="bold")
            bottom = [b + v for b, v in zip(bottom, vals)]
        ax.set_xticks(range(len(POLICIES)), ["СГ", "АГ", "АГ+10 %"])
        ax.set_title(titles[lv], fontsize=11)
        ax.set_ylim(0, 100)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("доля попыток, %")
    handles, labs = axes[0].get_legend_handles_labels()
    fig.legend(handles[::-1], labs[::-1], loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--reps", type=int, default=6, help="повторов калибровки на задачу и уровень")
    ap.add_argument("--students", type=int, default=6, help="студентов на уровень и правило")
    ap.add_argument("--attempts", type=int, default=30)
    ap.add_argument("--memory", type=int, default=6, help="сколько последних разборов помнит студент")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--offline", action="store_true", help="только журнал, без вызовов API")
    ap.add_argument("--profile", choices=("prompt", "topics", "cohort"), default="prompt",
                    help="prompt: уровень задан только описанием (v1); topics: явный список пройденных тем (v2); "
                         "cohort: профили из синтетической когорты bench/results/cohort.csv (v3)")
    ap.add_argument("--cohort", default=str(RESULTS / "cohort.csv"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    a.out = a.out or str(RESULTS if a.profile == "prompt" else RESULTS / f"llm_students_{a.profile}")
    if not a.offline and not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Нужен ANTHROPIC_API_KEY (или --offline для пересчёта по журналу).")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE)
    ans = Answerer(a.model, out / "llm_students_log.jsonl", a.offline)
    if a.profile == "cohort":
        run_cohort(a, ans, tasks, out)
        return

    p_true = calibrate(ans, tasks, a.reps, a.workers, a.profile)
    with (out / "llm_students_calibration.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["task", "title", "label_difficulty", *LEVELS])
        for tid, task in tasks.items():
            w.writerow([tid, task.title, task.difficulty, *(round(p_true[lv, tid], 3) for lv in LEVELS)])
    print("калибровка: средняя доля верных", {lv: round(sum(p_true[lv, q] for q in tasks) / len(tasks), 2)
                                             for lv in LEVELS}, flush=True)

    students = run_policies(ans, tasks, p_true, a.students, a.attempts, a.memory, a.seed, a.workers, a.profile)
    rows = [summarize(students, pol, lv) for pol in POLICIES for lv in (None, *LEVELS)]
    with (out / "llm_students.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)
    with (out / "llm_students_attempts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["policy", "level", "student", "t", "task", "ok", "explore", "p_true", "p_elo"])
        for s in students:
            for r in s.log:
                w.writerow([s.policy, s.level, s.idx, r["t"], r["task"], int(r["ok"]), int(r["explore"]),
                            r["p_true"], round(r["p_elo"], 4)])
    plot(rows, Path("bench/plots") / "llm_students.png" if a.out == str(RESULTS) else out / "llm_students.png")

    meta = {"model": a.model, "reps": a.reps, "students": a.students, "attempts": a.attempts,
            "memory": a.memory, "seed": a.seed, "profile": a.profile, "new_api_calls": ans.calls, "usage": dict(ans.usage)}
    (out / "llm_students_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(f"{POLICY_RU[r['policy']]:22} {r['level']:6} успех {r['success_rate']:.0%}  зона {r['zone_share']:.0%}  "
              f"легко {r['easy_share']:.0%}  трудно {r['hard_share']:.0%}  разных задач {r['distinct_tasks']:.1f}")


def sign_test(diffs: list[float]) -> float:
    """Двусторонний знаковый тест (точный, биномиальный): p-значение для гипотезы «разницы нет»."""
    pos, neg = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    n, k = pos + neg, min(pos, neg)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def run_cohort(a, ans: Answerer, tasks: dict[str, catalog.Task], out: Path) -> None:
    from simulation import cohort as co

    profiles = co.load(Path(a.cohort))
    p_true = calibrate_cohort(ans, tasks, a.reps, a.workers)
    with (out / "llm_students_calibration.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["task", "title", "topic", "p_known", "p_unknown"])
        for tid, task in tasks.items():
            w.writerow([tid, task.title, task.topic, round(p_true["known", tid], 3), round(p_true["unknown", tid], 3)])
    mk = sum(p_true["known", q] for q in tasks) / len(tasks)
    mu = sum(p_true["unknown", q] for q in tasks) / len(tasks)
    print(f"калибровка: тема освоена {mk:.2f}, не освоена {mu:.2f}", flush=True)

    students = run_policies(ans, tasks, p_true, 0, a.attempts, a.memory, a.seed, a.workers, "cohort",
                            students=cohort_students(profiles))
    segs = ("weak", "medium", "strong")
    rows = [summarize(students, pol, g, by) for by, groups in (("level", (None, *segs)), ("edu", tuple(co.EDUCATION)))
            for pol in POLICIES for g in groups]
    for r in rows:
        r.setdefault("level", "")
        r.setdefault("edu", "")
    with (out / "llm_students.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["policy", "level", "edu", *[k for k in rows[0] if k not in
                                                                      ("policy", "level", "edu")]])
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)

    # парное сравнение: один и тот же профиль в разных условиях
    per = defaultdict(dict)
    for s in students:
        n = len(s.log)
        per[s.sid][s.policy] = {"zone": sum(ZONE[0] <= r["p_true"] <= ZONE[1] for r in s.log) / n,
                                "success": sum(r["ok"] for r in s.log) / n,
                                "new_topics": len(s.known) - s.known0}
    paired = []
    for other in ("adaptive", "mixed"):
        for m in ("zone", "success", "new_topics"):
            d = [per[sid][other][m] - per[sid]["linear"][m] for sid in per]
            paired.append({"compare": f"{other} - linear", "metric": m, "n": len(d),
                           "mean_diff": round(sum(d) / len(d), 4),
                           "better": sum(x > 0 for x in d), "worse": sum(x < 0 for x in d),
                           "p_sign_test": float(f"{sign_test(d):.2g}")})
    with (out / "llm_students_paired.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(paired[0]))
        w.writeheader()
        w.writerows(paired)
    with (out / "llm_students_attempts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["policy", "student", "education", "segment", "t", "task", "ok", "explore", "p_true", "p_elo"])
        for s in students:
            for r in s.log:
                w.writerow([s.policy, s.sid, s.edu, s.level, r["t"], r["task"], int(r["ok"]), int(r["explore"]),
                            r["p_true"], round(r["p_elo"], 4)])
    short = {"school": "Школьники", "college": "Колледж", "bachelor1": "Бакалавры 1 к.",
             "bachelor3": "Бакалавры 3 к.", "master_switch": "Магистранты\n(смена профиля)"}
    plot([r for r in rows if r["edu"]], out / "llm_students_by_education.png", "edu", tuple(co.EDUCATION), short)
    plot([r for r in rows if r["level"] in segs], out / "llm_students.png", "level", segs,
         {lv: f"{LEVEL_RU[lv].capitalize()} профиль" for lv in segs})
    meta = {"model": a.model, "profile": "cohort", "cohort": a.cohort, "students": len(profiles), "reps": a.reps,
            "attempts": a.attempts, "memory": a.memory, "seed": a.seed, "new_api_calls": ans.calls,
            "usage": dict(ans.usage)}
    (out / "llm_students_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(f"{POLICY_RU[r['policy']]:22} {r['level'] or r['edu']:14} успех {r['success_rate']:.0%}  "
              f"зона {r['zone_share']:.0%}  новых тем {r['new_topics']:.1f}")
    for r in paired:
        print(r)


if __name__ == "__main__":
    main()
