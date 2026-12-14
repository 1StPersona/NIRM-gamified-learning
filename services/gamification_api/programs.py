"""Классификация предметов: направления, уровни, навыки, образовательные программы, пререквизиты, учебный план.

Модель повторяет то, как это устроено в вузах Казахстана (каталог элективных дисциплин, ИУП) и в каталогах
Coursera / Stepik:

- у предмета есть направление (категория), уровень сложности и навыки — их задаёт преподаватель;
- предмет входит в образовательную программу (специальность) с циклом ООД/БД/ПД, компонентом ОК/ВК/КВ и
  семестром по плану. Преподаватель предлагает включение, администратор утверждает или отклоняет;
- пререквизиты: строгие (без них не записаться) и рекомендуемые (только предупреждение).
  Пререквизит пройден, если решено не меньше PASS_SHARE задач курса;
- группа привязана к программе и к номеру семестра обучения (term_no). Студент видит, какие предметы для
  него обязательные, какие по выбору, а какие вне программы (свободный выбор).

Документы хранилища (store.*_doc):
- programs:        {id, code, name, degree, description, total_credits, terms}
- categories:      {id, name, icon, color, sort}
- skills:          {id, name}
- course_meta:     {id: курс, category, level, skills: [id], prereqs: [{course, strict}]}
- program_courses: {id: "программа:курс", program, course, cycle, component, term, state, note,
                    proposed_by, decided_by, updated_at}
У группы появляются поля program и term_no.
"""
from __future__ import annotations

import os
import re
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .auth import Principal, get_principal, me, require_roles

PASS_SHARE = float(os.getenv("NIRM_PASS_SHARE", "0.5"))
USER_ID = r"^[\w.@-]{1,64}$"
P = Depends(get_principal)

# ---------- перечисления (в PostgreSQL: справочники-перечисления с фиксированными id) ----------

LEVELS = [
    {"code": "beginner", "id": 1, "name": "Начальный", "hint": "Без подготовки: с нуля"},
    {"code": "intermediate", "id": 2, "name": "Средний", "hint": "Нужны основы предмета"},
    {"code": "advanced", "id": 3, "name": "Продвинутый", "hint": "Для уверенных: углублённая тема"},
]
CYCLES = [
    {"code": "ood", "id": 1, "short": "ООД", "name": "Общеобразовательные дисциплины"},
    {"code": "bd", "id": 2, "short": "БД", "name": "Базовые дисциплины"},
    {"code": "pd", "id": 3, "short": "ПД", "name": "Профилирующие дисциплины"},
]
COMPONENTS = [
    {"code": "ok", "id": 1, "short": "ОК", "name": "Обязательный компонент", "required": True},
    {"code": "vk", "id": 2, "short": "ВК", "name": "Вузовский компонент", "required": True},
    {"code": "kv", "id": 3, "short": "КВ", "name": "Компонент по выбору", "required": False},
]
DEGREES = [
    {"code": "bachelor", "id": 1, "name": "Бакалавриат", "terms": 8, "credits": 240},
    {"code": "master", "id": 2, "name": "Магистратура", "terms": 4, "credits": 120},
    {"code": "doctor", "id": 3, "name": "Докторантура", "terms": 6, "credits": 180},
]
STATES = [
    {"code": "proposed", "id": 1, "name": "На согласовании"},
    {"code": "approved", "id": 2, "name": "Утверждено"},
    {"code": "rejected", "id": 3, "name": "Отклонено"},
]
COLORS = ("violet", "blue", "teal", "green", "amber", "orange", "pink", "red")

_codes = lambda items: tuple(i["code"] for i in items)   # noqa: E731
LEVEL_RX = "^(" + "|".join(_codes(LEVELS)) + ")$"
CYCLE_RX = "^(" + "|".join(_codes(CYCLES)) + ")$"
COMP_RX = "^(" + "|".join(_codes(COMPONENTS)) + ")$"
DEGREE_RX = "^(" + "|".join(_codes(DEGREES)) + ")$"
REQUIRED = {c["code"] for c in COMPONENTS if c["required"]}

student = APIRouter(prefix="/api", tags=["programs"])
teacher = APIRouter(prefix="/api/teacher", dependencies=[Depends(require_roles("teacher", "admin"))],
                    tags=["programs"])
admin = APIRouter(prefix="/api/campus", dependencies=[Depends(require_roles("admin"))], tags=["programs"])


