"""Общие настройки тестов.

- Тесты по умолчанию работают в режиме разработки без входа (NIRM_DEV_NO_AUTH=1); проверки
  Keycloak и закрытого режима явно меняют окружение через monkeypatch.
- TEST_DATABASE_URL включает тесты PostgreSQL (tests/test_pg_store.py). Если ещё и PG_FULL=1,
  весь набор API-тестов прогоняется на PostgreSQL: вместо MemoryStore тесты получают
  PostgresStore на чистой базе (схемы создаются заново).
"""
import os

os.environ.setdefault("NIRM_DEV_NO_AUTH", "1")
os.environ.setdefault("NIRM_SEED_SEMESTERS", "0")   # без сроков запись открыта; сроки задают сами тесты семестров

PG = os.getenv("TEST_DATABASE_URL")

if PG and os.getenv("PG_FULL") == "1":
    import psycopg

    from services.gamification_api import app as app_mod
    from services.gamification_api import pgstore, store

    def _fresh_pg():
        with psycopg.connect(PG, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS exp CASCADE; DROP SCHEMA IF EXISTS gam CASCADE; DROP SCHEMA IF EXISTS edu CASCADE")
        return pgstore.PostgresStore(PG)

    store.MemoryStore = _fresh_pg
    app_mod.MemoryStore = _fresh_pg
