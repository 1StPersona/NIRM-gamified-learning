"""Сквозной тест веб-интерфейса в настоящем браузере (Playwright + Chromium).

Пропускается, если playwright не установлен. В CI ставится отдельным шагом.
Путь к браузеру можно задать переменной CHROMIUM_PATH.
"""
import os
import socket
import threading
import time

import pytest

pw = pytest.importorskip("playwright.sync_api")

import uvicorn  # noqa: E402

from services.gamification_api import catalog  # noqa: E402
from services.gamification_api.app import MemoryStore, app  # noqa: E402


@pytest.fixture(scope="module")
def base_url():
    app.state.store = MemoryStore()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    th.join(5)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        path = os.getenv("CHROMIUM_PATH")
        try:
            b = p.chromium.launch(executable_path=path) if path else p.chromium.launch()
        except Exception as e:  # браузер не скачан
            pytest.skip(f"Chromium недоступен: {e}")
        yield b
        b.close()


def open_page(browser, url, width=1180):
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.goto(url)
    return page, errors


def test_student_solves_task_and_sees_progress(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e")
    expect = pw.expect
    expect(page.locator("table.tbl tbody tr")).to_have_count(15)
    expect(page.locator(".list-footer")).to_contain_text("1–15 из 50")

    # «Следующее задание» открывает рекомендованную задачу
    page.get_by_role("button", name="Следующее задание").click()
    expect(page.locator("#answer")).to_be_visible()
    tid = page.url.rsplit("/", 1)[-1].split("?")[0]
    assert tid in catalog.CATALOG

    page.fill("#answer", "definitely wrong")
    page.get_by_role("button", name="Проверить").click()
    expect(page.locator("#t-out")).to_contain_text("Неверно, попытка 1")

    page.fill("#answer", catalog.CATALOG[tid].answer)
    page.get_by_role("button", name="Проверить").click()
    expect(page.locator("#t-out")).to_contain_text("Верно")
    expect(page.locator("#t-out")).to_contain_text("Первый шаг")
    expect(page.locator("#head-sub")).to_contain_text("Решено 1 из 50")

    # рейтинг: строка текущего пользователя выделена
    page.get_by_role("link", name="Рейтинг").click()
    expect(page.locator("tr.nq-me")).to_contain_text("e2e")

    # прогресс: значок получен, задача в истории
    page.get_by_role("link", name="Мой прогресс").click()
    expect(page.locator(".nq-badge.earned")).to_have_count(1)
    expect(page.locator("#hist")).to_contain_text(catalog.CATALOG[tid].title)
    assert not errors


def test_filters_live_in_address_and_empty_state(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e2#/tasks?q=zzzz")
    pw.expect(page.locator(".wx-empty-t")).to_have_text("Заданий по этому поиску нет")
    page.get_by_role("button", name="Сбросить фильтры").click()
    pw.expect(page.locator("table.tbl tbody tr")).to_have_count(15)
    page.get_by_role("button", name="Решённые", exact=True).click()
    pw.expect(page).to_have_url(f"{base_url}/app/?user=e2e2#/tasks?status=solved")
    assert not errors


def test_give_up_needs_inline_confirmation(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e3#/task/q30")
    page.get_by_role("button", name="Показать ответ").click()
    confirm = page.locator(".nq-confirm")
    pw.expect(confirm).to_be_visible()
    confirm.get_by_role("button", name="Показать ответ").click()
    pw.expect(page.locator(".nq-reveal")).to_have_text("120")
    pw.expect(page.locator("#t-status")).to_contain_text("Ответ показан")
    assert not errors


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_phone_width_has_no_horizontal_scroll(browser, base_url, theme):
    for route in ("#/tasks", "#/task/q48", "#/leaderboard", "#/progress", "#/group"):
        page, errors = open_page(browser, f"{base_url}/app/?user=e2e&role=teacher&theme={theme}{route}", width=390)
        page.wait_for_selector("#view > *")
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, route
        assert page.evaluate("document.documentElement.dataset.theme") == theme
        assert not errors
        page.close()


def test_control_condition_hides_game_layer(browser, base_url):
    import httpx
    httpx.put(f"{base_url}/api/teacher/students/ctrl/condition", json={"condition": "control"})
    page, errors = open_page(browser, f"{base_url}/app/?user=ctrl")
    pw.expect(page.locator("table.tbl tbody tr")).to_have_count(15)
    assert page.locator("thead th", has_text="Опыт").count() == 0
    assert page.locator("thead th", has_text="Шанс").count() == 0
    pw.expect(page.get_by_role("link", name="Рейтинг")).to_be_hidden()
    pw.expect(page.locator("#head-meta")).to_be_hidden()
    page.get_by_role("button", name="Следующее задание").click()
    pw.expect(page).to_have_url(f"{base_url}/app/?user=ctrl#/task/q00?src=recommended")
    page.fill("#answer", "14")
    page.get_by_role("button", name="Проверить").click()
    pw.expect(page.locator("#t-out")).to_contain_text("Верно")
    assert "XP" not in page.locator("#t-out").inner_text()
    assert not errors


def test_teacher_sees_group_and_changes_condition(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=teach&role=teacher#/group")
    pw.expect(page.locator("#g-sum .card")).to_have_count(4)
    row = page.locator("tr", has=page.locator('select[data-u="e2e"]'))
    pw.expect(row).to_be_visible()
    row.locator("select").select_option("static")
    pw.expect(page.locator("#g-msg")).to_contain_text("условие СГ")
    page.get_by_role("button", name="СГ", exact=True).click()
    pw.expect(page.locator('select[data-u="e2e"]')).to_have_value("static")
    # студент без роли преподавателя раздела не видит
    p2, _ = open_page(browser, f"{base_url}/app/?user=e2e#/group")
    pw.expect(p2.get_by_role("link", name="Группа")).to_be_hidden()
    assert not errors
