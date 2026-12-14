"""Движок «Код-арены»: робот на клетчатом поле и змейка.

Модуль без зависимостей. Он работает в двух местах:
- в дочернем процессе песочницы, где код студента управляет игрой. Исходник модуля передаётся туда текстом;
- в процессе сервиса, где действия студента воспроизводятся заново (replay_*).

Итог задачи считает только сервис по воспроизведению. Поэтому подмена состояния игры
в песочнице не даёт засчитать нерешённую задачу.
"""
from __future__ import annotations

import random

DIRS = {"up": (0, -1), "right": (1, 0), "down": (0, 1), "left": (-1, 0)}
ORDER = ["up", "right", "down", "left"]
MAX_ROBOT_ACTIONS = 300


class Stop(Exception):
    """Игра закончилась: робот врезался, змейка погибла или кончился лимит ходов."""


# ---------- робот ----------

class Robot:
    def __init__(self, level: dict):
        self.grid = [list(r) for r in level["grid"]]
        self.h, self.w = len(self.grid), len(self.grid[0])
        for y, row in enumerate(self.grid):
            for x, c in enumerate(row):
                if c == "R":
                    self.x, self.y = x, y
                    self.grid[y][x] = "."
        self.dir = level.get("dir", "right")
        self.stars = {(x, y) for y, row in enumerate(self.grid) for x, c in enumerate(row) if c == "*"}
        self.flag = next((x, y) for y, row in enumerate(self.grid) for x, c in enumerate(row) if c == "F")
        self.total_stars = len(self.stars)
        self.actions: list[str] = []
        self.crashed = False

    def _ahead(self) -> tuple[int, int]:
        dx, dy = DIRS[self.dir]
        return self.x + dx, self.y + dy

    def wall_ahead(self) -> bool:
        x, y = self._ahead()
        return not (0 <= x < self.w and 0 <= y < self.h) or self.grid[y][x] == "#"

    def at_flag(self) -> bool:
        return (self.x, self.y) == self.flag

    def _act(self, a: str) -> None:
        if self.crashed:
            raise Stop("Робот сломан после столкновения")
        if len(self.actions) >= MAX_ROBOT_ACTIONS:
            raise Stop(f"Больше {MAX_ROBOT_ACTIONS} команд: похоже на бесконечный цикл")
        self.actions.append(a)
        self.apply(a)
        if self.crashed:
            raise Stop("Робот врезался в стену")

    def apply(self, a: str) -> None:
        if a == "L":
            self.dir = ORDER[(ORDER.index(self.dir) - 1) % 4]
        elif a == "R":
            self.dir = ORDER[(ORDER.index(self.dir) + 1) % 4]
        elif a == "F":
            if self.wall_ahead():
                self.crashed = True
                return
            self.x, self.y = self._ahead()
            self.stars.discard((self.x, self.y))

    def frame(self) -> dict:
        return {"x": self.x, "y": self.y, "dir": self.dir, "stars": sorted(map(list, self.stars)),
                "crashed": self.crashed}

    def api(self) -> dict:
        """Функции, которые видит код студента."""
        return {
            "forward": lambda: self._act("F"), "left": lambda: self._act("L"), "right": lambda: self._act("R"),
            "wall_ahead": self.wall_ahead, "at_flag": self.at_flag,
            "stars_left": lambda: len(self.stars),
        }


def replay_robot(level: dict, actions: list[str]) -> dict:
    r = Robot(level)
    frames = [r.frame()]
    for a in actions[:MAX_ROBOT_ACTIONS]:
        if a not in ("F", "L", "R"):
            break
        r.apply(a)
        frames.append(r.frame())
        if r.crashed:
            break
    ok = not r.crashed and r.at_flag() and not r.stars
    if ok:
        msg = "Робот у флага" + (", все звёзды собраны" if r.total_stars else "")
    elif r.crashed:
        msg = "Робот врезался в стену"
    elif not r.at_flag():
        msg = "Робот не дошёл до флага"
    else:
        msg = f"Флаг взят, но осталось звёзд: {len(r.stars)}"
    return {"ok": ok, "message": msg, "frames": frames, "score": r.total_stars - len(r.stars)}


# ---------- змейка ----------

