"""Инструменты эксперимента К / СГ / АГ: информированное согласие, входной и итоговый тест,
анкеты мотивации (IMI) и удобства (SUS), распределение по условиям.

Порядок для студента (при NIRM_EXPERIMENT=1):
1. Экран согласия. Отказ не мешает учиться: студент работает с полной версией платформы,
   но его данные не попадают в выгрузку эксперимента (excluded).
2. Входной тест (форма A, 10 вопросов). По результату:
   - начальный рейтинг θ = logit((k + 0.5) / (n − k + 0.5)), обрезанный до ±2.5 — решение
     проблемы холодного старта из главы 3 (сильные студенты сразу получают посильные задачи);
   - страта (нижняя, средняя, верхняя треть) и условие методом минимизации: в своей страте
     студент попадает в условие, где сейчас меньше всего участников (при равенстве — случайно).
     Так группы выравниваются по входному уровню даже при малой выборке.
3. Задания курса в назначенном условии.
4. Когда преподаватель открывает итоговый этап: итоговый тест (параллельная форма B),
   затем анкета IMI (16 пунктов, 7 баллов) и SUS (10 пунктов, 5 баллов).

Тесты хранят ответы по пунктам; ключи ответов вычисляются запуском кода, как в каталоге задач.
"""
from __future__ import annotations

import contextlib
import csv
import io
import math
import os
import statistics
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .auth import Principal, get_principal, me, require_roles
from .store import Change

CONSENT_VERSION = "v1"
CONDITIONS = ("control", "static", "adaptive")
USER_ID = r"^[\w.@-]{1,64}$"
P = Depends(get_principal)

student = APIRouter(prefix="/api/experiment", tags=["experiment"])
teacher = APIRouter(prefix="/api/teacher/experiment", dependencies=[Depends(require_roles("teacher", "admin"))],
                    tags=["experiment"])


def enabled() -> bool:
    return os.getenv("NIRM_EXPERIMENT") == "1"


def _app():
    from . import app as a
    return a


def _now() -> str:
    return _app()._now().astimezone(timezone.utc).isoformat(timespec="seconds")


CONSENT_TEXT = {
    "title": "Согласие на участие в исследовании",
    "paragraphs": [
        "Платформа Questory используется в магистерском исследовании о том, как игровые элементы "
        "(опыт, уровни, значки, рейтинг, подбор сложности) влияют на вовлечённость и результаты обучения программированию.",
        "Что от вас нужно: пройти короткий входной тест (10 вопросов, около 10 минут), заниматься на платформе как обычно, "
        "в конце семестра пройти итоговый тест и ответить на две анкеты (около 15 минут).",
        "Участники случайно распределяются в одну из трёх версий платформы. Версии отличаются игровыми элементами, "
        "задачи и учебный материал одинаковые.",
        "Какие данные собираются: ответы на задачи и тесты, время и число попыток, ответы анкет. "
        "В выгрузке для анализа вместо имени стоит логин, результаты публикуются только в обобщённом виде.",
        "Участие добровольное и не влияет на оценки. Если вы откажетесь, платформой можно пользоваться как обычно, "
        "ваши данные просто не войдут в исследование. Отозвать согласие можно в любой момент у преподавателя.",
    ],
    "agree": "Я прочитал(а) и согласен(на) участвовать",
    "decline": "Не участвовать, просто учиться",
}


