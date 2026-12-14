"""Учебная часть платформы: группы, справочник пользователей, запись на курсы по кредитам.

Роли:
- студент выбирает курсы на семестр в пределах лимита кредитов своей группы (по умолчанию 30);
- преподаватель видит свои курсы и тех, кто на них записан;
- администратор ведёт группы и участников, видит пользователей и каталог, открывает и закрывает запись на курс.

Данные хранятся документами в общем хранилище (store.*_doc): groups, enroll, people, course_settings.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from . import catalog, courses, programs, semesters
from .auth import Principal, get_principal, me, require_roles

USER_ID = r"^[\w.@-]{1,64}$"

DEFAULT_LIMIT = 30
P = Depends(get_principal)

student = APIRouter(prefix="/api", tags=["campus"])
teacher = APIRouter(prefix="/api/teacher", dependencies=[Depends(require_roles("teacher", "admin"))], tags=["campus"])
admin = APIRouter(prefix="/api/campus", dependencies=[Depends(require_roles("admin"))], tags=["campus"])


def _app():
    from . import app as a
    return a


def _store():
    return _app()._store()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- справочник пользователей ----------

async def remember(user_id: str, *, name: str = "", email: str = "", role: str | None = "student") -> None:
    """Запоминает пользователя при входе: так администратор видит его и может добавить в группу.

    role=None (режим без Keycloak): роль уже известного пользователя не меняется.
    """
    store = _store()
    d = await store.get_doc("people", user_id) or {"id": user_id, "created_at": _now()}
    role = role or d.get("role") or "student"
    changed = d.get("name") != (name or d.get("name") or user_id) or d.get("role") != role or \
        (email and d.get("email") != email)
    d |= {"name": name or d.get("name") or user_id, "role": role, "last_seen": _now()}
    if email:
        d["email"] = email
    if changed or d.get("last_seen", "")[:13] != _now()[:13]:   # пишем не чаще раза в час, если ничего не поменялось
        await store.save_doc("people", d)


async def _groups() -> list[dict]:
    return sorted(await _store().list_docs("groups"), key=lambda g: g.get("name", ""))


async def group_of(user_id: str) -> dict | None:
    return next((g for g in await _groups() if user_id in g.get("members", [])), None)


# ---------- каталог курсов с кредитами ----------

async def _settings() -> dict[str, dict]:
    return {d["id"]: d for d in await _store().list_docs("course_settings")}


async def catalog_rows(include_drafts: bool = False) -> list[dict]:
    """Все курсы с кредитами, преподавателем, числом записавшихся и флагом «запись открыта»."""
    store = _store()
    rows = [courses._builtin_summary(), courses._arena_summary()]
    rows += [courses._summary(c) for c in await store.list_courses()
             if include_drafts or (c.get("status") == "published" and c.get("tasks"))]
    sett = await _settings()
    counts: dict[str, int] = {}
    for e in await store.list_docs("enroll"):
        for cid in e.get("courses", []):
            counts[cid] = counts.get(cid, 0) + 1
    people = {d["id"]: d for d in await store.list_docs("people")}
    for r in rows:
        r["open"] = sett.get(r["id"], {}).get("open", True)
        r["enrolled"] = counts.get(r["id"], 0)
        owner = r.get("created_by") or ""
        r["teacher"] = r.get("teacher") or (people.get(owner, {}).get("name") if owner else "") or owner or "Questory"
    return await programs.decorate(rows)


# ---------- студент: запись на курсы ----------

class EnrollIn(BaseModel):
    course: str = Field(min_length=1, max_length=64)
    user_id: str | None = Field(None, pattern=USER_ID)


async def enrollment(uid: str) -> dict:
    """Запись студента в текущем семестре его группы.

    Документ "enroll": {id, courses, terms: {курс: название семестра}}. Курсы прошлых семестров остаются
    доступными (можно решать), но не тратят кредиты нового семестра и не отписываются.
    """
    store = _store()
    g = await group_of(uid)
    limit = int(g.get("credit_limit", DEFAULT_LIMIT)) if g else DEFAULT_LIMIT
    sem_name = (g.get("semester") or "") if g else ""
    sem = await semesters.by_name(sem_name)
    doc = await store.get_doc("enroll", uid) or {}
    terms = doc.get("terms") or {}
    rows = await catalog_rows()
    by_id = {r["id"]: r for r in rows}
    allc = [c for c in doc.get("courses", []) if c in by_id]
    mine = [c for c in allc if (terms.get(c) or sem_name) == sem_name]
    past = [c for c in allc if c not in mine]
    used = sum(by_id[c]["credits"] for c in mine)
    for r in rows:
        r["is_enrolled"] = r["id"] in mine
        if r["id"] in past:
            r["past_term"] = terms[r["id"]]
    plan = await programs.annotate_for_student(uid, rows, g)
    budget = programs.term_budget(rows, limit) if plan["program"] else None
    return {"limit": limit, "program": plan["program"], "term_no": plan["term_no"], "budget": budget, "used": used, "left": limit - used, "enrolled": mine, "past": past,
            "group": {"id": g["id"], "name": g["name"], "semester": sem_name} if g else None,
            "semester": semesters.out(sem) if sem else {"id": None, "name": "", "phase": semesters.phase(None)},
            "courses": rows}


async def is_enrolled(uid: str, course: str) -> bool:
    return course in ((await _store().get_doc("enroll", uid)) or {}).get("courses", [])


async def ensure_enrolled(p: Principal, uid: str, course: str) -> None:
    """В режиме Keycloak студент решает задачи только записанных курсов."""
    if p.authenticated and p.role == "student" and not await is_enrolled(uid, course):
        raise HTTPException(403, "Сначала запишитесь на этот курс в разделе «Семестр»")


@student.get("/enrollment")
async def get_enrollment(user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    return await enrollment(me(p, user))


@student.get("/semesters")
async def my_semesters(user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    """Семестры студента: текущий семестр группы и прошлые, в которых у него были предметы."""
    uid = me(p, user)
    g = await group_of(uid)
    cur = (g.get("semester") or "") if g else ""
    doc = await _store().get_doc("enroll", uid) or {}
    terms = doc.get("terms") or {}
    by_id = {r["id"]: r for r in await catalog_rows()}
    taken: dict[str, list] = {}
    for c in doc.get("courses", []):
        if c in by_id:
            taken.setdefault(terms.get(c) or cur, []).append({"id": c, "title": by_id[c]["title"],
                                                              "credits": by_id[c]["credits"]})
    items = []
    for s in await semesters.all_semesters():
        if s["name"] == cur or s["name"] in taken:
            cs = taken.get(s["name"], [])
            items.append(semesters.out(s) | {"current": s["name"] == cur, "courses": cs,
                                             "credits": sum(c["credits"] for c in cs)})
    return {"current": semesters.code_of(cur) if cur else None, "items": items}


def _gate(state: dict, action: str) -> None:
    ph = state["semester"]["phase"]
    if not ph["can_add" if action == "add" else "can_drop"]:
        raise HTTPException(409, f"{ph['label']}: {ph['note']}")


@student.post("/enrollment")
async def enroll(body: EnrollIn, p: Principal = P) -> dict:
    uid = me(p, body.user_id)
    store = _store()
    state = await enrollment(uid)
    row = next((r for r in state["courses"] if r["id"] == body.course), None)
    if not row:
        raise HTTPException(404, "Курс не найден или не опубликован")
    if row["is_enrolled"]:
        return state
    if row.get("past_term"):
        raise HTTPException(409, f"Этот курс вы уже проходили: {row['past_term']}. Повторная запись не нужна")
    _gate(state, "add")
    if not row["open"]:
        raise HTTPException(409, "Запись на этот курс закрыта")
    programs.check_enroll(row, state)
    if state["used"] + row["credits"] > state["limit"]:
        raise HTTPException(409, f"Не хватает кредитов: осталось {state['left']}, курс стоит {row['credits']}")
    doc = await store.get_doc("enroll", uid) or {"id": uid, "courses": []}
    terms = doc.get("terms") or {}
    sem = (state["group"] or {}).get("semester") or ""
    await store.save_doc("enroll", {"id": uid, "courses": [*doc.get("courses", []), body.course],
                                    "terms": terms | ({body.course: sem} if sem else {}), "updated_at": _now()})
    return await enrollment(uid)


@student.delete("/enrollment/{course}")
async def drop(course: str, user: str | None = Query(None, pattern=USER_ID), p: Principal = P) -> dict:
    uid = me(p, user)
    store = _store()
    state = await enrollment(uid)
    if course in state["past"]:
        raise HTTPException(409, "Курс прошлого семестра: от него нельзя отписаться")
    if course not in state["enrolled"]:
        return state
    _gate(state, "drop")
    programs.check_drop(next(r for r in state["courses"] if r["id"] == course))
    d = await store.get_doc("enroll", uid) or {"id": uid, "courses": []}
    d["courses"] = [c for c in d["courses"] if c != course]
    d["terms"] = {k: v for k, v in (d.get("terms") or {}).items() if k != course}
    d["updated_at"] = _now()
    await store.save_doc("enroll", d)
    return await enrollment(uid)


# ---------- преподаватель ----------

@teacher.get("/overview")
async def teacher_overview(p=Depends(require_roles("teacher", "admin"))) -> dict:
    """Главная преподавателя: свои курсы, записавшиеся студенты, их прогресс и активность."""
    store = _store()
    rows = await catalog_rows(include_drafts=True)
    if p.authenticated and "admin" not in p.roles:
        rows = [r for r in rows if r.get("created_by") == p.user_id]
    else:
        rows = [r for r in rows if r.get("source") != "builtin"] or rows
    enrolls = await store.list_docs("enroll")
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    out = []
    for r in rows:
        ids = set(catalog.course_tasks(r["id"]))
        studs = [e["id"] for e in enrolls if r["id"] in e.get("courses", [])]
        solved = active = 0
        for uid in studs:
            s = await store.get_state(uid)
            solved += len(ids & s.solved)
            _, last = await store.history(uid, 0, 1)
            active += bool(last and last[0]["ts"] >= since[:19])
        total = len(ids) * len(studs)
        out.append(r | {"students": len(studs), "active_7d": active,
                        "progress": round(solved / total, 3) if total else None})
    groups = [g for g in await _groups() if not p.authenticated or p.user_id in g.get("teachers", [])
              or "admin" in p.roles]
    return {"courses": out, "groups": [{"id": g["id"], "name": g["name"], "members": len(g.get("members", []))}
                                       for g in groups]}


# ---------- администратор ----------

class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    semester: str = Field("", max_length=40)
    credit_limit: int = Field(DEFAULT_LIMIT, ge=1, le=90)
    teachers: list[str] = Field(default_factory=list, max_length=20)
    program: str | None = Field(None, max_length=64)
    term_no: int | None = Field(None, ge=1, le=12)


class GroupPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    semester: str | None = Field(None, max_length=40)
    credit_limit: int | None = Field(None, ge=1, le=90)
    teachers: list[str] | None = Field(None, max_length=20)
    program: str | None = Field(None, max_length=64)     # "" — снять программу
    term_no: int | None = Field(None, ge=0, le=12)       # 0 — снять номер семестра


class MembersIn(BaseModel):
    user_ids: list[str] = Field(min_length=1, max_length=500)


class OpenIn(BaseModel):
    open: bool


async def _people() -> list[dict]:
    """Справочник: кто входил на платформу, плюс все, у кого есть прогресс (например, демо-студенты)."""
    store = _store()
    people = {d["id"]: d for d in await store.list_docs("people")}
    for uid, _xp in await store.top(10_000):
        people.setdefault(uid, {"id": uid, "name": uid, "role": "student"})
    return list(people.values())


def _group_out(g: dict, people: dict[str, dict], progs: dict[str, dict] | None = None) -> dict:
    pr = (progs or {}).get(g.get("program") or "")
    return g | {"program_row": {"id": pr["id"], "code": pr.get("code"), "name": pr.get("name")} if pr else None,
                "member_rows": [{"id": m, "name": people.get(m, {}).get("name", m)} for m in g.get("members", [])],
                "teacher_rows": [{"id": t, "name": people.get(t, {}).get("name", t)} for t in g.get("teachers", [])]}


async def _group_or_404(gid: str) -> dict:
    g = await _store().get_doc("groups", gid)
    if not g:
        raise HTTPException(404, "Группа не найдена")
    return g


@admin.get("/overview")
async def admin_overview() -> dict:
    store = _store()
    people = await _people()
    rows = await catalog_rows(include_drafts=True)
    since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()[:19]
    active = 0
    for u in people:
        _, last = await store.history(u["id"], 0, 1)
        active += bool(last and last[0]["ts"] >= since)
    groups = await _groups()
    in_groups = {m for g in groups for m in g.get("members", [])}
    roles = {r: sum(1 for u in people if u.get("role") == r) for r in ("student", "teacher", "admin")}
    return {
        "users": len(people), "roles": roles, "active_7d": active,
        "groups": len(groups), "without_group": sum(1 for u in people if u.get("role") == "student"
                                                     and u["id"] not in in_groups),
        "courses": len(rows), "published": sum(1 for r in rows if r.get("status") == "published"),
        "drafts": sum(1 for r in rows if r.get("status") != "published"),
        "enrollments": sum(r["enrolled"] for r in rows),
        "top_courses": sorted(({"id": r["id"], "title": r["title"], "enrolled": r["enrolled"]} for r in rows),
                              key=lambda r: -r["enrolled"])[:5],
    }


@admin.get("/users")
async def admin_users(role: str | None = Query(None, pattern="^(student|teacher|admin)$"),
                      q: str = Query("", max_length=60)) -> list[dict]:
    store = _store()
    people = await _people()
    gmap = {m: g for g in await _groups() for m in g.get("members", [])}
    rows = await catalog_rows(include_drafts=True)
    credits = {r["id"]: r["credits"] for r in rows}
    enr = {e["id"]: e.get("courses", []) for e in await store.list_docs("enroll")}
    out = []
    for u in people:
        if role and u.get("role") != role:
            continue
        if q and q.casefold() not in (u.get("name", "") + " " + u["id"] + " " + u.get("email", "")).casefold():
            continue
        xp, _ = await store.get_user(u["id"])
        g = gmap.get(u["id"])
        mine = enr.get(u["id"], [])
        out.append({"id": u["id"], "name": u.get("name") or u["id"], "email": u.get("email", ""),
                    "role": u.get("role", "student"), "last_seen": u.get("last_seen"), "xp": xp,
                    "group": {"id": g["id"], "name": g["name"]} if g else None,
                    "courses": len(mine), "credits": sum(credits.get(c, 0) for c in mine)})
    out.sort(key=lambda r: ({"admin": 0, "teacher": 1}.get(r["role"], 2), r["name"].casefold()))
    return out


@admin.get("/groups")
async def list_groups() -> list[dict]:
    people = {u["id"]: u for u in await _people()}
    progs = {p["id"]: p for p in await programs.programs()}
    return [_group_out(g, people, progs) for g in await _groups()]


async def _check_program(pid: str | None, term: int | None) -> None:
    if not pid:
        return
    pr = next((p for p in await programs.programs() if p["id"] == pid), None)
    if not pr:
        raise HTTPException(422, "Образовательная программа не найдена")
    if term and term > int(pr.get("terms") or 12):
        raise HTTPException(422, f"В программе {pr.get('code')} всего {pr.get('terms')} семестров")


@admin.post("/groups", status_code=201)
async def create_group(body: GroupIn) -> dict:
    if any(g["name"].casefold() == body.name.strip().casefold() for g in await _groups()):
        raise HTTPException(409, "Группа с таким названием уже есть")
    await _check_program(body.program, body.term_no)
    g = {"id": "g" + secrets.token_hex(3), "name": body.name.strip(), "semester": body.semester.strip(),
         "credit_limit": body.credit_limit, "teachers": body.teachers, "members": [], "created_at": _now(),
         "program": body.program or None, "term_no": body.term_no}
    await _store().save_doc("groups", g)
    return g


@admin.put("/groups/{gid}")
async def update_group(gid: str, body: GroupPatch) -> dict:
    g = await _group_or_404(gid)
    for k, v in body.model_dump(exclude_none=True).items():
        g[k] = v.strip() if isinstance(v, str) else v
    if body.program is not None:
        g["program"] = body.program.strip() or None
    if body.term_no is not None:
        g["term_no"] = body.term_no or None
    await _check_program(g.get("program"), g.get("term_no"))
    await _store().save_doc("groups", g)
    return g


@admin.delete("/groups/{gid}", status_code=204)
async def delete_group(gid: str) -> None:
    await _group_or_404(gid)
    await _store().delete_doc("groups", gid)


@admin.post("/groups/{gid}/members")
async def add_members(gid: str, body: MembersIn) -> dict:
    """Добавляет студентов в группу. Студент состоит только в одной группе: из прежней он убирается."""
    store = _store()
    g = await _group_or_404(gid)
    ids = [u for u in dict.fromkeys(body.user_ids) if u]
    for other in await _groups():
        if other["id"] != gid and set(ids) & set(other.get("members", [])):
            other["members"] = [m for m in other["members"] if m not in ids]
            await store.save_doc("groups", other)
    g["members"] = list(dict.fromkeys([*g.get("members", []), *ids]))
    await store.save_doc("groups", g)
    return g


@admin.delete("/groups/{gid}/members/{uid}")
async def remove_member(gid: str, uid: str) -> dict:
    g = await _group_or_404(gid)
    g["members"] = [m for m in g.get("members", []) if m != uid]
    await _store().save_doc("groups", g)
    return g


@admin.get("/courses")
async def admin_courses() -> list[dict]:
    return await catalog_rows(include_drafts=True)


@admin.put("/courses/{cid}/open")
async def set_open(cid: str, body: OpenIn) -> dict:
    if cid not in {r["id"] for r in await catalog_rows(include_drafts=True)}:
        raise HTTPException(404, "Курс не найден")
    await _store().save_doc("course_settings", {"id": cid, "open": body.open})
    return {"id": cid, "open": body.open}
