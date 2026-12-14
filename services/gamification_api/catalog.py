"""Каталог задач: встроенный курс «Python» (50 задач «Что выведет программа?») и курсы,
созданные в админ-панели (в том числе из силлабуса через ИИ).

Задачи упорядочены по возрастанию начальной сложности: q00 = −2.5 … q49 = +2.4 по шкале Эло
(та же шкала, что в прототипе сервиса). Дальше сложность уточняется онлайн (adaptive.elo_update).
Правильный ответ не хранится вручную: он вычисляется запуском фрагмента при импорте,
поэтому ответ и код не могут разойтись.
"""
from __future__ import annotations

import contextlib
import io
import re
import textwrap
from dataclasses import dataclass

QUESTION = "Что выведет программа?"


BUILTIN_COURSE = "python"
KINDS = ("output", "choice", "short")   # вывод кода, выбор варианта, короткий ответ (их создаёт админ-панель)
# kind="arena": интерактивная задача «Код-арены», код студента управляет игрой (arena.py)


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    topic: str
    code: str
    answer: str
    difficulty: float  # начальная сложность по шкале Эло
    course: str = BUILTIN_COURSE
    kind: str = "output"
    question: str = QUESTION
    options: tuple[str, ...] = ()
    explanation: str = ""
    accept: tuple[str, ...] = ()   # другие верные ответы для kind=short


# (тема, название, код). Порядок задаёт сложность.
_RAW: list[tuple[str, str, str]] = [
    ("Основы", "Приоритет операций", "print(2 + 3 * 4)"),
    ("Основы", "Составное присваивание", "x = 7\nx += 3\nprint(x)"),
    ("Строки", "Длина строки", 'print(len("python"))'),
    ("Основы", "Целочисленное деление", "print(10 // 3, 10 % 3)"),
    ("Строки", "Повтор строки", 'print("ab" * 3)'),
    ("Основы", "Обмен значений", "a, b = 1, 2\na, b = b, a\nprint(a, b)"),
    ("Основы", "Истинность строк", 'print(bool(""), bool("0"))'),
    ("Списки", "Размах списка", "nums = [3, 1, 2]\nprint(max(nums) - min(nums))"),
    ("Строки", "Срез строки", 's = "hello"\nprint(s[1:4])'),
    ("Основы", "Тип результата деления", "print(type(3 / 2).__name__)"),
    ("Циклы", "Перебор range", 'for i in range(3):\n    print(i, end=" ")'),
    ("Циклы", "Накопление суммы", "total = 0\nfor i in range(1, 5):\n    total += i\nprint(total)"),
    ("Строки", "Отрицательный индекс", 'print("Python"[-1])'),
    ("Списки", "Вложенный append", "xs = [1, 2, 3]\nxs.append([4])\nprint(len(xs))"),
    ("Строки", "strip и split", 'print(" a b ".strip().split())'),
    ("Циклы", "Цикл while", "i = 0\nwhile i < 10:\n    i += 3\nprint(i)"),
    ("Строки", "Сортировка строки", 'print(sorted("bca"))'),
    ("Словари", "Метод get", 'd = {"a": 1}\nd["b"] = d.get("a", 0) + 1\nprint(d)'),
    ("Генераторы списков", "Квадраты", "print([x * x for x in range(4)])"),
    ("Функции", "Аргумент по умолчанию", "def f(x, y=2):\n    return x ** y\n\nprint(f(3), f(2, 3))"),
    ("Строки", "Метод join", 'print("-".join(["a", "b", "c"]))'),
    ("Списки", "Обратная сортировка", "xs = [5, 3, 8]\nxs.sort(reverse=True)\nprint(xs[0])"),
    ("Циклы", "Шаг range", "print(list(range(10, 0, -3)))"),
    ("Множества", "Уникальные элементы", "s = {1, 2, 2, 3}\nprint(len(s))"),
    ("Циклы", "Оператор break", 'for i in range(5):\n    if i == 3:\n        break\n    print(i, end="")'),
    ("Генераторы списков", "Фильтр в генераторе", "print([x for x in range(10) if x % 3 == 0])"),
    ("Изменяемость", "Две ссылки на список", "a = [1, 2, 3]\nb = a\nb.append(4)\nprint(a)"),
    ("Словари", "Словарь из zip", 'print({k: v for k, v in zip("ab", [1, 2])})'),
    ("Списки", "Разворот кортежа", "t = (1, 2, 3)\nprint(t[::-1])"),
    ("Исключения", "Перехват ValueError", 'try:\n    print(int("x"))\nexcept ValueError:\n    print("bad")'),
    ("Рекурсия", "Факториал", "def g(n):\n    return 1 if n <= 1 else n * g(n - 1)\n\nprint(g(5))"),
    ("Генераторы списков", "Сумма длин слов", 'print(sum(len(w) for w in "to be or".split()))'),
    ("Функции", "Сортировка по ключу", 'words = ["bb", "a", "ccc"]\nprint(sorted(words, key=len))'),
    ("Циклы", "enumerate со start", 'print(*enumerate("ab", start=1))'),
    ("Области видимости", "Локальная переменная", "x = 10\n\ndef f():\n    x = 5\n    return x\n\nprint(f(), x)"),
    ("Функции", "map и lambda", 'print(list(map(lambda s: s.upper(), ["a", "b"])))'),
    ("Изменяемость", "Умножение вложенного списка", "a = [[0] * 2] * 2\na[0][0] = 1\nprint(a)"),
    ("Изменяемость", "Изменяемый аргумент по умолчанию",
     "def add(item, bucket=[]):\n    bucket.append(item)\n    return bucket\n\nadd(1)\nprint(add(2))"),
    ("Основы", "Сравнение float", "print(0.1 + 0.2 == 0.3, round(0.1 + 0.2, 2) == 0.3)"),
    ("ООП", "Атрибут класса", "class C:\n    n = 0\n\n    def __init__(self):\n        C.n += 1\n\nC()\nC()\nprint(C.n)"),
    ("Генераторы", "Оператор yield", "def gen():\n    yield 1\n    yield 2\n\ng = gen()\nprint(next(g) + next(g))"),
    ("Исключения", "Блок finally",
     "try:\n    x = 1 / 0\nexcept ZeroDivisionError:\n    x = -1\nfinally:\n    x *= 2\nprint(x)"),
    ("Замыкания", "Позднее связывание", "fs = [lambda: i for i in range(3)]\nprint([f() for f in fs])"),
    ("Замыкания", "nonlocal",
     "def counter():\n    n = 0\n\n    def inc():\n        nonlocal n\n        n += 1\n        return n\n    return inc\n\n"
     "c = counter()\nc()\nprint(c())"),
    ("Словари", "Сортировка элементов словаря",
     'd = {3: "c", 1: "a", 2: "b"}\nprint(sorted(d.items(), key=lambda kv: -kv[0])[0])'),
    ("ООП", "Равенство и идентичность",
     "class P:\n    def __init__(self, x):\n        self.x = x\n\n    def __eq__(self, other):\n        return self.x == other.x\n\n"
     "print(P(1) == P(1), P(1) is P(1))"),
    ("Функции", "reduce", "from functools import reduce\n\nprint(reduce(lambda a, b: a * 10 + b, [1, 2, 3]))"),
    ("Декораторы", "Декоратор-удвоитель",
     "def deco(f):\n    def wrapper(*args):\n        return f(*args) * 2\n    return wrapper\n\n@deco\ndef sq(x):\n    return x * x\n\nprint(sq(3))"),
    ("ООП", "super() и наследование",
     'class A:\n    def who(self):\n        return "A"\n\nclass B(A):\n    def who(self):\n        return "B" + super().who()\n\n'
     "class C(B):\n    pass\n\nprint(C().who())"),
    ("Генераторы", "Бесконечный генератор",
     "from itertools import islice\n\ndef fib():\n    a, b = 0, 1\n    while True:\n        yield a\n        a, b = b, a + b\n\n"
     "print(list(islice(fib(), 10))[-1])"),
]


