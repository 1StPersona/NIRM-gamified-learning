"""Сервис геймификации: квесты, опыт, уровни, значки, рейтинг и адаптивный подбор задач.

Хранилище: Redis (если задан REDIS_URL) или память процесса (для тестов и CI).
В полной платформе событие «решение проверено» приходит из RabbitMQ; здесь оно
принимается по REST (POST /events/submission), чтобы сервис можно было измерять
нагрузочным тестом (лекция 8). Веб-интерфейс студента отдаётся из /app/.
"""
from __future__ import annotations

import asyncio
import os
import random
import zlib
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gamification import adaptive, progression

from . import catalog
from .store import Change, MemoryStore, RedisStore, Store, UserState  # noqa: F401 (реэкспорт для тестов)

# Каталог квестов: 50 задач со сложностью от −2.5 до +2.4 по шкале Эло.
TASKS: dict[str, float] = dict(catalog.INITIAL_DIFFICULTY)

USER_ID = r"^[\w.@-]{1,64}$"   # буквы любого алфавита, цифры, _ . @ -
PAGE_SIZE = 15

BADGES_META: dict[str, dict[str, str]] = {
    "first_blood": {"title": "Первый шаг", "hint": "Решите первую задачу", "mark": "1"},
    "ten_quests": {"title": "Десятка", "hint": "Решите 10 разных задач", "mark": "10"},
    "quest_master": {"title": "Мастер квестов", "hint": "Решите 25 разных задач", "mark": "25"},
    "sniper": {"title": "Снайпер", "hint": "5 задач с первой попытки", "mark": "◎"},
    "streak_7": {"title": "Неделя подряд", "hint": "Занимайтесь 7 дней подряд", "mark": "7д"},
    "level_5": {"title": "Пятый уровень", "hint": "Наберите опыт до 5-го уровня", "mark": "L5"},
}


# Условия эксперимента (лекция 7): К — без игрового слоя, СГ — статическая геймификация
# (фиксированный опыт, линейный порядок задач), АГ — адаптивная (Эло, p* = 0.7).
CONDITIONS: dict[str, str] = {"control": "К", "static": "СГ", "adaptive": "АГ"}
Condition = Literal["control", "static", "adaptive"]
# Доля случайных задач в АГ: на них прогноз Эло не зависит от выбора задачи, это нужно для RQ3.
EXPLORE_RATE = float(os.getenv("NIRM_EXPLORE", "0.1"))


def default_condition(user_id: str) -> str:
    """Без эксперимента у всех АГ. С NIRM_EXPERIMENT=1 условие задаётся хешем id (≈ поровну)."""
    if os.getenv("NIRM_EXPERIMENT") == "1":
        return list(CONDITIONS)[zlib.crc32(user_id.encode()) % 3]
    return "adaptive"


def make_store() -> Store:
    url = os.getenv("REDIS_URL")
    return RedisStore(url) if url else MemoryStore()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("NIRM_DEMO") == "1":
        from .seed import seed
        await seed(app.state.store)
    yield


app = FastAPI(title="gamification-service", lifespan=lifespan)
app.state.store = make_store()
app.state.clock = lambda: datetime.now(timezone.utc)
app.state.rng = random.Random()
app.state.explore_rate = EXPLORE_RATE

# Последовательная обработка событий одного студента внутри процесса: защищает
# проверку «задача уже решена» и серию дней от гонки двух одновременных запросов.
_LOCKS = [asyncio.Lock() for _ in range(256)]


def _lock(user_id: str) -> asyncio.Lock:
    return _LOCKS[zlib.crc32(user_id.encode()) % len(_LOCKS)]


# ---------- модели ----------

class SubmissionEvent(BaseModel):
    user_id: str = Field(pattern=USER_ID)
    task_id: str
    solved: bool
    attempts: int = Field(ge=1, le=100)


class BadgeOut(BaseModel):
    id: str
    title: str
    hint: str
    mark: str


class SubmissionResult(BaseModel):
    xp_gained: int
    xp_total: int
    level: int
    level_up: bool = False
    theta: float
    next_task: str
    new_badges: list[BadgeOut] = []


Source = Literal["list", "recommended", "explore"]


class AnswerIn(BaseModel):
    user_id: str = Field(pattern=USER_ID)
    answer: str = Field(max_length=2000)
    source: Source = "list"   # откуда студент открыл задачу: для анализа RQ3


