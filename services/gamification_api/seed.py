"""Демо-данные: синтетические студенты решают задачи 14 дней (NIRM_DEMO=1).

Модель та же, что в simulation/: у студента скрытая способность a ~ N(0, 1),
вероятность успеха попытки 1 / (1 + e^−(a − d)). Задачи выбирает адаптивный
алгоритм сервиса, неудача после 3 попыток означает «Сдаться».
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
    from .app import _next_task, process  # поздний импорт: app импортирует seed в lifespan

    if await store.users_total():
        return  # уже есть данные (например, в Redis) — не дублируем
    rng = random.Random(rng_seed)
    ability = {name: rng.gauss(0.2, 1.0) for name in STUDENTS}
    diligence = {name: rng.uniform(0.35, 0.95) for name in STUDENTS}
    start = datetime.now(timezone.utc).date() - timedelta(days=days)
    for day in range(days):
        for name in STUDENTS:
            if rng.random() > diligence[name]:
                continue
            for k in range(rng.randint(2, 6)):
                now = datetime.combine(start + timedelta(days=day), time(9 + k, rng.randint(0, 59)), timezone.utc)
                s = await store.get_state(name)
                tid = await _next_task(store, s.theta, s.solved | s.revealed)
                if tid in s.solved or tid in s.revealed:
                    break  # всё решено
                p = 1 / (1 + math.exp(-(ability[name] - catalog.CATALOG[tid].difficulty)))
                for attempt in range(1, 4):
                    if rng.random() < p:
                        await process(store, name, tid, True, attempt, now=now)
                        break
                else:
                    await process(store, name, tid, False, 3, now=now, reveal=True)