def normalize(text: str) -> str:
    """Сравнение без учёта пробелов по краям строк и пустых строк в конце."""
    lines = [" ".join(line.split()) for line in text.strip().splitlines()]
    return "\n".join(line for line in lines if line)


def _run(code: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(textwrap.dedent(code), "<task>", "exec"), {"__name__": "__task__"})  # noqa: S102 (свой код)
    return normalize(buf.getvalue())


def _build() -> dict[str, Task]:
    tasks = {}
    for i, (topic, title, code) in enumerate(_RAW):
        tid = f"q{i:02d}"
        tasks[tid] = Task(tid, title, topic, code, _run(code), round(-2.5 + i * 0.1, 2))
    return tasks


# Реестр всех опубликованных задач процесса. Меняется только через register_course/unregister_course.
CATALOG: dict[str, Task] = _build()
INITIAL_DIFFICULTY: dict[str, float] = {tid: t.difficulty for tid, t in CATALOG.items()}
TOPICS: list[str] = list(dict.fromkeys(t.topic for t in CATALOG.values()))   # темы встроенного курса


def course_tasks(course: str) -> dict[str, Task]:
    return {tid: t for tid, t in CATALOG.items() if t.course == course}


def course_topics(course: str) -> list[str]:
    return list(dict.fromkeys(t.topic for t in CATALOG.values() if t.course == course))


def unregister_course(course: str) -> None:
    for tid in [tid for tid, t in CATALOG.items() if t.course == course]:
        CATALOG.pop(tid, None)
        INITIAL_DIFFICULTY.pop(tid, None)


def register_course(course: dict) -> None:
    """Публикует задачи курса (dict из хранилища) в реестре. Черновики не регистрируются."""
    unregister_course(course["id"])
    if course.get("status") != "published":
        return
    for t in course.get("tasks", []):
        task = Task(
            id=t["id"], title=t["title"], topic=t.get("topic") or "Общее", code=t.get("code") or "",
            answer=t["answer"], difficulty=float(t.get("difficulty", 0.0)), course=course["id"],
            kind=t.get("kind", "short"), question=t.get("question") or QUESTION,
            options=tuple(t.get("options") or ()), explanation=t.get("explanation") or "",
            accept=tuple(t.get("accept") or ()),
        )
        CATALOG[task.id] = task
        INITIAL_DIFFICULTY[task.id] = task.difficulty


def _canonical(text: str) -> str:
    """Терпимость к форме записи: пробелы у скобок и запятых, кавычки ' и "."""
    return re.sub(r"\s*([,:\[\](){}])\s*", r"\1", normalize(text)).replace('"', "'")


def check_task(t: Task, answer: str) -> bool:
    if t.kind == "arena":
        from . import arena   # отложенный импорт: arena сама импортирует каталог
        return arena.check(t.id, answer)
    if t.kind == "choice":
        return normalize(answer) == normalize(t.answer)
    if t.kind == "short":
        given = normalize(answer).casefold()
        return any(given == normalize(a).casefold() for a in (t.answer, *t.accept))
    return _canonical(answer) == _canonical(t.answer)


def check(task_id: str, answer: str) -> bool:
    return check_task(CATALOG[task_id], answer)
