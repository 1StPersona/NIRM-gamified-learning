"""Синтетическая когорта студентов: профили разного уровня образования и знаний.

Данные СИНТЕТИЧЕСКИЕ: это не реальные студенты, а выборка из распределений, которые заданы ниже
как допущения исследования (их можно менять и проверять чувствительность выводов). Когорта нужна,
чтобы ИИ-студенты (simulation/llm_students.py, --profile cohort) отличались друг от друга так,
как отличаются группы реальных студентов: уровнем образования, опытом, набором освоенных тем и
скоростью обучения.

Как устроен профиль
  education      — одна из пяти групп (EDUCATION);
  experience     — опыт программирования на Python, месяцев;
  known_topics   — какие темы курса студент уже освоил. Тема осваивается с вероятностью,
                   которая зависит от группы образования и сложности темы (MASTERY);
  learn_after    — после скольких разборов задач новой темы студент её осваивает (1–3);
  segment        — слабый / средний / сильный по доле задач курса, темы которых освоены.

Запуск: python -m simulation.cohort --n 45 --seed 42  →  bench/results/cohort.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from services.gamification_api import catalog

# Темы курса по ступеням сложности (порядок как в каталоге задач).
TIERS = {
    "basic": ["Основы", "Строки", "Циклы"],
    "middle": ["Списки", "Функции", "Словари", "Генераторы списков", "Множества", "Исключения", "Рекурсия",
               "Области видимости"],
    "advanced": ["Изменяемость", "ООП"],
    "expert": ["Генераторы", "Замыкания", "Декораторы"],
}

# Группы образования: подпись, опыт (мин, макс, мес.), вероятности освоения тем по ступеням,
# распределение learn_after (1, 2, 3 разбора). Это допущения, а не измерения.
EDUCATION = {
    "school": ("ученик 11 класса, изучает информатику в школе", (1, 8),
               {"basic": 0.70, "middle": 0.20, "advanced": 0.05, "expert": 0.00}, (0.2, 0.4, 0.4)),
    "college": ("студент колледжа по ИТ-специальности", (6, 24),
                {"basic": 0.90, "middle": 0.50, "advanced": 0.15, "expert": 0.05}, (0.3, 0.4, 0.3)),
    "bachelor1": ("студент 1 курса бакалавриата по ИТ", (2, 12),
                  {"basic": 0.85, "middle": 0.40, "advanced": 0.10, "expert": 0.02}, (0.3, 0.4, 0.3)),
    "bachelor3": ("студент 3 курса бакалавриата по ИТ", (18, 36),
                  {"basic": 1.00, "middle": 0.85, "advanced": 0.50, "expert": 0.20}, (0.5, 0.4, 0.1)),
    "master_switch": ("магистрант, пришедший в ИТ из другой специальности", (0, 6),
                      {"basic": 0.60, "middle": 0.30, "advanced": 0.10, "expert": 0.05}, (0.5, 0.3, 0.2)),
}
SEGMENTS = (("weak", 0.45), ("medium", 0.80), ("strong", 1.01))


def task_share(known: list[str]) -> float:
    tasks = catalog.course_tasks(catalog.BUILTIN_COURSE).values()
    return sum(t.topic in known for t in tasks) / len(tasks)


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    groups = list(EDUCATION)
    rows = []
    for i in range(n):
        edu = groups[i % len(groups)]                      # поровну в каждой группе
        label, (lo, hi), mastery, learn = EDUCATION[edu]
        known = [topic for tier, topics in TIERS.items() for topic in topics if rng.random() < mastery[tier]]
        share = task_share(known)
        rows.append({
            "id": f"s{i:03d}",
            "education": edu,
            "education_ru": label,
            "experience": rng.randint(lo, hi),
            "learn_after": rng.choices((1, 2, 3), weights=learn)[0],
            "known_topics": known,
            "known_task_share": round(share, 3),
            "segment": next(name for name, cut in SEGMENTS if share < cut),
        })
    return rows


def save(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({**r, "known_topics": json.dumps(r["known_topics"], ensure_ascii=False)} for r in rows)


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["known_topics"] = json.loads(r["known_topics"])
        r["experience"], r["learn_after"] = int(r["experience"]), int(r["learn_after"])
        r["known_task_share"] = float(r["known_task_share"])
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Синтетическая когорта студентов")
    ap.add_argument("--n", type=int, default=45)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="bench/results/cohort.csv")
    a = ap.parse_args()
    rows = generate(a.n, a.seed)
    save(rows, Path(a.out))
    for edu in EDUCATION:
        sub = [r for r in rows if r["education"] == edu]
        segs = {s: sum(r["segment"] == s for r in sub) for s, _ in SEGMENTS}
        print(f"{edu:14} n={len(sub)}  доля задач по освоенным темам "
              f"{sum(r['known_task_share'] for r in sub) / len(sub):.2f}  сегменты {segs}")


if __name__ == "__main__":
    main()