def _app():
    from . import app as a
    return a


def _store():
    return _app()._store()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(name: str, prefix: str) -> str:
    s = re.sub(r"[^\w]+", "-", name.strip().casefold()).strip("-")[:40]
    return f"{prefix}-{s}" if s else f"{prefix}-{secrets.token_hex(3)}"


# ---------- чтение справочников ----------

async def programs() -> list[dict]:
    return sorted(await _store().list_docs("programs"), key=lambda p: p.get("code", ""))


async def categories() -> list[dict]:
    return sorted(await _store().list_docs("categories"), key=lambda c: (c.get("sort", 99), c.get("name", "")))


async def skills() -> list[dict]:
    return sorted(await _store().list_docs("skills"), key=lambda s: s.get("name", "").casefold())


async def metas() -> dict[str, dict]:
    return {m["id"]: m for m in await _store().list_docs("course_meta")}


async def links() -> list[dict]:
    return await _store().list_docs("program_courses")


def _enum(items: list[dict], code: str | None) -> dict | None:
    return next((i for i in items if i["code"] == code), None)


async def classifier() -> dict:
    return {"levels": LEVELS, "cycles": CYCLES, "components": COMPONENTS, "degrees": DEGREES, "states": STATES,
            "colors": list(COLORS), "pass_share": PASS_SHARE,
            "categories": await categories(), "skills": await skills(), "programs": await programs()}


@student.get("/classifier")
async def get_classifier() -> dict:
    """Справочники классификации для фильтров каталога и форм."""
    return await classifier()


# ---------- обогащение строк каталога ----------

async def decorate(rows: list[dict]) -> list[dict]:
    """Добавляет к строкам каталога направление, уровень, навыки, пререквизиты и утверждённые программы."""
    meta = await metas()
    cats = {c["id"]: c for c in await categories()}
    sk = {s["id"]: s for s in await skills()}
    progs = {p["id"]: p for p in await programs()}
    titles = {r["id"]: r["title"] for r in rows}
    by_course: dict[str, list] = {}
    for ln in await links():
        if ln.get("state") == "approved" and ln["program"] in progs:
            p = progs[ln["program"]]
            by_course.setdefault(ln["course"], []).append(
                {"program": p["id"], "code": p.get("code"), "name": p.get("name"), "cycle": ln.get("cycle"),
                 "component": ln.get("component"), "term": ln.get("term")})
    for r in rows:
        m = meta.get(r["id"], {})
        c = cats.get(m.get("category"))
        r["category"] = {k: c.get(k) for k in ("id", "name", "icon", "color")} if c else None
        r["level"] = m.get("level")
        r["skills"] = [{"id": s, "name": sk[s]["name"]} for s in m.get("skills", []) if s in sk]
        r["prereqs"] = [{"course": q["course"], "title": titles.get(q["course"], q["course"]),
                         "strict": bool(q.get("strict"))} for q in m.get("prereqs", [])]
        r["programs"] = sorted(by_course.get(r["id"], []), key=lambda x: x.get("code") or "")
    return rows


# ---------- студент: место предмета в его программе, пререквизиты ----------

async def solved_share(uid: str, course: str) -> float:
    from . import catalog
    ids = set(catalog.course_tasks(course))
    if not ids:
        return 0.0
    s = await _store().get_state(uid)
    return len(ids & s.solved) / len(ids)


async def prereq_status(uid: str, prereqs: list[dict]) -> list[dict]:
    out = []
    for q in prereqs:
        share = await solved_share(uid, q["course"])
        out.append(q | {"share": round(share, 3), "passed": share >= PASS_SHARE})
    return out


def placement(row: dict, program: str | None) -> dict | None:
    """Место предмета в программе студента или None, если предмет вне программы."""
    if not program:
        return None
    return next((p for p in row.get("programs", []) if p["program"] == program), None)


