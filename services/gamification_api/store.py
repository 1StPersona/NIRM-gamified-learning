"""Хранилища состояния: память процесса (тесты, CI, демо) и Redis (сравнение в бенчмарке лекции 8).
Основное хранилище платформы — PostgreSQL (pgstore.py).

Опыт, рейтинг Эло и сложность задач меняются атомарными приращениями
(HINCRBY / HINCRBYFLOAT / ZINCRBY), поэтому параллельные события одного
студента больше не теряют начисленный опыт (раньше было read-modify-write).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Protocol

from .catalog import INITIAL_DIFFICULTY

HISTORY_CAP = 200  # сколько последних событий хранится на студента
TASKS_TTL = 1.0    # с, сколько процесс держит копию сложностей всех задач для подбора следующей


@dataclass
class UserState:
    xp: int = 0
    theta: float = 0.0
    first_try: int = 0
    streak: int = 0
    last_day: str | None = None
    solved: set[str] = field(default_factory=set)
    revealed: set[str] = field(default_factory=set)   # ответ показан после «Сдаться»
    badges: set[str] = field(default_factory=set)
    tries: dict[str, int] = field(default_factory=dict)  # неверные попытки по нерешённым задачам
    condition: str | None = None   # условие эксперимента, если уже закреплено


@dataclass
class Change:
    """Результат одного события, который нужно записать."""
    xp_delta: int = 0
    theta_delta: float = 0.0
    task_id: str | None = None
    d_delta: float = 0.0
    solved_task: str | None = None
    revealed_task: str | None = None
    first_try: bool = False
    streak: int | None = None
    last_day: str | None = None
    new_badges: set[str] = field(default_factory=set)
    entry: dict | None = None
    condition: str | None = None    # условие эксперимента: свой рейтинг внутри условия


class Store(Protocol):
    async def get_user(self, user_id: str) -> tuple[int, float]: ...
    async def get_state(self, user_id: str) -> UserState: ...
    async def snapshot(self, user_id: str, task_id: str | None = None) -> tuple[UserState, dict[str, float]]: ...
    async def apply(self, user_id: str, ch: Change) -> tuple[int, float]: ...
    async def set_tries(self, user_id: str, task_id: str, n: int) -> None: ...
    async def get_task(self, task_id: str) -> float: ...
    async def all_tasks(self) -> dict[str, float]: ...
    async def top(self, n: int, offset: int = 0, condition: str | None = None) -> list[tuple[str, int]]: ...
    async def users_total(self, condition: str | None = None) -> int: ...
    async def rank(self, user_id: str, condition: str | None = None) -> int | None: ...
    async def get_condition(self, user_id: str) -> str | None: ...
    async def set_condition(self, user_id: str, condition: str) -> None: ...
    async def history(self, user_id: str, offset: int, limit: int) -> tuple[int, list[dict]]: ...
    async def list_courses(self) -> list[dict]: ...
    async def save_course(self, course: dict) -> None: ...
    async def delete_course(self, course_id: str) -> None: ...
    # документы платформы: группы, записи на курсы, справочник пользователей
    async def list_docs(self, kind: str) -> list[dict]: ...
    async def get_doc(self, kind: str, doc_id: str) -> dict | None: ...
    async def save_doc(self, kind: str, doc: dict) -> None: ...
    async def delete_doc(self, kind: str, doc_id: str) -> None: ...
    # эксперимент: согласие, тесты, анкеты (experiment.py)
    async def exp_get(self, user_id: str) -> dict: ...
    async def exp_set_consent(self, user_id: str, given: bool, version: str, at: str) -> None: ...
    async def exp_set_stratum(self, user_id: str, stratum: int) -> None: ...
    async def exp_save_test(self, user_id: str, kind: str, rec: dict) -> None: ...
    async def exp_save_survey(self, user_id: str, instrument: str, rec: dict) -> None: ...
    async def exp_list(self) -> list[tuple[str, dict]]: ...
    async def exp_get_setting(self, code: str): ...
    async def exp_set_setting(self, code: str, value) -> None: ...


class ExperimentDocs:
    """Данные эксперимента поверх документов (память и Redis). В PostgreSQL это схема exp."""

    async def exp_get(self, user_id):
        d = await self.get_doc("exp", user_id)
        return d["data"] if d else {"consent": None, "stratum": None, "tests": {}, "surveys": {}}

    async def _exp_put(self, user_id, data):
        await self.save_doc("exp", {"id": user_id, "data": data})

    async def exp_set_consent(self, user_id, given, version, at):
        d = await self.exp_get(user_id)
        d["consent"] = {"given": given, "version": version, "at": at}
        await self._exp_put(user_id, d)

    async def exp_set_stratum(self, user_id, stratum):
        d = await self.exp_get(user_id)
        d["stratum"] = stratum
        await self._exp_put(user_id, d)

    async def exp_save_test(self, user_id, kind, rec):
        d = await self.exp_get(user_id)
        d["tests"][kind] = rec
        await self._exp_put(user_id, d)

    async def exp_save_survey(self, user_id, instrument, rec):
        d = await self.exp_get(user_id)
        d["surveys"][instrument] = rec
        await self._exp_put(user_id, d)

    async def exp_list(self):
        return sorted(((d["id"], d["data"]) for d in await self.list_docs("exp")), key=lambda x: x[0])

    async def exp_get_setting(self, code):
        d = await self.get_doc("exp_settings", code)
        return d["value"] if d else None

    async def exp_set_setting(self, code, value):
        await self.save_doc("exp_settings", {"id": code, "value": value})


class MemoryStore(ExperimentDocs):
    def __init__(self) -> None:
        self.users: dict[str, UserState] = {}
        self.docs: dict[str, dict[str, dict]] = {}
        self.tasks = dict(INITIAL_DIFFICULTY)
        self.hist: dict[str, list[dict]] = {}
        self.conditions: dict[str, str] = {}
        self.courses: dict[str, dict] = {}

    async def get_user(self, user_id):
        s = self.users.get(user_id)
        return (s.xp, s.theta) if s else (0, 0.0)

    async def get_state(self, user_id):
        s = self.users.get(user_id) or UserState()
        return UserState(s.xp, s.theta, s.first_try, s.streak, s.last_day,
                         set(s.solved), set(s.revealed), set(s.badges), dict(s.tries),
                         self.conditions.get(user_id))

    async def snapshot(self, user_id, task_id=None):
        return await self.get_state(user_id), await self.all_tasks()

    async def apply(self, user_id, ch):
        s = self.users.setdefault(user_id, UserState())
        s.xp += ch.xp_delta
        s.theta += ch.theta_delta
        if ch.task_id:
            self.tasks[ch.task_id] = self.tasks.get(ch.task_id, INITIAL_DIFFICULTY.get(ch.task_id, 0.0)) + ch.d_delta
        if ch.solved_task:
            s.solved.add(ch.solved_task)
            s.tries.pop(ch.solved_task, None)
        if ch.revealed_task:
            s.revealed.add(ch.revealed_task)
            s.tries.pop(ch.revealed_task, None)
        s.first_try += int(ch.first_try)
        if ch.streak is not None:
            s.streak, s.last_day = ch.streak, ch.last_day
        s.badges |= ch.new_badges
        if ch.entry:
            h = self.hist.setdefault(user_id, [])
            h.insert(0, ch.entry)
            del h[HISTORY_CAP:]
        return s.xp, s.theta

    async def set_tries(self, user_id, task_id, n):
        self.users.setdefault(user_id, UserState()).tries[task_id] = n

    async def get_task(self, task_id):
        return self.tasks.get(task_id, INITIAL_DIFFICULTY.get(task_id, 0.0))

    async def all_tasks(self):
        # только опубликованные задачи: курс могли снять с публикации
        return {tid: self.tasks.get(tid, d) for tid, d in INITIAL_DIFFICULTY.items()}

    def _ordered(self, condition=None):
        # по опыту, при равенстве по имени: порядок детерминирован
        rows = ((u, s.xp) for u, s in self.users.items()
                if condition is None or self.conditions.get(u) == condition)
        return sorted(rows, key=lambda x: (-x[1], x[0]))

    async def top(self, n, offset=0, condition=None):
        return self._ordered(condition)[offset:offset + n]

    async def users_total(self, condition=None):
        return len(self._ordered(condition))

    async def get_condition(self, user_id):
        return self.conditions.get(user_id)

    async def set_condition(self, user_id, condition):
        self.conditions[user_id] = condition

    async def rank(self, user_id, condition=None):
        for i, (u, _) in enumerate(self._ordered(condition), 1):
            if u == user_id:
                return i
        return None

    async def history(self, user_id, offset, limit):
        h = self.hist.get(user_id, [])
        return len(h), h[offset:offset + limit]

    async def list_courses(self):
        return [json.loads(json.dumps(c)) for c in self.courses.values()]

    async def save_course(self, course):
        self.courses[course["id"]] = json.loads(json.dumps(course))

    async def delete_course(self, course_id):
        self.courses.pop(course_id, None)

    async def list_docs(self, kind):
        return [json.loads(json.dumps(d)) for d in self.docs.get(kind, {}).values()]

    async def get_doc(self, kind, doc_id):
        d = self.docs.get(kind, {}).get(doc_id)
        return json.loads(json.dumps(d)) if d is not None else None

    async def save_doc(self, kind, doc):
        self.docs.setdefault(kind, {})[doc["id"]] = json.loads(json.dumps(doc))

    async def delete_doc(self, kind, doc_id):
        self.docs.get(kind, {}).pop(doc_id, None)


class RedisStore(ExperimentDocs):
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis
        self.r = redis.from_url(url, decode_responses=True)
        self._ready = False
        self._tasks_cache: tuple[float, dict[str, float]] = (0.0, {})

    async def _init_tasks(self):
        if self._ready:
            return
        async with self.r.pipeline(transaction=False) as p:
            for tid, d in INITIAL_DIFFICULTY.items():
                p.hsetnx("tasks", tid, d)
            await p.execute()
        self._ready = True

    async def get_user(self, user_id):
        xp, theta = await self.r.hmget(f"user:{user_id}", "xp", "theta")
        return int(xp or 0), float(theta or 0.0)

    @staticmethod
    def _queue_state(p, user_id):
        p.hgetall(f"user:{user_id}")
        p.smembers(f"solved:{user_id}")
        p.smembers(f"revealed:{user_id}")
        p.smembers(f"badges:{user_id}")
        p.hgetall(f"tries:{user_id}")
        p.hget("conditions", user_id)

    async def get_state(self, user_id):
        async with self.r.pipeline(transaction=False) as p:
            self._queue_state(p, user_id)
            return self._state(*await p.execute())

    async def snapshot(self, user_id, task_id=None):
        """Состояние студента и сложности задач. Сложность текущей задачи читается точно,
        остальные берутся из копии не старше TASKS_TTL: чтение всех 50 полей на каждое
        событие съедало половину пропускной способности, а для подбора следующей задачи
        отставание на секунду несущественно (K_task = 0.1)."""
        await self._init_tasks()
        tasks = await self.all_tasks()
        async with self.r.pipeline(transaction=False) as p:
            self._queue_state(p, user_id)
            if task_id:
                p.hget("tasks", task_id)
            res = await p.execute()
        if task_id:
            d = res.pop()
            if d is not None:
                tasks[task_id] = float(d)
        return self._state(*res), tasks

    @staticmethod
    def _state(h, solved, revealed, badges, tries, condition):
        return UserState(
            xp=int(h.get("xp", 0)), theta=float(h.get("theta", 0.0)),
            first_try=int(h.get("first_try", 0)), streak=int(h.get("streak", 0)),
            last_day=h.get("last_day") or None, solved=set(solved), revealed=set(revealed),
            badges=set(badges), tries={k: int(v) for k, v in tries.items()}, condition=condition,
        )

    async def apply(self, user_id, ch):
        await self._init_tasks()
        key = f"user:{user_id}"
        async with self.r.pipeline(transaction=True) as p:
            p.hincrby(key, "xp", ch.xp_delta)
            p.hincrbyfloat(key, "theta", ch.theta_delta)
            p.zincrby("leaderboard", ch.xp_delta, user_id)
            if ch.condition:
                p.zincrby(f"leaderboard:{ch.condition}", ch.xp_delta, user_id)
            if ch.task_id:
                # задача из нового курса могла ещё не попасть в хеш: сначала начальная сложность
                p.hsetnx("tasks", ch.task_id, INITIAL_DIFFICULTY.get(ch.task_id, 0.0))
                p.hincrbyfloat("tasks", ch.task_id, ch.d_delta)
            if ch.solved_task:
                p.sadd(f"solved:{user_id}", ch.solved_task)
                p.hdel(f"tries:{user_id}", ch.solved_task)
            if ch.revealed_task:
                p.sadd(f"revealed:{user_id}", ch.revealed_task)
                p.hdel(f"tries:{user_id}", ch.revealed_task)
            if ch.first_try:
                p.hincrby(key, "first_try", 1)
            if ch.streak is not None:
                p.hset(key, mapping={"streak": ch.streak, "last_day": ch.last_day or ""})
            if ch.new_badges:
                p.sadd(f"badges:{user_id}", *ch.new_badges)
            if ch.entry:
                p.lpush(f"hist:{user_id}", json.dumps(ch.entry, ensure_ascii=False))
                p.ltrim(f"hist:{user_id}", 0, HISTORY_CAP - 1)
            res = await p.execute()
        return int(res[0]), float(res[1])

    async def set_tries(self, user_id, task_id, n):
        await self.r.hset(f"tries:{user_id}", task_id, n)

    async def get_task(self, task_id):
        d = await self.r.hget("tasks", task_id)
        return float(d) if d is not None else INITIAL_DIFFICULTY.get(task_id, 0.0)

    async def all_tasks(self):
        ts, cached = self._tasks_cache
        if time.monotonic() - ts > TASKS_TTL:
            stored = await self.r.hgetall("tasks")
            cached = {tid: float(stored.get(tid, d)) for tid, d in INITIAL_DIFFICULTY.items()}
            self._tasks_cache = (time.monotonic(), cached)
        return dict(cached)

    @staticmethod
    def _lb(condition):
        return f"leaderboard:{condition}" if condition else "leaderboard"

    async def top(self, n, offset=0, condition=None):
        if n <= 0:
            return []
        rows = await self.r.zrevrange(self._lb(condition), offset, offset + n - 1, withscores=True)
        return [(u, int(s)) for u, s in rows]

    async def users_total(self, condition=None):
        return await self.r.zcard(self._lb(condition))

    async def rank(self, user_id, condition=None):
        r = await self.r.zrevrank(self._lb(condition), user_id)
        return None if r is None else r + 1

    async def get_condition(self, user_id):
        return await self.r.hget("conditions", user_id)

    async def set_condition(self, user_id, condition):
        """Перенос студента в другое условие вместе с его строкой рейтинга."""
        old = await self.r.hget("conditions", user_id)
        xp = await self.r.zscore("leaderboard", user_id)
        async with self.r.pipeline(transaction=True) as p:
            p.hset("conditions", user_id, condition)
            if old and old != condition:
                p.zrem(f"leaderboard:{old}", user_id)
            if xp is not None:
                p.zadd(f"leaderboard:{condition}", {user_id: xp})
            await p.execute()

    async def history(self, user_id, offset, limit):
        key = f"hist:{user_id}"
        async with self.r.pipeline(transaction=False) as p:
            p.llen(key)
            p.lrange(key, offset, offset + limit - 1)
            total, rows = await p.execute()
        return total, [json.loads(x) for x in rows]

    async def list_courses(self):
        return [json.loads(v) for v in (await self.r.hgetall("courses")).values()]

    async def save_course(self, course):
        await self.r.hset("courses", course["id"], json.dumps(course, ensure_ascii=False))

    async def delete_course(self, course_id):
        await self.r.hdel("courses", course_id)

    async def list_docs(self, kind):
        return [json.loads(v) for v in (await self.r.hgetall(f"doc:{kind}")).values()]

    async def get_doc(self, kind, doc_id):
        v = await self.r.hget(f"doc:{kind}", doc_id)
        return json.loads(v) if v else None

    async def save_doc(self, kind, doc):
        await self.r.hset(f"doc:{kind}", doc["id"], json.dumps(doc, ensure_ascii=False))

    async def delete_doc(self, kind, doc_id):
        await self.r.hdel(f"doc:{kind}", doc_id)
