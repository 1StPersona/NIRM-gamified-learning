"""Курсы: список для студентов, админ-панель (курсы и задачи) и создание курса из силлабуса через ИИ.

Курс хранится целиком (JSON) в Store. Опубликованные курсы регистрируются в catalog.CATALOG,
после чего их задачи работают так же, как встроенные: Эло, опыт, значки, условия эксперимента.
Реестр живёт в памяти процесса: сервис рассчитан на один процесс uvicorn (так в Dockerfile).

Силлабус (PDF, DOCX, TXT, MD) читается сервером, ИИ (Claude, модель NIRM_AI_MODEL) возвращает
черновик курса строго по схеме. Задачи «вывод кода» перепроверяются запуском кода в песочнице,
ответ берётся из фактического вывода. Черновик видит только преподаватель; студентам курс
доступен после публикации. Без ключа ИИ создаётся черновик только с темами из текста.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from typing import Literal
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, model_validator

from . import arena, catalog
from .auth import require_roles

log = logging.getLogger(__name__)
AI_MODEL = os.getenv("NIRM_AI_MODEL", "claude-opus-5-5")
MAX_UPLOAD = 10 * 1024 * 1024

public = APIRouter(prefix="/api", tags=["courses"])


async def _own_course(request: Request, p=Depends(require_roles("teacher", "admin"))) -> None:
    """В режиме Keycloak преподаватель меняет только свои курсы. Встроенные курсы только читаются."""
    cid = request.path_params.get("cid")
    if not cid or not p.authenticated or "admin" in p.roles or request.method == "GET" and cid in BUILTIN_IDS:
        return
    for c in await _app()._store().list_courses():
        if c["id"] == cid and c.get("created_by") not in (p.user_id, "", None):
            raise HTTPException(403, "Это курс другого преподавателя")


admin = APIRouter(prefix="/api/admin", dependencies=[Depends(require_roles("teacher", "admin")), Depends(_own_course)],
                  tags=["admin"])
DEFAULT_CREDITS = 5


def _app():
    from . import app as a
    return a


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


BUILTIN = {
    "id": catalog.BUILTIN_COURSE, "title": "Python: что выведет программа",
    "description": "50 задач от приоритета операций до генераторов и super(). Встроенный курс.",
    "status": "published", "readonly": True, "source": "builtin", "credits": 6, "created_by": "",
    "teacher": "Questory",
}
BUILTIN_IDS = (catalog.BUILTIN_COURSE, arena.COURSE)


# ---------- модели ----------

class TaskIn(BaseModel):
    kind: Literal["output", "choice", "short"]
    title: str = Field(min_length=1, max_length=120)
    topic: str = Field("", max_length=80)
    question: str = Field("", max_length=2000)
    code: str = Field("", max_length=4000)
    options: list[str] = Field(default_factory=list, max_length=6)
    answer: str = Field("", max_length=500)
    accept: list[str] = Field(default_factory=list, max_length=10)
    explanation: str = Field("", max_length=2000)
    difficulty: float = Field(0.0, ge=-3, le=3)

    @model_validator(mode="after")
    def _check(self):
        if self.kind == "choice":
            opts = [o.strip() for o in self.options if o.strip()]
            if len(opts) < 2:
                raise ValueError("Для выбора нужно минимум два варианта")
            if self.answer.strip() not in opts:
                raise ValueError("Верный ответ должен совпадать с одним из вариантов")
            self.options = opts
        if self.kind == "output" and not self.code.strip():
            raise ValueError("Для задачи «вывод кода» нужен код")
        if self.kind != "output" and not self.answer.strip():
            raise ValueError("Нужен верный ответ")
        if self.kind != "output" and not self.question.strip():
            raise ValueError("Нужен текст вопроса")
        return self


class CourseIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=2000)
    credits: int = Field(DEFAULT_CREDITS, ge=1, le=15)


class CoursePatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)
    status: Literal["draft", "published"] | None = None
    credits: int | None = Field(None, ge=1, le=15)


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=4000)


# ---------- песочница для задач «вывод кода» ----------

def _limits():  # pragma: no cover (выполняется в дочернем процессе)
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    except (ImportError, ValueError, OSError):
        pass


def run_code(code: str, timeout: float = 3.0) -> str:
    """Запуск фрагмента в отдельном процессе Python (-I, пустое окружение, лимиты CPU/памяти).

    Код пишет только преподаватель или ИИ по его команде, но всё равно не в процессе сервиса.
    """
    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-c", code], cwd=tmp, env={"PYTHONIOENCODING": "utf-8"},
                capture_output=True, text=True, timeout=timeout,
                preexec_fn=_limits if os.name == "posix" else None,
            )
        except subprocess.TimeoutExpired as e:
            raise ValueError(f"Код выполнялся дольше {timeout:g} с") from e
    if r.returncode < 0:   # убит сигналом: лимит CPU или памяти
        raise ValueError("Код превысил лимит времени или памяти")
    if r.returncode != 0:
        last = (r.stderr.strip().splitlines() or ["ошибка"])[-1]
        raise ValueError(f"Код завершился с ошибкой: {last}")
    out = catalog.normalize(r.stdout[:10000])
    if not out:
        raise ValueError("Код ничего не вывел")
    return out


# ---------- хранение и реестр ----------

async def load_all(store) -> None:
    """При старте: опубликованные курсы из хранилища попадают в реестр задач."""
    for c in await store.list_courses():
        catalog.register_course(c)


async def _get(store, cid: str) -> dict:
    if cid in (catalog.BUILTIN_COURSE, arena.COURSE):
        raise HTTPException(409, "Встроенный курс не редактируется")
    for c in await store.list_courses():
        if c["id"] == cid:
            return c
    raise HTTPException(404, "Курс не найден")


async def _save(store, c: dict) -> dict:
    c["updated_at"] = _now()
    await store.save_course(c)
    catalog.register_course(c)
    return c


def _task_dict(cid: str, seq: int, t: TaskIn) -> dict:
    d = t.model_dump()
    d["id"] = f"{cid}-{seq:03d}"
    if t.kind == "output":
        try:
            actual = run_code(t.code)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        d["answer"] = actual
        d["question"] = d["question"] or catalog.QUESTION
    return d


def _summary(c: dict) -> dict:
    tasks = c.get("tasks", [])
    return {k: c.get(k) for k in ("id", "title", "description", "status", "source", "created_at", "updated_at",
                                  "created_by", "syllabus_name", "teacher")} | {
        "credits": int(c.get("credits") or DEFAULT_CREDITS),
        "tasks": len(tasks), "topics": list(dict.fromkeys(t.get("topic") or "Общее" for t in tasks)),
        "readonly": c.get("readonly", False)}


def _builtin_summary() -> dict:
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE)
    return BUILTIN | {"tasks": len(tasks), "topics": catalog.course_topics(catalog.BUILTIN_COURSE)}


def _arena_summary() -> dict:
    return arena.COURSE_INFO | {"tasks": len(catalog.course_tasks(arena.COURSE)),
                                "topics": catalog.course_topics(arena.COURSE)}


# ---------- для студентов ----------

@public.get("/courses")
async def published_courses() -> list[dict]:
    store = _app()._store()
    out = [_builtin_summary(), _arena_summary()]
    out += [_summary(c) for c in await store.list_courses() if c.get("status") == "published" and c.get("tasks")]
    return out


# ---------- админ-панель ----------

@admin.get("/courses")
async def all_courses(p=Depends(require_roles("teacher", "admin"))) -> list[dict]:
    rows = [_summary(c) for c in await _app()._store().list_courses()]
    if p.authenticated and "admin" not in p.roles:   # преподаватель видит только свои курсы
        rows = [c for c in rows if c.get("created_by") in (p.user_id, "", None)]
    rows.sort(key=lambda c: c.get("created_at") or "", reverse=True)
    return [_builtin_summary(), _arena_summary()] + rows


@admin.post("/courses", status_code=201)
async def create_course(body: CourseIn, p=Depends(require_roles("teacher", "admin"))) -> dict:
    c = {"id": "c" + secrets.token_hex(3), "title": body.title.strip(), "description": body.description.strip(),
         "status": "draft", "source": "manual", "created_at": _now(), "created_by": p.user_id or "", "seq": 0,
         "tasks": [], "credits": body.credits, "teacher": p.name or p.user_id or ""}
    return _summary(await _save(_app()._store(), c))


@admin.get("/courses/{cid}")
async def get_course(cid: str) -> dict:
    if cid in (catalog.BUILTIN_COURSE, arena.COURSE):
        tasks = [{"id": t.id, "kind": t.kind, "title": t.title, "topic": t.topic, "question": t.question,
                  "code": t.code, "options": list(t.options), "answer": t.answer, "accept": [],
                  "explanation": "", "difficulty": t.difficulty}
                 for t in catalog.course_tasks(cid).values()]
        return (BUILTIN if cid == catalog.BUILTIN_COURSE else arena.COURSE_INFO) | {"tasks": tasks}
    c = await _get(_app()._store(), cid)
    return c


@admin.put("/courses/{cid}")
async def update_course(cid: str, body: CoursePatch) -> dict:
    store = _app()._store()
    c = await _get(store, cid)
    if body.status == "published" and not c.get("tasks"):
        raise HTTPException(422, "Нельзя опубликовать курс без задач")
    for k, v in body.model_dump(exclude_none=True).items():
        c[k] = v.strip() if isinstance(v, str) and k != "status" else v
    return _summary(await _save(store, c))


@admin.delete("/courses/{cid}", status_code=204)
async def delete_course(cid: str) -> None:
    store = _app()._store()
    await _get(store, cid)
    await store.delete_course(cid)
    catalog.unregister_course(cid)


@admin.post("/courses/{cid}/tasks", status_code=201)
async def add_task(cid: str, body: TaskIn) -> dict:
    store = _app()._store()
    c = await _get(store, cid)
    c["seq"] = c.get("seq", len(c["tasks"])) + 1
    t = _task_dict(cid, c["seq"], body)
    c["tasks"].append(t)
    await _save(store, c)
    return t


@admin.put("/courses/{cid}/tasks/{tid}")
async def update_task(cid: str, tid: str, body: TaskIn) -> dict:
    store = _app()._store()
    c = await _get(store, cid)
    for i, t in enumerate(c["tasks"]):
        if t["id"] == tid:
            new = _task_dict(cid, 0, body)
            new["id"] = tid
            c["tasks"][i] = new
            await _save(store, c)
            return new
    raise HTTPException(404, "Задача не найдена")


@admin.delete("/courses/{cid}/tasks/{tid}", status_code=204)
async def delete_task(cid: str, tid: str) -> None:
    store = _app()._store()
    c = await _get(store, cid)
    before = len(c["tasks"])
    c["tasks"] = [t for t in c["tasks"] if t["id"] != tid]
    if len(c["tasks"]) == before:
        raise HTTPException(404, "Задача не найдена")
    if not c["tasks"]:
        c["status"] = "draft"
    await _save(store, c)


@admin.post("/run")
async def run(body: CodeIn) -> dict:
    """Предпросмотр вывода кода в редакторе задачи."""
    try:
        return {"output": await asyncio.to_thread(run_code, body.code)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


# ---------- силлабус → черновик курса ----------

def extract_text(name: str, data: bytes) -> str:
    low = name.lower()
    if low.endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
    if low.endswith(".docx"):
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ElementTree.fromstring(z.read("word/document.xml"))
        paras = ("".join(t.text or "" for t in p.iter(f"{ns}t")) for p in root.iter(f"{ns}p"))
        return "\n".join(p for p in paras if p.strip())
    if low.endswith((".txt", ".md")):
        for enc in ("utf-8-sig", "cp1251"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
    raise HTTPException(415, "Поддерживаются PDF, DOCX, TXT и MD")


def guess_topics(text: str, limit: int = 15) -> list[str]:
    """Темы без ИИ: строки, похожие на заголовки разделов силлабуса."""
    pat = re.compile(r"^\s*(?:(?:тема|раздел|неделя|лекция|модуль|week|topic|module|lecture)\s*\d+[.:)]?|\d{1,2}[.)])\s*(.{3,90})$", re.I)
    out = []
    for line in text.splitlines():
        m = pat.match(line)
        if m:
            t = m.group(1).strip(" .:-–")
            if t and t not in out:
                out.append(t)
        if len(out) >= limit:
            break
    return out


def guess_title(text: str, fallback: str) -> str:
    """Название предмета без ИИ: первая непустая строка без разметки и слова «силлабус»."""
    for line in text.splitlines():
        t = re.sub(r"^[#*\s]+|[*\s]+$", "", line)
        t = re.sub(r"^(?:силлабус|syllabus|рабочая программа)(?: (?:дисциплины|курса|по дисциплине))?\s*[:.«\-–]*\s*", "", t, flags=re.I)
        t = t.strip(" «»\"")
        if len(t) >= 3:
            return t[:120]
    return os.path.splitext(fallback)[0][:120]


class GenTask(BaseModel):
    kind: Literal["choice", "short", "output"]
    title: str
    topic: str
    question: str
    code: str
    options: list[str]
    answer: str
    explanation: str
    difficulty: float


class GenCourse(BaseModel):
    title: str
    description: str
    topics: list[str]
    tasks: list[GenTask]


SYSTEM_PROMPT = """Ты методист, который превращает силлабус учебного предмета в курс задач для \
геймифицированной платформы. Платформа подбирает задачи по рейтингу Эло, поэтому у каждой задачи \
есть начальная сложность по шкале от −2.5 (очень легко) до +2.5 (очень трудно).

