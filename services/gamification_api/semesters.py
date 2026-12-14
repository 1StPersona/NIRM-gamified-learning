"""Семестры и окно регистрации на предметы.

У семестра есть сроки:
- reg_from … reg_to — регистрация: студент свободно записывается на предметы и отписывается;
- reg_to + 1 … change_to — неделя замены (add/drop): ещё можно заменить предмет, по умолчанию 7 дней;
- после change_to набор предметов зафиксирован до конца семестра (starts … ends).

Если сроки не заданы (старые данные), запись открыта всегда, как было раньше.
Документ хранилища "semesters": {id, name, starts, ends, reg_from, reg_to, change_to} — даты ISO (YYYY-MM-DD) или null.
Группа ссылается на семестр по названию (group.semester).
"""
from __future__ import annotations

import os
import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from .auth import require_roles

CHANGE_DAYS = 7
TZ = ZoneInfo(os.getenv("NIRM_TZ", "Asia/Almaty"))
DATE_KEYS = ("starts", "ends", "reg_from", "reg_to", "change_to")

admin = APIRouter(prefix="/api/campus", dependencies=[Depends(require_roles("admin"))], tags=["campus"])


def code_of(name: str) -> str:
    """Тот же код, что даёт PostgresStore._semester: строки edu.semester и документы совпадают."""
    return "s-" + re.sub(r"[^\w]+", "-", name.strip().casefold()).strip("-")[:40]


def _app():
    from . import app as a
    return a


def today() -> date:
    return _app().app.state.clock().astimezone(TZ).date()


def _d(v) -> date | None:
    return date.fromisoformat(v) if v else None


def _ru(d: date) -> str:
    months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
              "ноября", "декабря")
    return f"{d.day} {months[d.month - 1]}"


def _days(n: int) -> str:
    w = "день" if n % 10 == 1 and n % 100 != 11 else "дня" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "дней"
    return f"{n} {w}"


def change_to(s: dict) -> date | None:
    rt = _d(s.get("reg_to"))
    return _d(s.get("change_to")) or (rt + timedelta(days=CHANGE_DAYS) if rt else None)


def phase(s: dict | None, on: date | None = None) -> dict:
    """Этап семестра на дату: что можно делать студенту и что ему сказать."""
    on = on or today()
    if not s or not s.get("reg_to"):
        return {"code": "open", "label": "Запись открыта", "can_add": True, "can_drop": True,
                "note": "Сроки регистрации пока не заданы администратором"}
    rf, rt, ct, en = _d(s.get("reg_from")), _d(s["reg_to"]), change_to(s), _d(s.get("ends"))
    if rf and on < rf:
        return {"code": "soon", "label": "Регистрация скоро", "can_add": False, "can_drop": False,
                "note": f"Регистрация откроется {_ru(rf)}, через {_days((rf - on).days)}"}
    if on <= rt:
        left = (rt - on).days
        return {"code": "registration", "label": "Идёт регистрация", "can_add": True, "can_drop": True,
                "note": ("Регистрация закрывается сегодня" if left == 0 else
                         f"Регистрация закроется {_ru(rt)}, осталось {_days(left + 1)}")
                + f". Потом до {_ru(ct)} ещё можно заменить предмет."}
    if on <= ct:
        return {"code": "change", "label": "Неделя замены", "can_add": True, "can_drop": True,
                "note": f"Регистрация закрыта, но до {_ru(ct)} включительно можно заменить предмет: "
                        "отписаться от одного и записаться на другой. Потом набор зафиксируется."}
    if en and on > en:
        return {"code": "finished", "label": "Семестр завершён", "can_add": False, "can_drop": False,
                "note": f"Семестр закончился {_ru(en)}"}
    return {"code": "locked", "label": "Идёт обучение", "can_add": False, "can_drop": False,
            "note": f"Неделя замены закончилась {_ru(ct)}, набор предметов зафиксирован. Изменить его может только администратор."}


