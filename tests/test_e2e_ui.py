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
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e#/tasks")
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
    expect(page.locator("li.nq-me")).to_contain_text("e2e")

    # личный кабинет: значок получен, задача в истории
    page.get_by_role("link", name="Личный кабинет").click()
    expect(page.locator(".nq-person-name")).to_have_text("e2e")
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
    routes = [("teacher", r) for r in ("#/home", "#/group", "#/admin", "#/admin/import", "#/admin/python", "#/admin/new",
                                       "#/analytics", "#/cabinet")]
    routes += [("student", r) for r in ("#/home", "#/enroll", "#/learn", "#/tasks", "#/task/q48", "#/leaderboard", "#/cabinet",
                                        "#/analytics", "#/task/a05", "#/task/a08")]
    routes += [("admin", r) for r in ("#/home", "#/semesters", "#/semesters/new", "#/groups", "#/groups/new", "#/users", "#/catalog",
                                      "#/cabinet")]
    for role, route in routes:
        page, errors = open_page(browser, f"{base_url}/app/?user=e2e-{role}&role={role}&theme={theme}{route}", width=390)
        page.wait_for_selector("#view > *")
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, (role, route)
        assert page.evaluate("document.documentElement.dataset.theme") == theme
        assert not errors
        page.close()


def test_control_condition_hides_game_layer(browser, base_url):
    import httpx
    httpx.put(f"{base_url}/api/teacher/students/ctrl/condition", json={"condition": "control"})
    page, errors = open_page(browser, f"{base_url}/app/?user=ctrl#/tasks")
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
    pw.expect(page.locator("#g-msg")).to_contain_text("«Статическая»")
    page.get_by_role("button", name="Статическая", exact=True).click()
    pw.expect(page.locator('select[data-u="e2e"]')).to_have_value("static")
    # студент без роли преподавателя раздела не видит
    p2, _ = open_page(browser, f"{base_url}/app/?user=e2e#/group")
    pw.expect(p2.get_by_role("link", name="Группа")).to_be_hidden()
    assert not errors