async def annotate_for_student(uid: str, rows: list[dict], group: dict | None) -> dict:
    """Помечает строки для студента: kind (required / elective / outside / none), статус пререквизитов,
    can_enroll и причина. Возвращает сводку по программе студента."""
    program = (group or {}).get("program") or None
    term = (group or {}).get("term_no")
    prog = next((p for p in await programs() if p["id"] == program), None) if program else None
    for r in rows:
        pl = placement(r, program)
        r["placement"] = pl
        if not prog:
            r["kind"] = "none"
        elif not pl:
            r["kind"] = "outside"
        else:
            r["kind"] = "required" if pl.get("component") in REQUIRED else "elective"
        r["this_term"] = bool(pl and term and pl.get("term") == term)
        r["prereqs"] = await prereq_status(uid, r.get("prereqs", []))
        r["blocked_by"] = [q["title"] for q in r["prereqs"] if q["strict"] and not q["passed"]]
        r["advice"] = [q["title"] for q in r["prereqs"] if not q["strict"] and not q["passed"]]
    return {"program": ({"id": prog["id"], "code": prog.get("code"), "name": prog.get("name"),
                         "degree": prog.get("degree")} if prog else None), "term_no": term}


def check_enroll(row: dict) -> None:
    if row.get("blocked_by"):
        need = round(PASS_SHARE * 100)
        raise HTTPException(409, "Сначала пройдите пререквизит: " + ", ".join(row["blocked_by"])
                            + f" (нужно решить не меньше {need}% задач)")


def check_drop(row: dict) -> None:
    if row.get("kind") == "required" and row.get("this_term"):
        short = _enum(COMPONENTS, (row.get("placement") or {}).get("component")) or {}
        raise HTTPException(409, f"Это обязательный предмет вашего семестра ({short.get('short', 'ОК')}): "
                                 "отписаться от него нельзя. Если нужно, обратитесь к администратору")


# ---------- студент: учебный план ----------