class UserIn(BaseModel):
    user_id: str = Field(pattern=USER_ID)
    source: Literal["list", "recommended", "explore"] = "list"


class AnswerResult(BaseModel):
    correct: bool
    attempts: int
    practice: bool = False          # задача уже закрыта: ответ проверен, но опыт не начисляется
    xp_next_try: int | None = None  # сколько опыта даст верный ответ со следующей попытки
    result: SubmissionResult | None = None


# ---------- ядро ----------

def _badge(bid: str) -> BadgeOut:
    return BadgeOut(id=bid, **BADGES_META.get(bid, {"title": bid, "hint": "", "mark": "★"}))


def _xp_difficulty(d: float) -> float:
    # опыт зависит от сложности задачи, приведённой к шкале > 0
    return max(0.5, 1.0 + d / 2)


def _task_xp_d(cond: str, task_id: str, current: float) -> float:
    """В СГ опыт за задачу фиксирован (исходная сложность), в АГ следует оценке Эло."""
    return _xp_difficulty(catalog.INITIAL_DIFFICULTY[task_id] if cond != "adaptive" else current)


async def _condition(store: Store, user_id: str) -> str:
    return await store.get_condition(user_id) or default_condition(user_id)


def _streak_after(state: UserState, today: date) -> int:
    if state.last_day == today.isoformat():
        return max(state.streak, 1)
    if state.last_day == (today - timedelta(days=1)).isoformat():
        return state.streak + 1
    return 1


def _current_streak(state: UserState, today: date) -> int:
    """Серия, которая ещё не прервана (занимался сегодня или вчера)."""
    if state.last_day in (today.isoformat(), (today - timedelta(days=1)).isoformat()):
        return state.streak
    return 0


def _pick(tasks: dict[str, float], theta: float, closed: set[str], cond: str = "adaptive",
          explore: bool = False) -> str:
    open_tasks = {t: d for t, d in tasks.items() if t not in closed} or tasks
    if cond != "adaptive":
        return min(open_tasks)            # К и СГ: линейный порядок по возрастанию сложности
    if explore:
        return app.state.rng.choice(sorted(open_tasks))
    return adaptive.select_task(theta, open_tasks)


async def _next_task(store: Store, theta: float, closed: set[str], cond: str = "adaptive") -> str:
    return _pick(await store.all_tasks(), theta, closed, cond)


async def process(
    store: Store, user_id: str, task_id: str, solved: bool, attempts: int,
    *, now: datetime, reveal: bool = False, source: str = "event",
) -> SubmissionResult:
    """Одно событие «решение проверено»: Эло, серия дней, опыт, значки, история."""
    if task_id not in catalog.CATALOG:
        raise HTTPException(404, f"Задача {task_id} не найдена")
    state, tasks = await store.snapshot(user_id, task_id)   # одно чтение, одна запись на событие
    cond = state.condition or default_condition(user_id)
    if state.condition is None:
        await store.set_condition(user_id, cond)   # условие закрепляется при первом событии
    d = tasks[task_id]
    p_pred = adaptive.p_success(state.theta, d)
    theta, d_new = adaptive.elo_update(state.theta, d, solved)
    today = now.date()
    streak = _streak_after(state, today)
    level_before = progression.level_for_xp(state.xp)

    gained, new_badges = 0, set()
    if solved:
        others = len(state.solved - {task_id})
        prof = progression.Profile(xp=state.xp, solved=others, streak_days=streak,
                                   first_try_solved=state.first_try, badges=set(state.badges))
        gained, new_badges = progression.apply_solution(prof, _task_xp_d(cond, task_id, d), attempts)

    t = catalog.CATALOG[task_id]
    entry = {"ts": now.isoformat(timespec="seconds"), "task_id": task_id, "title": t.title,
             "solved": solved, "attempts": attempts, "xp": gained, "theta": round(theta, 4),
             "p": round(p_pred, 4), "cond": cond, "source": source}
    xp, theta_stored = await store.apply(user_id, Change(
        xp_delta=gained, theta_delta=theta - state.theta, task_id=task_id, d_delta=d_new - d,
        solved_task=task_id if solved else None, revealed_task=task_id if reveal else None,
        first_try=solved and attempts == 1, streak=streak, last_day=today.isoformat(),
        new_badges=new_badges, entry=entry, condition=cond,
    ))
    closed = state.solved | state.revealed | {task_id}
    tasks[task_id] = d_new
    level = progression.level_for_xp(xp)
    return SubmissionResult(
        xp_gained=gained, xp_total=xp, level=level, level_up=level > level_before,
        theta=round(theta_stored, 4), next_task=_pick(tasks, theta_stored, closed, cond),
        new_badges=[_badge(b) for b in sorted(new_badges)],
    )