Типы задач:
- choice: вопрос с 3–5 вариантами, ровно один верный; answer дословно совпадает с одним из options.
- short: короткий однозначный ответ (термин, число, имя); answer — этот ответ, без пояснений.
- output: только если предмет связан с программированием. code — самодостаточная программа на Python 3 \
без ввода, сети, файлов и случайности, печатает короткий детерминированный результат; question пустой; \
answer — точный вывод программы.

Пиши на языке силлабуса. Задачи проверяют понимание тем силлабуса, а не память о самом документе. \
Сложность растёт от первых тем к последним и внутри темы. В explanation — одно-два предложения, почему ответ верный. \
Для неиспользуемых полей ставь пустую строку или пустой список."""


async def ai_generate(text: str | None, pdf: bytes | None, filename: str, n_tasks: int) -> GenCourse:
    """Один запрос к Claude со структурированным выводом по схеме GenCourse."""
    import base64

    import anthropic
    client = anthropic.AsyncAnthropic()
    content: list[dict] = []
    if pdf is not None:
        content.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                        "data": base64.standard_b64encode(pdf).decode()}})
    else:
        content.append({"type": "text", "text": f"<syllabus file=\"{filename}\">\n{text}\n</syllabus>"})
    content.append({"type": "text", "text": f"Составь курс по этому силлабусу: название, описание в 2–3 "
                                            f"предложения, список тем и {n_tasks} задач, распределённых по темам."})
    resp = await client.beta.messages.parse(
        model=AI_MODEL, max_tokens=16000, system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_format=GenCourse, output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("ИИ отказался обрабатывать этот документ")
    if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
        raise RuntimeError("Ответ ИИ оборвался: уменьшите число задач")
    return resp.parsed_output


def clean_generated(gen: GenCourse, cid: str) -> tuple[list[dict], int]:
    """Проверка черновика ИИ: вывод кода сверяется запуском, неверные задачи отбрасываются."""
    tasks, dropped = [], 0
    for t in gen.tasks:
        try:
            ti = TaskIn(kind=t.kind, title=t.title[:120], topic=t.topic[:80], question=t.question[:2000],
                        code=t.code[:4000], options=t.options[:6], answer=t.answer[:500],
                        explanation=t.explanation[:2000], difficulty=max(-3.0, min(3.0, t.difficulty)))
            tasks.append(_task_dict(cid, len(tasks) + 1, ti))
        except (ValueError, HTTPException):
            dropped += 1
    return tasks, dropped


JOBS: dict[str, dict] = {}
_TASKS: set[asyncio.Task] = set()


async def _ai_lessons(course: dict, limit: int = 4) -> list[dict]:
    """Теоретическая глава на каждую тему (до 15), параллельно не больше limit запросов. Сбой одной главы не мешает остальным."""
    from .lessons import _topics, ai_lesson
    sem = asyncio.Semaphore(limit)

    async def one(topic: str) -> dict | None:
        async with sem:
            try:
                g = await ai_lesson(course, topic)
                return {"topic": topic, "title": g.title[:120], "body": g.body[:20000]}
            except Exception as e:
                log.warning("lesson %s failed: %s", topic, e)
                return None
    got = await asyncio.gather(*(one(t) for t in _topics(course, course.get("tasks", []))[:15]))
    return [x for x in got if x]


async def _import_job(job_id: str, name: str, data: bytes, n_tasks: int, author: str) -> None:
    job = JOBS[job_id]
    store = _app()._store()
    cid = "c" + secrets.token_hex(3)
    try:
        is_pdf = name.lower().endswith(".pdf")
        text = await asyncio.to_thread(extract_text, name, data)
        if not text.strip() and not is_pdf:
            raise HTTPException(422, "В файле нет текста")
        course = {"id": cid, "status": "draft", "source": "syllabus", "syllabus_name": name,
                  "created_at": _now(), "created_by": author}
        try:
            job["step"] = "ИИ составляет курс"
            gen = await ai_generate(None if is_pdf else text, data if is_pdf else None, name, n_tasks)
            job["step"] = "Проверяем задачи"
            tasks, dropped = await asyncio.to_thread(clean_generated, gen, cid)
            course |= {"title": gen.title[:120] or name, "description": gen.description[:2000], "tasks": tasks,
                       "seq": len(tasks), "topics": gen.topics}
            job["step"] = "ИИ пишет теорию по темам"
            course["lessons"] = await _ai_lessons(course)
            job["message"] = (f"Создано задач: {len(tasks)}" + (f", отброшено при проверке: {dropped}" if dropped else "")
                              + f", теоретических глав: {len(course['lessons'])}")
            job["ai"] = True
        except Exception as e:  # нет ключа, сеть, отказ — черновик только с темами
            log.warning("syllabus AI failed: %s", e)
            topics = guess_topics(text)
            course |= {"title": guess_title(text, name),
                       "description": "Черновик без ИИ: темы найдены в тексте силлабуса, задачи нужно добавить вручную.",
                       "tasks": [], "seq": 0, "topics": topics}
            reason = ("ключ не задан: укажите ANTHROPIC_API_KEY" if "authentication" in str(e).lower()
                      else f"{type(e).__name__}: {str(e)[:160]}")
            job["message"] = f"ИИ недоступен ({reason}). Создан черновик с темами из силлабуса: {len(topics)}"
            job["ai"] = False
        await _save(store, course)
        job |= {"status": "done", "course_id": cid}
    except HTTPException as e:
        job |= {"status": "error", "message": e.detail}
    except Exception as e:
        log.exception("syllabus import failed")
        job |= {"status": "error", "message": f"Не удалось обработать файл: {e}"}


@admin.post("/syllabus", status_code=202)
async def upload_syllabus(file: UploadFile = File(...), n_tasks: int = Form(20, ge=5, le=40),
                          p=Depends(require_roles("teacher", "admin"))) -> dict:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Файл больше 10 МБ")
    name = os.path.basename(file.filename or "syllabus.txt")
    if not name.lower().endswith((".pdf", ".docx", ".txt", ".md")):
        raise HTTPException(415, "Поддерживаются PDF, DOCX, TXT и MD")
    job_id = secrets.token_hex(6)
    JOBS[job_id] = {"id": job_id, "status": "running", "step": "Читаем файл", "file": name, "started_at": _now()}
    t = asyncio.create_task(_import_job(job_id, name, data, n_tasks, p.user_id or ""))
    _TASKS.add(t)
    t.add_done_callback(_TASKS.discard)
    return JOBS[job_id]


@admin.get("/jobs/{job_id}")
async def job_status(job_id: str) -> dict:
    if job_id not in JOBS:
        raise HTTPException(404, "Задание не найдено")
    return JOBS[job_id]


