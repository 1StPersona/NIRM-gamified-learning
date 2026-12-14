"""Теоретические главы курса: по одной главе на тему, глава идёт перед задачами темы.

Глава хранится в курсе: course["lessons"] = [{"topic", "title", "body"}]. В PostgreSQL это
столбцы edu.course_topic.theory_title / theory_body (app-ext.sql).
Текст главы — простая разметка: абзацы, «## » подзаголовки, «- » списки, ```код```, `код`, **жирный**.
У встроенного курса Python и демо-курсов главы готовые (lessons_content.py).
Преподаватель пишет главу сам или просит ИИ набросать черновик и правит его.
"""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import arena, catalog, courses
from .lessons_content import BUILTIN_LESSONS

log = logging.getLogger(__name__)
public = APIRouter(prefix="/api", tags=["lessons"])
admin = APIRouter(prefix="/api/admin", dependencies=courses.admin.dependencies, tags=["lessons"])   # права как у курсов

WORDS_PER_MIN = 150


class LessonIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=20000)


class GenLesson(BaseModel):
    title: str
    body: str


def minutes(body: str) -> int:
    return max(1, round(len(re.findall(r"\w+", body)) / WORDS_PER_MIN))


def _topics(c: dict, tasks: list[dict]) -> list[str]:
    """Порядок тем: как в задачах курса, затем темы, у которых пока только глава или план."""
    names = [t.get("topic") or "Общее" for t in tasks]
    names += [x["topic"] for x in c.get("lessons", [])] + list(c.get("topics") or [])
    return list(dict.fromkeys(n for n in names if n))


def chapters(c: dict, tasks: list[dict]) -> list[dict]:
    by_topic = {x["topic"]: x for x in c.get("lessons", [])}
    out = []
    for i, topic in enumerate(_topics(c, tasks), 1):
        ts = [t for t in tasks if (t.get("topic") or "Общее") == topic]
        les = by_topic.get(topic)
        out.append({"n": i, "topic": topic, "title": les["title"] if les else topic,
                    "body": les["body"] if les else "", "has_theory": bool(les),
                    "minutes": minutes(les["body"]) if les else 0,
                    "tasks": [{"id": t["id"], "title": t["title"]} for t in ts]})
    return out


async def _course(cid: str) -> tuple[dict, list[dict]]:
    if cid in (catalog.BUILTIN_COURSE, arena.COURSE):
        tasks = [{"id": t.id, "title": t.title, "topic": t.topic} for t in catalog.course_tasks(cid).values()]
        info = courses.BUILTIN if cid == catalog.BUILTIN_COURSE else arena.COURSE_INFO
        return info | {"lessons": BUILTIN_LESSONS.get(cid, [])}, tasks
    for c in await courses._app()._store().list_courses():
        if c["id"] == cid:
            return c, c.get("tasks", [])
    raise HTTPException(404, "Курс не найден")


@public.get("/courses/{cid}/lessons")
async def course_lessons(cid: str) -> dict:
    c, tasks = await _course(cid)
    if c.get("status", "published") != "published":
        raise HTTPException(404, "Курс не опубликован")
    ch = chapters(c, tasks)
    return {"course": {"id": cid, "title": c.get("title", cid)}, "chapters": ch,
            "with_theory": sum(x["has_theory"] for x in ch)}


@admin.get("/courses/{cid}/lessons")
async def course_lessons_admin(cid: str) -> dict:
    c, tasks = await _course(cid)
    return {"course": {"id": cid, "title": c.get("title", cid)}, "chapters": chapters(c, tasks)}


@admin.put("/courses/{cid}/lessons/{topic}")
async def save_lesson(cid: str, topic: str, body: LessonIn) -> dict:
    store = courses._app()._store()
    c = await courses._get(store, cid)
    topic = topic.strip()[:80]
    lessons = [x for x in c.get("lessons", []) if x["topic"] != topic]
    lessons.append({"topic": topic, "title": body.title.strip(), "body": body.body.strip()})
    order = {t: i for i, t in enumerate(_topics(c | {"lessons": lessons}, c.get("tasks", [])))}
    c["lessons"] = sorted(lessons, key=lambda x: order.get(x["topic"], 999))
    await courses._save(store, c)
    return next(x for x in chapters(c, c.get("tasks", [])) if x["topic"] == topic)


@admin.delete("/courses/{cid}/lessons/{topic}", status_code=204)
async def delete_lesson(cid: str, topic: str) -> None:
    store = courses._app()._store()
    c = await courses._get(store, cid)
    c["lessons"] = [x for x in c.get("lessons", []) if x["topic"] != topic]
    await courses._save(store, c)


LESSON_PROMPT = """Ты методист. Напиши теоретическую главу учебного курса по одной теме: то, что студент \
читает перед задачами этой темы. Объём 250–450 слов, язык — русский, тон дружелюбный и точный, без воды.

Разметка (другую не используй): абзацы через пустую строку; «## » — подзаголовок; строки «- » — список; \
```блок кода```; `код в строке`; **жирный** для ключевых терминов.
Структура: зачем это нужно (1 абзац), главное понятие с определением, пример (для программирования — \
короткий код), типичные ошибки, итог в 2–3 пунктах. Не пересказывай задачи и не давай к ним ответы."""


async def ai_lesson(course: dict, topic: str) -> GenLesson:
    """Один запрос к Claude со структурированным выводом: черновик главы, преподаватель правит его."""
    import anthropic
    client = anthropic.AsyncAnthropic()
    tasks = [t for t in course.get("tasks", []) if (t.get("topic") or "Общее") == topic]
    others = [x for x in _topics(course, course.get("tasks", [])) if x != topic]
    ctx = (f"Курс: {course.get('title', '')}\nОписание курса: {course.get('description', '')}\n"
           f"Тема главы: {topic}\nДругие темы курса: {', '.join(others) or 'нет'}\n"
           f"Задачи этой темы (чтобы глава готовила к ним, ответы не раскрывай):\n"
           + "\n".join(f"- {t.get('title', '')}: {t.get('question', '')[:200]}" for t in tasks[:12]))
    resp = await client.beta.messages.parse(
        model=courses.AI_MODEL, max_tokens=4000, system=LESSON_PROMPT,
        messages=[{"role": "user", "content": ctx}],
        output_format=GenLesson, output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError("ИИ не вернул главу")
    return resp.parsed_output


@admin.post("/courses/{cid}/lessons/{topic}/draft")
async def draft_lesson(cid: str, topic: str) -> dict:
    """Черновик главы от ИИ. Не сохраняется: преподаватель читает, правит и сохраняет сам."""
    c = await courses._get(courses._app()._store(), cid)
    try:
        g = await ai_lesson(c, topic)
    except Exception as e:
        log.warning("lesson AI failed: %s", e)
        reason = ("ключ не задан: укажите ANTHROPIC_API_KEY" if "auth" in str(e).lower() or "api_key" in str(e).lower()
                  else f"{type(e).__name__}: {str(e)[:160]}")
        raise HTTPException(503, f"ИИ недоступен ({reason}). Главу можно написать вручную.") from e
    return {"topic": topic, "title": g.title[:120], "body": g.body[:20000]}