def out(s: dict, on: date | None = None) -> dict:
    ct = change_to(s)
    return {k: s.get(k) for k in ("id", "name", *DATE_KEYS)} | {
        "change_to": ct.isoformat() if ct else None, "phase": phase(s, on)}


async def all_semesters() -> list[dict]:
    """Документы семестров плюс семестры, которые упомянуты только в группах (без сроков)."""
    store = _app()._store()
    docs = {s["id"]: s for s in await store.list_docs("semesters")}
    names = {s["name"] for s in docs.values()}
    for g in await store.list_docs("groups"):
        n = (g.get("semester") or "").strip()
        if n and n not in names:
            docs[code_of(n)] = {"id": code_of(n), "name": n}
            names.add(n)
    return sorted(docs.values(), key=lambda s: (s.get("starts") or s.get("reg_from") or "9999", s["name"]))


async def by_name(name: str) -> dict | None:
    name = (name or "").strip()
    if not name:
        return None
    return next((s for s in await all_semesters() if s["name"] == name), None) or {"id": code_of(name), "name": name}


# ---------- администратор ----------

class SemesterIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    starts: date | None = None
    ends: date | None = None
    reg_from: date | None = None
    reg_to: date | None = None
    change_to: date | None = None

    @model_validator(mode="after")
    def _order(self):
        chain = [("reg_from", "начало регистрации"), ("reg_to", "конец регистрации"),
                 ("change_to", "конец недели замены")]
        vals = [(getattr(self, k), t) for k, t in chain if getattr(self, k)]
        for (a, ta), (b, tb) in zip(vals, vals[1:]):
            if a > b:
                raise ValueError(f"{ta.capitalize()} позже, чем {tb}")
        if self.starts and self.ends and self.starts > self.ends:
            raise ValueError("Начало обучения позже его конца")
        if self.change_to and not self.reg_to:
            raise ValueError("Сначала задайте конец регистрации")
        return self


def _doc(sid: str, body: SemesterIn) -> dict:
    d = {"id": sid, "name": body.name.strip()}
    for k in DATE_KEYS:
        v = getattr(body, k)
        d[k] = v.isoformat() if v else None
    if d["reg_to"] and not d["change_to"]:
        d["change_to"] = (body.reg_to + timedelta(days=CHANGE_DAYS)).isoformat()
    return d


async def _with_groups(items: list[dict]) -> list[dict]:
    groups = await _app()._store().list_docs("groups")
    return [out(s) | {"groups": sorted(g["name"] for g in groups if (g.get("semester") or "") == s["name"])}
            for s in items]


@admin.get("/semesters")
async def list_semesters() -> list[dict]:
    return await _with_groups(await all_semesters())


@admin.post("/semesters", status_code=201)
async def create_semester(body: SemesterIn) -> dict:
    if any(s["name"].casefold() == body.name.strip().casefold() for s in await all_semesters()):
        raise HTTPException(409, "Семестр с таким названием уже есть")
    d = _doc(code_of(body.name), body)
    await _app()._store().save_doc("semesters", d)
    return out(d)


@admin.put("/semesters/{sid}")
async def update_semester(sid: str, body: SemesterIn) -> dict:
    cur = next((s for s in await all_semesters() if s["id"] == sid), None)
    if not cur:
        raise HTTPException(404, "Семестр не найден")
    new = body.name.strip()
    if new != cur["name"] and any(s["name"].casefold() == new.casefold() for s in await all_semesters()):
        raise HTTPException(409, "Семестр с таким названием уже есть")
    store = _app()._store()
    d = _doc(sid, body)
    await store.save_doc("semesters", d)
    if new != cur["name"]:   # группы ссылаются на семестр по названию
        for g in await store.list_docs("groups"):
            if (g.get("semester") or "") == cur["name"]:
                await store.save_doc("groups", g | {"semester": new})
    return out(d)