class Snake:
    def __init__(self, level: dict):
        self.w, self.h = level["size"]
        self.body = [tuple(p) for p in level["body"]]          # голова первая
        self.dir = level.get("dir", "right")
        self.goal = level["goal"]
        self.max_ticks = level.get("ticks", 400)
        self.rng = random.Random(level.get("seed", 1))
        self.walls = {tuple(p) for p in level.get("walls", [])}
        self.score = 0
        self.dead = ""
        self.food = self._place_food()
        self.ticks = 0

    def _place_food(self):
        free = [(x, y) for y in range(self.h) for x in range(self.w)
                if (x, y) not in self.body and (x, y) not in self.walls]
        return self.rng.choice(free) if free else None

    def apply(self, d: str) -> None:
        if d not in DIRS:
            self.dead = f"Неизвестное направление: {d!r}"
            return
        dx, dy = DIRS[d]
        hx, hy = self.body[0]
        nx, ny = hx + dx, hy + dy
        self.ticks += 1
        self.dir = d
        if not (0 <= nx < self.w and 0 <= ny < self.h) or (nx, ny) in self.walls:
            self.dead = "Змейка врезалась в стену"
            return
        grow = (nx, ny) == self.food
        body = self.body if grow else self.body[:-1]
        if (nx, ny) in body:
            self.dead = "Змейка укусила себя"
            return
        self.body = [(nx, ny), *body]
        if grow:
            self.score += 1
            self.food = self._place_food()

    @property
    def done(self) -> bool:
        return bool(self.dead) or self.score >= self.goal or self.ticks >= self.max_ticks or self.food is None

    def frame(self) -> dict:
        return {"body": [list(p) for p in self.body], "food": list(self.food) if self.food else None,
                "score": self.score, "dead": self.dead}

    def args(self) -> tuple:
        """Аргументы функции step(head, food, body, width, height) — копии, менять их бесполезно."""
        return (tuple(self.body[0]), tuple(self.food) if self.food else None,
                [tuple(p) for p in self.body], self.w, self.h)


def replay_snake(level: dict, moves: list[str]) -> dict:
    s = Snake(level)
    frames = [s.frame()]
    for d in moves:
        if s.done:
            break
        s.apply(d)
        frames.append(s.frame())
    ok = s.score >= s.goal
    if ok:
        msg = f"Съедено яблок: {s.score} из {s.goal}"
    elif s.dead:
        msg = f"{s.dead}. Яблок: {s.score} из {s.goal}"
    else:
        msg = f"Время вышло: яблок {s.score} из {s.goal}"
    return {"ok": ok, "message": msg, "frames": frames, "score": s.score}


# ---------- запуск в песочнице ----------

def sandbox_main(game: str, level: dict, code: str) -> dict:
    """Выполняется в дочернем процессе: запускает код студента и собирает его действия."""
    import contextlib
    import io
    import traceback

    out = io.StringIO()
    error = ""
    actions: list[str] = []
    try:
        if game == "robot":
            r = Robot(level)
            actions = r.actions
            env = {"__name__": "__arena__", **r.api()}
            with contextlib.redirect_stdout(out):
                try:
                    exec(compile(code, "<ваш код>", "exec"), env)   # noqa: S102 (песочница)
                except Stop as e:
                    error = str(e)
        else:
            s = Snake(level)
            env = {"__name__": "__arena__"}
            with contextlib.redirect_stdout(out):
                exec(compile(code, "<ваш код>", "exec"), env)   # noqa: S102 (песочница)
                step = env.get("step")
                if not callable(step):
                    raise NameError("Определите функцию step(head, food, body, width, height)")  # noqa: TRY004
                while not s.done:
                    d = step(*s.args())
                    d = d if isinstance(d, str) else repr(d)
                    actions.append(d)
                    s.apply(d)
    except Exception as e:   # noqa: BLE001 (ошибка в коде студента)
        tb = traceback.extract_tb(e.__traceback__)
        line = next((f.lineno for f in reversed(tb) if f.filename == "<ваш код>"), None)
        error = f"{type(e).__name__}: {e}" + (f" (строка {line})" if line else "")
    return {"actions": actions, "log": out.getvalue()[-2000:], "error": error}
