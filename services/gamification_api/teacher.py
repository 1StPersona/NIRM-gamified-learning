"""Раздел преподавателя: группа, индекс вовлечённости по условиям К / СГ / АГ, выгрузка данных.

EI считается по формулам главы 2.1 (gamification.metrics) из журнала событий студента
за последние WINDOW_DAYS дней. Сессия: события с перерывом не больше SESSION_GAP.
Доступ: если задан TEACHER_TOKEN, запросы должны нести заголовок X-Teacher-Token.
В портале роль и вход проверяет Keycloak, токен здесь нужен для автономного запуска.
"""
from __future__ import annotations

import csv
import io
import math
import os
import statistics
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import Response
from pydantic import BaseModel

from gamification import metrics, progression

from . import catalog
from .store import HISTORY_CAP

WINDOW_DAYS = 14
SESSION_GAP = timedelta(minutes=30)


def require_teacher(x_teacher_token: str | None = Header(None), token: str | None = Query(None)) -> None:
    """Токен в заголовке; в ссылках на выгрузку CSV заголовок не передать, поэтому есть ?token=."""
    expected = os.getenv("TEACHER_TOKEN")
    if expected and expected not in (x_teacher_token, token):
        raise HTTPException(403, "Раздел доступен только преподавателю")


router = APIRouter(prefix="/api/teacher", dependencies=[Depends(require_teacher)], tags=["teacher"])


def _app():
    from . import app as a  # поздний импорт: app подключает этот модуль
    return a


def period_stats(events: list[dict], now: datetime, days: int = WINDOW_DAYS) -> metrics.UserPeriodStats:
    start = now - timedelta(days=days)
    evs = sorted((e for e in events if start <= datetime.fromisoformat(e["ts"]) <= now), key=lambda e: e["ts"])
    sessions, last = 0, None
    for e in evs:
        t = datetime.fromisoformat(e["ts"])
        if last is None or t - last > SESSION_GAP:
            sessions += 1
        last = t
    attempted = {e["task_id"] for e in evs}
    solved = {e["task_id"] for e in evs if e["solved"]}
    days_active = {e["ts"][:10] for e in evs}
    return metrics.UserPeriodStats(sessions=sessions, period_days=days, attempted=len(attempted),
                                   solved=len(solved), active_days=len(days_active))


def auc(scores: list[float], labels: list[int]) -> float | None:
    """AUC через ранги (Манн–Уитни) с усреднением рангов при равенстве."""
    pos = sum(labels)
    neg = len(labels) - pos
    if not pos or not neg:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return (sum(r for r, y in zip(ranks, labels) if y) - pos * (pos + 1) / 2) / (pos * neg)


def logloss(ps: list[float], ys: list[int]) -> float | None:
    if not ps:
        return None
    eps = 1e-6
    return -sum(y * math.log(max(p, eps)) + (1 - y) * math.log(max(1 - p, eps)) for p, y in zip(ps, ys)) / len(ps)


async def _students(condition: str | None = None) -> list[dict]:
    a = _app()
    store = a._store()
    now = a._now()
    rows = []
    for uid, xp in await store.top(10 ** 6):
        cond = await a._condition(store, uid)
        if condition and cond != condition:
            continue
        s = await store.get_state(uid)
        _, events = await store.history(uid, 0, HISTORY_CAP)
        ps = period_stats(events, now)
        rows.append({
            "user_id": uid, "condition": cond, "condition_label": a.CONDITIONS[cond],
            "xp": xp, "level": progression.level_for_xp(max(xp, 0)), "solved": len(s.solved),
            "revealed": len(s.revealed), "first_try": s.first_try, "theta": round(s.theta, 3),
            "ei": round(metrics.engagement_index(ps), 3), "sessions": ps.sessions,
            "active_days": ps.active_days, "last_active": events[0]["ts"] if events else None,
            "_events": events,
        })
    return rows


def _public(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


@router.get("/summary")
async def summary() -> dict:
    a = _app()
    rows = await _students()
    out = []
    for cond, label in a.CONDITIONS.items():
        g = [r for r in rows if r["condition"] == cond]
        eis = [r["ei"] for r in g]
        out.append({
            "condition": cond, "label": label, "n": len(g),
            "ei_mean": round(statistics.fmean(eis), 3) if eis else None,
            "ei_sd": round(statistics.stdev(eis), 3) if len(eis) > 1 else None,
            "solved_mean": round(statistics.fmean(r["solved"] for r in g), 1) if g else None,
            "active_days_mean": round(statistics.fmean(r["active_days"] for r in g), 1) if g else None,
        })
    # RQ3: качество прогноза Эло на случайных задачах АГ (на них выбор не зависит от θ)
    ev = [e for r in rows if r["condition"] == "adaptive" for e in r["_events"] if "p" in e]
    rnd = [e for e in ev if e.get("source") == "explore"]

    def quality(es):
        ps, ys = [e["p"] for e in es], [int(e["solved"]) for e in es]
        a_ = auc(ps, ys)
        ll = logloss(ps, ys)
        return {"n": len(es), "auc": round(a_, 3) if a_ is not None else None,
                "logloss": round(ll, 3) if ll is not None else None}

    return {"window_days": WINDOW_DAYS, "conditions": out,
            "rq3": {"explore": quality(rnd), "all_adaptive": quality(ev)}}


@router.get("/students")
async def students(
    condition: str | None = Query(None, pattern="^(control|static|adaptive)$"),
    q: str | None = Query(None, max_length=64),
    page: int = Query(1, ge=1, le=1000), size: int = Query(15, ge=1, le=50),
) -> dict:
    rows = await _students(condition)
    if q:
        rows = [r for r in rows if q.strip().casefold() in r["user_id"].casefold()]
    rows.sort(key=lambda r: r["user_id"].casefold())
    off = (page - 1) * size
    return {"items": [_public(r) for r in rows[off:off + size]], "total": len(rows), "page": page, "size": size}


class ConditionIn(BaseModel):
    condition: str


@router.put("/students/{user_id}/condition")
async def set_condition(body: ConditionIn, user_id: str = PathParam(pattern=r"^[\w.@-]{1,64}$")) -> dict:
    a = _app()
    if body.condition not in a.CONDITIONS:
        raise HTTPException(422, "Условие должно быть control, static или adaptive")
    await a._store().set_condition(user_id, body.condition)
    return {"user_id": user_id, "condition": body.condition, "condition_label": a.CONDITIONS[body.condition]}


def _csv(name: str, header: list[str], rows: list[list]) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    # BOM, чтобы Excel открыл кириллицу без вопросов
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/export/students.csv")
async def export_students() -> Response:
    rows = await _students()
    cols = ["user_id", "condition", "ei", "sessions", "active_days", "solved", "revealed", "first_try",
            "xp", "level", "theta", "last_active"]
    return _csv("students.csv", cols, [[r[c] for c in cols] for r in rows])


@router.get("/export/events.csv")
async def export_events() -> Response:
    rows = await _students()
    cols = ["user_id", "condition", "ts", "task_id", "topic", "solved", "attempts", "xp", "theta_after",
            "p_pred", "source"]
    out = []
    for r in rows:
        for e in reversed(r["_events"]):
            t = catalog.CATALOG.get(e["task_id"])
            out.append([r["user_id"], e.get("cond", r["condition"]), e["ts"], e["task_id"], t.topic if t else "",
                        int(e["solved"]), e["attempts"], e["xp"], e["theta"], e.get("p", ""), e.get("source", "")])
    return _csv("events.csv", cols, out)
