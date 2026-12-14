"""«Код-арена»: интерактивные задачи, в которых код студента управляет роботом или змейкой.

Код студента выполняется в отдельном процессе (python -I, лимиты CPU и памяти, как у песочницы курсов).
Процесс возвращает только список действий. Сервис воспроизводит их своим движком (arena_engine),
по этому воспроизведению решает, пройдена ли задача, и отдаёт кадры для анимации в браузере.
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from . import arena_engine as eng
from . import catalog

COURSE = "arena"
COURSE_INFO = {
    "id": COURSE, "title": "Код-арена: робот и змейка",
    "description": "Интерактивные задачи: пишите код на Python и смотрите, как он управляет роботом "
                   "в лабиринте и змейкой на поле. Циклы, условия и функции на живых примерах.",
    "status": "published", "readonly": True, "source": "builtin", "credits": 4, "created_by": "",
    "teacher": "Questory",
}
_ENGINE_SRC = Path(eng.__file__).read_text(encoding="utf-8")

ROBOT_API = ("Команды: forward() — шаг вперёд, left() и right() — поворот на месте. "
             "Датчики: wall_ahead() — впереди стена, at_flag() — робот на флаге, stars_left() — сколько звёзд осталось.")
SNAKE_API = ("Напишите функцию step(head, food, body, width, height). Она вызывается на каждом ходу и возвращает "
             "направление: \"up\", \"down\", \"left\" или \"right\". head и food — пары (x, y), x растёт вправо, "
             "y растёт вниз; body — список клеток змейки, голова первая.")

# id, тема, название, сложность, игра, уровень, условие, заготовка, эталон
LEVELS: list[dict] = [
    {
        "id": "a01", "topic": "Робот: команды", "title": "Первые шаги", "difficulty": -2.0, "game": "robot",
        "level": {"grid": ["#######", "#R...F#", "#######"], "dir": "right"},
        "goal": "Доведите робота до флага.",
        "starter": "# Робот смотрит вправо. Флаг в 4 клетках впереди.\nforward()\n",
        "solution": "for _ in range(4):\n    forward()\n",
    },
    {
        "id": "a02", "topic": "Робот: команды", "title": "Поворот за угол", "difficulty": -1.6, "game": "robot",
        "level": {"grid": ["######", "#R...#", "####.#", "####.#", "####F#", "######"], "dir": "right"},
        "goal": "Пройдите коридор с поворотом и встаньте на флаг.",
        "starter": "forward()\nforward()\n# теперь нужно повернуть\n",
        "solution": "forward()\nforward()\nforward()\nright()\nforward()\nforward()\nforward()\n",
    },
    {
        "id": "a03", "topic": "Робот: циклы", "title": "Лестница", "difficulty": -1.0, "game": "robot",
        "level": {"grid": ["########", "#R######", "#..#####", "##..####", "###..###", "####..##",
                           "#####.F#", "########"], "dir": "down"},
        "goal": "Спуститесь по лестнице к флагу. Ступени одинаковые, поэтому удобен цикл for.",
        "starter": "# одна ступенька: шаг вниз, поворот, шаг вправо, поворот обратно\nfor _ in range(5):\n    pass\n",
        "solution": "for _ in range(5):\n    forward()\n    left()\n    forward()\n    right()\n",
    },
    {
        "id": "a04", "topic": "Робот: циклы", "title": "Звёздная дорожка", "difficulty": -0.5, "game": "robot",
        "level": {"grid": ["##########", "#R*.*.*.*#", "########.#", "#F*.*.*..#", "##########"], "dir": "right"},
        "goal": "Соберите все звёзды и встаньте на флаг. Звезда собирается, когда робот встаёт на её клетку.",
        "starter": "def go(steps):\n    for _ in range(steps):\n        forward()\n\ngo(7)\n",
        "solution": "def go(steps):\n    for _ in range(steps):\n        forward()\n\ngo(7)\nright()\ngo(2)\nright()\ngo(7)\n",
    },
    {
        "id": "a05", "topic": "Робот: условия", "title": "Лабиринт", "difficulty": 0.0, "game": "robot",
        "level": {"grid": ["#########", "#R..#...#", "###.#.#.#", "#...#.#.#", "#.###.#.#",
                           "#.....#F#", "#########"], "dir": "right"},
        "goal": "Найдите выход из лабиринта. Подсказка: идите вдоль правой стены, проверяя её датчиком.",
        "starter": "while not at_flag():\n    if wall_ahead():\n        left()\n    else:\n        forward()\n",
        "solution": ("while not at_flag():\n    right()\n    if wall_ahead():\n        left()\n"
                     "        if wall_ahead():\n            left()\n            if wall_ahead():\n                left()\n"
                     "    forward()\n"),
    },
    {
        "id": "a06", "topic": "Змейка", "title": "Змейка: первое яблоко", "difficulty": 0.3, "game": "snake",
        "level": {"size": [10, 10], "body": [[2, 5], [1, 5]], "dir": "right", "goal": 3, "seed": 7, "ticks": 200},
        "goal": "Съешьте 3 яблока. Сначала доберитесь до яблока по горизонтали, потом по вертикали.",
        "starter": ('def step(head, food, body, width, height):\n    hx, hy = head\n    fx, fy = food\n'
                    '    if fx > hx:\n        return "right"\n    # допишите остальные случаи\n    return "right"\n'),
        "solution": ('def step(head, food, body, width, height):\n    hx, hy = head\n    fx, fy = food\n'
                     '    if fx > hx:\n        return "right"\n    if fx < hx:\n        return "left"\n'
                     '    if fy > hy:\n        return "down"\n    return "up"\n'),
    },
    {
        "id": "a07", "topic": "Змейка", "title": "Змейка: не кусай себя", "difficulty": 0.9, "game": "snake",
        "level": {"size": [12, 12], "body": [[3, 6], [2, 6], [1, 6]], "dir": "right", "goal": 12, "seed": 21,
                  "ticks": 900},
        "goal": "Съешьте 12 яблок. Змейка растёт, поэтому выбирайте только безопасный ход: не в стену и не в своё тело.",
        "starter": ('MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}\n\n'
                    'def safe(cell, body, width, height):\n    x, y = cell\n'
                    '    return 0 <= x < width and 0 <= y < height and cell not in body[:-1]\n\n'
                    'def step(head, food, body, width, height):\n    # 1) соберите ходы, которые ведут к яблоку\n'
                    '    # 2) из них выберите безопасный, иначе любой безопасный\n    return "right"\n'),
        "solution": ('MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}\n\n'
                     'def safe(cell, body, width, height):\n    x, y = cell\n'
                     '    return 0 <= x < width and 0 <= y < height and cell not in body[:-1]\n\n'
                     'def free_space(start, body, width, height):\n    seen, stack = {start}, [start]\n'
                     '    while stack:\n        x, y = stack.pop()\n        for dx, dy in MOVES.values():\n'
                     '            c = (x + dx, y + dy)\n            if c not in seen and safe(c, body, width, height):\n'
                     '                seen.add(c)\n                stack.append(c)\n    return len(seen)\n\n'
                     'def step(head, food, body, width, height):\n    hx, hy = head\n    options = []\n'
                     '    for name, (dx, dy) in MOVES.items():\n        cell = (hx + dx, hy + dy)\n'
                     '        if safe(cell, body, width, height):\n'
                     '            dist = abs(cell[0] - food[0]) + abs(cell[1] - food[1])\n'
                     '            room = free_space(cell, [cell] + body, width, height)\n'
                     '            options.append((room < len(body), dist, name))\n'
                     '    if not options:\n        return "up"\n    return min(options)[2]\n'),
    },
    {
        "id": "a08", "topic": "Змейка", "title": "Змейка: стены на поле", "difficulty": 1.5, "game": "snake",
        "level": {"size": [14, 12], "body": [[2, 2], [1, 2]], "dir": "right", "goal": 15, "seed": 5, "ticks": 1500,
                  "walls": [[6, y] for y in range(3, 9)] + [[x, 9] for x in range(9, 13)]},
        "goal": "Съешьте 15 яблок на поле со стенами. Добавьте стены в проверку безопасности: "
                "клетку стены можно узнать через переменную WALLS, она уже задана.",
        "starter": ('WALLS = {(6, y) for y in range(3, 9)} | {(x, 9) for x in range(9, 13)}\n\n'
                    'def step(head, food, body, width, height):\n    return "right"\n'),
        "solution": ('from collections import deque\n\n'
                     'WALLS = {(6, y) for y in range(3, 9)} | {(x, 9) for x in range(9, 13)}\n'
                     'MOVES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}\n\n'
                     'def free(c, blocked, width, height):\n'
                     '    return 0 <= c[0] < width and 0 <= c[1] < height and c not in blocked and c not in WALLS\n\n'
                     'def reach(start, blocked, width, height):\n    seen, q = {start}, deque([start])\n'
                     '    while q:\n        x, y = q.popleft()\n        for dx, dy in MOVES.values():\n'
                     '            c = (x + dx, y + dy)\n            if c not in seen and free(c, blocked, width, height):\n'
                     '                seen.add(c)\n                q.append(c)\n    return seen\n\n'
                     'def dist(start, goal, blocked, width, height):\n    seen, q = {start: 0}, deque([start])\n'
                     '    while q:\n        c = q.popleft()\n        if c == goal:\n            return seen[c]\n'
                     '        for dx, dy in MOVES.values():\n            n = (c[0] + dx, c[1] + dy)\n'
                     '            if n not in seen and free(n, blocked, width, height):\n'
                     '                seen[n] = seen[c] + 1\n                q.append(n)\n    return 10 ** 6\n\n'
                     'def step(head, food, body, width, height):\n    best = None\n'
                     '    for name, (dx, dy) in MOVES.items():\n        c = (head[0] + dx, head[1] + dy)\n'
                     '        blocked = set(body[:-1])\n        if not free(c, blocked, width, height):\n            continue\n'
                     '        room = len(reach(c, blocked | {c}, width, height))\n'
                     '        key = (room < len(body) + 2, dist(c, food, blocked, width, height), -room)\n'
                     '        if best is None or key < best[0]:\n            best = (key, name)\n'
                     '    return best[1] if best else "up"\n'),
    },
]
BY_ID = {lv["id"]: lv for lv in LEVELS}


def register() -> None:
    """Публикует задачи арены в общем каталоге: Эло, опыт и значки работают так же, как для других задач."""
    for lv in LEVELS:
        api = ROBOT_API if lv["game"] == "robot" else SNAKE_API
        catalog.CATALOG[lv["id"]] = catalog.Task(
            id=lv["id"], title=lv["title"], topic=lv["topic"], code=lv["starter"], answer=lv["solution"],
            difficulty=lv["difficulty"], course=COURSE, kind="arena", question=f'{lv["goal"]}\n\n{api}',
            explanation="Это одно из возможных решений. Ваше может быть другим, если проходит уровень.",
        )
        catalog.INITIAL_DIFFICULTY[lv["id"]] = lv["difficulty"]


def level_public(tid: str) -> dict:
    lv = BY_ID[tid]
    return {"game": lv["game"], "level": lv["level"], "goal": lv["goal"]}


def _limits():  # pragma: no cover (выполняется в дочернем процессе)
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    except (ImportError, ValueError, OSError):
        pass


def _sandbox(game: str, level: dict, code: str, timeout: float = 5.0) -> dict:
    marker = secrets.token_hex(8)
    script = (_ENGINE_SRC + "\n\nimport json as _j, sys as _s\n_r = sandbox_main(" + repr(game) + ", "
              + repr(level) + ", _s.stdin.read())\n_s.__stdout__.write(" + repr(marker) + " + _j.dumps(_r))\n")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-c", script], input=code, cwd=tmp, env={"PYTHONIOENCODING": "utf-8"},
                capture_output=True, text=True, timeout=timeout, check=False,
                preexec_fn=_limits if os.name == "posix" else None,
            )
        except subprocess.TimeoutExpired:
            return {"actions": [], "log": "", "error": f"Код выполнялся дольше {timeout:g} с: проверьте циклы"}
    if marker not in r.stdout:
        why = "Код превысил лимит времени или памяти" if r.returncode < 0 else \
            ((r.stderr.strip().splitlines() or ["ошибка запуска"])[-1])
        return {"actions": [], "log": "", "error": why}
    try:
        res = json.loads(r.stdout.rsplit(marker, 1)[1])
    except ValueError:
        return {"actions": [], "log": "", "error": "Не удалось прочитать результат запуска"}
    acts = res.get("actions")
    res["actions"] = [str(a)[:16] for a in acts][:5000] if isinstance(acts, list) else []
    return res


def run(tid: str, code: str) -> dict:
    """Запуск кода на уровне: кадры для анимации и итог (ok)."""
    lv = BY_ID[tid]
    box = _sandbox(lv["game"], lv["level"], code)
    rep = (eng.replay_robot if lv["game"] == "robot" else eng.replay_snake)(lv["level"], box["actions"])
    if box.get("error") and not rep["ok"]:
        rep["message"] = box["error"] if "врезал" not in box["error"] else rep["message"]
    rep["error"] = box.get("error") or ""
    rep["log"] = str(box.get("log") or "")[-2000:]
    return rep


def check(tid: str, code: str) -> bool:
    return tid in BY_ID and run(tid, code)["ok"]
