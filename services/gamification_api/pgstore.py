"""Хранилище на PostgreSQL: схемы edu и gam (модель данных infrastructure/gamification-db)
и схема exp (инструменты эксперимента).

Что где лежит:
- edu.person — пользователь (логин из Keycloak, ФИО, почта, кэш роли);
- edu.semester, edu.study_group (+ *_rel) — группы, их преподаватели и студенты;
- edu.course / course_topic / task / task_option / task_accepted_answer — курсы и задачи,
  встроенные курсы (Python, Код-арена) синхронизируются из кода при старте;
- edu.course_enrollment — запись на курсы;
- gam.learner_profile, task_progress, task_rating, learner_profile_badge_type_rel — опыт, θ,
  попытки, сложность задач, значки; gam.answer_event — журнал ответов (данные эксперимента);
- exp.* — согласие, входной и итоговый тест, анкеты.

Опыт и рейтинг меняются одним UPDATE ... SET xp = xp + %s в транзакции, так что параллельные
события не теряют приращения. Пул соединений создаётся на каждый цикл событий (TestClient и
uvicorn живут в разных циклах).
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .catalog import INITIAL_DIFFICULTY
from .store import Change, UserState

APP = "questory"
DDL_DIR = Path(__file__).resolve().parents[2] / "infrastructure" / "gamification-db" / "data-domain"
DDL_FILES = ("edu.sql", "gam.sql", "edu-init-data.sql", "gam-init-data.sql")
EXT_FILE = "app-ext.sql"
# Классификация предметов: накатывается при каждом старте (идемпотентно), в том числе на рабочую базу
CLASS_FILES = ("edu-classification.sql", "edu-classification-init-data.sql")
LEVEL_ID = {"beginner": 1, "intermediate": 2, "advanced": 3}
CYCLE_ID = {"ood": 1, "bd": 2, "pd": 3}
COMP_ID = {"ok": 1, "vk": 2, "kv": 3}
DEGREE_ID = {"bachelor": 1, "master": 2, "doctor": 3}
PSTATE_ID = {"proposed": 1, "approved": 2, "rejected": 3}
_rev = lambda d: {v: k for k, v in d.items()}   # noqa: E731
LEVEL_CODE, CYCLE_CODE, COMP_CODE, DEGREE_CODE, PSTATE_CODE = map(_rev, (LEVEL_ID, CYCLE_ID, COMP_ID, DEGREE_ID, PSTATE_ID))

CONDITION_ID = {"control": 1, "static": 2, "adaptive": 3}
CONDITION_CODE = {v: k for k, v in CONDITION_ID.items()}
BADGE_ID = {"first_blood": 1, "ten_quests": 2, "quest_master": 3, "sniper": 4, "streak_7": 5, "level_5": 6}
BADGE_CODE = {v: k for k, v in BADGE_ID.items()}
TASK_TYPE = {"choice": 1, "short": 2, "output": 3, "arena": 4}
TASK_KIND = {v: k for k, v in TASK_TYPE.items()}
SOURCE_TYPE = {"builtin": 1, "manual": 2, "syllabus": 3}
SOURCE_CODE = {v: k for k, v in SOURCE_TYPE.items()}
STATE = {"draft": 1, "published": 2}
STATE_CODE = {v: k for k, v in STATE.items()}
DEFAULT_SEMESTER = "Текущий семестр"
SEM_COLS = "code, name_ru, date_from, date_to, registration_from, registration_to, change_to"

COURSE_COLS = {"id", "title", "description", "credits", "status", "source", "created_by", "tasks", "open", "lessons"}
TASK_COLS = {"id", "kind", "title", "topic", "question", "code", "answer", "explanation", "difficulty",
             "options", "accept", "arena"}


# Документы классификации предметов (programs.py) → таблицы edu-classification.sql
CLASSIFICATION_KINDS = frozenset({"programs", "categories", "skills", "course_meta", "program_courses"})


def _audit(by: str = APP) -> dict:
    return {"create_by": by, "update_by": by, "create_app": APP, "update_app": APP}


def _strip_tablespaces(sql: str) -> str:
    # В корпоративной среде табличные пространства заводит DBA. В docker и CI их нет.
    return re.sub(r"\s+TABLESPACE\s+tbs_[a-z0-9_]+", "", sql)


def migrate_sql() -> list[str]:
    return [_strip_tablespaces((DDL_DIR / f).read_text(encoding="utf-8")) for f in DDL_FILES]


def _iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat(timespec="seconds")
    return str(v)


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class PostgresStore:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self._pools: dict[int, object] = {}
        self._migrated = False
        self._mig_lock: asyncio.Lock | None = None

    # ---------- соединения и миграция ----------

    async def _pool(self):
        from psycopg_pool import AsyncConnectionPool
        loop = asyncio.get_running_loop()
        key = id(loop)
        pool = self._pools.get(key)
        if pool is None:
            pool = AsyncConnectionPool(self.dsn, min_size=1, max_size=10, open=False,
                                       kwargs={"autocommit": False})
            await pool.open()
            self._pools[key] = pool
        if not self._migrated:
            await self.migrate()
        return pool

    def _conn(self):
        return _ConnCtx(self)

    async def migrate(self) -> None:
        """Создаёт схемы edu, gam, exp, если их ещё нет, и применяет дополнения (идемпотентно)."""
        import psycopg
        if self._migrated:
            return
        async with await psycopg.AsyncConnection.connect(self.dsn, autocommit=True) as c:
            await c.execute("SELECT pg_advisory_lock(7942)")   # два процесса не накатывают DDL одновременно
            try:
                cur = await c.execute("SELECT to_regclass('gam.answer_event') IS NOT NULL")
                exists = (await cur.fetchone())[0]
                if not exists:
                    for sql in migrate_sql():
                        await c.execute(sql)
                await c.execute((DDL_DIR / EXT_FILE).read_text(encoding="utf-8"))
                for f in CLASS_FILES:
                    await c.execute(_strip_tablespaces((DDL_DIR / f).read_text(encoding="utf-8")))
            finally:
                await c.execute("SELECT pg_advisory_unlock(7942)")
        self._migrated = True
        await self._sync_builtin()

    async def close(self) -> None:
        for p in self._pools.values():
            await p.close()
        self._pools.clear()

    # ---------- справочные помощники ----------

    @staticmethod
    async def _person(cur, login: str, name: str | None = None) -> int:
        await cur.execute("SELECT id FROM edu.person WHERE login = %s", (login,))
        row = await cur.fetchone()
        if row:
            return row[0]
        await cur.execute(
            """INSERT INTO edu.person (login, full_name, create_by, update_by, create_app, update_app)
               VALUES (%(l)s, %(n)s, %(by)s, %(by)s, %(app)s, %(app)s)
               ON CONFLICT (login) DO UPDATE SET login = EXCLUDED.login RETURNING id""",
            {"l": login, "n": name or login, "by": APP, "app": APP})
        return (await cur.fetchone())[0]

    async def _profile(self, cur, login: str) -> int:
        pid = await self._person(cur, login)
        await cur.execute(
            """INSERT INTO gam.learner_profile (person_id, experiment_condition_type_id,
                   create_by, update_by, create_app, update_app)
               VALUES (%s, 3, %s, %s, %s, %s)
               ON CONFLICT (person_id) DO UPDATE SET person_id = EXCLUDED.person_id RETURNING id""",
            (pid, APP, APP, APP, APP))
        return (await cur.fetchone())[0]

    @staticmethod
    async def _task(cur, code: str) -> int:
        await cur.execute("SELECT id FROM edu.task WHERE task_code = %s", (code,))
        row = await cur.fetchone()
        if row is None:
            raise KeyError(f"Задача {code} не найдена в edu.task")
        return row[0]

    async def _semester(self, cur, name: str) -> int:
        name = (name or "").strip() or DEFAULT_SEMESTER
        await cur.execute("SELECT id FROM edu.semester WHERE name_ru = %s", (name,))
        row = await cur.fetchone()
        if row:
            return row[0]
        code = "s-" + re.sub(r"[^\w]+", "-", name.casefold()).strip("-")[:40]
        await cur.execute(
            """INSERT INTO edu.semester (code, name_ru, name_kz, date_from, create_by, update_by, create_app, update_app)
               VALUES (%s, %s, %s, CURRENT_DATE, %s, %s, %s, %s)
               ON CONFLICT (code) DO UPDATE SET code = EXCLUDED.code RETURNING id""",
            (code, name, name, APP, APP, APP, APP))
        return (await cur.fetchone())[0]

    # ---------- встроенные курсы: строки edu.course / edu.task для внешних ключей ----------

    async def _sync_builtin(self) -> None:
        from . import arena, catalog, courses
        by_course: dict[str, list] = {catalog.BUILTIN_COURSE: [], arena.COURSE: []}
        for t in catalog.CATALOG.values():
            if t.course in (catalog.BUILTIN_COURSE, arena.COURSE):
                by_course.setdefault(t.course, []).append(t)
        infos = {catalog.BUILTIN_COURSE: courses.BUILTIN, arena.COURSE: arena.COURSE_INFO}
        async with self._conn() as cur:
            for cid, tasks in by_course.items():
                info = infos[cid]
                course = {"id": cid, "title": info["title"], "description": info.get("description", ""),
                          "credits": info.get("credits", 5), "status": "published", "source": "builtin",
                          "created_by": "", "tasks": [
                              {"id": t.id, "kind": t.kind, "title": t.title, "topic": t.topic, "question": t.question,
                               "code": t.code, "answer": t.answer, "explanation": t.explanation,
                               "difficulty": t.difficulty, "options": list(t.options), "accept": list(t.accept)}
                              for t in tasks]}
                await self._write_course(cur, course, keep_open=True)

    # ---------- игровое состояние ----------

    async def get_user(self, user_id):
        async with self._conn() as cur:
            await cur.execute("""SELECT lp.xp, lp.theta FROM gam.learner_profile lp
                                 JOIN edu.person p ON p.id = lp.person_id WHERE p.login = %s""", (user_id,))
            row = await cur.fetchone()
        return (int(row[0]), float(row[1])) if row else (0, 0.0)

    async def _state(self, cur, user_id) -> UserState:
        await cur.execute(
            """SELECT lp.id, lp.xp, lp.theta, lp.first_try_count, lp.streak_days, lp.last_active_date,
                      lp.experiment_condition_type_id, lp.is_condition_fixed
               FROM gam.learner_profile lp JOIN edu.person p ON p.id = lp.person_id WHERE p.login = %s""",
            (user_id,))
        row = await cur.fetchone()
        if not row:
            return UserState()
        lpid, xp, theta, ft, streak, last, cond, fixed = row
        s = UserState(xp=int(xp), theta=float(theta), first_try=int(ft), streak=int(streak),
                      last_day=last.isoformat() if last else None,
                      condition=CONDITION_CODE[cond] if fixed else None)
        await cur.execute("""SELECT t.task_code, tp.try_count, tp.is_solved, tp.is_revealed FROM gam.task_progress tp
                             JOIN edu.task t ON t.id = tp.task_id WHERE tp.learner_profile_id = %s""", (lpid,))
        for code, tries, solved, revealed in await cur.fetchall():
            if solved:
                s.solved.add(code)
            elif revealed:
                s.revealed.add(code)
            elif tries:
                s.tries[code] = int(tries)
            if solved and revealed:
                s.revealed.add(code)
        await cur.execute("""SELECT badge_type_id FROM gam.learner_profile_badge_type_rel
                             WHERE learner_profile_id = %s AND is_active""", (lpid,))
        s.badges = {BADGE_CODE[b] for (b,) in await cur.fetchall() if b in BADGE_CODE}
        return s

    async def get_state(self, user_id):
        async with self._conn() as cur:
            return await self._state(cur, user_id)

    async def snapshot(self, user_id, task_id=None):
        async with self._conn() as cur:
            state = await self._state(cur, user_id)
        return state, await self.all_tasks()

    async def apply(self, user_id, ch: Change):
        async with self._conn() as cur:
            lpid = await self._profile(cur, user_id)
            sets = ["xp = xp + %(xp)s", "theta = theta + %(th)s", "first_try_count = first_try_count + %(ft)s",
                    "update_at = now()"]
            args = {"xp": ch.xp_delta, "th": ch.theta_delta, "ft": int(ch.first_try), "id": lpid}
            if ch.streak is not None:
                sets += ["streak_days = %(st)s", "last_active_date = %(ld)s"]
                args |= {"st": ch.streak, "ld": date.fromisoformat(ch.last_day) if ch.last_day else None}
            await cur.execute(f"UPDATE gam.learner_profile SET {', '.join(sets)} WHERE id = %(id)s RETURNING xp, theta",
                              args)
            xp, theta = await cur.fetchone()
            d_after = None
            if ch.task_id:
                tid = await self._task(cur, ch.task_id)
                await cur.execute(
                    """INSERT INTO gam.task_rating (task_id, difficulty, answer_count, create_by, update_by, create_app, update_app)
                       VALUES (%(t)s, %(d0)s + %(dd)s, 1, %(by)s, %(by)s, %(app)s, %(app)s)
                       ON CONFLICT (task_id) DO UPDATE SET difficulty = gam.task_rating.difficulty + %(dd)s,
                           answer_count = gam.task_rating.answer_count + 1, update_at = now()
                       RETURNING difficulty""",
                    {"t": tid, "d0": INITIAL_DIFFICULTY.get(ch.task_id, 0.0), "dd": ch.d_delta, "by": APP, "app": APP})
                d_after = float((await cur.fetchone())[0])
            for code, solved in ((ch.solved_task, True), (ch.revealed_task, False)):
                if not code:
                    continue
                tid = await self._task(cur, code)
                await cur.execute(
                    f"""INSERT INTO gam.task_progress (learner_profile_id, task_id, try_count, is_solved, is_revealed,
                            solved_at, create_by, update_by, create_app, update_app)
                        VALUES (%(lp)s, %(t)s, 0, %(s)s, %(r)s, CASE WHEN %(s)s THEN now() END, %(by)s, %(by)s, %(app)s, %(app)s)
                        ON CONFLICT (learner_profile_id, task_id) DO UPDATE SET try_count = 0, update_at = now(),
                            {"is_solved = true, solved_at = now()" if solved else "is_revealed = true"}""",
                    {"lp": lpid, "t": tid, "s": solved, "r": not solved, "by": APP, "app": APP})
            for b in ch.new_badges:
                if b in BADGE_ID:
                    await cur.execute(
                        """INSERT INTO gam.learner_profile_badge_type_rel (learner_profile_id, badge_type_id,
                               create_by, update_by, create_app, update_app)
                           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                        (lpid, BADGE_ID[b], APP, APP, APP, APP))
            if ch.entry:
                e = ch.entry
                tid = await self._task(cur, e["task_id"])
                if d_after is None:
                    d_after = float(INITIAL_DIFFICULTY.get(e["task_id"], 0.0))
                await cur.execute(
                    """INSERT INTO gam.answer_event (learner_profile_id, task_id, answer, is_correct, xp_gain, theta_after,
                           difficulty_after, try_number, p_success, source_code, experiment_condition_type_id,
                           is_revealed, create_at, create_by, update_by, create_app, update_app)
                       VALUES (%(lp)s, %(t)s, %(ans)s, %(ok)s, %(xp)s, %(th)s, %(d)s, %(n)s, %(p)s, %(src)s, %(c)s,
                               %(rev)s, %(ts)s, %(by)s, %(by)s, %(app)s, %(app)s)""",
                    {"lp": lpid, "t": tid, "ans": e.get("answer", ""), "ok": bool(e["solved"]), "xp": int(e["xp"]),
                     "th": e["theta"], "d": d_after, "n": min(int(e["attempts"]), 32767), "p": e.get("p"),
                     "src": e.get("source", "event"), "c": CONDITION_ID.get(e.get("cond")),
                     "rev": bool(ch.revealed_task), "ts": _ts(e["ts"]) or datetime.now(timezone.utc),
                     "by": user_id, "app": APP})
        return int(xp), float(theta)

    async def set_tries(self, user_id, task_id, n):
        async with self._conn() as cur:
            lpid = await self._profile(cur, user_id)
            tid = await self._task(cur, task_id)
            await cur.execute(
                """INSERT INTO gam.task_progress (learner_profile_id, task_id, try_count, create_by, update_by, create_app, update_app)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (learner_profile_id, task_id) DO UPDATE SET try_count = EXCLUDED.try_count, update_at = now()""",
                (lpid, tid, n, APP, APP, APP, APP))

    async def get_task(self, task_id):
        async with self._conn() as cur:
            await cur.execute("""SELECT r.difficulty FROM gam.task_rating r JOIN edu.task t ON t.id = r.task_id
                                 WHERE t.task_code = %s""", (task_id,))
            row = await cur.fetchone()
        return float(row[0]) if row else INITIAL_DIFFICULTY.get(task_id, 0.0)

    async def all_tasks(self):
        async with self._conn() as cur:
            await cur.execute("""SELECT t.task_code, r.difficulty FROM gam.task_rating r JOIN edu.task t ON t.id = r.task_id""")
            stored = {code: float(d) for code, d in await cur.fetchall()}
        return {tid: stored.get(tid, d) for tid, d in INITIAL_DIFFICULTY.items()}

    _BOARD = """FROM gam.learner_profile lp JOIN edu.person p ON p.id = lp.person_id
                WHERE (%(c)s::smallint IS NULL OR (lp.is_condition_fixed AND lp.experiment_condition_type_id = %(c)s))"""

    async def top(self, n, offset=0, condition=None):
        if n <= 0:
            return []
        async with self._conn() as cur:
            await cur.execute(f"SELECT p.login, lp.xp {self._BOARD} ORDER BY lp.xp DESC, p.login LIMIT %(n)s OFFSET %(o)s",
                              {"c": CONDITION_ID.get(condition), "n": n, "o": offset})
            return [(u, int(x)) for u, x in await cur.fetchall()]

    async def users_total(self, condition=None):
        async with self._conn() as cur:
            await cur.execute(f"SELECT count(*) {self._BOARD}", {"c": CONDITION_ID.get(condition)})
            return (await cur.fetchone())[0]

    async def rank(self, user_id, condition=None):
        async with self._conn() as cur:
            await cur.execute(
                f"""SELECT r FROM (SELECT p.login, row_number() OVER (ORDER BY lp.xp DESC, p.login) AS r {self._BOARD}) x
                    WHERE login = %(u)s""", {"c": CONDITION_ID.get(condition), "u": user_id})
            row = await cur.fetchone()
        return row[0] if row else None

    async def get_condition(self, user_id):
        async with self._conn() as cur:
            await cur.execute("""SELECT lp.experiment_condition_type_id, lp.is_condition_fixed FROM gam.learner_profile lp
                                 JOIN edu.person p ON p.id = lp.person_id WHERE p.login = %s""", (user_id,))
            row = await cur.fetchone()
        return CONDITION_CODE[row[0]] if row and row[1] else None

    async def set_condition(self, user_id, condition):
        async with self._conn() as cur:
            lpid = await self._profile(cur, user_id)
            await cur.execute("""UPDATE gam.learner_profile SET experiment_condition_type_id = %s,
                                     is_condition_fixed = true, update_at = now() WHERE id = %s""",
                              (CONDITION_ID[condition], lpid))

    async def history(self, user_id, offset, limit):
        async with self._conn() as cur:
            await cur.execute(
                """SELECT count(*) FROM gam.answer_event e JOIN gam.learner_profile lp ON lp.id = e.learner_profile_id
                   JOIN edu.person p ON p.id = lp.person_id WHERE p.login = %s""", (user_id,))
            total = (await cur.fetchone())[0]
            await cur.execute(
                """SELECT e.create_at, t.task_code, t.name_ru, e.is_correct, e.try_number, e.xp_gain, e.theta_after,
                          e.p_success, e.experiment_condition_type_id, e.source_code, c.code
                   FROM gam.answer_event e JOIN gam.learner_profile lp ON lp.id = e.learner_profile_id
                   JOIN edu.person p ON p.id = lp.person_id JOIN edu.task t ON t.id = e.task_id
                   JOIN edu.course_topic ct ON ct.id = t.course_topic_id JOIN edu.course c ON c.id = ct.course_id
                   WHERE p.login = %s ORDER BY e.create_at DESC, e.id DESC LIMIT %s OFFSET %s""",
                (user_id, limit, offset))
            rows = await cur.fetchall()
        return total, [{"ts": _iso(ts), "task_id": code, "title": title, "solved": ok, "attempts": n, "xp": xp,
                        "theta": float(th), "p": float(p) if p is not None else None,
                        "cond": CONDITION_CODE.get(c), "source": src, "course": course}
                       for ts, code, title, ok, n, xp, th, p, c, src, course in rows]

    # ---------- курсы ----------

    async def _write_course(self, cur, c: dict, keep_open: bool = False) -> None:
        author = await self._person(cur, c.get("created_by") or "system", c.get("teacher") or None)
        extra = {k: v for k, v in c.items() if k not in COURSE_COLS}
        args = {"code": c["id"], "name": c.get("title") or c["id"], "desc": (c.get("description") or "")[:2048],
                "cr": int(c.get("credits") or 5), "st": STATE.get(c.get("status"), 1),
                "src": SOURCE_TYPE.get(c.get("source"), 2), "pid": author,
                "extra": json.dumps(extra, ensure_ascii=False), "by": c.get("created_by") or APP, "app": APP}
        await cur.execute(
            """INSERT INTO edu.course (code, name_ru, desc_ru, credits, course_state_id, course_source_type_id, person_id,
                   extra_data, create_by, update_by, create_app, update_app)
               VALUES (%(code)s, %(name)s, %(desc)s, %(cr)s, %(st)s, %(src)s, %(pid)s, %(extra)s, %(by)s, %(by)s, %(app)s, %(app)s)
               ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, desc_ru = EXCLUDED.desc_ru,
                   credits = EXCLUDED.credits, course_state_id = EXCLUDED.course_state_id,
                   course_source_type_id = EXCLUDED.course_source_type_id, person_id = EXCLUDED.person_id,
                   extra_data = EXCLUDED.extra_data, is_active = true, update_at = now(), update_by = EXCLUDED.update_by
               RETURNING id""", args)
        course_id = (await cur.fetchone())[0]
        topics: dict[str, int] = {}
        lessons = {x["topic"]: x for x in c.get("lessons", [])}
        names = list(dict.fromkeys([(t.get("topic") or "").strip() or "Общее" for t in c.get("tasks", [])]
                                   + list(lessons)))
        for i, name in enumerate(names):
            les = lessons.get(name) or {}
            await cur.execute(
                """INSERT INTO edu.course_topic (course_id, name_ru, sort_order, theory_title, theory_body,
                       create_by, update_by, create_app, update_app)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (course_id, name_ru) DO UPDATE SET sort_order = EXCLUDED.sort_order, is_active = true,
                       theory_title = EXCLUDED.theory_title, theory_body = EXCLUDED.theory_body
                   RETURNING id""", (course_id, name[:255], i, les.get("title"), les.get("body"), APP, APP, APP, APP))
            topics[name] = (await cur.fetchone())[0]
        await cur.execute("""UPDATE edu.course_topic SET is_active = false WHERE course_id = %s AND NOT (name_ru = ANY(%s))""",
                          (course_id, names))
        keep = []
        for i, t in enumerate(c.get("tasks", [])):
            keep.append(t["id"])
            extra_t = {k: v for k, v in t.items() if k not in TASK_COLS}
            if not (t.get("topic") or "").strip():
                extra_t["topic"] = t.get("topic") or ""   # пустая тема хранится как «Общее», читается обратно как была
            ta = {"topic": topics[(t.get("topic") or "").strip() or "Общее"], "type": TASK_TYPE.get(t.get("kind"), 3),
                  "name": (t.get("title") or t["id"])[:255], "q": t.get("question") or "", "code": t.get("code") or None,
                  "ans": (t.get("answer") or "")[:500] or None, "expl": t.get("explanation") or None,
                  "d": max(-3.0, min(3.0, float(t.get("difficulty") or 0.0))), "i": i, "tc": t["id"],
                  "extra": json.dumps(extra_t, ensure_ascii=False), "by": APP, "app": APP,
                  "arena": json.dumps(t["arena"], ensure_ascii=False) if t.get("arena") else None}
            await cur.execute(
                """INSERT INTO edu.task (task_code, course_topic_id, task_type_id, name_ru, question, code, answer, explanation,
                       arena_config, difficulty, sort_order, extra_data, create_by, update_by, create_app, update_app)
                   VALUES (%(tc)s, %(topic)s, %(type)s, %(name)s, %(q)s, %(code)s, %(ans)s, %(expl)s, %(arena)s, %(d)s, %(i)s,
                           %(extra)s, %(by)s, %(by)s, %(app)s, %(app)s)
                   ON CONFLICT (task_code) DO UPDATE SET course_topic_id = EXCLUDED.course_topic_id,
                       task_type_id = EXCLUDED.task_type_id, name_ru = EXCLUDED.name_ru, question = EXCLUDED.question,
                       code = EXCLUDED.code, answer = EXCLUDED.answer, explanation = EXCLUDED.explanation,
                       arena_config = EXCLUDED.arena_config, difficulty = EXCLUDED.difficulty,
                       sort_order = EXCLUDED.sort_order, extra_data = EXCLUDED.extra_data, is_active = true,
                       update_at = now()
                   RETURNING id""", ta)
            task_id = (await cur.fetchone())[0]
            await cur.execute("DELETE FROM edu.task_option WHERE task_id = %s", (task_id,))
            for j, opt in enumerate(dict.fromkeys(t.get("options") or [])):
                await cur.execute(
                    """INSERT INTO edu.task_option (task_id, option_text, is_correct, sort_order, create_by, update_by,
                           create_app, update_app) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (task_id, str(opt)[:500], opt == t.get("answer"), j, APP, APP, APP, APP))
            await cur.execute("DELETE FROM edu.task_accepted_answer WHERE task_id = %s", (task_id,))
            for a in dict.fromkeys(t.get("accept") or []):
                await cur.execute(
                    """INSERT INTO edu.task_accepted_answer (task_id, answer_text, create_by, update_by, create_app, update_app)
                       VALUES (%s, %s, %s, %s, %s, %s)""", (task_id, str(a)[:500], APP, APP, APP, APP))
        await cur.execute(
            """UPDATE edu.task SET is_active = false WHERE course_topic_id IN
                   (SELECT id FROM edu.course_topic WHERE course_id = %s) AND NOT (task_code = ANY(%s))""", (course_id, keep))

    async def save_course(self, course):
        async with self._conn() as cur:
            await self._write_course(cur, course)

    async def delete_course(self, course_id):
        # Строки остаются: на задачи ссылается журнал ответов. Курс просто перестаёт быть активным.
        async with self._conn() as cur:
            await cur.execute("UPDATE edu.course SET is_active = false, update_at = now() WHERE code = %s", (course_id,))

    async def list_courses(self):
        async with self._conn() as cur:
            await cur.execute(
                """SELECT c.id, c.code, c.name_ru, c.desc_ru, c.credits, c.course_state_id, c.course_source_type_id,
                          p.login, c.extra_data
                   FROM edu.course c JOIN edu.person p ON p.id = c.person_id
                   WHERE c.is_active AND c.course_source_type_id <> 1 ORDER BY c.id""")
            courses = await cur.fetchall()
            out = []
            for cid, code, name, desc, credits, st, src, author, extra in courses:
                await cur.execute(
                    """SELECT t.id, t.task_code, t.task_type_id, t.name_ru, ct.name_ru, t.question, t.code, t.answer,
                              t.explanation, t.difficulty, t.extra_data, t.arena_config
                       FROM edu.task t JOIN edu.course_topic ct ON ct.id = t.course_topic_id
                       WHERE ct.course_id = %s AND t.is_active ORDER BY t.sort_order, t.id""", (cid,))
                tasks = []
                for tid, tcode, ttype, tname, topic, q, snippet, ans, expl, d, textra, arena in await cur.fetchall():
                    await cur.execute("SELECT option_text FROM edu.task_option WHERE task_id = %s ORDER BY sort_order", (tid,))
                    opts = [o for (o,) in await cur.fetchall()]
                    await cur.execute("SELECT answer_text FROM edu.task_accepted_answer WHERE task_id = %s ORDER BY id", (tid,))
                    acc = [a for (a,) in await cur.fetchall()]
                    td = {"id": tcode, "kind": TASK_KIND.get(ttype, "output"), "title": tname,
                          "topic": topic,
                          "question": q, "code": snippet or "", "options": opts, "answer": ans or "", "accept": acc,
                          "explanation": expl or "", "difficulty": float(d)}
                    if arena:
                        td["arena"] = arena
                    tasks.append(td | (textra or {}))
                await cur.execute("""SELECT name_ru, theory_title, theory_body FROM edu.course_topic
                                     WHERE course_id = %s AND is_active AND theory_body IS NOT NULL ORDER BY sort_order""", (cid,))
                lessons = [{"topic": n, "title": t or n, "body": b} for n, t, b in await cur.fetchall()]
                c = {"id": code, "title": name, "description": desc or "", "credits": credits,
                     "status": STATE_CODE.get(st, "draft"), "source": SOURCE_CODE.get(src, "manual"),
                     "created_by": "" if author == "system" else author, "tasks": tasks}
                if lessons:
                    c["lessons"] = lessons
                out.append(c | {k: v for k, v in (extra or {}).items() if k != "lessons"})
        return out

    # ---------- документы платформы: люди, группы, запись, настройки курсов ----------

    async def list_docs(self, kind):
        if kind in CLASSIFICATION_KINDS:
            async with self._conn() as cur:
                return await self._cls_list(cur, kind)
        async with self._conn() as cur:
            if kind == "people":
                await cur.execute("""SELECT login, full_name, email, role_cache, create_at, last_login_at FROM edu.person
                                     WHERE is_active AND login <> 'system' AND role_cache IS NOT NULL ORDER BY login""")
                return [self._person_doc(*r) for r in await cur.fetchall()]
            if kind == "groups":
                await cur.execute("SELECT code FROM edu.study_group WHERE is_active ORDER BY name_ru")
                return [await self._group_doc(cur, code) for (code,) in await cur.fetchall()]
            if kind == "enroll":
                await cur.execute("""SELECT DISTINCT p.login FROM edu.course_enrollment e JOIN edu.person p ON p.id = e.person_id""")
                return [await self._enroll_doc(cur, login) for (login,) in await cur.fetchall()]
            if kind == "semesters":
                await cur.execute(f"""SELECT {SEM_COLS} FROM edu.semester WHERE is_active AND name_ru <> %s ORDER BY date_from""",
                                  (DEFAULT_SEMESTER,))
                return [self._sem_doc(*r) for r in await cur.fetchall()]
            if kind == "course_settings":
                await cur.execute("SELECT code, is_open FROM edu.course WHERE is_active AND code IS NOT NULL")
                return [{"id": code, "open": op} for code, op in await cur.fetchall()]
        raise KeyError(f"Неизвестный вид документа: {kind}")

    async def get_doc(self, kind, doc_id):
        if kind in CLASSIFICATION_KINDS:
            async with self._conn() as cur:
                return next((d for d in await self._cls_list(cur, kind, doc_id) if d["id"] == doc_id), None)
        async with self._conn() as cur:
            if kind == "people":
                await cur.execute("""SELECT login, full_name, email, role_cache, create_at, last_login_at FROM edu.person
                                     WHERE login = %s AND role_cache IS NOT NULL""", (doc_id,))
                row = await cur.fetchone()
                return self._person_doc(*row) if row else None
            if kind == "groups":
                return await self._group_doc(cur, doc_id)
            if kind == "enroll":
                d = await self._enroll_doc(cur, doc_id)
                return d if d["courses"] or d.get("_any") else None
            if kind == "semesters":
                await cur.execute(f"SELECT {SEM_COLS} FROM edu.semester WHERE code = %s AND is_active", (doc_id,))
                row = await cur.fetchone()
                return self._sem_doc(*row) if row else None
            if kind == "course_settings":
                await cur.execute("SELECT code, is_open FROM edu.course WHERE code = %s", (doc_id,))
                row = await cur.fetchone()
                return {"id": row[0], "open": row[1]} if row else None
        raise KeyError(f"Неизвестный вид документа: {kind}")

    @staticmethod
    def _person_doc(login, name, email, role, created, seen) -> dict:
        d = {"id": login, "name": name, "role": role or "student", "created_at": _iso(created)}
        if email:
            d["email"] = email
        if seen:
            d["last_seen"] = _iso(seen)
        return d

    @staticmethod
    def _sem_doc(code, name, starts, ends, rf, rt, ct) -> dict:
        iso = lambda d: d.isoformat() if d else None   # noqa: E731
        # date_from обязателен в edu.semester: у семестра, созданного по названию группы, сроки не заданы
        return {"id": code, "name": name, "starts": iso(starts) if rt else None, "ends": iso(ends),
                "reg_from": iso(rf), "reg_to": iso(rt), "change_to": iso(ct)}

    async def _group_doc(self, cur, code) -> dict | None:
        await cur.execute("""SELECT g.id, g.name_ru, g.credit_limit, g.create_at, s.name_ru, sp.code, g.study_term_no
                             FROM edu.study_group g LEFT JOIN edu.semester s ON s.id = g.semester_id
                             LEFT JOIN edu.study_program sp ON sp.id = g.study_program_id AND sp.is_active
                             WHERE g.code = %s AND g.is_active""", (code,))
        row = await cur.fetchone()
        if not row:
            return None
        gid, name, limit, created, sem, prog, term = row
        await cur.execute("""SELECT p.login FROM edu.study_group_teacher_rel r JOIN edu.person p ON p.id = r.person_id
                             WHERE r.study_group_id = %s AND r.is_active ORDER BY r.id""", (gid,))
        teachers = [x for (x,) in await cur.fetchall()]
        await cur.execute("""SELECT p.login FROM edu.study_group_student_rel r JOIN edu.person p ON p.id = r.person_id
                             WHERE r.study_group_id = %s AND r.is_active ORDER BY r.update_at, r.id""", (gid,))
        members = [x for (x,) in await cur.fetchall()]
        return {"id": code, "name": name, "semester": "" if sem == DEFAULT_SEMESTER else (sem or ""),
                "credit_limit": limit, "teachers": teachers, "members": members, "created_at": _iso(created),
                "program": prog, "term_no": term}

    async def _enroll_doc(self, cur, login) -> dict:
        await cur.execute("""SELECT c.code, e.update_at, s.name_ru FROM edu.course_enrollment e
                             JOIN edu.person p ON p.id = e.person_id JOIN edu.course c ON c.id = e.course_id
                             JOIN edu.semester s ON s.id = e.semester_id WHERE p.login = %s AND e.is_active
                             ORDER BY e.update_at, e.id""", (login,))
        full = await cur.fetchall()
        rows = [(c, u) for c, u, _ in full]
        terms = {c: n for c, _, n in full if n != DEFAULT_SEMESTER}
        await cur.execute("""SELECT count(*) FROM edu.course_enrollment e JOIN edu.person p ON p.id = e.person_id
                             WHERE p.login = %s""", (login,))
        any_rows = (await cur.fetchone())[0] > 0
        return {"id": login, "courses": [c for c, _ in rows], "terms": terms,
                "updated_at": _iso(max((u for _, u in rows), default=None)), "_any": any_rows} if any_rows else {"id": login, "courses": []}

    async def save_doc(self, kind, doc):
        if kind in CLASSIFICATION_KINDS:
            async with self._conn() as cur:
                await self._cls_save(cur, kind, doc)
            return
        async with self._conn() as cur:
            if kind == "people":
                pid = await self._person(cur, doc["id"], doc.get("name"))
                await cur.execute(
                    """UPDATE edu.person SET full_name = %s, email = COALESCE(%s, email), role_cache = %s,
                           last_login_at = COALESCE(%s, last_login_at), update_at = now() WHERE id = %s""",
                    (doc.get("name") or doc["id"], doc.get("email"), doc.get("role") or "student",
                     _ts(doc.get("last_seen")), pid))
                return
            if kind == "groups":
                await self._save_group(cur, doc)
                return
            if kind == "enroll":
                await self._save_enroll(cur, doc)
                return
            if kind == "semesters":
                await cur.execute(
                    """INSERT INTO edu.semester (code, name_ru, name_kz, date_from, date_to, registration_from,
                           registration_to, change_to, create_by, update_by, create_app, update_app)
                       VALUES (%(c)s, %(n)s, %(n)s, COALESCE(%(st)s, %(rf)s, CURRENT_DATE), %(en)s, %(rf)s, %(rt)s, %(ct)s,
                               %(app)s, %(app)s, %(app)s, %(app)s)
                       ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, name_kz = EXCLUDED.name_kz,
                           date_from = EXCLUDED.date_from, date_to = EXCLUDED.date_to,
                           registration_from = EXCLUDED.registration_from, registration_to = EXCLUDED.registration_to,
                           change_to = EXCLUDED.change_to, is_active = true, update_at = now()""",
                    {"c": doc["id"], "n": doc["name"], "st": doc.get("starts"), "en": doc.get("ends"),
                     "rf": doc.get("reg_from"), "rt": doc.get("reg_to"), "ct": doc.get("change_to"), "app": APP})
                return
            if kind == "course_settings":
                await cur.execute("UPDATE edu.course SET is_open = %s, update_at = now() WHERE code = %s",
                                  (bool(doc.get("open", True)), doc["id"]))
                return
        raise KeyError(f"Неизвестный вид документа: {kind}")

    async def _save_group(self, cur, g: dict) -> None:
        sem = await self._semester(cur, g.get("semester") or "")
        await cur.execute(
            """INSERT INTO edu.study_group (code, name_ru, name_kz, credit_limit, semester_id, study_program_id,
                   study_term_no, create_at, create_by, update_by, create_app, update_app)
               VALUES (%(c)s, %(n)s, %(n)s, %(l)s, %(s)s,
                       (SELECT id FROM edu.study_program WHERE code = %(p)s AND is_active), %(t)s,
                       COALESCE(%(at)s, now()), %(by)s, %(by)s, %(app)s, %(app)s)
               ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, name_kz = EXCLUDED.name_kz,
                   credit_limit = EXCLUDED.credit_limit, semester_id = EXCLUDED.semester_id,
                   study_program_id = EXCLUDED.study_program_id, study_term_no = EXCLUDED.study_term_no,
                   is_active = true, update_at = now()
               RETURNING id""",
            {"c": g["id"], "n": g["name"], "l": int(g.get("credit_limit") or 30), "s": sem,
             "p": g.get("program"), "t": g.get("term_no"),
             "at": _ts(g.get("created_at")), "by": APP, "app": APP})
        gid = (await cur.fetchone())[0]
        for table, people in (("study_group_teacher_rel", g.get("teachers", [])),
                              ("study_group_student_rel", g.get("members", []))):
            ids = [await self._person(cur, u) for u in dict.fromkeys(people)]
            await cur.execute(f"""UPDATE edu.{table} SET is_active = false, update_at = now()
                                  WHERE study_group_id = %s AND is_active AND NOT (person_id = ANY(%s))""", (gid, ids))
            for pid in ids:
                if table == "study_group_student_rel":
                    # студент состоит только в одной группе (частичный UQ по person_id WHERE is_active)
                    await cur.execute("""UPDATE edu.study_group_student_rel SET is_active = false, update_at = now()
                                         WHERE person_id = %s AND study_group_id <> %s AND is_active""", (pid, gid))
                await cur.execute(
                    f"""INSERT INTO edu.{table} (study_group_id, person_id, create_by, update_by, create_app, update_app)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (study_group_id, person_id) DO UPDATE SET
                            update_at = CASE WHEN edu.{table}.is_active THEN edu.{table}.update_at ELSE now() END,
                            is_active = true""",
                    (gid, pid, APP, APP, APP, APP))

    async def _save_enroll(self, cur, doc: dict) -> None:
        pid = await self._person(cur, doc["id"])
        await cur.execute("""SELECT g.semester_id FROM edu.study_group_student_rel r JOIN edu.study_group g ON g.id = r.study_group_id
                             WHERE r.person_id = %s AND r.is_active""", (pid,))
        row = await cur.fetchone()
        sem = row[0] if row and row[0] else await self._semester(cur, "")
        codes = list(dict.fromkeys(doc.get("courses", [])))
        terms = doc.get("terms") or {}
        await cur.execute("SELECT id, code, credits FROM edu.course WHERE code = ANY(%s)", (codes,))
        found = {code: (cid, cr) for cid, code, cr in await cur.fetchall()}
        ids = [found[c][0] for c in codes if c in found]
        await cur.execute("""UPDATE edu.course_enrollment SET is_active = false, update_at = now()
                             WHERE person_id = %s AND is_active AND NOT (course_id = ANY(%s))""", (pid, ids))
        for code in codes:
            if code not in found:
                continue
            cid, cr = found[code]
            await cur.execute(
                """INSERT INTO edu.course_enrollment (person_id, course_id, semester_id, credits, create_by, update_by,
                       create_app, update_app) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (person_id, course_id) DO UPDATE SET
                       update_at = CASE WHEN edu.course_enrollment.is_active THEN edu.course_enrollment.update_at ELSE now() END,
                       semester_id = CASE WHEN edu.course_enrollment.is_active THEN edu.course_enrollment.semester_id
                                          ELSE EXCLUDED.semester_id END,
                       is_active = true""",
                (pid, cid, await self._semester(cur, terms[code]) if terms.get(code) else sem, cr,
                 doc["id"], doc["id"], APP, APP))

    async def delete_doc(self, kind, doc_id):
        if kind in CLASSIFICATION_KINDS:
            async with self._conn() as cur:
                await self._cls_delete(cur, kind, doc_id)
            return
        async with self._conn() as cur:
            if kind == "groups":
                await cur.execute("SELECT id FROM edu.study_group WHERE code = %s", (doc_id,))
                row = await cur.fetchone()
                if row:
                    await cur.execute("UPDATE edu.study_group_student_rel SET is_active = false WHERE study_group_id = %s", row)
                    await cur.execute("UPDATE edu.study_group_teacher_rel SET is_active = false WHERE study_group_id = %s", row)
                    # код и название освобождаются: можно снова создать группу с тем же именем
                    await cur.execute("""UPDATE edu.study_group SET is_active = false, code = code || '~' || id,
                                             name_ru = name_ru || '~' || id, name_kz = name_kz || '~' || id,
                                             update_at = now() WHERE id = %s""", row)
                return
            if kind == "enroll":
                await self._save_enroll(cur, {"id": doc_id, "courses": []})
                return
            if kind == "people":
                await cur.execute("UPDATE edu.person SET role_cache = NULL WHERE login = %s", (doc_id,))
                return
            if kind == "course_settings":
                await cur.execute("UPDATE edu.course SET is_open = true WHERE code = %s", (doc_id,))
                return
        raise KeyError(f"Неизвестный вид документа: {kind}")

    # ---------- эксперимент ----------

    # ---------- классификация предметов (edu-classification.sql) ----------

    async def _cls_list(self, cur, kind, one: str | None = None) -> list[dict]:
        if kind == "programs":
            await cur.execute("""SELECT code, name_ru, degree_type_id, desc_ru, total_credits, term_count, create_at
                                 FROM edu.study_program WHERE is_active AND (%s::text IS NULL OR code = %s)""", (one, one))
            return [{"id": c, "code": c, "name": n, "degree": DEGREE_CODE.get(d, "bachelor"), "description": ds or "",
                     "total_credits": tc, "terms": tt, "created_at": _iso(at)} for c, n, d, ds, tc, tt, at in await cur.fetchall()]
        if kind == "categories":
            await cur.execute("""SELECT code, name_ru, icon_code, color_code, sort_order FROM edu.course_category
                                 WHERE is_active AND (%s::text IS NULL OR code = %s)""", (one, one))
            return [{"id": c, "name": n, "icon": i, "color": col, "sort": so} for c, n, i, col, so in await cur.fetchall()]
        if kind == "skills":
            await cur.execute("SELECT code, name_ru FROM edu.skill WHERE is_active AND (%s::text IS NULL OR code = %s)",
                              (one, one))
            return [{"id": c, "name": n} for c, n in await cur.fetchall()]
        if kind == "course_meta":
            await cur.execute("""SELECT c.code, cc.code, c.course_level_type_id,
                                   COALESCE((SELECT array_agg(s.code ORDER BY r.id) FROM edu.course_skill_rel r
                                             JOIN edu.skill s ON s.id = r.skill_id AND s.is_active
                                             WHERE r.course_id = c.id AND r.is_active), '{}'),
                                   COALESCE((SELECT json_agg(json_build_object('course', p.code, 'strict', r.is_strict) ORDER BY r.id)
                                             FROM edu.course_prerequisite_rel r JOIN edu.course p ON p.id = r.prerequisite_course_id
                                             WHERE r.course_id = c.id AND r.is_active), '[]')
                                 FROM edu.course c LEFT JOIN edu.course_category cc ON cc.id = c.course_category_id
                                 WHERE c.is_active AND c.code IS NOT NULL AND (%s::text IS NULL OR c.code = %s)""", (one, one))
            out = []
            for code, cat, lvl, skills, pre in await cur.fetchall():
                pre = json.loads(pre) if isinstance(pre, str) else pre
                if cat or lvl or skills or pre:
                    out.append({"id": code, "category": cat, "level": LEVEL_CODE.get(lvl), "skills": list(skills),
                                "prereqs": pre})
            return out
        if kind == "program_courses":
            pc = None
            if one and ":" in one:
                pc = one.split(":", 1)
            await cur.execute("""SELECT sp.code, c.code, r.discipline_cycle_type_id, r.discipline_component_type_id,
                                        r.term_no, r.program_course_state_id, r.review_note, pp.login, pd.login, r.update_at
                                 FROM edu.study_program_course_rel r
                                 JOIN edu.study_program sp ON sp.id = r.study_program_id AND sp.is_active
                                 JOIN edu.course c ON c.id = r.course_id
                                 JOIN edu.person pp ON pp.id = r.proposed_person_id
                                 LEFT JOIN edu.person pd ON pd.id = r.decided_person_id
                                 WHERE r.is_active AND (%s::text IS NULL OR (sp.code = %s AND c.code = %s))
                                 ORDER BY r.id""", (pc and pc[0], pc and pc[0], pc and pc[1]))
            return [{"id": f"{p}:{c}", "program": p, "course": c, "cycle": CYCLE_CODE.get(cy), "component": COMP_CODE.get(co),
                     "term": t, "state": PSTATE_CODE.get(st), "note": note or "", "proposed_by": pb, "decided_by": db,
                     "updated_at": _iso(u)} for p, c, cy, co, t, st, note, pb, db, u in await cur.fetchall()]
        raise KeyError(f"Неизвестный вид документа: {kind}")

    async def _cls_save(self, cur, kind, d: dict) -> None:
        a = {"by": d.get("updated_by") or APP, "app": APP}
        if kind == "programs":
            await cur.execute(
                """INSERT INTO edu.study_program (code, name_ru, name_kz, desc_ru, degree_type_id, total_credits, term_count,
                       create_by, update_by, create_app, update_app)
                   VALUES (%(c)s, %(n)s, %(n)s, NULLIF(%(ds)s, ''), %(dg)s, %(tc)s, %(tt)s, %(by)s, %(by)s, %(app)s, %(app)s)
                   ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, name_kz = EXCLUDED.name_kz,
                       desc_ru = EXCLUDED.desc_ru, degree_type_id = EXCLUDED.degree_type_id,
                       total_credits = EXCLUDED.total_credits, term_count = EXCLUDED.term_count, is_active = true,
                       update_at = now(), update_by = EXCLUDED.update_by""",
                a | {"c": d["id"], "n": d["name"], "ds": d.get("description") or "", "dg": DEGREE_ID.get(d.get("degree"), 1),
                     "tc": int(d.get("total_credits") or 240), "tt": int(d.get("terms") or 8)})
            return
        if kind == "categories":
            await cur.execute(
                """INSERT INTO edu.course_category (code, name_ru, name_kz, icon_code, color_code, sort_order,
                       create_by, update_by, create_app, update_app)
                   VALUES (%(c)s, %(n)s, %(n)s, %(i)s, %(col)s, %(so)s, %(by)s, %(by)s, %(app)s, %(app)s)
                   ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, name_kz = EXCLUDED.name_kz,
                       icon_code = EXCLUDED.icon_code, color_code = EXCLUDED.color_code, sort_order = EXCLUDED.sort_order,
                       is_active = true, update_at = now()""",
                a | {"c": d["id"], "n": d["name"], "i": d.get("icon") or "", "col": d.get("color") or "violet",
                     "so": int(d.get("sort", 50))})
            return
        if kind == "skills":
            await cur.execute(
                """INSERT INTO edu.skill (code, name_ru, name_kz, create_by, update_by, create_app, update_app)
                   VALUES (%(c)s, %(n)s, %(n)s, %(by)s, %(by)s, %(app)s, %(app)s)
                   ON CONFLICT (code) DO UPDATE SET name_ru = EXCLUDED.name_ru, name_kz = EXCLUDED.name_kz,
                       is_active = true, update_at = now()""", a | {"c": d["id"], "n": d["name"]})
            return
        if kind == "course_meta":
            await cur.execute(
                """UPDATE edu.course SET course_category_id = (SELECT id FROM edu.course_category WHERE code = %s AND is_active),
                       course_level_type_id = %s, update_at = now() WHERE code = %s RETURNING id""",
                (d.get("category"), LEVEL_ID.get(d.get("level") or ""), d["id"]))
            row = await cur.fetchone()
            if not row:
                return   # курса ещё нет в edu.course
            cid = row[0]
            await cur.execute("SELECT id FROM edu.skill WHERE code = ANY(%s) AND is_active", (d.get("skills") or [],))
            sk = [x for (x,) in await cur.fetchall()]
            await cur.execute("""UPDATE edu.course_skill_rel SET is_active = false, update_at = now()
                                 WHERE course_id = %s AND is_active AND NOT (skill_id = ANY(%s))""", (cid, sk))
            for sid in sk:
                await cur.execute(
                    """INSERT INTO edu.course_skill_rel (course_id, skill_id, create_by, update_by, create_app, update_app)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (course_id, skill_id) DO UPDATE SET is_active = true, update_at = now()""",
                    (cid, sid, a["by"], a["by"], APP, APP))
            pre = {q["course"]: bool(q.get("strict")) for q in d.get("prereqs") or []}
            await cur.execute("SELECT code, id FROM edu.course WHERE code = ANY(%s)", (list(pre),))
            ids = dict(await cur.fetchall())
            await cur.execute("""UPDATE edu.course_prerequisite_rel SET is_active = false, update_at = now()
                                 WHERE course_id = %s AND is_active AND NOT (prerequisite_course_id = ANY(%s))""",
                              (cid, list(ids.values())))
            for code, pid in ids.items():
                await cur.execute(
                    """INSERT INTO edu.course_prerequisite_rel (course_id, prerequisite_course_id, is_strict,
                           create_by, update_by, create_app, update_app) VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (course_id, prerequisite_course_id) DO UPDATE SET is_strict = EXCLUDED.is_strict,
                           is_active = true, update_at = now()""",
                    (cid, pid, pre[code], a["by"], a["by"], APP, APP))
            return
        if kind == "program_courses":
            proposed = await self._person(cur, d.get("proposed_by") or "system")
            decided = await self._person(cur, d["decided_by"]) if d.get("decided_by") else None
            await cur.execute(
                """INSERT INTO edu.study_program_course_rel (study_program_id, course_id, discipline_cycle_type_id,
                       discipline_component_type_id, program_course_state_id, term_no, review_note, proposed_person_id,
                       decided_person_id, create_by, update_by, create_app, update_app)
                   SELECT sp.id, c.id, %(cy)s, %(co)s, %(st)s, %(t)s, NULLIF(%(note)s, ''), %(pp)s, %(pd)s,
                          %(by)s, %(by)s, %(app)s, %(app)s
                   FROM edu.study_program sp, edu.course c WHERE sp.code = %(p)s AND c.code = %(c)s
                   ON CONFLICT (study_program_id, course_id) DO UPDATE SET
                       discipline_cycle_type_id = EXCLUDED.discipline_cycle_type_id,
                       discipline_component_type_id = EXCLUDED.discipline_component_type_id,
                       program_course_state_id = EXCLUDED.program_course_state_id, term_no = EXCLUDED.term_no,
                       review_note = EXCLUDED.review_note, proposed_person_id = EXCLUDED.proposed_person_id,
                       decided_person_id = EXCLUDED.decided_person_id, is_active = true, update_at = now(),
                       update_by = EXCLUDED.update_by""",
                a | {"p": d["program"], "c": d["course"], "cy": CYCLE_ID[d["cycle"]], "co": COMP_ID[d["component"]],
                     "st": PSTATE_ID[d.get("state") or "proposed"], "t": int(d["term"]), "note": d.get("note") or "",
                     "pp": proposed, "pd": decided})
            return
        raise KeyError(f"Неизвестный вид документа: {kind}")

    async def _cls_delete(self, cur, kind, doc_id) -> None:
        if kind == "program_courses":
            p, _, c = doc_id.partition(":")
            await cur.execute("""UPDATE edu.study_program_course_rel r SET is_active = false, update_at = now()
                                 FROM edu.study_program sp, edu.course c
                                 WHERE sp.id = r.study_program_id AND c.id = r.course_id AND sp.code = %s AND c.code = %s""",
                              (p, c))
            return
        if kind == "programs":
            await cur.execute("""UPDATE edu.study_program_course_rel r SET is_active = false, update_at = now()
                                 FROM edu.study_program sp WHERE sp.id = r.study_program_id AND sp.code = %s""", (doc_id,))
            await cur.execute("UPDATE edu.study_program SET is_active = false, update_at = now() WHERE code = %s", (doc_id,))
            return
        if kind == "categories":
            await cur.execute("UPDATE edu.course_category SET is_active = false, update_at = now() WHERE code = %s", (doc_id,))
            return
        if kind == "skills":
            await cur.execute("""UPDATE edu.course_skill_rel r SET is_active = false, update_at = now()
                                 FROM edu.skill s WHERE s.id = r.skill_id AND s.code = %s""", (doc_id,))
            await cur.execute("UPDATE edu.skill SET is_active = false, update_at = now() WHERE code = %s", (doc_id,))
            return
        if kind == "course_meta":
            await self._cls_save(cur, kind, {"id": doc_id})
            return
        raise KeyError(f"Неизвестный вид документа: {kind}")

    async def exp_get(self, user_id) -> dict:
        async with self._conn() as cur:
            return await self._exp(cur, user_id)

    async def _exp(self, cur, user_id) -> dict:
        out: dict = {"consent": None, "stratum": None, "tests": {}, "surveys": {}}
        await cur.execute("SELECT id FROM edu.person WHERE login = %s", (user_id,))
        row = await cur.fetchone()
        if not row:
            return out
        pid = row[0]
        await cur.execute("""SELECT is_consent_given, consent_version, consent_at, stratum FROM exp.participant
                             WHERE person_id = %s""", (pid,))
        row = await cur.fetchone()
        if row:
            out["consent"] = {"given": row[0], "version": row[1], "at": _iso(row[2])}
            out["stratum"] = row[3]
        await cur.execute("""SELECT id, test_kind, form_code, score, max_score, theta_init, duration_sec, create_at
                             FROM exp.test_attempt WHERE person_id = %s""", (pid,))
        for aid, kind, form, score, mx, th, dur, at in await cur.fetchall():
            await cur.execute("SELECT item_code, answer, is_correct FROM exp.test_answer WHERE test_attempt_id = %s ORDER BY id",
                              (aid,))
            out["tests"][kind] = {"form": form, "score": score, "max": mx,
                                  "theta_init": float(th) if th is not None else None, "duration_sec": dur,
                                  "at": _iso(at), "answers": [{"item": i, "answer": a, "correct": c}
                                                              for i, a, c in await cur.fetchall()]}
        await cur.execute("SELECT id, instrument_code, create_at FROM exp.survey_response WHERE person_id = %s", (pid,))
        for sid, inst, at in await cur.fetchall():
            await cur.execute("SELECT item_code, value FROM exp.survey_answer WHERE survey_response_id = %s ORDER BY id", (sid,))
            out["surveys"][inst] = {"at": _iso(at), "answers": {i: v for i, v in await cur.fetchall()}}
        return out

    async def exp_set_consent(self, user_id, given, version, at):
        async with self._conn() as cur:
            pid = await self._person(cur, user_id)
            await cur.execute(
                """INSERT INTO exp.participant (person_id, consent_version, is_consent_given, consent_at,
                       create_by, update_by, create_app, update_app)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (person_id) DO UPDATE SET consent_version = EXCLUDED.consent_version,
                       is_consent_given = EXCLUDED.is_consent_given, consent_at = EXCLUDED.consent_at, update_at = now()""",
                (pid, version, given, _ts(at), user_id, user_id, APP, APP))

    async def exp_set_stratum(self, user_id, stratum):
        async with self._conn() as cur:
            pid = await self._person(cur, user_id)
            await cur.execute("UPDATE exp.participant SET stratum = %s, update_at = now() WHERE person_id = %s", (stratum, pid))

    async def exp_save_test(self, user_id, kind, rec):
        async with self._conn() as cur:
            pid = await self._person(cur, user_id)
            await cur.execute(
                """INSERT INTO exp.test_attempt (person_id, test_kind, form_code, score, max_score, theta_init, duration_sec,
                       create_at, create_by, update_by, create_app, update_app)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (pid, kind, rec["form"], rec["score"], rec["max"], rec.get("theta_init"), rec.get("duration_sec"),
                 _ts(rec.get("at")) or datetime.now(timezone.utc), user_id, user_id, APP, APP))
            aid = (await cur.fetchone())[0]
            for a in rec["answers"]:
                await cur.execute(
                    """INSERT INTO exp.test_answer (test_attempt_id, item_code, answer, is_correct, create_by, update_by,
                           create_app, update_app) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (aid, a["item"], str(a["answer"])[:500], bool(a["correct"]), user_id, user_id, APP, APP))

    async def exp_save_survey(self, user_id, instrument, rec):
        async with self._conn() as cur:
            pid = await self._person(cur, user_id)
            await cur.execute(
                """INSERT INTO exp.survey_response (person_id, instrument_code, create_at, create_by, update_by, create_app,
                       update_app) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (pid, instrument, _ts(rec.get("at")) or datetime.now(timezone.utc), user_id, user_id, APP, APP))
            sid = (await cur.fetchone())[0]
            for item, v in rec["answers"].items():
                await cur.execute(
                    """INSERT INTO exp.survey_answer (survey_response_id, item_code, value, create_by, update_by, create_app,
                           update_app) VALUES (%s, %s, %s, %s, %s, %s, %s)""", (sid, item, int(v), user_id, user_id, APP, APP))

    async def exp_list(self) -> list[tuple[str, dict]]:
        async with self._conn() as cur:
            await cur.execute("""SELECT DISTINCT p.login FROM edu.person p WHERE EXISTS
                                     (SELECT 1 FROM exp.participant x WHERE x.person_id = p.id)
                                 OR EXISTS (SELECT 1 FROM exp.test_attempt x WHERE x.person_id = p.id) ORDER BY p.login""")
            return [(login, await self._exp(cur, login)) for (login,) in await cur.fetchall()]

    async def exp_get_setting(self, code):
        async with self._conn() as cur:
            await cur.execute("SELECT value FROM exp.setting WHERE code = %s", (code,))
            row = await cur.fetchone()
        return row[0] if row else None

    async def exp_set_setting(self, code, value):
        async with self._conn() as cur:
            await cur.execute(
                """INSERT INTO exp.setting (code, value, create_by, update_by, create_app, update_app)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (code) DO UPDATE SET value = EXCLUDED.value, update_at = now()""",
                (code, json.dumps(value), APP, APP, APP, APP))


class _ConnCtx:
    """Соединение из пула + курсор в одной транзакции: commit при выходе, rollback при ошибке."""

    def __init__(self, store: PostgresStore) -> None:
        self.store = store

    async def __aenter__(self):
        pool = await self.store._pool()
        self._cm = pool.connection()
        self.conn = await self._cm.__aenter__()
        self.cur = self.conn.cursor()
        return self.cur

    async def __aexit__(self, et, ev, tb):
        try:
            await self.cur.close()
        finally:
            await self._cm.__aexit__(et, ev, tb)   # пул сам делает commit / rollback