def _store() -> Store:
    return app.state.store


def _now() -> datetime:
    return app.state.clock()


def _page(page: int, size: int) -> tuple[int, int]:
    return (page - 1) * size, size


# ---------- события (контракт для шины и нагрузочного теста) ----------

@app.post("/events/submission", response_model=SubmissionResult)
async def on_submission(ev: SubmissionEvent) -> SubmissionResult:
    async with _lock(ev.user_id):
        return await process(_store(), ev.user_id, ev.task_id, ev.solved, ev.attempts, now=_now())


@app.get("/leaderboard")
async def leaderboard(n: int = Query(10, ge=1, le=100)) -> list[dict]:
    return [{"user_id": u, "xp": x} for u, x in await _store().top(n)]


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# ---------- API веб-интерфейса ----------

def _task_status(tid: str, s: UserState) -> str:
    if tid in s.solved:
        return "solved"
    if tid in s.revealed:
        return "revealed"
    if s.tries.get(tid):
        return "tried"
    return "new"


@app.get("/api/tasks")
async def list_tasks(
    user: str = Query(pattern=USER_ID),
    status: Literal["all", "open", "solved"] = "all",
    topic: str | None = Query(None, max_length=64),
    q: str | None = Query(None, max_length=64),
    page: int = Query(1, ge=1, le=1000),
    size: int = Query(PAGE_SIZE, ge=1, le=50),
) -> dict:
    store = _store()
    s = await store.get_state(user)
    cond = await _condition(store, user)
    diffs = await store.all_tasks()
    streak = _current_streak(s, _now().date())
    closed = s.solved | s.revealed
    recommended = _pick(diffs, s.theta, closed, cond) if len(closed) < len(diffs) else None
    needle = (q or "").strip().casefold()
    rows = []
    for tid, t in catalog.CATALOG.items():
        st = _task_status(tid, s)
        if status == "open" and st in ("solved", "revealed"):
            continue
        if status == "solved" and st != "solved":
            continue
        if topic and t.topic != topic:
            continue
        if needle and needle not in f"{tid} {t.title} {t.topic}".casefold():
            continue
        d = diffs[tid]
        rows.append({
            "id": tid, "title": t.title, "topic": t.topic, "status": st,
            "attempts": s.tries.get(tid, 0),
            "p_success": round(adaptive.p_success(s.theta, d), 3),
            "xp": progression.xp_for_solution(_task_xp_d(cond, tid, d), s.tries.get(tid, 0) + 1, streak)
            if st in ("new", "tried") else 0,
            "recommended": tid == recommended,
        })
    off, lim = _page(page, size)
    return {"items": rows[off:off + lim], "total": len(rows), "page": page, "size": size,
            "topics": catalog.TOPICS, "recommended": recommended, "condition": cond}


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str, user: str = Query(pattern=USER_ID)) -> dict:
    t = catalog.CATALOG.get(task_id)
    if not t:
        raise HTTPException(404, f"Задача {task_id} не найдена")
    store = _store()
    s = await store.get_state(user)
    d = await store.get_task(task_id)
    st = _task_status(task_id, s)
    tries = s.tries.get(task_id, 0)
    cond = await _condition(store, user)
    out = {
        "id": t.id, "title": t.title, "topic": t.topic, "question": catalog.QUESTION, "code": t.code,
        "status": st, "attempts": tries, "difficulty": round(d, 3),
        "p_success": round(adaptive.p_success(s.theta, d), 3),
        "xp": progression.xp_for_solution(_task_xp_d(cond, task_id, d), tries + 1, _current_streak(s, _now().date()))
        if st in ("new", "tried") else 0,
        "condition": cond,
    }
    if st in ("solved", "revealed"):
        out["answer"] = t.answer
    return out