# ---------- тесты: параллельные формы A (входной) и B (итоговый) ----------
# (код вопроса, тема, фрагмент, варианты). Верный ответ вычисляется запуском фрагмента.
_FORM_A = [
    ("A1", "Основы", "print(3 + 2 * 5)", ["25", "13", "11", "17"]),
    ("A2", "Строки", 'print("hello"[1:3])', ["he", "el", "ell", "hel"]),
    ("A3", "Циклы", "s = 0\nfor i in range(4):\n    s += i\nprint(s)", ["10", "6", "4", "3"]),
    ("A4", "Списки", "xs = [4, 1, 3]\nxs.sort()\nprint(xs[-1])", ["4", "1", "3", "[1, 3, 4]"]),
    ("A5", "Условия", "x = 7\nprint('a' if x % 2 else 'b')", ["a", "b", "True", "1"]),
    ("A6", "Словари", 'd = {"a": 1, "b": 2}\nprint(d.get("c", 0) + d["b"])', ["2", "3", "0", "KeyError"]),
    ("A7", "Функции", "def f(x, y=3):\n    return x * y\n\nprint(f(2), f(2, 2))", ["6 4", "6 6", "4 6", "5 4"]),
    ("A8", "Генераторы списков", "print([x * 2 for x in range(5) if x % 2])", ["[2, 6]", "[0, 4, 8]", "[1, 3]", "[2, 4, 6, 8]"]),
    ("A9", "Изменяемость", "a = [1, 2]\nb = a\nb.append(3)\nprint(len(a))", ["2", "3", "1", "4"]),
    ("A10", "Исключения", 'try:\n    print(10 // 0)\nexcept ZeroDivisionError:\n    print("zero")', ["0", "zero", "inf", "None"]),
]
_FORM_B = [
    ("B1", "Основы", "print(4 + 3 * 2)", ["14", "10", "9", "12"]),
    ("B2", "Строки", 'print("python"[2:5])', ["tho", "yth", "thon", "pyt"]),
    ("B3", "Циклы", "s = 0\nfor i in range(5):\n    s += i\nprint(s)", ["15", "10", "5", "4"]),
    ("B4", "Списки", "xs = [5, 2, 8]\nxs.sort()\nprint(xs[0])", ["5", "2", "8", "[2, 5, 8]"]),
    ("B5", "Условия", "x = 8\nprint('a' if x % 2 else 'b')", ["a", "b", "False", "0"]),
    ("B6", "Словари", 'd = {"x": 5, "y": 1}\nprint(d.get("z", 2) + d["x"])', ["5", "7", "2", "KeyError"]),
    ("B7", "Функции", "def f(x, y=2):\n    return x + y\n\nprint(f(3), f(3, 3))", ["5 6", "5 5", "6 5", "3 6"]),
    ("B8", "Генераторы списков", "print([x + 1 for x in range(5) if x % 2 == 0])", ["[1, 3, 5]", "[0, 2, 4]", "[2, 4]", "[1, 2, 3, 4, 5]"]),
    ("B9", "Изменяемость", "a = [1, 2, 3]\nb = a\nb.pop()\nprint(len(a))", ["3", "2", "1", "4"]),
    ("B10", "Исключения", 'try:\n    print(int("x"))\nexcept ValueError:\n    print("bad")', ["x", "bad", "0", "None"]),
]