def test_tabs_do_not_scroll_vertically(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e&role=teacher#/tasks")
    page.wait_for_selector("table.tbl")
    tabs = page.locator(".hr-tabs")
    assert tabs.evaluate("el => el.scrollHeight <= el.clientHeight")
    assert tabs.evaluate("el => getComputedStyle(el).overflowY") == "hidden"
    assert not errors


def test_teacher_builds_course_and_student_solves_it(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=prof&role=teacher#/admin")
    expect = pw.expect
    expect(page.locator("#a-list tbody tr")).to_have_count(21)           # Python, Код-арена и 19 стартовых курсов преподавателя
    page.get_by_role("link", name="Новый курс").click()
    page.fill("input[name=title]", "Структуры данных")
    page.get_by_role("button", name="Создать черновик").click()
    form = page.locator("[data-task-form]")
    expect(form).to_be_visible()                                         # редактор первой задачи открыт сразу
    form.locator("label.nq-kind", has_text="Выбор варианта").click()
    form.locator("input[name=title]").fill("Стек")
    form.locator("input[name=topic]").fill("Линейные структуры")
    form.locator("textarea[name=question]").fill("Какая структура работает по принципу LIFO?")
    form.get_by_role("button", name="+ Вариант").click()
    opts = form.locator("[data-opt]")
    expect(opts).to_have_count(3)
    for i, v in enumerate(["Очередь", "Стек", "Дек"]):
        opts.nth(i).fill(v)
    form.locator(".nq-optrow").nth(1).locator("input[name=correct]").check()
    expect(form.locator("[data-preview]")).to_contain_text("Дек")       # предпросмотр живой
    form.locator("textarea[name=explanation]").fill("Last in, first out")
    form.get_by_role("button", name="Добавить и создать ещё").click()
    expect(page.locator(".toast.success")).to_contain_text("Задача добавлена")
    form = page.locator("[data-task-form]")                              # вторая: вывод кода с запуском
    expect(form.locator("input[name=title]")).to_have_value("")
    form.locator("label.nq-kind", has_text="Что выведет код").click()
    form.locator("input[name=title]").fill("Срез")
    form.locator("textarea[name=code]").fill("print([1, 2, 3][::-1])")
    form.get_by_role("button", name="Запустить и взять ответ").click()
    expect(form.locator(".nq-reveal")).to_have_text("[3, 2, 1]")
    form.get_by_role("button", name="Добавить задачу").click()
    expect(page.locator(".nq-ctask[data-tid]")).to_have_count(2)

    page.locator("label", has=page.locator("#c-pub")).click()
    expect(page.locator(".toast.success")).to_contain_text("Курс опубликован")
    assert not errors

    st, errors2 = open_page(browser, f"{base_url}/app/?user=learner#/tasks")
    st.locator("#f-course").select_option(label="Структуры данных · 2")
    expect(st.locator("table.tbl tbody tr")).to_have_count(2)
    st.get_by_role("link", name="Стек").click()
    st.get_by_label("Стек").check()
    st.get_by_role("button", name="Проверить").click()
    expect(st.locator("#t-out")).to_contain_text("Верно")
    expect(st.locator(".nq-explain")).to_have_text("Last in, first out")
    st.get_by_role("link", name="Личный кабинет").click()
    expect(st.locator(".nq-courses")).to_contain_text("Решено 1 из 2")
    assert not errors2


def test_syllabus_upload_without_ai_creates_draft(browser, base_url, monkeypatch, tmp_path):
    from services.gamification_api import courses

    async def no_ai(*a):
        raise TypeError("Could not resolve authentication method")
    monkeypatch.setattr(courses, "ai_generate", no_ai)
    f = tmp_path / "syllabus.txt"
    f.write_text("Силлабус: Компьютерные сети\nНеделя 1. Модель OSI\nНеделя 2. TCP и UDP\n", encoding="utf-8")
    page, errors = open_page(browser, f"{base_url}/app/?user=prof&role=teacher#/admin/import")
    page.set_input_files("#s-file", str(f))
    pw.expect(page.locator("#s-name")).to_have_text("syllabus.txt")
    page.get_by_role("button", name="Составить курс").click()
    pw.expect(page.locator(".nq-task-h h2")).to_have_text("Компьютерные сети", timeout=10000)
    pw.expect(page.locator(".toast.success")).to_contain_text("ANTHROPIC_API_KEY")
    pw.expect(page.locator(".nq-topics .chip")).to_have_count(2)
    assert not errors


def test_keycloak_mode_shows_login_and_starts_pkce(browser, base_url, monkeypatch):
    monkeypatch.setenv("OIDC_ISSUER", "http://kc.invalid/realms/nirm")
    page, errors = open_page(browser, f"{base_url}/app/#/tasks")
    pw.expect(page.get_by_role("button", name="Войти через Keycloak")).to_be_visible()
    pw.expect(page.locator("#shell")).to_be_hidden()
    seen = []
    page.route("http://kc.invalid/**", lambda route: (seen.append(route.request.url), route.fulfill(body="ok")))
    page.get_by_role("button", name="Войти через Keycloak").click()
    page.wait_for_timeout(500)
    assert seen and seen[0].startswith("http://kc.invalid/realms/nirm/protocol/openid-connect/auth?")
    assert "code_challenge_method=S256" in seen[0] and "client_id=nirm-web" in seen[0]
    assert not errors


def test_home_is_default_and_continues_course(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=homer")
    pw.expect(page.locator(".nq-hero")).to_be_visible()
    pw.expect(page.locator("#head-title")).to_contain_text("homer")
    pw.expect(page.locator(".nq-nav.active")).to_have_text("Главная")
    assert not page.locator("#btn-next").is_visible()
    # новый студент сначала выбирает курсы на семестр
    page.get_by_role("link", name="Перейти к записи").click()
    pw.expect(page.locator(".nq-credit-top")).to_contain_text("0")
    page.locator("[data-enroll='python']").click()
    pw.expect(page.locator(".nq-credit-top")).to_contain_text("6")
    pw.expect(page.locator(".nq-mine-chip")).to_contain_text("Python")
    page.get_by_role("link", name="Главная").first.click()
    pw.expect(page.locator(".nq-course").first).to_be_visible()
    page.get_by_role("link", name="Начать").click()
    pw.expect(page.locator("#answer")).to_be_visible()
    assert "src=recommended" in page.url or "src=explore" in page.url
    assert not errors


def test_arena_robot_runs_animation_and_counts_solution(browser, base_url):
    from services.gamification_api import arena
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-arena#/task/a01")
    page.wait_for_selector("#ar-canvas")
    expect = pw.expect
    expect(page.locator("#head-title")).to_have_text("Код-арена: робот и змейка")
    # неудачный запуск: подсказка, задача остаётся открытой
    page.fill("#ar-code", "forward()")
    page.click("#ar-run")
    expect(page.locator("#ar-ov")).to_contain_text("не дошёл", timeout=8000)
    expect(page.locator("#t-status")).to_contain_text("Новая")
    page.fill("#ar-code", arena.BY_ID["a01"]["solution"])
    page.click("[data-sp='4']")
    page.click("#ar-run")
    expect(page.locator("#ar-ov")).to_contain_text("Уровень пройден", timeout=8000)
    expect(page.locator("#t-out")).to_contain_text("XP", timeout=8000)
    expect(page.locator("#t-status")).to_contain_text("Решена")
    assert not errors


def test_analytics_page_for_student_and_teacher(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-an#/analytics")
    expect = pw.expect
    expect(page.locator(".nq-kpi")).to_have_count(4)
    expect(page.locator(".nq-heat")).to_be_visible()
    expect(page.locator(".nq-topic-row").first).to_be_visible()
    page2, errors2 = open_page(browser, f"{base_url}/app/?user=e2e-t&role=teacher#/analytics?scope=group")
    expect(page2.locator(".filter-pill.active")).to_have_text("Группа")
    expect(page2.locator(".nq-kpi").first).to_contain_text("Студентов")
    assert not errors and not errors2


def test_theme_toggle_is_remembered(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-theme#/home")
    page.wait_for_selector("#view > *")
    before = page.evaluate("document.documentElement.dataset.theme")
    page.click("#btn-theme")
    after = page.evaluate("document.documentElement.dataset.theme")
    assert {before, after} == {"light", "dark"}
    page.reload()
    page.wait_for_selector("#view > *")
    assert page.evaluate("document.documentElement.dataset.theme") == after   # выбор сохранился
    assert page.get_attribute("#btn-theme", "aria-pressed") == str(after == "dark").lower()
    assert not errors


def test_three_cabinets_have_their_own_menus(browser, base_url):
    menus = {"student": "Рейтинг", "teacher": "Мои курсы", "admin": "Группы"}
    for role, item in menus.items():
        page, errors = open_page(browser, f"{base_url}/app/?user=menu-{role}&role={role}")
        pw.expect(page.locator(".nq-nav", has_text=item)).to_be_visible()
        others = [v for k, v in menus.items() if k != role]
        for o in others:
            assert page.locator(".nq-nav", has_text=o).count() == 0, (role, o)
        assert not errors
    # админ не попадает в чужие экраны: «Задания» превращаются в его обзор
    page, _ = open_page(browser, f"{base_url}/app/?user=menu-admin&role=admin#/tasks")
    pw.expect(page.locator(".nq-nav.active")).to_have_text("Обзор")


def test_admin_creates_group_and_adds_student(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=adm&role=admin#/groups/new")
    page.fill("input[name=name]", "ИС-99")
    page.fill("input[name=credit_limit]", "24")
    page.get_by_role("button", name="Создать группу").click()
    pw.expect(page.locator(".nq-task-h")).to_contain_text("ИС-99")
    page.locator("#g-pick input").first.check()
    page.get_by_role("button", name="Добавить отмеченных").click()
    pw.expect(page.locator(".nq-task-h")).to_contain_text("1 студент")
    assert not errors


def test_study_consent_pretest_and_surveys(browser, base_url, monkeypatch):
    """Эксперимент: задания закрыты до согласия и входного теста, итоговый этап открывает преподаватель."""
    from services.gamification_api import experiment
    monkeypatch.setenv("NIRM_EXPERIMENT", "1")
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-study#/tasks", width=390)
    expect = pw.expect
    expect(page.locator("h2")).to_have_text("Согласие на участие в исследовании")
    page.get_by_role("button", name="Я прочитал(а) и согласен(на) участвовать").click()
    expect(page.locator("h2")).to_have_text("Входной тест")
    send = page.get_by_role("button", name="Отправить ответы")
    expect(send).to_be_disabled()
    for it in experiment.TESTS["pre"]["items"]:
        page.locator(f'input[name="{it["id"]}"][value="{it["answer"]}"]').check()
    expect(send).to_be_enabled()
    send.click()
    expect(page.locator("h2")).to_have_text("Спасибо, входной тест пройден")
    expect(page.locator(".nq-study")).to_contain_text("10 из 10")
    # преподаватель открывает итоговый этап
    teacher, t_err = open_page(browser, f"{base_url}/app/?user=t-study&role=teacher#/group")
    expect(teacher.locator("#st-phase")).not_to_be_checked()
    teacher.locator("label.nq-switch:has(#st-phase)").click()
    expect(teacher.locator("label.nq-switch:has(#st-phase)")).to_contain_text("открыт")
    page.goto(f"{base_url}/app/?user=e2e-study#/home")
    page.reload()
    page.locator(".nq-study-banner").get_by_role("link", name="Начать").click()
    expect(page.locator("h2")).to_have_text("Итоговый тест")
    for it in experiment.TESTS["post"]["items"]:
        page.locator(f'input[name="{it["id"]}"]').first.check()
    page.get_by_role("button", name="Отправить ответы").click()
    for inst in ("imi", "sus"):
        expect(page.locator("h2")).to_have_text(experiment.SURVEYS[inst]["title"])
        for row in page.locator(".nq-likert-row").all():
            row.locator("label").nth(2).click()
        page.get_by_role("button", name="Отправить", exact=True).click()
    expect(page.locator("h2")).to_have_text("Спасибо за участие!")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors and not t_err


def test_admin_sets_semester_dates_and_student_sees_stage(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-adm&role=admin#/semesters/new")
    f = page.locator("#s-form")
    f.locator("input[name=name]").fill("Весна E2E")
    f.locator("input[name=reg_from]").fill("2020-01-01")
    f.locator("input[name=reg_to]").fill("2099-01-10")
    pw.expect(page.locator("#s-preview .nq-timeline li")).to_have_count(4)
    f.get_by_role("button", name="Создать семестр").click()
    row = page.locator("tr", has_text="Весна E2E")
    pw.expect(row).to_contain_text("Идёт регистрация")
    pw.expect(row).to_contain_text("17 янв")                            # неделя замены по умолчанию +7 дней
    assert not errors


def test_student_reads_theory_then_goes_to_topic_tasks(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=e2e-reader#/task/q00")
    page.locator(".nq-theory-link").click()
    pw.expect(page.locator(".nq-lesson h2")).to_have_text("Выражения, типы и print")
    pw.expect(page.locator(".nq-prose pre")).to_have_count(1)
    pw.expect(page.locator(".nq-toc .nq-toc-n.read")).to_have_count(1)        # глава отмечена прочитанной
    page.get_by_role("link", name="Дальше: Строки: индексы, срезы, методы →").click()
    pw.expect(page.locator(".nq-lesson .nq-eyebrow")).to_contain_text("Строки")
    page.get_by_role("link", name="Решать задачи темы · 7").click()
    pw.expect(page.locator("#f-topic")).to_have_value("Строки")
    assert not errors


def test_empty_route_opens_home_not_tasks(browser, base_url):
    page, errors = open_page(browser, f"{base_url}/app/?user=homer2#/")
    pw.expect(page.locator(".nq-nav.active")).to_have_text("Главная")
    assert not errors
