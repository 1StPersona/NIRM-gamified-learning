"""Демо-данные: синтетические студенты решают задачи 14 дней (NIRM_DEMO=1).

Модель та же, что в simulation/: у студента скрытая способность a ~ N(0, 1),
вероятность успеха попытки 1 / (1 + e^−(a − d)). Студенты поровну разбиты на условия К / СГ / АГ, задачи выбирает
алгоритм своего условия, неудача после 3 попыток означает «Сдаться».
"""
from __future__ import annotations

import math
import random
from datetime import datetime, time, timedelta, timezone

from . import catalog
from .store import Store

STUDENTS = ["Айгерим", "Данияр", "Мария", "Тимур", "Алия", "Ерлан", "София", "Арман", "Дина",
            "Нурлан", "Ольга", "Руслан", "Камила", "Бекзат", "Елена", "Санжар", "Асель", "Илья"]


async def seed(store: Store, days: int = 14, rng_seed: int = 7) -> None:
    from .app import CONDITIONS, _pick, process  # поздний импорт: app импортирует seed в lifespan

    if await store.users_total():
        return  # уже есть данные (например, в Redis) — не дублируем
    rng = random.Random(rng_seed)
    ability = {name: rng.gauss(0.2, 1.0) for name in STUDENTS}
    diligence = {name: rng.uniform(0.35, 0.95) for name in STUDENTS}
    conds = list(CONDITIONS)
    for i, name in enumerate(STUDENTS):   # группы эксперимента К / СГ / АГ поровну
        await store.set_condition(name, conds[i % 3])
    start = datetime.now(timezone.utc).date() - timedelta(days=days)
    for day in range(days):
        for name in STUDENTS:
            if rng.random() > diligence[name]:
                continue
            for k in range(rng.randint(2, 6)):
                now = datetime.combine(start + timedelta(days=day), time(9 + k, rng.randint(0, 59)), timezone.utc)
                s = await store.get_state(name)
                cond = conds[STUDENTS.index(name) % 3]
                explore = cond == "adaptive" and rng.random() < 0.1
                tid = _pick(await store.all_tasks(), s.theta, s.solved | s.revealed, cond, explore)
                src = "explore" if explore else "recommended"
                if tid in s.solved or tid in s.revealed:
                    break  # всё решено
                p = 1 / (1 + math.exp(-(ability[name] - catalog.CATALOG[tid].difficulty)))
                for attempt in range(1, 4):
                    if rng.random() < p:
                        await process(store, name, tid, True, attempt, now=now, source=src)
                        break
                else:
                    await process(store, name, tid, False, 3, now=now, reveal=True, source=src)


# ---------- учебная часть: группы, преподаватели, курсы с кредитами ----------

def _ch(title, topic, question, options, answer, explanation=""):
    return {"kind": "choice", "title": title, "topic": topic, "question": question, "options": options,
            "answer": answer, "accept": [], "code": "", "explanation": explanation, "difficulty": 0.0}


def _sh(title, topic, question, answer, accept=(), explanation=""):
    return {"kind": "short", "title": title, "topic": topic, "question": question, "options": [],
            "answer": answer, "accept": list(accept), "code": "", "explanation": explanation, "difficulty": 0.0}


DEMO_COURSES = [
    ("cdemo1", "ООП на Python", 5, "Классы, наследование, инкапсуляция и полиморфизм на практических примерах.", [
        _ch("Инкапсуляция", "Принципы ООП", "Какой принцип ООП скрывает внутреннее состояние объекта?",
            ["Наследование", "Инкапсуляция", "Полиморфизм"], "Инкапсуляция"),
        _ch("Конструктор", "Классы", "Как называется метод-конструктор в Python?",
            ["__new__", "__init__", "__call__"], "__init__"),
        _sh("Родитель класса", "Наследование", "Как называется функция, через которую вызывают метод родителя?",
            "super", ["super()"]),
        _ch("Полиморфизм", "Принципы ООП", "Один интерфейс, разные реализации. Как называется принцип?",
            ["Полиморфизм", "Абстракция", "Композиция"], "Полиморфизм"),
    ]),
    ("cdemo2", "Базы данных и SQL", 5, "Реляционная модель, нормальные формы и запросы SELECT, JOIN, GROUP BY.", [
        _ch("Первичный ключ", "Реляционная модель", "Что однозначно определяет строку таблицы?",
            ["Внешний ключ", "Первичный ключ", "Индекс"], "Первичный ключ"),
        _sh("Выборка", "SQL", "Каким оператором SQL выбирают строки из таблицы?", "SELECT"),
        _ch("Соединение", "SQL", "Какой JOIN вернёт только строки, у которых есть пара в обеих таблицах?",
            ["LEFT JOIN", "INNER JOIN", "FULL JOIN"], "INNER JOIN"),
        _ch("3НФ", "Нормализация", "Что запрещает третья нормальная форма?",
            ["Повторяющиеся группы", "Транзитивные зависимости", "Составные ключи"], "Транзитивные зависимости"),
    ]),
    ("cdemo3", "Основы системного анализа", 4, "Требования, моделирование процессов, UML и BPMN.", [
        _ch("Функциональные требования", "Требования", "Что описывают функциональные требования?",
            ["Что система делает", "Насколько система быстрая", "Как выглядит код"], "Что система делает"),
        _ch("Диаграмма вариантов", "UML", "Какая диаграмма UML показывает акторов и их цели?",
            ["Диаграмма классов", "Диаграмма вариантов использования", "Диаграмма развёртывания"],
            "Диаграмма вариантов использования"),
        _sh("Нотация процессов", "Моделирование", "Как называется нотация для моделирования бизнес-процессов (4 буквы)?",
            "BPMN"),
    ]),
    ("cdemo4", "Основы UI/UX-дизайна", 3, "Сетки, типографика, контраст, пользовательские сценарии и прототипы.", [
        _ch("Контраст", "Доступность", "Какой минимальный контраст текста по WCAG AA для обычного шрифта?",
            ["3:1", "4.5:1", "7:1"], "4.5:1"),
        _ch("Прототип", "Процесс", "Как называется кликабельный макет интерфейса до разработки?",
            ["Прототип", "Спецификация", "Бэклог"], "Прототип"),
        _sh("Сетка", "Композиция", "Сколько колонок в классической веб-сетке Bootstrap?", "12"),
    ]),
    ("cdemo5", "Алгоритмы и структуры данных", 6, "Сложность, сортировки, стек, очередь, деревья и графы.", [
        _ch("Стек", "Структуры данных", "Какая структура работает по принципу LIFO?", ["Очередь", "Стек", "Дек"], "Стек"),
        _ch("Бинарный поиск", "Сложность", "Какова сложность бинарного поиска?", ["O(n)", "O(log n)", "O(n log n)"],
            "O(log n)"),
        _sh("Обход в ширину", "Графы", "Какую структуру данных использует обход графа в ширину?", "очередь",
            ["queue", "очередь"]),
    ]),
    ("cdemo6", "Веб-разработка: HTTP и REST", 4, "Как работает веб: HTTP, REST API, JSON, cookies и безопасность.", [
        _ch("Код ответа", "HTTP", "Какой код HTTP означает «не найдено»?", ["200", "404", "500"], "404"),
        _ch("Идемпотентность", "REST", "Какой метод HTTP не идемпотентен?", ["GET", "PUT", "POST"], "POST"),
        _sh("Формат", "REST", "В каком текстовом формате обычно передают данные REST API?", "JSON"),
    ]),
]


