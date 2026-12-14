"""Аналитика: личная (студент видит свою активность и освоение тем) и по группе (преподаватель).

Источник — журнал событий студента (последние HISTORY_CAP записей). Событие пишется,
когда задача решена или ответ показан; неверные попытки до решения учитываются в поле attempts.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from . import catalog
from .auth import Principal, get_principal, me, require_roles
from .store import HISTORY_CAP

public = APIRouter(prefix="/api", tags=["analytics"])
staff = APIRouter(prefix="/api/teacher", dependencies=[Depends(require_roles("teacher", "admin"))], tags=["analytics"])

USER_ID = r"^[\w.@-]{1,64}$"


def _app():
    from . import app as a
    return a


def _day(e: dict) -> date:
    return datetime.fromisoformat(e["ts"]).date()


def _daily(events: list[dict], today: date, days: int) -> list[dict]:
    by = defaultdict(lambda: {"events": 0, "solved": 0, "xp": 0})
    for e in events:
        d = by[_day(e)]
        d["events"] += 1
        d["solved"] += int(bool(e["solved"]))
        d["xp"] += e.get("xp", 0)
    return [{"date": (today - timedelta(days=i)).isoformat(), **by[today - timedelta(days=i)]}
            for i in range(days - 1, -1, -1)]


def _sum(rows: list[dict], key: str) -> int:
    return sum(r[key] for r in rows)


def _course_or_404(course: str) -> dict:
    tasks = catalog.course_tasks(course)
    if not tasks:
        raise HTTPException(404, "Курс не найден или не опубликован")
    return tasks


@public.get("/analytics")
async def my_analytics(user: str | None = Query(None, pattern=USER_ID),
                       course: str = Query(catalog.BUILTIN_COURSE, max_length=64),
                       p: Principal = Depends(get_principal)) -> dict:
    a = _app()
    uid = me(p, user)
    tasks = _course_or_404(course)
    store = a._store()
    s = await store.get_state(uid)
    _, events = await store.history(uid, 0, HISTORY_CAP)
    today = a._now().date()
    daily = _daily(events, today, 84)
    week, prev = daily[-7:], daily[-14:-7]
    solved_ev = [e for e in events if e["solved"]]
    topics: dict[str, dict] = {}
    for tid, t in tasks.items():
        r = topics.setdefault(t.topic, {"topic": t.topic, "total": 0, "solved": 0, "revealed": 0, "tried": 0})
        r["total"] += 1
        r["solved"] += tid in s.solved
        r["revealed"] += tid in s.revealed
        r["tried"] += bool(s.tries.get(tid)) and tid not in s.solved and tid not in s.revealed
    cond = await a._condition(store, uid)
    return {
        "user_id": uid, "course": course, "condition": cond,
        "kpi": {
            "xp_7d": _sum(week, "xp"), "xp_prev_7d": _sum(prev, "xp"),
            "solved_7d": _sum(week, "solved"), "solved_prev_7d": _sum(prev, "solved"),
            "active_days_28": sum(1 for d in daily[-28:] if d["events"]),
            "first_try_rate": round(s.first_try / len(s.solved), 3) if s.solved else None,
            "avg_attempts": round(statistics.fmean(e["attempts"] for e in solved_ev), 2) if solved_ev else None,
            "revealed": len(s.revealed), "solved_total": len(s.solved),
        },
        "daily": daily,
        "topics": list(topics.values()),
        "theta": [{"ts": e["ts"], "theta": e["theta"], "solved": e["solved"], "title": e.get("title", "")}
                  for e in reversed(events[:60])],
    }


@staff.get("/analytics")
async def group_analytics(course: str = Query(catalog.BUILTIN_COURSE, max_length=64)) -> dict:
    a = _app()
    tasks = _course_or_404(course)
    store = a._store()
    today = a._now().date()
    per_day_users: dict[date, set] = defaultdict(set)
    per_day_events: Counter = Counter()
    per_task = {tid: {"users": set(), "solved": 0, "gave_up": 0, "attempts": []} for tid in tasks}
    students = 0
    active7 = set()
    for uid, _xp in await store.top(10 ** 6):
        students += 1
        _, events = await store.history(uid, 0, HISTORY_CAP)
        for e in events:
            d = _day(e)
            per_day_users[d].add(uid)
            per_day_events[d] += 1
            if (today - d).days < 7:
                active7.add(uid)
            r = per_task.get(e["task_id"])
            if r is None:
                continue
            r["users"].add(uid)
            if e["solved"]:
                r["solved"] += 1
                r["attempts"].append(e["attempts"])
            else:
                r["gave_up"] += 1
    days = [today - timedelta(days=i) for i in range(27, -1, -1)]
    diffs = await store.all_tasks()
    rows = []
    for tid, r in per_task.items():
        n = r["solved"] + r["gave_up"]
        t = tasks[tid]
        rows.append({
            "id": tid, "title": t.title, "topic": t.topic, "kind": t.kind, "students": len(r["users"]),
            "solved": r["solved"], "gave_up": r["gave_up"],
            "solve_rate": round(r["solved"] / n, 3) if n else None,
            "avg_attempts": round(statistics.fmean(r["attempts"]), 2) if r["attempts"] else None,
            "difficulty": round(diffs.get(tid, t.difficulty), 2), "initial": t.difficulty,
        })
    topics: dict[str, dict] = {}
    for r in rows:
        x = topics.setdefault(r["topic"], {"topic": r["topic"], "tasks": 0, "solved": 0, "gave_up": 0})
        x["tasks"] += 1
        x["solved"] += r["solved"]
        x["gave_up"] += r["gave_up"]
    for x in topics.values():
        n = x["solved"] + x["gave_up"]
        x["solve_rate"] = round(x["solved"] / n, 3) if n else None
    hardest = sorted((r for r in rows if r["solved"] + r["gave_up"] >= 1),
                     key=lambda r: (r["solve_rate"], -(r["avg_attempts"] or 0)))[:10]
    return {
        "course": course, "students": students, "active_7d": len(active7),
        "events_7d": sum(per_day_events[d] for d in days[-7:]),
        "daily": [{"date": d.isoformat(), "active": len(per_day_users[d]), "events": per_day_events[d]} for d in days],
        "topics": list(topics.values()), "hardest": hardest, "tasks": rows,
    }