def _run(code: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(code, {"__builtins__": __builtins__}, {})   # noqa: S102 (фиксированные фрагменты из этого файла)
    return buf.getvalue().strip()


def _build(raw) -> list[dict]:
    items = []
    for code_id, topic, code, options in raw:
        answer = _run(code)
        assert answer in options, (code_id, answer)
        items.append({"id": code_id, "topic": topic, "code": code, "options": options, "answer": answer})
    return items


TESTS = {"pre": {"form": "A", "items": _build(_FORM_A)}, "post": {"form": "B", "items": _build(_FORM_B)}}


# ---------- анкеты ----------
# IMI (Intrinsic Motivation Inventory, Ryan & Deci; русская адаптация пунктов для этой работы):
# 4 подшкалы по 4 пункта, шкала 1–7, (r) — обратный пункт. Инструмент открыт для исследований.
IMI = [
    ("ie1", "interest", "Заниматься на платформе было интересно", False),
    ("ie2", "interest", "Мне нравилось решать задачи на платформе", False),
    ("ie3", "interest", "Занятия на платформе были скучными", True),
    ("ie4", "interest", "Я бы описал(а) занятия на платформе как увлекательные", False),
    ("pc1", "competence", "Думаю, у меня неплохо получалось решать задачи", False),
    ("pc2", "competence", "Я доволен(льна) своими результатами на платформе", False),
    ("pc3", "competence", "По сравнению с другими студентами я справлялся(лась) хорошо", False),
    ("pc4", "competence", "Задачи давались мне с трудом, я чувствовал(а) себя неумелым(ой)", True),
    ("ef1", "effort", "Я старался(лась) решать задачи как можно лучше", False),
    ("ef2", "effort", "Я вкладывал(а) в занятия много сил", False),
    ("ef3", "effort", "Я не особенно старался(лась), решая задачи", True),
    ("ef4", "effort", "Для меня было важно хорошо справиться с задачами", False),
    ("pt1", "pressure", "Во время занятий я чувствовал(а) напряжение", False),
    ("pt2", "pressure", "Я был(а) спокоен(йна), решая задачи", True),
    ("pt3", "pressure", "Я переживал(а), что у меня не получится", False),
    ("pt4", "pressure", "Я чувствовал(а) давление, когда решал(а) задачи", False),
]
# SUS (System Usability Scale, Brooke 1996): 10 пунктов, 1–5, нечётные — прямые, чётные — обратные.
SUS = [
    ("sus1", "Я бы хотел(а) пользоваться этой платформой регулярно"),
    ("sus2", "Платформа показалась мне излишне сложной"),
    ("sus3", "Платформой было легко пользоваться"),
    ("sus4", "Мне понадобилась бы помощь специалиста, чтобы пользоваться платформой"),
    ("sus5", "Разные функции платформы хорошо связаны между собой"),
    ("sus6", "В платформе слишком много несогласованности"),
    ("sus7", "Думаю, большинство людей быстро научится пользоваться платформой"),
    ("sus8", "Платформа показалась мне очень неудобной"),
    ("sus9", "Пользуясь платформой, я чувствовал(а) себя уверенно"),
    ("sus10", "Мне пришлось многому научиться, прежде чем начать работать с платформой"),
]
SURVEYS = {
    "imi": {"title": "Анкета мотивации (IMI)", "scale": 7,
            "low": "совсем не согласен", "high": "полностью согласен",
            "items": [{"id": i, "text": t} for i, _, t, _ in IMI]},
    "sus": {"title": "Удобство платформы (SUS)", "scale": 5,
            "low": "совсем не согласен", "high": "полностью согласен",
            "items": [{"id": i, "text": t} for i, t in SUS]},
}


def imi_scores(ans: dict[str, int]) -> dict[str, float | None]:
    out = {}
    for sub in ("interest", "competence", "effort", "pressure"):
        vals = [(8 - ans[i]) if rev else ans[i] for i, s, _, rev in IMI if s == sub and i in ans]
        out[sub] = round(statistics.fmean(vals), 3) if vals else None
    return out


def sus_score(ans: dict[str, int]) -> float | None:
    if len(ans) < len(SUS):
        return None
    total = sum((ans[f"sus{k}"] - 1) if k % 2 else (5 - ans[f"sus{k}"]) for k in range(1, 11))
    return total * 2.5


def theta_from_score(k: int, n: int) -> float:
    """Начальный θ по входному тесту: логит сглаженной доли верных, обрезанный до шкалы задач."""
    return round(max(-2.5, min(2.5, math.log((k + 0.5) / (n - k + 0.5)))), 3)


def stratum_of(k: int, n: int) -> int:
    share = k / n if n else 0
    return 0 if share <= 1 / 3 else 1 if share <= 2 / 3 else 2


# ---------- состояние участника ----------

async def _post_open() -> bool:
    return bool(await _app()._store().exp_get_setting("post_open"))


def stage_of(d: dict, post_open: bool) -> str:
    """consent → pretest → ready → (итоговый этап) post → imi → sus → done; excluded — отказ."""
    if not enabled():
        return "off"
    c = d.get("consent")
    if not c:
        return "consent"
    if not c.get("given"):
        return "excluded"
    if "pre" not in d["tests"]:
        return "pretest"
    if not post_open:
        return "ready"
    if "post" not in d["tests"]:
        return "post"
    for inst in ("imi", "sus"):
        if inst not in d["surveys"]:
            return inst
    return "done"


async def require_ready(p: Principal, uid: str) -> None:
    """Задания курса открываются после согласия и входного теста (только для студентов в эксперименте)."""
    if not enabled() or (p.authenticated and p.is_staff):
        return
    st = stage_of(await _app()._store().exp_get(uid), False)
    if st == "consent":
        raise HTTPException(403, "Сначала ответьте на приглашение участвовать в исследовании")
    if st == "pretest":
        raise HTTPException(403, "Сначала пройдите входной тест")


async def _choose_condition(stratum: int) -> str:
    """Минимизация: условие, где в этой страте меньше всего участников; при равенстве случайно."""
    store = _app()._store()
    counts = {c: 0 for c in CONDITIONS}
    for uid, d in await store.exp_list():
        if d.get("stratum") == stratum and (d.get("consent") or {}).get("given"):
            c = await store.get_condition(uid)
            if c in counts:
                counts[c] += 1
    low = min(counts.values())
    return _app().app.state.rng.choice(sorted(c for c, v in counts.items() if v == low))


@student.get("/state")
async def state(user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    uid = me(p, user)
    store = _app()._store()
    d = await store.exp_get(uid)
    post_open = await _post_open()
    out = {"enabled": enabled(), "stage": stage_of(d, post_open), "post_open": post_open,
           "consent": d.get("consent"),
           "tests": {k: {"score": v["score"], "max": v["max"]} for k, v in d["tests"].items()},
           "surveys": sorted(d["surveys"])}
    if out["stage"] == "consent":
        out["consent_text"] = CONSENT_TEXT
    return out


class ConsentIn(BaseModel):
    user_id: str | None = Field(None, pattern=USER_ID)
    agree: bool


@student.post("/consent")
async def consent(body: ConsentIn, p: Principal = P) -> dict:
    uid = me(p, body.user_id)
    if not enabled():
        raise HTTPException(409, "Эксперимент сейчас не проводится")
    store = _app()._store()
    d = await store.exp_get(uid)
    if d.get("consent") and d["consent"].get("given") and body.agree:
        return await state(uid if not p.authenticated else None, p)
    await store.exp_set_consent(uid, body.agree, CONSENT_VERSION, _now())
    if not body.agree and await store.get_condition(uid) is None:
        await store.set_condition(uid, "adaptive")   # не участвует: полная версия платформы
    return await state(uid if not p.authenticated else None, p)


def _public_items(kind: str) -> list[dict]:
    return [{k: v for k, v in it.items() if k != "answer"} for it in TESTS[kind]["items"]]


@student.get("/test/{kind}")
async def get_test(kind: str, user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    uid = me(p, user)
    if kind not in TESTS:
        raise HTTPException(404, "Нет такого теста")
    st = stage_of(await _app()._store().exp_get(uid), await _post_open())
    if st != ("pretest" if kind == "pre" else "post"):
        raise HTTPException(409, "Этот тест сейчас недоступен")
    return {"kind": kind, "form": TESTS[kind]["form"], "items": _public_items(kind),
            "title": "Входной тест" if kind == "pre" else "Итоговый тест"}


class TestIn(BaseModel):
    user_id: str | None = Field(None, pattern=USER_ID)
    answers: dict[str, str] = Field(max_length=20)
    duration_sec: int | None = Field(None, ge=0, le=24 * 3600)


@student.post("/test/{kind}")
async def submit_test(kind: str, body: TestIn, p: Principal = P) -> dict:
    uid = me(p, body.user_id)
    if kind not in TESTS:
        raise HTTPException(404, "Нет такого теста")
    store = _app()._store()
    async with _app()._lock(uid):
        d = await store.exp_get(uid)
        if stage_of(d, await _post_open()) != ("pretest" if kind == "pre" else "post"):
            raise HTTPException(409, "Тест уже пройден или сейчас недоступен")
        items = TESTS[kind]["items"]
        if any(it["id"] not in body.answers for it in items):
            raise HTTPException(422, "Ответьте на все вопросы")
        answers = [{"item": it["id"], "answer": body.answers[it["id"]], "correct": body.answers[it["id"]] == it["answer"]}
                   for it in items]
        k, n = sum(a["correct"] for a in answers), len(items)
        rec = {"form": TESTS[kind]["form"], "score": k, "max": n, "answers": answers, "at": _now(),
               "duration_sec": body.duration_sec, "theta_init": None}
        out = {"score": k, "max": n}
        if kind == "pre":
            st = await store.get_state(uid)
            fresh = not (st.solved or st.revealed or st.tries) and st.theta == 0
            if fresh:   # холодный старт: θ из входного теста, если студент ещё не решал задачи
                rec["theta_init"] = theta_from_score(k, n)
                await store.apply(uid, Change(theta_delta=rec["theta_init"]))
            stratum = stratum_of(k, n)
            await store.exp_set_stratum(uid, stratum)
            if await store.get_condition(uid) is None:
                await store.set_condition(uid, await _choose_condition(stratum))
            out["theta_init"] = rec["theta_init"]
        await store.exp_save_test(uid, kind, rec)
    return out


@student.get("/survey/{instrument}")
async def get_survey(instrument: str, _p: Principal = P) -> dict:
    if instrument not in SURVEYS:
        raise HTTPException(404, "Нет такой анкеты")
    return {"id": instrument, **SURVEYS[instrument]}


class SurveyIn(BaseModel):
    user_id: str | None = Field(None, pattern=USER_ID)
    answers: dict[str, int] = Field(max_length=30)


@student.post("/survey/{instrument}")
async def submit_survey(instrument: str, body: SurveyIn, p: Principal = P) -> dict:
    uid = me(p, body.user_id)
    if instrument not in SURVEYS:
        raise HTTPException(404, "Нет такой анкеты")
    s = SURVEYS[instrument]
    store = _app()._store()
    async with _app()._lock(uid):
        if stage_of(await store.exp_get(uid), await _post_open()) != instrument:
            raise HTTPException(409, "Анкета уже заполнена или сейчас недоступна")
        ids = [it["id"] for it in s["items"]]
        if set(body.answers) != set(ids) or any(not 1 <= v <= s["scale"] for v in body.answers.values()):
            raise HTTPException(422, f"Ответьте на все пункты по шкале 1–{s['scale']}")
        await store.exp_save_survey(uid, instrument, {"answers": {i: body.answers[i] for i in ids}, "at": _now()})
    return imi_scores(body.answers) if instrument == "imi" else {"sus": sus_score(body.answers)}


# ---------- преподаватель ----------

async def _rows() -> list[dict]:
    store = _app()._store()
    rows = []
    for uid, d in await store.exp_list():
        pre, post = d["tests"].get("pre"), d["tests"].get("post")
        imi = imi_scores(d["surveys"]["imi"]["answers"]) if "imi" in d["surveys"] else {}
        sus = sus_score(d["surveys"]["sus"]["answers"]) if "sus" in d["surveys"] else None
        gain = norm_gain = None
        if pre and post:
            gain = post["score"] / post["max"] - pre["score"] / pre["max"]
            room = 1 - pre["score"] / pre["max"]
            norm_gain = gain / room if room > 0 else None   # нормализованный прирост Хейка
        rows.append({
            "user_id": uid, "consent": (d.get("consent") or {}).get("given"),
            "condition": await store.get_condition(uid), "stratum": d.get("stratum"),
            "pre": pre["score"] if pre else None, "pre_max": pre["max"] if pre else None,
            "theta_init": pre.get("theta_init") if pre else None,
            "post": post["score"] if post else None, "post_max": post["max"] if post else None,
            "gain": round(gain, 4) if gain is not None else None,
            "norm_gain": round(norm_gain, 4) if norm_gain is not None else None,
            "imi_interest": imi.get("interest"), "imi_competence": imi.get("competence"),
            "imi_effort": imi.get("effort"), "imi_pressure": imi.get("pressure"), "sus": sus,
        })
    return rows


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.fmean(xs), 3) if xs else None


@teacher.get("")
async def overview() -> dict:
    rows = await _rows()
    part = [r for r in rows if r["consent"]]
    by = {}
    for c in CONDITIONS:
        rs = [r for r in part if r["condition"] == c]
        by[c] = {"n": len(rs), "pre_done": sum(r["pre"] is not None for r in rs),
                 "post_done": sum(r["post"] is not None for r in rs),
                 "pre_mean": _mean([r["pre"] / r["pre_max"] if r["pre"] is not None else None for r in rs]),
                 "post_mean": _mean([r["post"] / r["post_max"] if r["post"] is not None else None for r in rs]),
                 "gain_mean": _mean([r["gain"] for r in rs]),
                 "imi_interest": _mean([r["imi_interest"] for r in rs]), "sus": _mean([r["sus"] for r in rs]),
                 "strata": [sum(r["stratum"] == s for r in rs) for s in range(3)]}
    return {"enabled": enabled(), "post_open": await _post_open(), "invited": len(rows), "consented": len(part),
            "declined": sum(r["consent"] is False for r in rows), "by_condition": by}


class PhaseIn(BaseModel):
    post_open: bool


@teacher.put("/phase")
async def set_phase(body: PhaseIn) -> dict:
    await _app()._store().exp_set_setting("post_open", body.post_open)
    return {"post_open": body.post_open}


@teacher.get("/export.csv")
async def export() -> Response:
    """Одна строка на участника с согласием: входной/итоговый тест, прирост, IMI, SUS (для ANCOVA)."""
    rows = [r for r in await _rows() if r["consent"]]
    cols = ["user_id", "condition", "stratum", "pre", "pre_max", "theta_init", "post", "post_max", "gain", "norm_gain",
            "imi_interest", "imi_competence", "imi_effort", "imi_pressure", "sus"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if r[c] is None else r[c] for c in cols])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="experiment-{datetime.now():%Y%m%d}.csv"'})