@student.get("/study-plan")
async def study_plan(user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    """Учебный план студента по семестрам его программы: что пройдено, на что записан, что впереди."""
    from . import campus
    uid = me(p, user)
    state = await campus.enrollment(uid)
    g = await campus.group_of(uid)
    prog = next((x for x in await programs() if x["id"] == (g or {}).get("program")), None)
    if not prog:
        return {"program": None, "group": state["group"], "terms": [], "free": [], "totals": None,
                "warnings": []}
    term_now = (g or {}).get("term_no")
    by_id = {r["id"]: r for r in state["courses"]}
    terms: dict[int, list] = {}
    for r in state["courses"]:
        pl = r.get("placement")
        if not pl:
            continue
        share = await solved_share(uid, r["id"])
        status = ("done" if share >= PASS_SHARE and (r["is_enrolled"] or r.get("past_term")) else
                  "past" if r.get("past_term") else "enrolled" if r["is_enrolled"] else "planned")
        terms.setdefault(int(pl.get("term") or 0), []).append({
            "id": r["id"], "title": r["title"], "credits": r["credits"], "cycle": pl.get("cycle"),
            "component": pl.get("component"), "kind": r["kind"], "status": status, "share": round(share, 3),
            "category": r.get("category"), "level": r.get("level"), "blocked_by": r.get("blocked_by", []),
            "open": r.get("open", True)})
    order = {"ok": 0, "vk": 1, "kv": 2}
    term_rows = []
    for t in sorted(terms):
        items = sorted(terms[t], key=lambda x: (order.get(x["component"], 9), x["title"]))
        req = [i for i in items if i["component"] in REQUIRED]
        term_rows.append({"term": t, "current": t == term_now, "past": bool(term_now and t < term_now),
                          "items": items, "credits": sum(i["credits"] for i in req),
                          "elective_credits": sum(i["credits"] for i in items if i["component"] not in REQUIRED),
                          "taken": sum(i["credits"] for i in items if i["status"] in ("done", "enrolled", "past"))})
    free = [{"id": r["id"], "title": r["title"], "credits": r["credits"],
             "status": "enrolled" if r["is_enrolled"] else "past"}
            for r in state["courses"] if r["kind"] == "outside" and (r["is_enrolled"] or r.get("past_term"))]
    plan_ids = [i for t in term_rows for i in t["items"]]
    req_total = sum(i["credits"] for i in plan_ids if i["component"] in REQUIRED)
    done = sum(i["credits"] for i in plan_ids if i["status"] == "done")
    in_work = sum(i["credits"] for i in plan_ids if i["status"] in ("enrolled", "past"))
    warnings = []
    if term_now:
        cur = next((t for t in term_rows if t["term"] == term_now), None)
        missing = [i for i in (cur or {}).get("items", []) if i["component"] in REQUIRED
                   and i["status"] == "planned"]
        if missing:
            warnings.append({"code": "missing_required", "courses": [i["id"] for i in missing],
                             "text": "Не записаны обязательные предметы этого семестра: "
                                     + ", ".join(i["title"] for i in missing)})
        behind = [i for t in term_rows if t["past"] for i in t["items"]
                  if i["component"] in REQUIRED and i["status"] == "planned"]
        if behind:
            warnings.append({"code": "debt", "courses": [i["id"] for i in behind],
                             "text": "Академическая разница: обязательные предметы прошлых семестров не взяты: "
                                     + ", ".join(i["title"] for i in behind)})
    _ = by_id
    return {"program": {k: prog.get(k) for k in ("id", "code", "name", "degree", "description", "total_credits",
                                                  "terms")},
            "group": state["group"], "term_no": term_now, "terms": term_rows, "free": free,
            "semester": state["semester"], "limit": state["limit"], "used": state["used"],
            "totals": {"required": req_total, "plan": sum(i["credits"] for i in plan_ids), "done": done,
                       "in_work": in_work, "norm": prog.get("total_credits")},
            "warnings": warnings}


@student.post("/enrollment/required")
async def enroll_required(user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    """Записывает студента на все обязательные предметы его текущего семестра, на которые хватает кредитов."""
    from . import campus
    uid = me(p, user)
    state = await campus.enrollment(uid)
    added, skipped = [], []
    for r in sorted(state["courses"], key=lambda r: r["title"]):
        if r.get("kind") == "required" and r.get("this_term") and not r["is_enrolled"] and not r.get("past_term"):
            try:
                await campus.enroll(campus.EnrollIn(course=r["id"], user_id=user), p)
                added.append(r["title"])
            except HTTPException as e:
                skipped.append({"title": r["title"], "reason": e.detail})
    return {"added": added, "skipped": skipped, "enrollment": await campus.enrollment(uid)}


# ---------- преподаватель: классификация своего курса ----------

class PrereqIn(BaseModel):
    course: str = Field(min_length=1, max_length=64)
    strict: bool = False


class ClassifyIn(BaseModel):
    category: str | None = Field(None, max_length=64)
    level: str | None = Field(None, pattern=LEVEL_RX)
    skills: list[str] = Field(default_factory=list, max_length=12)
    prereqs: list[PrereqIn] = Field(default_factory=list, max_length=8)


class ProposeIn(BaseModel):
    program: str = Field(min_length=1, max_length=64)
    cycle: str = Field(pattern=CYCLE_RX)
    component: str = Field(pattern=COMP_RX)
    term: int = Field(ge=1, le=12)


async def _course_row(cid: str) -> dict:
    from . import campus
    row = next((r for r in await campus.catalog_rows(include_drafts=True) if r["id"] == cid), None)
    if not row:
        raise HTTPException(404, "Курс не найден")
    return row


def _can_edit(p: Principal, row: dict) -> None:
    """Классифицирует курс его автор; встроенные курсы и чужие — только администратор."""
    if not p.authenticated or "admin" in p.roles:
        return
    if row.get("source") == "builtin" or row.get("created_by") != p.user_id:
        raise HTTPException(403, "Классифицировать можно только свои курсы")


def _has_cycle(graph: dict[str, list[str]], start: str) -> bool:
    seen, stack = set(), list(graph.get(start, []))
    while stack:
        c = stack.pop()
        if c == start:
            return True
        if c not in seen:
            seen.add(c)
            stack += graph.get(c, [])
    return False


async def course_classification(cid: str) -> dict:
    from . import campus
    rows = await decorate(await campus.catalog_rows(include_drafts=True))
    row = next((r for r in rows if r["id"] == cid), None)
    if not row:
        raise HTTPException(404, "Курс не найден")
    progs = {p["id"]: p for p in await programs()}
    mine = [ln | {"program_code": progs.get(ln["program"], {}).get("code"),
                  "program_name": progs.get(ln["program"], {}).get("name")}
            for ln in await links() if ln["course"] == cid]
    m = (await metas()).get(cid, {})
    return {"course": {k: row.get(k) for k in ("id", "title", "credits", "status", "source", "created_by")},
            "category": m.get("category"), "level": m.get("level"), "skills": m.get("skills", []),
            "prereqs": m.get("prereqs", []), "programs": sorted(mine, key=lambda x: x.get("program_code") or ""),
            "candidates": [{"id": r["id"], "title": r["title"]} for r in rows if r["id"] != cid]}


@teacher.get("/courses/{cid}/classification")
async def get_classification(cid: str, p=Depends(require_roles("teacher", "admin"))) -> dict:
    _can_edit(p, await _course_row(cid))
    return await course_classification(cid)


@teacher.put("/courses/{cid}/classification")
async def put_classification(cid: str, body: ClassifyIn, p=Depends(require_roles("teacher", "admin"))) -> dict:
    from . import campus
    _can_edit(p, await _course_row(cid))
    if body.category and body.category not in {c["id"] for c in await categories()}:
        raise HTTPException(422, "Нет такого направления")
    known_sk = {s["id"] for s in await skills()}
    if any(s not in known_sk for s in body.skills):
        raise HTTPException(422, "Нет такого навыка")
    ids = {r["id"] for r in await campus.catalog_rows(include_drafts=True)}
    pre = list({q.course: q for q in body.prereqs}.values())
    for q in pre:
        if q.course == cid:
            raise HTTPException(422, "Курс не может быть пререквизитом самого себя")
        if q.course not in ids:
            raise HTTPException(422, f"Курс-пререквизит не найден: {q.course}")
    meta = await metas()
    graph = {k: [q["course"] for q in v.get("prereqs", [])] for k, v in meta.items()}
    graph[cid] = [q.course for q in pre]
    if _has_cycle(graph, cid):
        raise HTTPException(409, "Получается замкнутый круг пререквизитов: этот курс сам нужен для одного из них")
    await _store().save_doc("course_meta", {"id": cid, "category": body.category, "level": body.level,
                                            "skills": list(dict.fromkeys(body.skills)),
                                            "prereqs": [q.model_dump() for q in pre], "updated_at": _now(),
                                            "updated_by": p.user_id})
    return await course_classification(cid)


@teacher.post("/courses/{cid}/programs")
async def propose(cid: str, body: ProposeIn, p=Depends(require_roles("teacher", "admin"))) -> dict:
    """Преподаватель предлагает включить курс в программу; у администратора включение сразу утверждено."""
    _can_edit(p, await _course_row(cid))
    prog = next((x for x in await programs() if x["id"] == body.program), None)
    if not prog:
        raise HTTPException(404, "Образовательная программа не найдена")
    if body.term > int(prog.get("terms") or 12):
        raise HTTPException(422, f"В программе {prog.get('code')} всего {prog.get('terms')} семестров")
    lid = f"{body.program}:{cid}"
    old = await _store().get_doc("program_courses", lid)
    if old and old.get("state") == "approved" and p.authenticated and "admin" not in p.roles:
        raise HTTPException(409, "Курс уже утверждён в этой программе. Изменить его может администратор")
    is_admin = not p.authenticated or "admin" in p.roles
    await _store().save_doc("program_courses", {
        "id": lid, "program": body.program, "course": cid, "cycle": body.cycle, "component": body.component,
        "term": body.term, "state": "approved" if is_admin else "proposed", "note": "",
        "proposed_by": p.user_id, "decided_by": p.user_id if is_admin else None, "updated_at": _now()})
    return await course_classification(cid)


@teacher.delete("/courses/{cid}/programs/{pid}")
async def withdraw(cid: str, pid: str, p=Depends(require_roles("teacher", "admin"))) -> dict:
    _can_edit(p, await _course_row(cid))
    lid = f"{pid}:{cid}"
    old = await _store().get_doc("program_courses", lid)
    if not old:
        raise HTTPException(404, "Предложение не найдено")
    if old.get("state") == "approved" and p.authenticated and "admin" not in p.roles:
        raise HTTPException(409, "Утверждённое включение снимает только администратор")
    await _store().delete_doc("program_courses", lid)
    return await course_classification(cid)


# ---------- администратор: программы, направления, навыки, согласование ----------

class ProgramIn(BaseModel):
    code: str = Field(min_length=2, max_length=20, pattern=r"^[\w.-]+$")
    name: str = Field(min_length=2, max_length=120)
    degree: str = Field("bachelor", pattern=DEGREE_RX)
    description: str = Field("", max_length=1000)
    total_credits: int = Field(240, ge=1, le=400)
    terms: int = Field(8, ge=1, le=12)


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    icon: str = Field("📘", max_length=8)
    color: str = Field("violet", pattern="^(" + "|".join(COLORS) + ")$")
    sort: int = Field(50, ge=0, le=999)


class SkillIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)


class DecideIn(BaseModel):
    state: str = Field(pattern="^(approved|rejected)$")
    note: str = Field("", max_length=500)
    cycle: str | None = Field(None, pattern=CYCLE_RX)
    component: str | None = Field(None, pattern=COMP_RX)
    term: int | None = Field(None, ge=1, le=12)


async def _programs_out() -> list[dict]:
    from . import campus
    groups = await campus._groups()
    rows = {r["id"]: r for r in await campus.catalog_rows(include_drafts=True)}
    lk = await links()
    out = []
    for pr in await programs():
        mine = [ln for ln in lk if ln["program"] == pr["id"]]
        ok = [ln for ln in mine if ln.get("state") == "approved" and ln["course"] in rows]
        out.append(pr | {"groups": sorted(g["name"] for g in groups if g.get("program") == pr["id"]),
                         "courses": len(ok), "pending": sum(1 for ln in mine if ln.get("state") == "proposed"),
                         "plan_credits": sum(rows[ln["course"]]["credits"] for ln in ok),
                         "required_credits": sum(rows[ln["course"]]["credits"] for ln in ok
                                                 if ln.get("component") in REQUIRED)})
    return out


@admin.get("/programs")
async def list_programs() -> list[dict]:
    return await _programs_out()


@admin.get("/programs/{pid}")
async def program_detail(pid: str) -> dict:
    from . import campus
    pr = next((x for x in await _programs_out() if x["id"] == pid), None)
    if not pr:
        raise HTTPException(404, "Образовательная программа не найдена")
    rows = {r["id"]: r for r in await decorate(await campus.catalog_rows(include_drafts=True))}
    items = [ln | {"title": rows[ln["course"]]["title"], "credits": rows[ln["course"]]["credits"],
                   "teacher": rows[ln["course"]].get("teacher"), "category": rows[ln["course"]].get("category"),
                   "level": rows[ln["course"]].get("level"), "prereqs": rows[ln["course"]].get("prereqs", [])}
             for ln in await links() if ln["program"] == pid and ln["course"] in rows]
    items.sort(key=lambda x: (x.get("term") or 0, x.get("component") or "", x["title"]))
    return pr | {"items": items}


@admin.post("/programs", status_code=201)
async def create_program(body: ProgramIn) -> dict:
    have = await programs()
    if any(x.get("code", "").casefold() == body.code.casefold() for x in have):
        raise HTTPException(409, "Программа с таким шифром уже есть")
    if any(x.get("name", "").casefold() == body.name.strip().casefold() for x in have):
        raise HTTPException(409, "Программа с таким названием уже есть")
    code = body.code.strip().upper()
    d = {"id": code, **body.model_dump(), "code": code, "name": body.name.strip(), "created_at": _now()}
    await _store().save_doc("programs", d)
    return d


@admin.put("/programs/{pid}")
async def update_program(pid: str, body: ProgramIn) -> dict:
    cur = await _store().get_doc("programs", pid)
    if not cur:
        raise HTTPException(404, "Образовательная программа не найдена")
    if body.code.strip().casefold() != cur.get("code", "").casefold():
        raise HTTPException(409, "Шифр программы не меняется: создайте новую программу")
    if any(x["id"] != pid and x.get("name", "").casefold() == body.name.strip().casefold() for x in await programs()):
        raise HTTPException(409, "Программа с таким названием уже есть")
    d = cur | body.model_dump() | {"name": body.name.strip(), "code": cur["code"]}
    await _store().save_doc("programs", d)
    return d


@admin.delete("/programs/{pid}", status_code=204)
async def delete_program(pid: str) -> None:
    from . import campus
    if not await _store().get_doc("programs", pid):
        raise HTTPException(404, "Образовательная программа не найдена")
    used = [g["name"] for g in await campus._groups() if g.get("program") == pid]
    if used:
        raise HTTPException(409, "Программа назначена группам: " + ", ".join(used) + ". Сначала смените её у групп")
    for ln in await links():
        if ln["program"] == pid:
            await _store().delete_doc("program_courses", ln["id"])
    await _store().delete_doc("programs", pid)


@admin.get("/program-courses")
async def queue(state: str | None = Query("proposed", pattern="^(proposed|approved|rejected|all)$")) -> list[dict]:
    """Очередь согласования: что преподаватели предложили включить в программы."""
    from . import campus
    rows = {r["id"]: r for r in await decorate(await campus.catalog_rows(include_drafts=True))}
    progs = {p["id"]: p for p in await programs()}
    people = {d["id"]: d for d in await _store().list_docs("people")}
    out = []
    for ln in await links():
        if (state != "all" and ln.get("state") != state) or ln["course"] not in rows:
            continue
        r = rows[ln["course"]]
        out.append(ln | {"title": r["title"], "credits": r["credits"], "status": r.get("status"),
                         "category": r.get("category"), "level": r.get("level"), "prereqs": r.get("prereqs", []),
                         "program_code": progs.get(ln["program"], {}).get("code"),
                         "program_name": progs.get(ln["program"], {}).get("name"),
                         "proposed_by_name": people.get(ln.get("proposed_by") or "", {}).get("name")
                         or ln.get("proposed_by")})
    out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return out


@admin.put("/program-courses/{pid}/{cid}")
async def decide(pid: str, cid: str, body: DecideIn, p=Depends(require_roles("admin"))) -> dict:
    lid = f"{pid}:{cid}"
    ln = await _store().get_doc("program_courses", lid)
    if not ln:
        raise HTTPException(404, "Предложение не найдено")
    if body.state == "rejected" and not body.note.strip():
        raise HTTPException(422, "Напишите преподавателю, почему предложение отклонено")
    for k in ("cycle", "component", "term"):
        v = getattr(body, k)
        if v is not None:
            ln[k] = v
    ln |= {"state": body.state, "note": body.note.strip(), "decided_by": p.user_id, "updated_at": _now()}
    await _store().save_doc("program_courses", ln)
    return ln


@admin.delete("/program-courses/{pid}/{cid}", status_code=204)
async def remove_link(pid: str, cid: str) -> None:
    await _store().delete_doc("program_courses", f"{pid}:{cid}")


@admin.post("/categories", status_code=201)
async def create_category(body: CategoryIn) -> dict:
    if any(c["name"].casefold() == body.name.strip().casefold() for c in await categories()):
        raise HTTPException(409, "Такое направление уже есть")
    d = {"id": slug(body.name, "cat"), **body.model_dump(), "name": body.name.strip()}
    await _store().save_doc("categories", d)
    return d


@admin.put("/categories/{cid}")
async def update_category(cid: str, body: CategoryIn) -> dict:
    cur = await _store().get_doc("categories", cid)
    if not cur:
        raise HTTPException(404, "Направление не найдено")
    d = cur | body.model_dump() | {"name": body.name.strip()}
    await _store().save_doc("categories", d)
    return d


@admin.delete("/categories/{cid}", status_code=204)
async def delete_category(cid: str) -> None:
    used = [m["id"] for m in (await metas()).values() if m.get("category") == cid]
    if used:
        raise HTTPException(409, f"Направление указано у курсов: {len(used)}. Сначала смените его у курсов")
    await _store().delete_doc("categories", cid)


@admin.post("/skills", status_code=201)
async def create_skill(body: SkillIn) -> dict:
    if any(s["name"].casefold() == body.name.strip().casefold() for s in await skills()):
        raise HTTPException(409, "Такой навык уже есть")
    d = {"id": slug(body.name, "sk"), "name": body.name.strip()}
    await _store().save_doc("skills", d)
    return d


@admin.delete("/skills/{sid}", status_code=204)
async def delete_skill(sid: str) -> None:
    for m in (await metas()).values():
        if sid in m.get("skills", []):
            await _store().save_doc("course_meta", m | {"skills": [s for s in m["skills"] if s != sid]})
    await _store().delete_doc("skills", sid)


# ---------- стартовые данные ----------

SEED_CATEGORIES = [
    ("cat-programming", "Программирование", "💻", "violet", 10),
    ("cat-databases", "Базы данных", "🗄️", "blue", 20),
    ("cat-analysis", "Системный анализ", "🧩", "teal", 30),
    ("cat-design", "Дизайн и UX", "🎨", "pink", 40),
    ("cat-algorithms", "Алгоритмы", "🧠", "amber", 50),
    ("cat-web", "Веб-разработка", "🌐", "green", 60),
]
SEED_SKILLS = ["Python", "ООП", "SQL", "Нормализация БД", "UML", "BPMN", "Требования", "Прототипирование",
               "Типографика", "Сложность алгоритмов", "Структуры данных", "HTTP", "REST API", "Циклы и условия"]
# курс: (направление, уровень, навыки, пререквизиты [(курс, строгий)])
SEED_META = {
    "python": ("cat-programming", "beginner", ["Python", "Циклы и условия"], []),
    "arena": ("cat-programming", "beginner", ["Python", "Циклы и условия"], []),
    "cdemo1": ("cat-programming", "intermediate", ["Python", "ООП"], [("python", False)]),
    "cdemo2": ("cat-databases", "beginner", ["SQL", "Нормализация БД"], []),
    "cdemo3": ("cat-analysis", "beginner", ["UML", "BPMN", "Требования"], []),
    "cdemo4": ("cat-design", "beginner", ["Прототипирование", "Типографика"], []),
    "cdemo5": ("cat-algorithms", "advanced", ["Сложность алгоритмов", "Структуры данных"], [("python", True)]),
    "cdemo6": ("cat-web", "intermediate", ["HTTP", "REST API"], [("cdemo2", False)]),
}
SEED_PROGRAMS = [
    {"id": "6B06102", "code": "6B06102", "name": "Информационные системы", "degree": "bachelor",
     "description": "Проектирование, разработка и сопровождение информационных систем: программирование, "
                    "базы данных, системный анализ и веб.", "total_credits": 240, "terms": 8},
    {"id": "6B06101", "code": "6B06101", "name": "Программная инженерия", "degree": "bachelor",
     "description": "Разработка программного обеспечения: алгоритмы, ООП, архитектура и качество кода.",
     "total_credits": 240, "terms": 8},
]
# программа: [(курс, цикл, компонент, семестр)]
SEED_PLAN = {
    "6B06102": [("python", "bd", "ok", 1), ("arena", "bd", "vk", 1), ("cdemo4", "bd", "kv", 1),
                  ("cdemo1", "bd", "ok", 2), ("cdemo2", "bd", "ok", 2), ("cdemo3", "pd", "kv", 2),
                  ("cdemo5", "pd", "vk", 3), ("cdemo6", "pd", "kv", 3)],
    "6B06101": [("python", "bd", "ok", 1), ("arena", "bd", "kv", 1), ("cdemo5", "bd", "ok", 2),
                  ("cdemo1", "bd", "ok", 2), ("cdemo2", "pd", "vk", 3), ("cdemo6", "pd", "kv", 3)],
}


async def seed_classification(store) -> None:
    """Направления, навыки, две программы и классификация стартовых курсов. Только если направлений ещё нет."""
    if await store.list_docs("categories"):
        return
    now = _now()
    for cid, name, icon, color, sort in SEED_CATEGORIES:
        await store.save_doc("categories", {"id": cid, "name": name, "icon": icon, "color": color, "sort": sort})
    sk = {}
    for name in SEED_SKILLS:
        sk[name] = slug(name, "sk")
        await store.save_doc("skills", {"id": sk[name], "name": name})
    have = {c["id"] for c in await store.list_courses()} | {"python", "arena"}
    for cid, (cat, level, names, pre) in SEED_META.items():
        if cid in have and not await store.get_doc("course_meta", cid):
            await store.save_doc("course_meta", {"id": cid, "category": cat, "level": level,
                                                 "skills": [sk[n] for n in names],
                                                 "prereqs": [{"course": c, "strict": s} for c, s in pre if c in have],
                                                 "updated_at": now, "updated_by": "seed"})
    for pr in SEED_PROGRAMS:
        await store.save_doc("programs", pr | {"created_at": now})
        for cid, cycle, comp, term in SEED_PLAN[pr["id"]]:
            if cid in have:
                await store.save_doc("program_courses", {
                    "id": f"{pr['id']}:{cid}", "program": pr["id"], "course": cid, "cycle": cycle, "component": comp,
                    "term": term, "state": "approved", "note": "", "proposed_by": "seed", "decided_by": "seed",
                    "updated_at": now})
    for gid in ("g-is21", "g-is22"):
        g = await store.get_doc("groups", gid)
        if g and not g.get("program"):
            await store.save_doc("groups", g | {"program": "6B06102", "term_no": 2})
