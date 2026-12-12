/* Квесты по Python: экран приложения для iframe портала Workspace.
   Без библиотек и внешних ресурсов. Адрес экрана живёт в hash: #/tasks?status=open&page=2, #/task/q12 … */
"use strict";

(function () {
  const $view = document.getElementById("view");
  const $sub = document.getElementById("head-sub");
  const $meta = document.getElementById("head-meta");
  const $next = document.getElementById("btn-next");
  const inFrame = window.parent !== window;
  // в iframe портала навигацию даёт портал: свой сайдбар не показываем, остаются вкладки
  if (inFrame) document.documentElement.classList.add("in-frame");
  const qs = new URLSearchParams(location.search);
  const fmt = new Intl.NumberFormat("ru-RU");

  const S = {
    user: qs.get("user") || localStorage.getItem("nq.user") || "demo",
    profile: null,
    recommended: null,
    lastList: "#/tasks",
    renderId: 0,
    // Без Keycloak роль задаёт портал (init) или ?role=teacher|admin, токен нужен, только если задан TEACHER_TOKEN.
    // С Keycloak роль и пользователь берутся из токена (см. /api/me).
    role: ["teacher", "admin"].includes(qs.get("role")) ? qs.get("role") : "student",
    token: qs.get("token") || sessionStorage.getItem("nq.token") || "",
    course: localStorage.getItem("nq.course") || "python",
    courses: null,
  };
  const isStaff = () => S.role === "teacher" || S.role === "admin";
  if (qs.get("token")) sessionStorage.setItem("nq.token", qs.get("token"));
  const gamified = () => !S.profile || S.profile.gamified;
  const adaptiveUi = () => !S.profile || S.profile.adaptive;

  // ---------- мост с порталом ----------
  function post(msg) { if (inFrame) window.parent.postMessage(msg, "*"); }
  window.addEventListener("message", (e) => {
    const m = e.data || {};
    if (e.source !== window.parent) return;
    if (m.type === "init" || m.type === "theme") {
      if (m.theme === "dark" || m.theme === "light") document.documentElement.dataset.theme = m.theme;
    }
    if (m.type === "init" && !AUTH.on && ["student", "teacher", "admin"].includes(m.role) && m.role !== S.role) {
      S.role = m.role; if (m.teacherToken) S.token = m.teacherToken; route();
    }
    if (m.type === "init" && !AUTH.on && m.user && /^[\w.@-]{1,64}$/u.test(m.user) && m.user !== S.user) {
      S.user = m.user; S.profile = null; route();
    }
    if (m.type === "logout") { localStorage.removeItem("nq.user"); $view.innerHTML = ""; }
  });
  if (inFrame) {
    new ResizeObserver(() => post({ type: "resize", height: document.documentElement.scrollHeight }))
      .observe(document.body);
  }

  // ---------- утилиты ----------
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const n = (x) => fmt.format(x);
  const pct = (p) => Math.round(p * 100) + " %";
  const plural = (k, one, few, many) => {
    const a = Math.abs(k) % 100, b = a % 10;
    if (a > 10 && a < 20) return many;
    if (b > 1 && b < 5) return few;
    return b === 1 ? one : many;
  };
  const ICON = {
    search: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    back: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M19 12H5M11 18l-6-6 6-6"/></svg>',
    next: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    refresh: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/></svg>',
    empty: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 7h16M4 12h10M4 17h7"/></svg>',
    err: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 8v5M12 16.5v.5"/><circle cx="12" cy="12" r="9"/></svg>',
  };

  // ---------- вход через Keycloak (OIDC, код авторизации + PKCE) ----------
  const AUTH = { on: false, cfg: null, tok: null };
  const b64url = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const rnd = (k) => b64url(crypto.getRandomValues(new Uint8Array(k)));
  const redirectUri = () => location.origin + location.pathname;
  const oidc = (what) => `${AUTH.cfg.issuer}/protocol/openid-connect/${what}`;
  function saveTok(j) {
    AUTH.tok = { access: j.access_token, refresh: j.refresh_token, id: j.id_token || (AUTH.tok && AUTH.tok.id),
      exp: Date.now() + (j.expires_in || 300) * 1000 };
    sessionStorage.setItem("nq.tok", JSON.stringify(AUTH.tok));
  }
  function dropTok() { AUTH.tok = null; sessionStorage.removeItem("nq.tok"); }
  async function login(register) {
    const verifier = rnd(48), state = rnd(16);
    const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
    sessionStorage.setItem("nq.pkce", JSON.stringify({ verifier, state, hash: location.hash }));
    const p = new URLSearchParams({ client_id: AUTH.cfg.client_id, redirect_uri: redirectUri(), response_type: "code",
      scope: "openid profile email", state, code_challenge: challenge, code_challenge_method: "S256", ui_locales: "ru" });
    location.assign(`${oidc(register ? "registrations" : "auth")}?${p}`);
  }
  function logout() {
    const id = AUTH.tok && AUTH.tok.id;
    dropTok();
    const p = new URLSearchParams({ client_id: AUTH.cfg.client_id, post_logout_redirect_uri: redirectUri() });
    if (id) p.set("id_token_hint", id);
    location.assign(`${oidc("logout")}?${p}`);
  }
  async function tokenRequest(params) {
    let r;
    try {
      r = await fetch(oidc("token"), { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ client_id: AUTH.cfg.client_id, ...params }) });
    } catch (e) { throw new Error("Keycloak недоступен"); }
    if (!r.ok) throw new Error("Keycloak отказал во входе (" + r.status + ")");
    saveTok(await r.json());
  }
  let refreshing = null;
  async function freshToken() {
    if (!AUTH.tok) return null;
    if (AUTH.tok.exp - Date.now() > 30000) return AUTH.tok.access;
    refreshing = refreshing || tokenRequest({ grant_type: "refresh_token", refresh_token: AUTH.tok.refresh })
      .catch(() => dropTok()).finally(() => { refreshing = null; });
    await refreshing;
    return AUTH.tok && AUTH.tok.access;
  }
  async function initAuth() {
    try { AUTH.cfg = await fetch("/api/config").then((r) => r.json()); } catch (e) { AUTH.cfg = { auth: "none" }; }
    AUTH.on = AUTH.cfg.auth === "keycloak" && !!AUTH.cfg.issuer;
    if (!AUTH.on) return;
    try { AUTH.tok = JSON.parse(sessionStorage.getItem("nq.tok") || "null"); } catch (e) { AUTH.tok = null; }
    const err = qs.get("error"), code = qs.get("code");
    if (!code && !err) return;
    const saved = JSON.parse(sessionStorage.getItem("nq.pkce") || "null");
    sessionStorage.removeItem("nq.pkce");
    history.replaceState(null, "", location.pathname + ((saved && saved.hash) || "#/tasks"));
    if (err) { AUTH.error = qs.get("error_description") || "вход отменён"; return; }
    if (!saved || saved.state !== qs.get("state")) { AUTH.error = "ответ Keycloak не совпал с запросом, войдите ещё раз"; return; }
    try {
      await tokenRequest({ grant_type: "authorization_code", code, redirect_uri: redirectUri(), code_verifier: saved.verifier });
    } catch (e) { AUTH.error = e.message; }
  }

  async function api(path, body) {
    const headers = body && !body.form ? { "Content-Type": "application/json" } : {};
    if (S.token && /^\/api\/(teacher|admin)/.test(path)) headers["X-Teacher-Token"] = S.token;
    if (AUTH.on) {
      const t = await freshToken();
      if (!t) { showLogin("Сессия закончилась, войдите снова"); throw new Error("нужен вход"); }
      headers.Authorization = "Bearer " + t;
    }
    const opt = !body ? { headers }
      : body.form ? { method: "POST", headers, body: body.form }
      : { method: body.method || "POST", headers, body: body.method === "DELETE" ? undefined : JSON.stringify(body.data || body) };
    let r;
    try { r = await fetch(path, opt); } catch (e) { throw new Error("нет связи с сервером"); }
    if (r.status === 401 && AUTH.on) { dropTok(); showLogin("Сессия закончилась, войдите снова"); throw new Error("нужен вход"); }
    if (!r.ok) {
      let msg = "ошибка сервера " + r.status;
      try {
        const j = await r.json();
        if (typeof j.detail === "string") msg = j.detail;
        else if (Array.isArray(j.detail) && j.detail[0]) msg = String(j.detail[0].msg || msg).replace(/^Value error, /, "");
      } catch (e) { /* не JSON */ }
      throw new Error(msg);
    }
    return r.status === 204 ? null : r.json();
  }

  // ---------- экран входа ----------
  const $login = document.getElementById("login"), $shell = document.getElementById("shell");
  function showLogin(message) {
    $shell.hidden = true; $login.hidden = false;
    const local = /^https?:\/\/(localhost|127\.0\.0\.1)[:/]/.test(AUTH.cfg.issuer || "");
    $login.innerHTML = `<div class="nq-login"><div class="card nq-login-card">
      <div class="nq-login-logo" aria-hidden="true">Py</div>
      <h1>Квесты по Python</h1>
      <p class="muted">Задачи с адаптивной сложностью, опыт, уровни и рейтинг группы</p>
      ${message ? `<div class="toast error" role="alert" style="margin-top:16px;text-align:left">${esc(message)}</div>` : ""}
      <button class="btn btn-primary" type="button" id="btn-login" style="margin-top:22px">Войти через Keycloak</button>
      <button class="btn btn-secondary" type="button" id="btn-register">Создать аккаунт</button>
      <div class="nq-login-hint">Вход общий для платформы: один аккаунт для студентов, преподавателей и администраторов.
        ${local ? "<br>Тестовые учётные записи: <b>student</b>, <b>teacher</b>, <b>admin</b>, пароль совпадает с логином." : ""}</div>
    </div></div>`;
    document.getElementById("btn-login").onclick = () => login(false);
    document.getElementById("btn-register").onclick = () => login(true);
  }
  const enc = encodeURIComponent;

  function parseHash() {
    const h = location.hash.replace(/^#/, "") || "/home";
    const [path, query] = h.split("?");
    const parts = path.split("/").filter(Boolean);
    return { view: parts[0] || "tasks", id: parts[1], params: new URLSearchParams(query || "") };
  }
  function go(hash, replace) {
    if (replace) history.replaceState(null, "", hash); else location.hash = hash;
    if (replace) route();
  }
  function hashWith(base, params) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v !== "" && v != null && !(k === "page" && +v === 1)) p.set(k, v);
    const s = p.toString();
    return base + (s ? "?" + s : "");
  }

  // ---------- состояния ----------
  const loading = (what) => `<div class="nq-loading">Загружаем ${esc(what)}…</div>`;
  const emptyBlock = (t, s, action) => `<div class="wx-empty"><div class="wx-empty-ic">${ICON.empty}</div>
    <div class="wx-empty-t">${esc(t)}</div><div class="wx-empty-s">${esc(s)}</div>${action || ""}</div>`;
  function errorBlock(el, what, err, retry) {
    el.innerHTML = `<div class="wx-empty nq-err" role="alert"><div class="wx-empty-ic">${ICON.err}</div>
      <div class="wx-empty-t">Не удалось загрузить ${esc(what)}</div><div class="wx-empty-s">Причина: ${esc(err.message)}</div>
      <button class="btn btn-secondary btn-sm" type="button" data-retry>${ICON.refresh} Повторить</button></div>`;
    el.querySelector("[data-retry]").onclick = retry;
  }
  function pager(page, size, total, toHash) {
    const pages = Math.max(1, Math.ceil(total / size));
    const from = total ? (page - 1) * size + 1 : 0, to = Math.min(total, page * size);
    const nums = [];
    for (let i = 1; i <= pages; i++) if (i === 1 || i === pages || Math.abs(i - page) <= 1) nums.push(i);
    let html = "", prev = 0;
    for (const i of nums) {
      if (i - prev > 1) html += '<span class="muted2" aria-hidden="true">…</span>';
      html += `<a class="pager-btn row" style="justify-content:center;text-decoration:none" href="${toHash(i)}"${i === page ? ' aria-current="page"' : ""} aria-label="Страница ${i}">${i}</a>`;
      prev = i;
    }
    const nav = pages > 1 ? `<nav class="row" aria-label="Страницы">
      <a class="pager-btn row" style="justify-content:center;text-decoration:none${page <= 1 ? ";visibility:hidden" : ""}" href="${toHash(page - 1)}" aria-label="Предыдущая">‹</a>${html}
      <a class="pager-btn row" style="justify-content:center;text-decoration:none${page >= pages ? ";visibility:hidden" : ""}" href="${toHash(page + 1)}" aria-label="Следующая">›</a></nav>` : "";
    return `<div class="list-footer"><span class="muted num">${from}–${to} из ${n(total)}</span>${nav}</div>`;
  }
  const STATUS = {
    new: ['chip-gray', "Новая"], tried: ['chip-amber', "Есть попытки"],
    solved: ['chip-green', "Решена"], revealed: ['chip-gray', "Ответ показан"],
  };
  const statusChip = (st) => `<span class="chip ${STATUS[st][0]}">${STATUS[st][1]}</span>`;

  // ---------- шапка: уровень ----------
  async function loadProfile(force) {
    if (S.profile && !force) return S.profile;
    S.profile = await api(AUTH.on ? "/api/me" : `/api/me?user=${enc(S.user)}`);
    if (AUTH.on) { S.user = S.profile.user_id; S.role = S.profile.role; }
    paintHead();
    return S.profile;
  }
  async function loadCourses(force) {
    if (S.courses && !force) return S.courses;
    try { S.courses = await api("/api/courses"); } catch (e) { S.courses = S.courses || [{ id: "python", title: "Python", tasks: 50 }]; }
    if (!S.courses.some((c) => c.id === S.course)) setCourse("python");
    return S.courses;
  }
  function setCourse(id) { S.course = id; localStorage.setItem("nq.course", id); paintHead(); }
  const TITLES = { cabinet: "Личный кабинет", leaderboard: "Рейтинг", group: "Группа", admin: "Курсы" };
  function paintTitle(view) {
    S.view = view;
    document.body.dataset.view = view || "home";
    const c = (S.courses || []).find((x) => x.id === S.course);
    document.getElementById("head-title").textContent = view === "home" || !view
      ? greet(S.profile && S.profile.name) : TITLES[view] || (c ? c.title : "Задания");
    document.title = (view === "home" ? "Главная" : document.getElementById("head-title").textContent) + " · Квесты";
  }
  function paintSideUser() {
    const p = S.profile, el = document.getElementById("side-user");
    if (!p || !el) return;
    const name = p.name || p.user_id;
    const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    el.innerHTML = `<a class="nq-side-me" href="#/cabinet"><span class="nq-avatar sm" aria-hidden="true">${esc(initials || "?")}</span>
      <span style="min-width:0"><span class="nq-side-name">${esc(name)}</span><span class="nq-sub">${ROLE[AUTH.on ? p.role : S.role] || ROLE.student}${p.gamified ? ` · ур. ${p.level}` : ""}</span></span></a>
      ${AUTH.on ? '<button class="btn btn-ghost btn-sm" type="button" id="side-logout" title="Выйти">Выйти</button>' : ""}`;
    const lo = document.getElementById("side-logout");
    if (lo) lo.onclick = logout;
  }
  function paintHead() {
    const p = S.profile;
    if (!p) return;
    const span = p.level_to - p.level_from, done = p.xp - p.level_from;
    const w = span > 0 ? Math.min(100, (done / span) * 100) : 100;
    const c = (S.courses || []).find((x) => x.id === S.course);
    const intro = c && c.id !== "python" ? `${c.title}: ${c.tasks} ${plural(c.tasks, "задача", "задачи", "задач")}${p.adaptive ? " с адаптивным подбором сложности" : ""}`
      : p.adaptive ? "Задачи «что выведет программа» с адаптивным подбором сложности" : "Задачи «что выведет программа» по возрастанию сложности";
    if (!p.gamified) {   // условие К: без игрового слоя
      $sub.textContent = p.solved ? `Решено ${p.solved} из ${p.total_tasks}` : intro;
      $meta.hidden = true;
      return;
    }
    $sub.textContent = p.solved
      ? `Решено ${p.solved} из ${p.total_tasks} · ${p.rank ? `место ${p.rank} из ${p.users_total}` : "ещё нет в рейтинге"}${p.streak ? ` · серия ${p.streak} ${plural(p.streak, "день", "дня", "дней")}` : ""}`
      : intro;
    $meta.hidden = false;
    $meta.innerHTML = `<span class="nq-lvl" title="Уровень">${p.level}</span>
      <div class="nq-bar" role="progressbar" aria-label="Опыт до следующего уровня" aria-valuemin="0" aria-valuemax="${span}" aria-valuenow="${done}"><span style="width:${w}%"></span></div>
      <span class="muted num" style="font-size:var(--fs-2)">${n(p.xp)} XP · до ${p.level + 1}-го уровня ${n(p.level_to - p.xp)} XP</span>`;
  }

  $next.onclick = async () => {
    $next.disabled = true;
    try {
      const r = await api(`/api/recommend?user=${enc(S.user)}&course=${enc(S.course)}`);
      go(`#/task/${r.task_id}?src=${r.source}`);
    } catch (e) {
      $sub.textContent = "Не удалось подобрать задание: " + e.message;
    } finally { $next.disabled = false; }
  };

  // ---------- вкладка «Задания» ----------
  async function viewTasks(params, rid) {
    const st = params.get("status") || "all", topic = params.get("topic") || "", q = params.get("q") || "";
    const page = Math.max(1, +params.get("page") || 1);
    const here = (over) => hashWith("#/tasks", { status: st === "all" ? "" : st, topic, q, page, ...over });
    S.lastList = location.hash || "#/tasks";

    const courses = await loadCourses();
    if (rid !== S.renderId) return;
    $view.innerHTML = `${courses.length > 1 ? `<div class="nq-course-pick"><label for="f-course" class="muted">Курс</label>
        <select class="select" id="f-course">${courses.map((c) => `<option value="${esc(c.id)}"${c.id === S.course ? " selected" : ""}>${esc(c.title)} · ${c.tasks}</option>`).join("")}</select></div>` : ""}
      <div class="card card-table">
      <div class="list-filters">
        <label class="row" style="flex:1 1 220px;position:relative">
          <span class="nq-sr">Поиск по заданиям</span>
          <span class="muted2" style="position:absolute;left:10px;display:flex">${ICON.search}</span>
          <input class="input" id="f-q" type="search" placeholder="Поиск: название, тема или номер" value="${esc(q)}" style="width:100%;padding-left:34px">
        </label>
        <div class="filter-pills" role="group" aria-label="Статус">
          ${[["all", "Все"], ["open", "Не решённые"], ["solved", "Решённые"]].map(([v, l]) =>
            `<button type="button" class="filter-pill${st === v ? " active" : ""}" aria-pressed="${st === v}" data-st="${v}">${l}</button>`).join("")}
        </div>
        <label><span class="nq-sr">Тема</span><select class="select" id="f-topic"><option value="">Все темы</option></select></label>
      </div>
      <div id="list">${loading("задания")}</div>
    </div>`;

    const $q = document.getElementById("f-q");
    let t;
    $q.oninput = () => { clearTimeout(t); t = setTimeout(() => go(here({ q: $q.value.trim(), page: 1 }), true), 300); };
    $view.querySelectorAll("[data-st]").forEach((b) => b.onclick = () => go(here({ status: b.dataset.st === "all" ? "" : b.dataset.st, page: 1 })));
    const $topic = document.getElementById("f-topic");
    $topic.onchange = () => go(here({ topic: $topic.value, page: 1 }));
    const $course = document.getElementById("f-course");
    if ($course) $course.onchange = () => { setCourse($course.value); go("#/tasks", true); };

    const $list = document.getElementById("list");
    const load = async () => {
      $list.innerHTML = loading("задания");
      let data;
      try {
        data = await api(`/api/tasks?user=${enc(S.user)}&course=${enc(S.course)}&status=${st}&page=${page}` + (topic ? `&topic=${enc(topic)}` : "") + (q ? `&q=${enc(q)}` : ""));
      } catch (e) { if (rid === S.renderId) errorBlock($list, "задания", e, load); return; }
      if (rid !== S.renderId) return;
      S.recommended = data.recommended;
      if ($topic.options.length === 1) {
        $topic.insertAdjacentHTML("beforeend", data.topics.map((x) => `<option${x === topic ? " selected" : ""}>${esc(x)}</option>`).join(""));
      }
      if (!data.items.length) {
        const filtered = q || topic || st !== "all";
        $list.innerHTML = filtered
          ? emptyBlock("Заданий по этому поиску нет", "Измените запрос или сбросьте фильтры",
              '<button class="btn btn-secondary btn-sm" type="button" data-reset>Сбросить фильтры</button>')
          : emptyBlock("Заданий пока нет", "Каталог пуст: проверьте настройку сервиса");
        const r = $list.querySelector("[data-reset]");
        if (r) r.onclick = () => go("#/tasks");
        return;
      }
      $list.innerHTML = `<div class="nq-scroll"><table class="tbl">
        <thead><tr><th class="nq-hide-sm">№</th><th>Задание</th>${adaptiveUi() ? '<th class="nq-hide-sm" title="Вероятность решить с первой попытки по модели Эло">Шанс решить</th>' : ""}
          ${gamified() ? '<th class="right">Опыт</th>' : ""}<th>Статус</th></tr></thead>
        <tbody>${data.items.map((r) => `<tr class="hover-row" data-id="${r.id}">
          <td class="mono muted nq-hide-sm">${r.id}</td>
          <td><a href="#/task/${r.id}" class="nq-title" style="color:inherit;text-decoration:none">${esc(r.title)}</a>
            ${r.recommended ? ` <span class="chip chip-blue">${adaptiveUi() ? "Рекомендуем" : "Следующее"}</span>` : ""}
            <div class="nq-sub">${esc(r.topic)}${r.attempts ? ` · попыток: ${r.attempts}` : ""}</div></td>
          ${adaptiveUi() ? `<td class="nq-hide-sm"><span class="nq-chance num"><span class="nq-bar"><span style="width:${r.p_success * 100}%"></span></span>${pct(r.p_success)}</span></td>` : ""}
          ${gamified() ? `<td class="right num">${r.xp ? "+" + n(r.xp) : '<span class="muted2">—</span>'}</td>` : ""}
          <td>${statusChip(r.status)}</td></tr>`).join("")}</tbody></table></div>
        ${pager(page, data.size, data.total, (i) => here({ page: i }))}`;
      $list.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = (e) => { if (e.target.tagName !== "A") go(`#/task/${tr.dataset.id}`); });
    };
    await load();
  }

  // ---------- карточка задачи ----------
  const KW = new Set("False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield".split(" "));
  const BUILTIN = new Set("print len range sorted sum max min map list dict set tuple int str type bool enumerate zip next round isinstance super".split(" "));
  function highlight(code) {
    const re = /(#[^\n]*)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_]\w*)|(@\w+)/g;
    const lineHtml = (line) => {
      let out = "", last = 0, m;
      re.lastIndex = 0;
      while ((m = re.exec(line))) {
        out += esc(line.slice(last, m.index));
        const [tok, com, str, num, word, deco] = m;
        if (com) out += `<span class="tk-com">${esc(tok)}</span>`;
        else if (str) out += `<span class="tk-str">${esc(tok)}</span>`;
        else if (num) out += `<span class="tk-num">${tok}</span>`;
        else if (deco) out += `<span class="tk-fn">${esc(tok)}</span>`;
        else if (KW.has(word)) out += `<span class="tk-kw">${tok}</span>`;
        else if (BUILTIN.has(word)) out += `<span class="tk-fn">${tok}</span>`;
        else out += esc(tok);
        last = m.index + tok.length;
      }
      return out + esc(line.slice(last));
    };
    return code.split("\n").map((l) => `<span class="ln">${lineHtml(l) || " "}</span>`).join("");
  }

  const KIND = { output: "Что выведет программа?", choice: "Выберите верный вариант", short: "Впишите ответ" };
  async function viewTask(id, rid, params) {
    const src = ["recommended", "explore"].includes(params.get("src")) ? params.get("src") : "list";
    $view.innerHTML = loading("задание");
    let t;
    try { t = await api(`/api/tasks/${enc(id)}?user=${enc(S.user)}`); } catch (e) {
      if (rid === S.renderId) errorBlock($view, "задание", e, () => viewTask(id, rid, params));
      return;
    }
    if (rid !== S.renderId) return;
    const closed = t.status === "solved" || t.status === "revealed";
    $view.innerHTML = `
      <a class="btn btn-ghost btn-sm" href="${S.lastList}" style="text-decoration:none;margin-left:-10px">${ICON.back} К списку</a>
      <div class="nq-task-h"><span class="mono muted">${t.id}</span><h2>${esc(t.title)}</h2><span id="t-status">${statusChip(t.status)}</span></div>
      <div class="nq-task" style="margin-top:12px">
        <div class="card">
          <div class="card-h"><span>${t.kind === "output" ? esc(t.question) : KIND[t.kind]}</span><span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(t.topic)}</span></div>
          ${t.kind !== "output" ? `<p class="nq-question">${esc(t.question)}</p>` : ""}
          ${t.code ? `<pre class="nq-code" aria-label="Код программы"><code>${highlight(t.code)}</code></pre>` : ""}
          <form id="answer-form" autocomplete="off">
            ${t.kind === "choice" ? `<fieldset class="nq-options" style="border:0;padding:0;margin:14px 0 0"><legend class="nq-sr">Варианты ответа</legend>
              ${t.options.map((o, i) => `<label class="nq-option"><input type="radio" name="answer" value="${esc(o)}"${i === 0 ? " required" : ""}><span>${esc(o)}</span></label>`).join("")}</fieldset>
              <div class="nq-answer"><button class="btn btn-primary" type="submit" id="btn-check">Проверить</button></div>`
            : `<div class="nq-answer"><label class="nq-sr" for="answer">Ваш ответ</label>
              <input class="input" id="answer" name="answer" placeholder="${t.kind === "output" ? "Точный вывод программы, например: 3 1" : "Короткий ответ"}" maxlength="2000" required>
              <button class="btn btn-primary" type="submit" id="btn-check">Проверить</button></div>`}
          </form>
          <div id="t-out"></div>
          ${closed ? "" : `<div class="row" style="margin-top:12px"><button class="btn btn-ghost btn-sm" type="button" id="btn-giveup">Показать ответ</button></div>`}
          <div id="t-confirm"></div>
        </div>
        <aside class="nq-stack">
          <div class="card"><div class="card-h">О задаче</div>
            <dl class="nq-facts" id="t-facts" style="margin:0">
              ${adaptiveUi() ? `<dt>Шанс решить</dt><dd>${pct(t.p_success)}</dd>` : ""}
              ${gamified() ? `<dt id="f-xp-l">Опыт за верный ответ</dt><dd id="f-xp">${t.xp ? "+" + n(t.xp) + " XP" : "—"}</dd>` : ""}
              <dt>Неверных попыток</dt><dd id="f-tries">${t.attempts}</dd>
              <dt>Тема</dt><dd>${esc(t.topic)}</dd>
              ${adaptiveUi() ? `<dt>Сложность (Эло)</dt><dd>${t.difficulty.toFixed(2)}</dd>` : ""}
            </dl>
          </div>
          <div class="card muted" style="font-size:var(--fs-2);line-height:1.5">
            ${gamified() ? `Каждая лишняя попытка уменьшает опыт на 15 %. Серия дней подряд добавляет до +50 %.
            «Показать ответ» закрывает задачу без опыта${adaptiveUi() ? ", а рейтинг навыка учитывает её как нерешённую" : ""}.`
            : "«Показать ответ» закрывает задачу."}
            ${t.kind === "output" ? " Пробелы и вид кавычек в ответе не важны." : t.kind === "short" ? " Регистр букв в ответе не важен." : ""}
          </div>
        </aside>
      </div>`;

    const $out = document.getElementById("t-out");
    const $form = document.getElementById("answer-form");
    // для выбора варианта поле ответа: отмеченная радиокнопка
    const $inp = document.getElementById("answer") || {
      get value() { const c = $form.querySelector("input[name=answer]:checked"); return c ? c.value : ""; },
      set readOnly(v) { $form.querySelectorAll("input[name=answer]").forEach((x) => { x.disabled = v; }); },
      focus() {}, select() {},
    };
    const $btn = document.getElementById("btn-check");
    if (closed) showReveal(t.answer, t.status, t.explanation);
    if (t.kind !== "choice") $inp.focus({ preventScroll: true });
    $form.oninput = () => post({ type: "unsaved", value: !!$inp.value.trim() });

    $form.onsubmit = async (e) => {
      e.preventDefault();
      if (!$inp.value.trim()) return;
      $btn.disabled = true;
      try {
        const r = await api(`/api/tasks/${enc(id)}/answer`, { user_id: S.user, answer: $inp.value, source: src });
        post({ type: "unsaved", value: false });
        if (r.practice) {
          $out.innerHTML = `<div class="toast nq-result ${r.correct ? "success" : "error"}">${r.correct ? "Верно. Задача уже закрыта, опыт не начисляется." : "Неверно. Задача уже закрыта, правильный ответ ниже."}</div>`;
        } else if (r.correct) {
          solved(r.result, r.attempts);
        } else {
          document.getElementById("f-tries").textContent = r.attempts;
          if (gamified()) document.getElementById("f-xp").textContent = "+" + n(r.xp_next_try) + " XP";
          document.getElementById("t-status").innerHTML = statusChip("tried");
          $out.innerHTML = `<div class="toast nq-result error nq-pop" role="status">Неверно, попытка ${r.attempts}.${gamified() ? ` Верный ответ сейчас даст +${n(r.xp_next_try)} XP.` : " Попробуйте ещё раз."}</div>`;
          $inp.select();
        }
      } catch (err) {
        $out.innerHTML = `<div class="toast nq-result error" role="alert">Не удалось проверить ответ: ${esc(err.message)}</div>`;
      } finally { $btn.disabled = false; }
    };

    function solved(res, attempts) {
      document.getElementById("t-status").innerHTML = statusChip("solved");
      if (gamified()) {
        document.getElementById("f-xp-l").textContent = "Получено опыта";
        document.getElementById("f-xp").textContent = "+" + n(res.xp_gained) + " XP";
      }
      const gb = document.getElementById("btn-giveup"); if (gb) gb.parentElement.remove();
      $form.querySelector("button").disabled = true; $inp.readOnly = true;
      const extras = [];
      const nextHref = `#/task/${res.next_task}?src=recommended`;
      if (res.level_up) extras.push(`<span class="chip chip-blue">Новый уровень: ${res.level}</span>`);
      res.new_badges.forEach((b) => extras.push(`<span class="chip chip-green">Значок «${esc(b.title)}»</span>`));
      $out.innerHTML = `<div class="toast success nq-result nq-pop" role="status">
        <b>Верно${attempts === 1 ? " с первой попытки" : ""}!</b>${gamified() ? ` +${n(res.xp_gained)} XP, всего ${n(res.xp_total)} XP.` : ""}
        ${extras.length && gamified() ? `<div class="row">${extras.join("")}</div>` : ""}
        <div class="row"><a class="btn btn-primary btn-sm" href="${nextHref}" style="text-decoration:none">Следующее задание ${ICON.next}</a>
        <a class="btn btn-secondary btn-sm" href="${S.lastList}" style="text-decoration:none">К списку</a></div></div>`;
      {
        api(`/api/tasks/${enc(id)}?user=${enc(S.user)}`).then((tt) => {
          if (tt.explanation) $out.insertAdjacentHTML("beforeend", `<div class="nq-explain">${esc(tt.explanation)}</div>`);
        }).catch(() => {});
      }
      loadProfile(true).catch(() => {});
    }

    function showReveal(answer, status, explanation) {
      $out.insertAdjacentHTML("beforeend", `<div style="margin-top:14px"><div class="nq-sub" style="margin-bottom:6px">${status === "solved" ? "Задача решена. Правильный ответ:" : "Правильный ответ:"}</div>
        <div class="nq-reveal">${esc(answer)}</div>${explanation ? `<div class="nq-explain">${esc(explanation)}</div>` : ""}</div>`);
    }

    const $gu = document.getElementById("btn-giveup");
    if ($gu) $gu.onclick = () => {
      const $c = document.getElementById("t-confirm");
      $c.innerHTML = `<div class="wx-panel nq-confirm" style="margin-top:12px" role="group" aria-label="Подтверждение">
        <p>Показать ответ? ${gamified() ? "Опыт за задачу начислить уже не получится" : "Задача будет закрыта"}${adaptiveUi() ? ", рейтинг навыка учтёт её как нерешённую" : ""}.</p>
        <div class="row"><button class="btn btn-secondary btn-sm" type="button" data-no>Вернуться к решению</button>
        <button class="btn btn-danger btn-sm" type="button" data-yes>Показать ответ</button></div></div>`;
      $c.querySelector("[data-no]").onclick = () => { $c.innerHTML = ""; $gu.focus(); };
      $c.querySelector("[data-yes]").onclick = async (ev) => {
        ev.target.disabled = true;
        try {
          const r = await api(`/api/tasks/${enc(id)}/give-up`, { user_id: S.user, source: src });
          $c.innerHTML = ""; $gu.parentElement.remove();
          document.getElementById("t-status").innerHTML = statusChip("revealed");
          if (gamified()) document.getElementById("f-xp").textContent = "—";
          showReveal(r.answer, "revealed", r.explanation);
          $out.insertAdjacentHTML("beforeend", `<div class="row" style="margin-top:12px"><a class="btn btn-primary btn-sm" href="#/task/${r.result.next_task}?src=recommended" style="text-decoration:none">Следующее задание ${ICON.next}</a></div>`);
          loadProfile(true).catch(() => {});
        } catch (err) {
          ev.target.disabled = false;
          $c.insertAdjacentHTML("beforeend", `<div class="toast error" style="margin-top:8px" role="alert">Не удалось показать ответ: ${esc(err.message)}</div>`);
        }
      };
    };
  }

  // ---------- вкладка «Рейтинг» ----------
  async function viewLeaderboard(params, rid) {
    const page = Math.max(1, +params.get("page") || 1);
    $view.innerHTML = `<div class="card card-table">
      <div class="list-filters spread"><span class="muted" id="lb-me">Рейтинг по опыту за все решённые задачи</span>
        <button class="btn btn-secondary btn-sm" type="button" id="lb-refresh">${ICON.refresh} Обновить</button></div>
      <div id="lb">${loading("рейтинг")}</div></div>`;
    const $lb = document.getElementById("lb");
    const load = async () => {
      $lb.innerHTML = loading("рейтинг");
      let data;
      try {
        await loadProfile(true);
        data = await api(`/api/leaderboard?page=${page}&condition=${S.profile.condition}`);
      } catch (e) { if (rid === S.renderId) errorBlock($lb, "рейтинг", e, load); return; }
      if (rid !== S.renderId) return;
      const p = S.profile;
      document.getElementById("lb-me").textContent = p.rank ? `Вы на ${p.rank}-м месте из ${p.users_total}` : "Решите первую задачу, чтобы попасть в рейтинг";
      if (!data.items.length) {
        $lb.innerHTML = emptyBlock("В рейтинге пока никого", "Он появится после первых решённых задач",
          '<a class="btn btn-secondary btn-sm" href="#/tasks" style="text-decoration:none">К заданиям</a>');
        return;
      }
      $lb.innerHTML = `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Место</th><th>Студент</th><th>Уровень</th><th class="right">Опыт</th></tr></thead>
        <tbody>${data.items.map((r) => `<tr class="${r.user_id === S.user ? "nq-me" : ""}">
          <td><span class="nq-rank${r.rank <= 3 ? " top" : ""}">${r.rank}</span></td>
          <td>${esc(r.user_id)}${r.user_id === S.user ? ' <span class="chip chip-blue">Вы</span>' : ""}</td>
          <td><span class="nq-lvl">${r.level}</span></td>
          <td class="right num">${n(r.xp)} XP</td></tr>`).join("")}</tbody></table></div>
        ${pager(page, data.size, data.total, (i) => hashWith("#/leaderboard", { page: i }))}`;
    };
    document.getElementById("lb-refresh").onclick = load;
    await load();
  }

  // ---------- вкладка «Личный кабинет» ----------
  const ROLE = { student: "Студент", teacher: "Преподаватель", admin: "Администратор" };
  function personCard(p) {
    const name = p.name || p.user_id;
    const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    return `<div class="card" style="margin-bottom:12px"><div class="nq-person">
      <div class="nq-avatar" aria-hidden="true">${esc(initials || "?")}</div>
      <div class="grow"><div class="nq-person-name">${esc(name)}</div>
        <div class="nq-sub">${esc(p.user_id)}${p.email ? " · " + esc(p.email) : ""}</div>
        <div class="row" style="margin-top:8px;flex-wrap:wrap">
          <span class="chip chip-blue">${ROLE[p.role] || ROLE.student}</span>
          ${p.role === "student" || !AUTH.on ? `<span class="chip chip-gray" title="Условие эксперимента">Группа ${esc(p.condition_label)}</span>` : ""}
          ${!AUTH.on ? '<span class="chip chip-amber" title="Сервис запущен без Keycloak">Без входа</span>' : ""}
        </div></div>
      ${AUTH.on ? `<div class="nq-actions">
        <a class="btn btn-secondary btn-sm" style="text-decoration:none" href="${esc(AUTH.cfg.issuer)}/account" target="_blank" rel="noopener">Профиль и пароль</a>
        <button class="btn btn-secondary btn-sm" type="button" id="btn-logout">Выйти</button></div>` : ""}
    </div></div>`;
  }
  function coursesCard(p) {
    const rows = (p.courses || []).filter((c) => c.total);
    if (rows.length < 2) return "";
    return `<div class="card" style="margin-bottom:16px"><div class="card-h">Курсы</div><div class="nq-courses">
      ${rows.map((c) => `<div class="nq-course-row">
        <div><a href="#/tasks" data-course="${esc(c.id)}" style="color:inherit;text-decoration:none;font-weight:500">${esc(c.title)}</a>
          <div class="nq-sub">Решено ${c.solved} из ${c.total}${c.revealed ? `, ответ показан: ${c.revealed}` : ""}</div></div>
        <div class="nq-bar" role="progressbar" aria-label="Прогресс по курсу" aria-valuemin="0" aria-valuemax="${c.total}" aria-valuenow="${c.solved}"><span style="width:${(c.solved / c.total) * 100}%"></span></div>
        <span class="muted num">${Math.round((c.solved / c.total) * 100)} %</span></div>`).join("")}
    </div></div>`;
  }
  function spark(items) {
    const pts = items.slice().reverse(); // от старых к новым
    if (pts.length < 2) return '<div class="wx-empty-s" style="padding:24px 0;text-align:center">График появится после двух решённых или закрытых задач</div>';
    const W = 600, H = 120, P = 18;
    const ys = pts.map((p) => p.theta), lo = Math.min(0, ...ys) - 0.2, hi = Math.max(0, ...ys) + 0.2;
    const x = (i) => P + (i * (W - 2 * P)) / (pts.length - 1), y = (v) => H - P - ((v - lo) / (hi - lo)) * (H - 2 * P);
    const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.theta).toFixed(1)}`).join("");
    return `<svg class="nq-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Рейтинг навыка по последним ${pts.length} задачам: от ${ys[0].toFixed(2)} до ${ys[ys.length - 1].toFixed(2)}">
      <line class="target" x1="${P}" x2="${W - P}" y1="${y(0)}" y2="${y(0)}"/>
      <path class="area" d="${line}L${x(pts.length - 1)},${H - P}L${x(0)},${H - P}Z"/>
      <path class="line" d="${line}" vector-effect="non-scaling-stroke"/>
      ${pts.map((p, i) => `<circle class="${p.solved ? "pt-ok" : "pt-fail"}" cx="${x(i)}" cy="${y(p.theta)}" r="3"><title>${esc(p.title)}: ${p.solved ? "решена" : "не решена"}, θ = ${p.theta.toFixed(2)}</title></circle>`).join("")}
    </svg>`;
  }

  async function viewCabinet(params, rid) {
    const page = Math.max(1, +params.get("page") || 1);
    $view.innerHTML = loading("прогресс");
    let p, hist, trend;
    try {
      [p, hist, trend] = await Promise.all([
        loadProfile(true),
        api(`/api/users/${enc(S.user)}/history?page=${page}`),
        api(`/api/users/${enc(S.user)}/history?page=1&size=40`),
      ]);
    } catch (e) { if (rid === S.renderId) errorBlock($view, "прогресс", e, () => viewCabinet(params, rid)); return; }
    if (rid !== S.renderId) return;
    const span = p.level_to - p.level_from, done = p.xp - p.level_from;
    const earned = p.badges.filter((b) => b.earned).length;
    $view.innerHTML = `${personCard(p)}${coursesCard(p)}
      <div class="nq-grid">
        ${p.gamified ? `<div class="card"><div class="card-h">Уровень</div>
          <div class="row" style="align-items:baseline;gap:10px"><span class="nq-big">${p.level}</span><span class="muted num">${n(p.xp)} XP</span></div>
          <div class="nq-bar wide" style="margin:12px 0 8px"><span style="width:${span > 0 ? Math.min(100, done / span * 100) : 100}%"></span></div>
          <div class="nq-sub">До ${p.level + 1}-го уровня ${n(p.level_to - p.xp)} XP</div></div>` : ""}
        <div class="card"><div class="card-h">Задачи</div>
          <dl class="nq-facts" style="margin:0">
            <dt>Решено</dt><dd>${p.solved} из ${p.total_tasks}</dd>
            <dt>С первой попытки</dt><dd>${p.first_try}</dd>
            <dt>Ответ показан</dt><dd>${p.revealed}</dd>
            <dt>Серия дней</dt><dd>${p.streak}</dd>
          </dl></div>
        ${p.adaptive ? `<div class="card"><div class="card-h">Рейтинг навыка <span class="chip chip-gray" style="text-transform:none;letter-spacing:0">θ = ${p.theta.toFixed(2)}</span></div>
          ${spark(trend.items)}
          <div class="nq-sub">Пунктир: стартовый уровень 0. Задания подбираются так, чтобы шанс решить был около 70 %.</div></div>` : ""}
      </div>
      ${p.gamified ? `<div class="card" style="margin-bottom:16px"><div class="card-h">Значки <span class="muted num" style="text-transform:none;letter-spacing:0">${earned} из ${p.badges.length}</span></div>
        <div class="nq-badges">${p.badges.map((b) => `<div class="nq-badge${b.earned ? " earned" : ""}">
          <div class="nq-badge-ic" aria-hidden="true">${esc(b.mark)}</div>
          <div><div class="nq-badge-t">${esc(b.title)}</div><div class="nq-badge-s">${b.earned ? "Получен" : esc(b.hint)}</div></div></div>`).join("")}</div></div>` : ""}
      <div class="card card-table"><div class="list-filters"><span class="card-h" style="border:0;margin:0;padding:0">История</span></div>
        <div id="hist"></div></div>`;
    const $lo = document.getElementById("btn-logout");
    if ($lo) $lo.onclick = logout;
    $view.querySelectorAll("[data-course]").forEach((a) => a.onclick = () => setCourse(a.dataset.course));
    const $h = document.getElementById("hist");
    if (!hist.items.length) {
      $h.innerHTML = emptyBlock("История пуста", "Здесь появятся решённые и закрытые задачи",
        '<a class="btn btn-secondary btn-sm" href="#/tasks" style="text-decoration:none">К заданиям</a>');
      return;
    }
    const dt = new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    $h.innerHTML = `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Когда</th><th>Задание</th><th>Итог</th><th class="nq-hide-sm right">Попыток</th>${p.gamified ? '<th class="right">Опыт</th>' : ""}</tr></thead>
      <tbody>${hist.items.map((r) => `<tr>
        <td class="muted num">${dt.format(new Date(r.ts))}</td>
        <td><a href="#/task/${r.task_id}" style="color:inherit;text-decoration:none">${esc(r.title)}</a> <span class="mono muted2">${r.task_id}</span></td>
        <td>${r.solved ? '<span class="chip chip-green">Решена</span>' : '<span class="chip chip-gray">Не решена</span>'}</td>
        <td class="nq-hide-sm right num">${r.attempts}</td>
        ${p.gamified ? `<td class="right num">${r.xp ? "+" + n(r.xp) : '<span class="muted2">0</span>'}</td>` : ""}</tr>`).join("")}</tbody></table></div>
      ${pager(page, hist.size, hist.total, (i) => hashWith("#/cabinet", { page: i }))}`;
  }

  // ---------- вкладка преподавателя «Группа» ----------
  const COND = { control: "К", static: "СГ", adaptive: "АГ" };
  const COND_NAME = { control: "без игрового слоя", static: "статическая геймификация", adaptive: "адаптивная геймификация" };

  async function viewGroup(params, rid) {
    const cond = params.get("condition") || "", q = params.get("q") || "";
    const page = Math.max(1, +params.get("page") || 1);
    const here = (over) => hashWith("#/group", { condition: cond, q, page, ...over });
    $view.innerHTML = `<div id="g-sum">${loading("сводку")}</div>
      <div class="card card-table">
        <div class="list-filters">
          <label class="row" style="flex:1 1 200px;position:relative"><span class="nq-sr">Поиск студента</span>
            <span class="muted2" style="position:absolute;left:10px;display:flex">${ICON.search}</span>
            <input class="input" id="g-q" type="search" placeholder="Поиск студента" value="${esc(q)}" style="width:100%;padding-left:34px"></label>
          <div class="filter-pills" role="group" aria-label="Условие">
            ${[["", "Все"], ...Object.entries(COND)].map(([v, l]) =>
              `<button type="button" class="filter-pill${cond === v ? " active" : ""}" aria-pressed="${cond === v}" data-c="${v}">${l}</button>`).join("")}
          </div>
          <button class="btn btn-secondary btn-sm" type="button" data-csv="students">Студенты CSV</button>
          <button class="btn btn-secondary btn-sm" type="button" data-csv="events">События CSV</button>
        </div>
        <div id="g-list">${loading("студентов")}</div>
      </div>`;
    const $q = document.getElementById("g-q");
    let t;
    $q.oninput = () => { clearTimeout(t); t = setTimeout(() => go(here({ q: $q.value.trim(), page: 1 }), true), 300); };
    $view.querySelectorAll("[data-c]").forEach((b) => b.onclick = () => go(here({ condition: b.dataset.c, page: 1 })));
    // выгрузка через fetch: с Keycloak ссылка без заголовка Authorization не пройдёт
    $view.querySelectorAll("[data-csv]").forEach((b) => b.onclick = async () => {
      b.disabled = true;
      try {
        const headers = {};
        if (AUTH.on) headers.Authorization = "Bearer " + await freshToken();
        if (S.token) headers["X-Teacher-Token"] = S.token;
        const r = await fetch(`/api/teacher/export/${b.dataset.csv}.csv`, { headers });
        if (!r.ok) throw new Error("ошибка " + r.status);
        const a = document.createElement("a");
        a.href = URL.createObjectURL(await r.blob()); a.download = `${b.dataset.csv}.csv`; a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      } catch (e) { $sum.insertAdjacentHTML("afterbegin", `<div class="toast error" role="alert" style="margin-bottom:12px">Не удалось выгрузить CSV: ${esc(e.message)}</div>`); }
      finally { b.disabled = false; }
    });

    const $sum = document.getElementById("g-sum"), $list = document.getElementById("g-list");
    const loadSummary = async () => {
      $sum.innerHTML = loading("сводку");
      let d;
      try { d = await api("/api/teacher/summary"); } catch (e) { if (rid === S.renderId) errorBlock($sum, "сводку", e, loadSummary); return; }
      if (rid !== S.renderId) return;
      const f = (x, k = 2) => (x == null ? "—" : Number(x).toFixed(k).replace(".", ","));
      const r3 = d.rq3.explore;
      $sum.innerHTML = `<div class="nq-grid">${d.conditions.map((c) => `
        <div class="card"><div class="card-h"><span>Условие ${c.label}</span></div>
          <div class="nq-sub" style="margin:-6px 0 10px">${esc(COND_NAME[c.condition])}</div>
          <div class="row" style="align-items:baseline;gap:8px"><span class="nq-big">${f(c.ei_mean)}</span><span class="muted">EI${c.ei_sd != null ? ` ± ${f(c.ei_sd)}` : ""}</span></div>
          <dl class="nq-facts" style="margin:12px 0 0">
            <dt>Студентов</dt><dd>${c.n}</dd>
            <dt>Решено в среднем</dt><dd>${f(c.solved_mean, 1)}</dd>
            <dt>Активных дней</dt><dd>${f(c.active_days_mean, 1)} из ${d.window_days}</dd>
          </dl></div>`).join("")}
        <div class="card"><div class="card-h">RQ3: прогноз Эло</div>
          <dl class="nq-facts" style="margin:0">
            <dt>Случайных задач в АГ</dt><dd>${r3.n}</dd>
            <dt>AUC на них</dt><dd>${f(r3.auc)}</dd>
            <dt>Log-loss</dt><dd>${f(r3.logloss)}</dd>
          </dl>
          <div class="nq-sub" style="margin-top:10px">Случайные задачи выбраны без учёта θ, поэтому оценка не смещена адаптивным подбором.</div></div>
      </div>
      <p class="nq-sub" style="margin:-4px 0 16px">EI за последние ${d.window_days} дней: 0,4 · активность + 0,4 · доля решённых + 0,2 · регулярность. Проверку гипотез (ANCOVA по претесту) делайте по выгрузке CSV.</p>`;
    };
    const loadList = async () => {
      $list.innerHTML = loading("студентов");
      let d;
      try {
        d = await api(`/api/teacher/students?page=${page}` + (cond ? `&condition=${cond}` : "") + (q ? `&q=${enc(q)}` : ""));
      } catch (e) { if (rid === S.renderId) errorBlock($list, "студентов", e, loadList); return; }
      if (rid !== S.renderId) return;
      if (!d.items.length) {
        $list.innerHTML = (cond || q)
          ? emptyBlock("Студентов по этому поиску нет", "Измените запрос или сбросьте фильтры", '<a class="btn btn-secondary btn-sm" href="#/group" style="text-decoration:none">Сбросить фильтры</a>')
          : emptyBlock("В группе пока никого", "Студенты появятся после первых решённых задач");
        return;
      }
      const dt = new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit" });
      $list.innerHTML = `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Студент</th><th>Условие</th>
          <th class="right" title="Индекс вовлечённости за последние 14 дней">EI</th><th class="right">Решено</th>
          <th class="right nq-hide-sm">Активных дней</th><th class="nq-hide-sm">Был</th></tr></thead>
        <tbody>${d.items.map((r) => `<tr>
          <td>${esc(r.user_id)}</td>
          <td><label class="nq-sr" for="c-${esc(r.user_id)}">Условие</label>
            <select class="select" style="padding:4px 8px" id="c-${esc(r.user_id)}" data-u="${esc(r.user_id)}">
            ${Object.entries(COND).map(([v, l]) => `<option value="${v}"${v === r.condition ? " selected" : ""}>${l}</option>`).join("")}</select></td>
          <td class="right num">${r.ei.toFixed(2).replace(".", ",")}</td>
          <td class="right num">${r.solved}</td>
          <td class="right num nq-hide-sm">${r.active_days}</td>
          <td class="muted num nq-hide-sm">${r.last_active ? dt.format(new Date(r.last_active)) : "—"}</td></tr>`).join("")}</tbody></table></div>
        <div id="g-msg" style="padding:0 18px"></div>
        ${pager(page, d.size, d.total, (i) => here({ page: i }))}`;
      $list.querySelectorAll("select[data-u]").forEach((sel) => sel.onchange = async () => {
        const msg = document.getElementById("g-msg");
        sel.disabled = true;
        try {
          await api(`/api/teacher/students/${enc(sel.dataset.u)}/condition`, { method: "PUT", data: { condition: sel.value } });
          msg.innerHTML = `<div class="toast success" style="margin:10px 0" role="status">${esc(sel.dataset.u)}: условие ${COND[sel.value]}. Сводка обновлена.</div>`;
          loadSummary();
        } catch (e) {
          msg.innerHTML = `<div class="toast error" style="margin:10px 0" role="alert">Не удалось сменить условие: ${esc(e.message)}</div>`;
        } finally { sel.disabled = false; }
      });
    };
    await Promise.all([loadSummary(), loadList()]);
  }

  // ---------- вкладка «Курсы» (преподаватель и администратор) ----------
  const SOURCE = { builtin: ["chip-gray", "Встроенный"], manual: ["chip-gray", "Вручную"], syllabus: ["chip-blue", "Из силлабуса"] };
  const KIND_SHORT = { output: "Вывод кода", choice: "Выбор", short: "Короткий ответ" };
  const statusChipCourse = (st) => st === "published" ? '<span class="chip chip-green">Опубликован</span>' : '<span class="chip chip-amber">Черновик</span>';
  const backLink = (href, text) => `<a class="btn btn-ghost btn-sm" href="${href}" style="text-decoration:none;margin-left:-10px">${ICON.back} ${text}</a>`;

  async function viewAdmin(id, params, rid) {
    if (id === "import") return viewImport(params, rid);
    if (id === "new") return viewNewCourse(rid);
    if (id) return viewCourse(id, params, rid);
    $view.innerHTML = `<div class="card card-table">
      <div class="list-filters spread"><span class="muted">Курсы платформы. Студенты видят только опубликованные.</span>
        <div class="nq-actions"><a class="btn btn-secondary btn-sm" href="#/admin/new" style="text-decoration:none">Новый курс</a>
        <a class="btn btn-primary btn-sm" href="#/admin/import" style="text-decoration:none">Создать из силлабуса</a></div></div>
      <div id="a-list">${loading("курсы")}</div></div>`;
    const $l = document.getElementById("a-list");
    const load = async () => {
      let rows;
      try { rows = await api("/api/admin/courses"); } catch (e) { if (rid === S.renderId) errorBlock($l, "курсы", e, load); return; }
      if (rid !== S.renderId) return;
      const dt = new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
      $l.innerHTML = `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Курс</th><th class="nq-hide-sm">Источник</th>
        <th class="right">Задач</th><th>Статус</th><th class="nq-hide-sm">Изменён</th></tr></thead>
        <tbody>${rows.map((c) => `<tr class="hover-row" data-id="${esc(c.id)}">
          <td><a href="#/admin/${esc(c.id)}" class="nq-title" style="color:inherit;text-decoration:none">${esc(c.title)}</a>
            <div class="nq-sub">${esc((c.topics || []).slice(0, 4).join(", "))}${(c.topics || []).length > 4 ? "…" : ""}</div></td>
          <td class="nq-hide-sm"><span class="chip ${(SOURCE[c.source] || SOURCE.manual)[0]}">${(SOURCE[c.source] || SOURCE.manual)[1]}</span></td>
          <td class="right num">${c.tasks}</td><td>${statusChipCourse(c.status)}</td>
          <td class="muted num nq-hide-sm">${c.updated_at ? dt.format(new Date(c.updated_at)) : "—"}</td></tr>`).join("")}</tbody></table></div>`;
      $l.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = (e) => { if (e.target.tagName !== "A") go(`#/admin/${tr.dataset.id}`); });
    };
    await load();
  }

  function viewNewCourse(rid) {
    $view.innerHTML = `${backLink("#/admin", "К курсам")}
      <div class="card" style="margin-top:8px;max-width:720px"><div class="card-h">Новый курс</div>
      <form class="nq-form" id="c-form">
        <label class="nq-field full"><span>Название</span><input class="input" name="title" required maxlength="120" placeholder="Например: Алгоритмы и структуры данных"></label>
        <label class="nq-field full"><span>Описание</span><textarea class="textarea" name="description" rows="3" maxlength="2000" placeholder="Для кого курс и чему учит"></textarea></label>
        <div class="nq-actions full"><button class="btn btn-primary" type="submit">Создать черновик</button>
          <a class="btn btn-ghost" href="#/admin" style="text-decoration:none">Отмена</a></div>
        <div id="c-msg" class="full"></div>
      </form></div>`;
    const f = document.getElementById("c-form");
    f.title.focus();
    f.onsubmit = async (e) => {
      e.preventDefault();
      const b = f.querySelector("button[type=submit]"); b.disabled = true;
      try {
        const c = await api("/api/admin/courses", { title: f.title.value, description: f.description.value });
        go(`#/admin/${c.id}?edit=new`);
      } catch (err) {
        b.disabled = false;
        document.getElementById("c-msg").innerHTML = `<div class="toast error" role="alert">Не удалось создать курс: ${esc(err.message)}</div>`;
      }
    };
  }

  async function viewCourse(cid, params, rid) {
    $view.innerHTML = loading("курс");
    let c;
    try { c = await api(`/api/admin/courses/${enc(cid)}`); } catch (e) {
      if (rid === S.renderId) errorBlock($view, "курс", e, () => viewCourse(cid, params, rid));
      return;
    }
    if (rid !== S.renderId) return;
    const ro = !!c.readonly;
    const editId = params.get("edit");
    const msg = params.get("msg");
    $view.innerHTML = `${backLink("#/admin", "К курсам")}
      <div class="nq-task-h"><h2>${esc(c.title)}</h2>${statusChipCourse(c.status)}
        ${c.source === "syllabus" ? `<span class="chip chip-blue" title="${esc(c.syllabus_name || "")}">Из силлабуса</span>` : ""}</div>
      ${msg ? `<div class="toast success" role="status" style="margin:8px 0">${esc(msg)}</div>` : ""}
      <div class="nq-task" style="margin-top:12px">
        <div class="nq-stack" style="min-width:0">
          <div class="card card-table">
            <div class="list-filters spread"><span class="card-h" style="border:0;margin:0;padding:0">Задачи · ${c.tasks.length}</span>
              ${ro ? "" : `<button class="btn btn-primary btn-sm" type="button" id="t-add">Добавить задачу</button>`}</div>
            <div id="t-editor-new"></div>
            ${c.tasks.length ? `<div class="nq-scroll"><table class="tbl"><thead><tr><th class="nq-hide-sm">№</th><th>Задача</th><th class="nq-hide-sm">Тип</th>
              <th class="right nq-hide-sm" title="Начальная сложность по шкале Эло">Сложность</th>${ro ? "" : "<th></th>"}</tr></thead>
              <tbody>${c.tasks.map((t) => `<tr data-tid="${esc(t.id)}">
                <td class="mono muted nq-hide-sm">${esc(t.id)}</td>
                <td><span class="nq-title">${esc(t.title)}</span><div class="nq-sub">${esc(t.topic || "Общее")}</div></td>
                <td class="nq-hide-sm"><span class="chip chip-gray">${KIND_SHORT[t.kind] || t.kind}</span></td>
                <td class="right num nq-hide-sm">${Number(t.difficulty).toFixed(1).replace(".", ",")}</td>
                ${ro ? "" : `<td class="right" style="white-space:nowrap"><button class="btn btn-ghost btn-sm" type="button" data-edit="${esc(t.id)}">Изменить</button>
                  <button class="btn btn-ghost btn-sm" type="button" data-del="${esc(t.id)}" aria-label="Удалить ${esc(t.title)}">Удалить</button></td>`}</tr>
                <tr data-editor="${esc(t.id)}" hidden><td colspan="5" style="background:var(--s2)"></td></tr>`).join("")}</tbody></table></div>`
              : emptyBlock("В курсе пока нет задач", ro ? "" : "Добавьте задачи вручную или создайте курс из силлабуса")}
          </div>
        </div>
        <aside class="nq-stack">
          ${ro ? `<div class="card"><div class="card-h">Встроенный курс</div><p class="muted" style="line-height:1.5">${esc(c.description)}</p>
            <p class="nq-sub" style="margin-top:10px">Задачи встроенного курса заданы в коде (catalog.py) и здесь не редактируются.</p></div>`
          : `<div class="card"><div class="card-h">Публикация</div>
            <label class="row" style="gap:10px;cursor:pointer"><span class="switch"><input type="checkbox" id="c-pub"${c.status === "published" ? " checked" : ""}${c.tasks.length ? "" : " disabled"}><span class="track"></span><span class="thumb"></span></span>
              <span>${c.status === "published" ? "Студенты видят курс" : "Черновик, студенты не видят"}</span></label>
            ${c.tasks.length ? "" : '<div class="nq-sub" style="margin-top:8px">Опубликовать можно, когда есть хотя бы одна задача</div>'}
            <div id="c-pub-msg"></div></div>
          <div class="card"><div class="card-h">О курсе</div>
            <form class="nq-stack" id="c-meta">
              <label class="nq-field"><span>Название</span><input class="input" name="title" value="${esc(c.title)}" required maxlength="120"></label>
              <label class="nq-field"><span>Описание</span><textarea class="textarea" name="description" rows="4" maxlength="2000">${esc(c.description || "")}</textarea></label>
              ${(c.topics || []).length ? `<div class="nq-field"><span>Темы силлабуса</span><div class="nq-topics">${c.topics.map((x) => `<span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(x)}</span>`).join("")}</div></div>` : ""}
              <div class="nq-actions"><button class="btn btn-secondary btn-sm" type="submit">Сохранить</button></div>
              <div id="c-meta-msg"></div>
            </form></div>
          <div class="card"><div class="card-h">Удаление</div>
            <p class="nq-sub" style="margin-bottom:10px">Курс и его задачи пропадут у студентов. Опыт за уже решённые задачи останется.</p>
            <button class="btn btn-danger btn-sm" type="button" id="c-del">Удалить курс</button><div id="c-del-confirm"></div></div>`}
        </aside>
      </div>`;
    if (ro) return;
    const reload = (m, edit) => go(hashWith(`#/admin/${enc(cid)}`, { msg: m || "", edit: edit || "" }), true);

    document.getElementById("c-pub").onchange = async (e) => {
      e.target.disabled = true;
      try {
        await api(`/api/admin/courses/${enc(cid)}`, { method: "PUT", data: { status: e.target.checked ? "published" : "draft" } });
        S.courses = null;
        reload(e.target.checked ? "Курс опубликован: студенты увидят его в списке курсов" : "Курс снят с публикации");
      } catch (err) {
        e.target.checked = !e.target.checked; e.target.disabled = false;
        document.getElementById("c-pub-msg").innerHTML = `<div class="toast error" style="margin-top:10px" role="alert">${esc(err.message)}</div>`;
      }
    };
    const meta = document.getElementById("c-meta");
    meta.onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api(`/api/admin/courses/${enc(cid)}`, { method: "PUT", data: { title: meta.title.value, description: meta.description.value } });
        S.courses = null;
        reload("Сохранено");
      } catch (err) { document.getElementById("c-meta-msg").innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
    };
    document.getElementById("c-del").onclick = () => {
      const box = document.getElementById("c-del-confirm");
      box.innerHTML = `<div class="wx-panel nq-confirm" style="margin-top:12px" role="group" aria-label="Подтверждение">
        <p>Удалить курс «${esc(c.title)}» и ${c.tasks.length} ${plural(c.tasks.length, "задачу", "задачи", "задач")}? Отменить будет нельзя.</p>
        <div class="row"><button class="btn btn-secondary btn-sm" type="button" data-no>Оставить</button>
        <button class="btn btn-danger btn-sm" type="button" data-yes>Удалить</button></div></div>`;
      box.querySelector("[data-no]").onclick = () => { box.innerHTML = ""; };
      box.querySelector("[data-yes]").onclick = async (ev) => {
        ev.target.disabled = true;
        try { await api(`/api/admin/courses/${enc(cid)}`, { method: "DELETE" }); S.courses = null; go("#/admin"); }
        catch (err) { ev.target.disabled = false; box.insertAdjacentHTML("beforeend", `<div class="toast error" role="alert">${esc(err.message)}</div>`); }
      };
    };

    const openEditor = (host, task) => {
      host.innerHTML = taskForm(task);
      wireTaskForm(host, task, async (data) => {
        if (task) await api(`/api/admin/courses/${enc(cid)}/tasks/${enc(task.id)}`, { method: "PUT", data });
        else await api(`/api/admin/courses/${enc(cid)}/tasks`, data);
        S.courses = null;
        reload(task ? "Задача сохранена" : "Задача добавлена");
      }, () => { host.innerHTML = ""; const row = host.closest("tr"); if (row) row.hidden = true; });
    };
    document.getElementById("t-add").onclick = () => openEditor(document.getElementById("t-editor-new"), null);
    if (editId === "new" && !c.tasks.length) openEditor(document.getElementById("t-editor-new"), null);
    $view.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => {
      const row = $view.querySelector(`tr[data-editor="${CSS.escape(b.dataset.edit)}"]`);
      row.hidden = false;
      openEditor(row.firstElementChild, c.tasks.find((t) => t.id === b.dataset.edit));
    });
    $view.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => {
      const row = $view.querySelector(`tr[data-editor="${CSS.escape(b.dataset.del)}"]`);
      const t = c.tasks.find((x) => x.id === b.dataset.del);
      row.hidden = false;
      row.firstElementChild.innerHTML = `<div class="nq-confirm wx-panel" role="group" aria-label="Подтверждение"><p>Удалить задачу «${esc(t.title)}»?${c.tasks.length === 1 ? " Это последняя задача: курс станет черновиком." : ""}</p>
        <div class="row"><button class="btn btn-secondary btn-sm" type="button" data-no>Оставить</button><button class="btn btn-danger btn-sm" type="button" data-yes>Удалить</button></div></div>`;
      row.querySelector("[data-no]").onclick = () => { row.hidden = true; row.firstElementChild.innerHTML = ""; };
      row.querySelector("[data-yes]").onclick = async (ev) => {
        ev.target.disabled = true;
        try { await api(`/api/admin/courses/${enc(cid)}/tasks/${enc(t.id)}`, { method: "DELETE" }); S.courses = null; reload("Задача удалена"); }
        catch (err) { ev.target.disabled = false; row.firstElementChild.insertAdjacentHTML("beforeend", `<div class="toast error" role="alert">${esc(err.message)}</div>`); }
      };
    });
  }

  function taskForm(t) {
    t = t || { kind: "choice", title: "", topic: "", question: "", code: "", options: [], answer: "", accept: [], explanation: "", difficulty: 0 };
    const kindOpt = (v) => `<option value="${v}"${t.kind === v ? " selected" : ""}>${KIND_SHORT[v]}</option>`;
    return `<form class="nq-form wx-panel" data-task-form style="margin:12px 0" novalidate>
      <label class="nq-field"><span>Тип задачи</span><select class="select" name="kind">${kindOpt("choice")}${kindOpt("short")}${kindOpt("output")}</select></label>
      <label class="nq-field"><span>Сложность (Эло)</span><input class="input" name="difficulty" type="number" step="0.1" min="-3" max="3" value="${Number(t.difficulty)}">
        <span class="hint">−3 очень легко, 0 средне, +3 очень сложно</span></label>
      <label class="nq-field"><span>Название</span><input class="input" name="title" value="${esc(t.title)}" maxlength="120" required></label>
      <label class="nq-field"><span>Тема</span><input class="input" name="topic" value="${esc(t.topic || "")}" maxlength="80" placeholder="Например: Сортировки"></label>
      <label class="nq-field full"><span>Вопрос</span><textarea class="textarea" name="question" rows="2" maxlength="2000">${esc(t.kind === "output" && t.question === "Что выведет программа?" ? "" : t.question || "")}</textarea>
        <span class="hint" data-for="output">Для «вывода кода» можно оставить пустым: будет «Что выведет программа?»</span></label>
      <label class="nq-field full" data-only="output short choice"><span>Код (необязательно, для «вывода кода» обязательно)</span>
        <textarea class="textarea mono" name="code" rows="6" maxlength="4000" spellcheck="false">${esc(t.code || "")}</textarea></label>
      <div class="nq-actions full" data-only="output"><button class="btn btn-secondary btn-sm" type="button" data-run>Запустить код</button>
        <span class="nq-sub">Ответ для «вывода кода» берётся из фактического вывода, вписывать не нужно.</span></div>
      <div class="full" data-only="output" data-run-out></div>
      <label class="nq-field full" data-only="choice"><span>Варианты, по одному в строке</span>
        <textarea class="textarea" name="options" rows="4" maxlength="3000">${esc((t.options || []).join("\n"))}</textarea></label>
      <label class="nq-field" data-only="choice short"><span>Верный ответ</span><input class="input" name="answer" value="${esc(t.kind !== "output" ? t.answer : "")}" maxlength="500">
        <span class="hint" data-for="choice">Должен совпадать с одним из вариантов</span></label>
      <label class="nq-field" data-only="short"><span>Другие верные ответы, по одному в строке</span>
        <textarea class="textarea" name="accept" rows="2" maxlength="2000">${esc((t.accept || []).join("\n"))}</textarea></label>
      <label class="nq-field full"><span>Объяснение (видно после ответа)</span><textarea class="textarea" name="explanation" rows="2" maxlength="2000">${esc(t.explanation || "")}</textarea></label>
      <div class="nq-actions full"><button class="btn btn-primary btn-sm" type="submit">${t.id ? "Сохранить задачу" : "Добавить задачу"}</button>
        <button class="btn btn-ghost btn-sm" type="button" data-cancel>Отмена</button></div>
      <div class="full" data-msg></div>
    </form>`;
  }

  function wireTaskForm(host, task, save, cancel) {
    const f = host.querySelector("[data-task-form]");
    const sync = () => {
      const k = f.kind.value;
      f.querySelectorAll("[data-only]").forEach((el) => { el.hidden = !el.dataset.only.split(" ").includes(k); });
      f.querySelectorAll("[data-for]").forEach((el) => { el.hidden = el.dataset.for !== k; });
    };
    sync();
    f.kind.onchange = sync;
    f.title.focus();
    f.querySelector("[data-cancel]").onclick = cancel;
    const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean);
    f.querySelector("[data-run]").onclick = async (e) => {
      const out = f.querySelector("[data-run-out]");
      e.target.disabled = true;
      try {
        const r = await api("/api/admin/run", { code: f.code.value });
        out.innerHTML = `<div class="nq-sub" style="margin-bottom:6px">Вывод (это и будет верный ответ):</div><div class="nq-reveal">${esc(r.output)}</div>`;
      } catch (err) { out.innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
      finally { e.target.disabled = false; }
    };
    f.onsubmit = async (e) => {
      e.preventDefault();
      const k = f.kind.value;
      const data = { kind: k, title: f.title.value.trim(), topic: f.topic.value.trim(), question: f.question.value.trim(),
        code: f.code.value.replace(/\s+$/, ""), options: k === "choice" ? lines(f.options.value) : [],
        answer: k === "output" ? "" : f.answer.value.trim(), accept: k === "short" ? lines(f.accept.value) : [],
        explanation: f.explanation.value.trim(), difficulty: Math.max(-3, Math.min(3, +f.difficulty.value || 0)) };
      const m = f.querySelector("[data-msg]");
      if (!data.title) { m.innerHTML = '<div class="toast error" role="alert">Укажите название</div>'; f.title.focus(); return; }
      const b = f.querySelector("button[type=submit]"); b.disabled = true;
      try { await save(data); } catch (err) {
        b.disabled = false;
        m.innerHTML = `<div class="toast error" role="alert">Не удалось сохранить: ${esc(err.message)}</div>`;
      }
    };
  }

  function viewImport(params, rid) {
    $view.innerHTML = `${backLink("#/admin", "К курсам")}
      <div class="nq-task" style="margin-top:8px">
        <div class="card"><div class="card-h">Курс из силлабуса</div>
          <form id="s-form" class="nq-stack">
            <label class="nq-drop" id="s-drop" tabindex="0">
              <input type="file" id="s-file" name="file" accept=".pdf,.docx,.txt,.md" required>
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 16V4M7 9l5-5 5 5M5 20h14"/></svg>
              <b id="s-name">Выберите файл или перетащите его сюда</b>
              <span class="nq-sub">PDF, DOCX, TXT или MD, до 10 МБ</span>
            </label>
            <label class="nq-field" style="max-width:260px"><span>Сколько задач составить</span>
              <input class="input" type="number" name="n_tasks" min="5" max="40" value="20"></label>
            <div class="nq-actions"><button class="btn btn-primary" type="submit" id="s-go">Составить курс</button></div>
            <div id="s-status" aria-live="polite"></div>
          </form></div>
        <aside class="nq-stack"><div class="card muted" style="font-size:var(--fs-2);line-height:1.55">
          <div class="card-h" style="color:var(--text)">Как это работает</div>
          ИИ (Claude) читает силлабус, выделяет темы и составляет задачи трёх типов: выбор варианта, короткий ответ и «что выведет программа».
          Ответы к задачам с кодом сервер перепроверяет запуском кода, неверные задачи отбрасываются.<br><br>
          Курс создаётся черновиком: проверьте задачи, поправьте и опубликуйте. Если ИИ недоступен, будет черновик с темами из силлабуса, задачи добавите вручную.
        </div></aside>
      </div>`;
    const f = document.getElementById("s-form"), drop = document.getElementById("s-drop"), file = document.getElementById("s-file");
    const showName = () => { document.getElementById("s-name").textContent = file.files[0] ? file.files[0].name : "Выберите файл или перетащите его сюда"; };
    file.onchange = showName;
    drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } };
    ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { file.files = e.dataTransfer.files; showName(); } });
    const $st = document.getElementById("s-status");
    const STEPS = ["Читаем файл", "ИИ составляет курс", "Проверяем задачи"];
    const paint = (job) => {
      const i = Math.max(0, STEPS.indexOf(job.step));
      $st.innerHTML = `<ul class="nq-steps">${STEPS.map((s, k) => `<li class="${k < i ? "done" : k === i ? "on" : ""}"><span class="nq-dot"></span>${s}</li>`).join("")}</ul>
        <div class="nq-sub" style="margin-top:8px">Обычно это занимает 1–3 минуты. Страницу можно не обновлять.</div>`;
    };
    f.onsubmit = async (e) => {
      e.preventDefault();
      if (!file.files[0]) { $st.innerHTML = '<div class="toast error" role="alert">Выберите файл силлабуса</div>'; return; }
      const go_ = document.getElementById("s-go"); go_.disabled = true;
      const fd = new FormData(); fd.append("file", file.files[0]); fd.append("n_tasks", f.n_tasks.value || "20");
      let job;
      try { job = await api("/api/admin/syllabus", { form: fd }); } catch (err) {
        go_.disabled = false; $st.innerHTML = `<div class="toast error" role="alert">Не удалось загрузить: ${esc(err.message)}</div>`; return;
      }
      paint(job);
      while (job.status === "running") {
        await new Promise((r) => setTimeout(r, 1500));
        if (rid !== S.renderId) return;   // ушли со страницы: задание продолжится на сервере
        try { job = await api(`/api/admin/jobs/${job.id}`); } catch (err) { continue; }
        paint(job);
      }
      if (job.status === "done") { S.courses = null; go(hashWith(`#/admin/${job.course_id}`, { msg: job.message })); return; }
      go_.disabled = false;
      $st.innerHTML = `<div class="toast error" role="alert">${esc(job.message || "Не удалось составить курс")}</div>`;
    };
  }

  // ---------- «Главная»: что делать дальше, курсы, цель дня, рейтинг ----------
  const DAILY_GOAL = 3;
  function greet(name) {
    const h = new Date().getHours();
    const part = h < 5 ? "Доброй ночи" : h < 12 ? "Доброе утро" : h < 18 ? "Добрый день" : "Добрый вечер";
    return `${part}, ${(name || "").split(/\s+/)[0] || "друг"}`;
  }
  function ring(done, goal) {
    const r = 30, c = 2 * Math.PI * r, k = Math.min(1, done / goal);
    return `<svg class="nq-ring" viewBox="0 0 76 76" role="img" aria-label="Цель дня: ${Math.min(done, goal)} из ${goal}">
      <circle cx="38" cy="38" r="${r}" class="bg"/><circle cx="38" cy="38" r="${r}" class="fg" stroke-dasharray="${(c * k).toFixed(1)} ${c.toFixed(1)}"/>
      <text x="38" y="43" text-anchor="middle">${Math.min(done, goal)}/${goal}</text></svg>`;
  }

  async function viewHome(params, rid) {
    $view.innerHTML = loading("главную");
    let p, courses, hist, next, lb;
    try {
      [p, courses, hist] = await Promise.all([loadProfile(true), loadCourses(true), api(`/api/users/${enc(S.user)}/history?page=1&size=50`)]);
      const cur = courses.find((c) => c.id === S.course) || courses[0];
      const rec = await api(`/api/recommend?user=${enc(S.user)}&course=${enc(cur.id)}`).catch(() => null);
      [next, lb] = await Promise.all([
        rec ? api(`/api/tasks/${enc(rec.task_id)}?user=${enc(S.user)}`).then((t) => ({ ...t, src: rec.source })).catch(() => null) : null,
        p.gamified ? api(`/api/leaderboard?page=1&size=5&condition=${p.condition}`) : null,
      ]);
    } catch (e) { if (rid === S.renderId) errorBlock($view, "главную", e, () => viewHome(params, rid)); return; }
    if (rid !== S.renderId) return;
    const prog = Object.fromEntries((p.courses || []).map((c) => [c.id, c]));
    const cur = courses.find((c) => c.id === S.course) || courses[0];
    const cp = prog[cur.id] || { solved: 0, total: cur.tasks };
    const today = new Date().toDateString();
    const doneToday = hist.items.filter((h) => h.solved && new Date(h.ts).toDateString() === today).length;
    const pctOf = (c) => (c.total ? Math.round((c.solved / c.total) * 100) : 0);
    const finished = next && (next.status === "solved" || next.status === "revealed");
    const span = p.level_to - p.level_from;
    const nextBadge = (p.badges || []).find((b) => !b.earned);

    $view.innerHTML = `<div class="nq-home">
      <div class="nq-stack" style="min-width:0">
        <section class="card nq-hero" aria-labelledby="h-cont">
          <div class="nq-hero-top"><span class="chip chip-blue" style="text-transform:none;letter-spacing:0">${esc(cur.title)}</span>
            <span class="muted num">Решено ${cp.solved} из ${cp.total} · ${pctOf(cp)} %</span></div>
          <div class="nq-bar wide" style="margin:10px 0 18px"><span style="width:${pctOf(cp)}%"></span></div>
          ${next && !finished ? `<div class="nq-eyebrow" id="h-cont">${cp.solved ? "Продолжить обучение" : "Начать курс"}</div>
            <h2 class="nq-hero-t">${esc(next.title)}</h2>
            <div class="nq-sub">${esc(next.topic)}${adaptiveUi() ? ` · шанс решить ${pct(next.p_success)}` : ""}${gamified() && next.xp ? ` · +${n(next.xp)} XP` : ""}</div>
            <div class="nq-actions" style="margin-top:16px">
              <a class="btn btn-primary" style="text-decoration:none" href="#/task/${esc(next.id)}?src=${next.src}">${cp.solved ? "Продолжить" : "Начать"} ${ICON.next}</a>
              <a class="btn btn-secondary" style="text-decoration:none" href="#/tasks">Все задания курса</a></div>`
          : `<div class="nq-eyebrow" id="h-cont">Курс пройден</div><h2 class="nq-hero-t">Все задания курса закрыты</h2>
            <div class="nq-sub">Выберите другой курс ниже или вернитесь к задачам, чтобы попрактиковаться.</div>`}
        </section>

        <section aria-labelledby="h-courses">
          <div class="nq-sec-h"><h2 id="h-courses">Мои курсы</h2><span class="muted">${courses.length} ${plural(courses.length, "курс", "курса", "курсов")}</span></div>
          <div class="nq-course-grid">${courses.map((c) => {
            const pr = prog[c.id] || { solved: 0, total: c.tasks };
            const on = c.id === cur.id;
            return `<article class="card nq-course${on ? " current" : ""}">
              <div class="nq-course-ic" aria-hidden="true">${esc((c.title || "?").trim().slice(0, 2))}</div>
              <h3>${esc(c.title)}</h3>
              <p class="nq-clamp muted">${esc(c.description || "")}</p>
              <div class="nq-topics">${(c.topics || []).slice(0, 3).map((t) => `<span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(t)}</span>`).join("")}</div>
              <div class="nq-course-foot">
                <div style="flex:1;min-width:0"><div class="nq-bar wide"><span style="width:${pctOf(pr)}%"></span></div>
                  <div class="nq-sub num" style="margin-top:6px">${pr.solved} из ${pr.total} · ${pctOf(pr)} %</div></div>
                <button class="btn ${on ? "btn-secondary" : "btn-primary"} btn-sm" type="button" data-open="${esc(c.id)}">${on ? "Открыть" : pr.solved ? "Продолжить" : "Начать"}</button>
              </div></article>`;
          }).join("")}</div>
        </section>
      </div>

      <aside class="nq-stack">
        ${p.gamified ? `<section class="card"><div class="card-h">Сегодня</div>
          <div class="nq-today">${ring(doneToday, DAILY_GOAL)}
            <div><div class="nq-today-t">${doneToday >= DAILY_GOAL ? "Цель дня выполнена" : `Цель дня: ${DAILY_GOAL} ${plural(DAILY_GOAL, "задача", "задачи", "задач")}`}</div>
              <div class="nq-sub">${p.streak ? `Серия ${p.streak} ${plural(p.streak, "день", "дня", "дней")} подряд` : "Решите задачу, чтобы начать серию"}</div></div></div>
          <div class="nq-lvl-row"><span class="nq-lvl">${p.level}</span>
            <div style="flex:1"><div class="nq-bar wide"><span style="width:${span > 0 ? Math.min(100, ((p.xp - p.level_from) / span) * 100) : 100}%"></span></div>
            <div class="nq-sub num" style="margin-top:6px">${n(p.xp)} XP · до ${p.level + 1}-го уровня ${n(p.level_to - p.xp)} XP</div></div></div>
          ${nextBadge ? `<div class="nq-next-badge"><span class="nq-badge-ic" aria-hidden="true">${esc(nextBadge.mark)}</span>
            <div><div class="nq-badge-t">Следующий значок: ${esc(nextBadge.title)}</div><div class="nq-badge-s">${esc(nextBadge.hint)}</div></div></div>` : ""}
        </section>` : `<section class="card"><div class="card-h">Сегодня</div>
          <div class="nq-sub">Решено сегодня: ${doneToday}. Всего решено: ${p.solved}.</div></section>`}

        ${lb ? `<section class="card card-table"><div class="list-filters spread"><span class="card-h" style="border:0;margin:0;padding:0">Рейтинг</span>
            <a href="#/leaderboard" class="muted" style="font-size:var(--fs-2)">Весь рейтинг</a></div>
          ${lb.items.length ? `<ol class="nq-lb">${lb.items.map((r) => `<li class="${r.user_id === S.user ? "me" : ""}">
            <span class="nq-rank${r.rank <= 3 ? " top" : ""}">${r.rank}</span><span class="nq-lb-name">${esc(r.user_id)}${r.user_id === S.user ? " · вы" : ""}</span>
            <span class="num muted">${n(r.xp)} XP</span></li>`).join("")}</ol>
            ${p.rank && p.rank > 5 ? `<div class="nq-sub" style="padding:0 18px 14px">Вы на ${p.rank}-м месте из ${p.users_total}</div>` : ""}`
          : `<div class="nq-sub" style="padding:0 18px 16px">Рейтинг появится после первых решённых задач</div>`}</section>` : ""}

        ${isStaff() ? `<section class="card"><div class="card-h">Преподавателю</div>
          <div class="nq-quick">
            <a href="#/admin/import">Создать курс из силлабуса</a>
            <a href="#/admin">Курсы и задачи</a>
            <a href="#/group">Группа и вовлечённость</a></div></section>` : ""}
      </aside>
    </div>`;
    $view.querySelectorAll("[data-open]").forEach((b) => b.onclick = () => { setCourse(b.dataset.open); go("#/tasks"); });
  }

  // ---------- маршрутизация ----------
  async function route() {
    const rid = ++S.renderId;
    if (AUTH.on && !AUTH.tok) return showLogin(AUTH.error);
    $login.hidden = true; $shell.hidden = false;
    let { view, id, params } = parseHash();
    if (view === "progress") view = "cabinet";   // старые ссылки
    const tab = view === "task" ? "tasks" : view;
    document.querySelectorAll(".hr-tab, .nq-nav").forEach((a) => {
      const on = a.dataset.tab === tab;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    // одно главное действие на экран: в карточке задачи главная кнопка «Проверить»
    $next.classList.toggle("btn-primary", view !== "task");
    $next.classList.toggle("btn-secondary", view === "task");
    $next.style.display = view === "tasks" || view === "task" ? "" : "none";   // у .btn свой display, [hidden] его не перебивает
    paintTitle(view);
    post({ type: "navigate", path: location.hash || "#/tasks" });
    if (!S.profile) {
      $view.innerHTML = loading("профиль");
      try { await loadProfile(); } catch (e) {
        if (rid === S.renderId) errorBlock($view, "профиль", e, route);
        return;
      }
      if (rid !== S.renderId) return;
    }
    const show = (t, on) => document.querySelectorAll(`[data-tab="${t}"]`).forEach((a) => { a.hidden = !on; });
    show("leaderboard", S.profile.gamified);
    show("group", isStaff());
    show("admin", isStaff());
    paintTitle(view);
    paintSideUser();
    if (view === "group" && isStaff()) return viewGroup(params, rid);
    if (view === "admin" && isStaff()) return viewAdmin(id, params, rid);
    if (view === "task" && id) return viewTask(id, rid, params);
    if (view === "leaderboard" && S.profile.gamified) return viewLeaderboard(params, rid);
    if (view === "cabinet") return viewCabinet(params, rid);
    if (view === "tasks") return viewTasks(params, rid);
    return viewHome(params, rid);
  }
  window.addEventListener("hashchange", route);
  if (qs.get("user")) localStorage.setItem("nq.user", qs.get("user"));
  initAuth().then(route);
})();