# Стартовые семестры: весенний с открытой регистрацией (неделя замены после неё) и прошедший осенний.
SEMESTERS = [
    {"id": "s-осень-2026", "name": "Осень 2026", "starts": "2026-09-01", "ends": "2026-12-27",
     "reg_from": "2026-08-10", "reg_to": "2026-08-31", "change_to": "2026-09-07"},
    {"id": "s-весна-2027", "name": "Весна 2027", "starts": "2027-01-18", "ends": "2027-05-30",
     "reg_from": "2026-12-01", "reg_to": "2027-01-17", "change_to": "2027-01-24"},
]


async def seed_semesters(store: Store) -> None:
    """Сроки стартовых семестров. Семестр, у которого администратор уже задал сроки, не трогаем."""
    have = {s["id"]: s for s in await store.list_docs("semesters")}
    for s in SEMESTERS:
        if not (have.get(s["id"]) or {}).get("reg_to"):
            await store.save_doc("semesters", dict(s))


async def seed_lessons(store: Store) -> None:
    """Теоретические главы стартовых курсов. Курс, где преподаватель уже завёл главы, не трогаем."""
    from . import catalog as cat
    from .lessons_content import DEMO

    for c in await store.list_courses():
        if c["id"] in DEMO and not c.get("lessons") and not c.get("lessons_seeded"):
            c["lessons"], c["lessons_seeded"] = DEMO[c["id"]], True
            await store.save_course(c)
            cat.register_course(c)


async def seed_campus(store: Store, with_students: bool = True) -> None:
    """Группы, преподаватель и каталог курсов для демонстрации. Повторно не создаётся."""
    from . import catalog as cat

    if await store.list_docs("groups"):
        return
    students = STUDENTS if with_students else []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for uid, name, role in (("admin", "Админ Платформы", "admin"), ("teacher", "Преподаватель Курсов", "teacher"),
                            ("student", "Студент Тестовый", "student")):
        await store.save_doc("people", {"id": uid, "name": name, "role": role, "created_at": now})
    for name in students:
        await store.save_doc("people", {"id": name, "name": name, "role": "student", "created_at": now})
    half = len(students) // 2
    await store.save_doc("groups", {"id": "g-is21", "name": "ИС-21", "semester": "Весна 2027", "credit_limit": 30,
                                    "teachers": ["teacher"], "members": ["student", *students[:half]],
                                    "created_at": now})
    await store.save_doc("groups", {"id": "g-is22", "name": "ИС-22", "semester": "Весна 2027", "credit_limit": 30,
                                    "teachers": ["teacher"], "members": students[half:], "created_at": now})
    for cid, title, credits, desc, tasks in DEMO_COURSES:
        rows = [t | {"id": f"{cid}-{i + 1:03d}", "difficulty": round(-1 + i * 0.5, 2)} for i, t in enumerate(tasks)]
        c = {"id": cid, "title": title, "description": desc, "status": "published", "source": "manual",
             "created_at": now, "created_by": "teacher", "teacher": "Преподаватель Курсов", "seq": len(rows),
             "tasks": rows, "credits": credits}
        await store.save_course(c)
        cat.register_course(c)
    rng = random.Random(11)
    extra = [c[0] for c in DEMO_COURSES]
    for name in students:   # демо-студенты уже решали Python, и у каждого есть ещё пара курсов
        await store.save_doc("enroll", {"id": name, "courses": ["python", *rng.sample(extra, 2)], "updated_at": now})