@app.post("/api/tasks/{task_id}/answer", response_model=AnswerResult)
async def answer(task_id: str, body: AnswerIn) -> AnswerResult:
    if task_id not in catalog.CATALOG:
        raise HTTPException(404, f"Задача {task_id} не найдена")
    store = _store()
    async with _lock(body.user_id):
        s = await store.get_state(body.user_id)
        correct = catalog.check(task_id, body.answer)
        if task_id in s.solved or task_id in s.revealed:
            return AnswerResult(correct=correct, attempts=0, practice=True)
        attempts = s.tries.get(task_id, 0) + 1
        if correct:
            res = await process(store, body.user_id, task_id, True, attempts, now=_now(), source=body.source)
            return AnswerResult(correct=True, attempts=attempts, result=res)
        await store.set_tries(body.user_id, task_id, attempts)
        d = await store.get_task(task_id)
        cond = await _condition(store, body.user_id)
        nxt = progression.xp_for_solution(_task_xp_d(cond, task_id, d), attempts + 1, _current_streak(s, _now().date()))
        return AnswerResult(correct=False, attempts=attempts, xp_next_try=nxt)


@app.post("/api/tasks/{task_id}/give-up")
async def give_up(task_id: str, body: UserIn) -> dict:
    """Сдаться: ответ показывается, рейтинг Эло учитывает неудачу, опыт за задачу больше не начисляется."""
    if task_id not in catalog.CATALOG:
        raise HTTPException(404, f"Задача {task_id} не найдена")
    store = _store()
    async with _lock(body.user_id):
        s = await store.get_state(body.user_id)
        if task_id in s.solved or task_id in s.revealed:
            raise HTTPException(409, "Задача уже закрыта")
        attempts = s.tries.get(task_id, 0) + 1
        res = await process(store, body.user_id, task_id, False, attempts, now=_now(), reveal=True,
                            source=body.source)
    return {"answer": catalog.CATALOG[task_id].answer, "result": res.model_dump()}


@app.get("/api/users/{user_id}")
async def profile(user_id: str = PathParam(pattern=USER_ID)) -> dict:
    store = _store()
    s = await store.get_state(user_id)
    cond = await _condition(store, user_id)
    level = progression.level_for_xp(s.xp)
    return {
        "user_id": user_id, "condition": cond, "condition_label": CONDITIONS[cond],
        "gamified": cond != "control", "adaptive": cond == "adaptive",
        "xp": s.xp, "level": level,
        "level_from": progression.xp_to_reach(level), "level_to": progression.xp_to_reach(level + 1),
        "theta": round(s.theta, 4), "solved": len(s.solved), "revealed": len(s.revealed),
        "total_tasks": len(catalog.CATALOG), "first_try": s.first_try,
        "streak": _current_streak(s, _now().date()),
        # рейтинг внутри своего условия: группы эксперимента не видят друг друга
        "rank": await store.rank(user_id, cond), "users_total": await store.users_total(cond),
        "badges": [{**_badge(b).model_dump(), "earned": b in s.badges} for b in BADGES_META],
    }


@app.get("/api/users/{user_id}/history")
async def history(
    user_id: str = PathParam(pattern=USER_ID), page: int = Query(1, ge=1, le=1000), size: int = Query(PAGE_SIZE, ge=1, le=50),
) -> dict:
    off, lim = _page(page, size)
    total, items = await _store().history(user_id, off, lim)
    return {"items": items, "total": total, "page": page, "size": size}


@app.get("/api/leaderboard")
async def leaderboard_page(
    page: int = Query(1, ge=1, le=1000), size: int = Query(PAGE_SIZE, ge=1, le=50),
    condition: Condition | None = None,
) -> dict:
    store = _store()
    off, lim = _page(page, size)
    rows = await store.top(lim, off, condition)
    return {
        "items": [{"rank": off + i + 1, "user_id": u, "xp": x, "level": progression.level_for_xp(max(x, 0))}
                  for i, (u, x) in enumerate(rows)],
        "total": await store.users_total(condition), "page": page, "size": size,
    }


@app.get("/api/recommend")
async def recommend(user: str = Query(pattern=USER_ID)) -> dict:
    store = _store()
    s = await store.get_state(user)
    cond = await _condition(store, user)
    explore = cond == "adaptive" and app.state.rng.random() < app.state.explore_rate
    tid = _pick(await store.all_tasks(), s.theta, s.solved | s.revealed, cond, explore)
    return {"task_id": tid, "source": "explore" if explore else "recommended"}


from .teacher import router as teacher_router  # noqa: E402  (нужны функции выше)

app.include_router(teacher_router)

# ---------- статика ----------

STATIC = Path(__file__).parent / "static"
app.mount("/app", StaticFiles(directory=STATIC, html=True), name="app")


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse("/app/")
