/* Questory: геймифицированная платформа обучения. Работает самостоятельно и во iframe портала Workspace.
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

  // ---------- тема: переключатель в шапке, выбор хранится в браузере ----------
  const $theme = document.getElementById("btn-theme");
  function paintTheme() {
    const dark = document.documentElement.dataset.theme === "dark";
    $theme.setAttribute("aria-pressed", String(dark));
    $theme.title = dark ? "Светлая тема" : "Тёмная тема";
    $theme.setAttribute("aria-label", $theme.title);
  }
  $theme.onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("nq.theme", next);
    paintTheme();
  };
  if (inFrame) $theme.hidden = true;   // во iframe тему задаёт портал
  new MutationObserver(paintTheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  paintTheme();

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
    fire: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2c1 3.5 5 5.5 5 11a5 5 0 0 1-10 0c0-2.4 1.2-4 2.5-5 .1 1.6.8 2.7 2 3.2C11 8.7 11.2 5 12 2z"/></svg>',
    bolt: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M13 2 4 14h6l-1 8 9-12h-6z"/></svg>',
    gem: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 3h12l4 6-10 12L2 9z"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>',
    cal: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="3"/><path d="M8 3v4M16 3v4M4 10h16"/></svg>',
    users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18.5 15c1.6.7 2.6 2.4 3 5"/></svg>',
    play: '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>',
    joy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="2.5" y="7" width="19" height="11" rx="5.5"/><path d="M7.5 10.5v4M5.5 12.5h4"/><circle cx="15.5" cy="11.5" r="1" fill="currentColor"/><circle cx="17.8" cy="13.8" r="1" fill="currentColor"/></svg>',
    code: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 7l-5 5 5 5M16 7l5 5-5 5M13.5 4l-3 16"/></svg>',
    book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2.5l2.9 6 6.6.8-4.9 4.6 1.3 6.6L12 17.2l-5.9 3.3 1.3-6.6L2.5 9.3l6.6-.8z"/></svg>',
    apple: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 7c-1.5-1-5-1.3-6.3 2-1.4 3.6.6 9 3.3 10.5 1.2.7 2 .2 3-.3 1 .5 1.8 1 3 .3C17.7 18 19.7 12.6 18.3 9 17 5.7 13.5 6 12 7z"/><path d="M12 7c0-2 1-3.5 3-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    enroll: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l9 4.5-9 4.5-9-4.5z"/><path d="M6 9.5V15c0 1.5 2.7 3 6 3s6-1.5 6-3V9.5"/></svg>',
    plus: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    x: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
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
    // после входа — главная; ссылка на конкретную задачу, главу или карточку сохраняется
    const back = saved && saved.hash && /^#\/(task|learn|admin|groups|semesters)\//.test(saved.hash) ? saved.hash : "#/home";
    history.replaceState(null, "", location.pathname + back);
    if (err) { AUTH.error = qs.get("error_description") || "вход отменён"; return; }
    if (!saved || saved.state !== qs.get("state")) { AUTH.error = "ответ Keycloak не совпал с запросом, войдите ещё раз"; return; }
    try {
      await tokenRequest({ grant_type: "authorization_code", code, redirect_uri: redirectUri(), code_verifier: saved.verifier });
    } catch (e) { AUTH.error = e.message; }
  }

  async function api(path, body) {
    const headers = body && !body.form ? { "Content-Type": "application/json" } : {};
    if (S.token && /^\/api\/(teacher|admin|campus)/.test(path)) headers["X-Teacher-Token"] = S.token;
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
      <div class="nq-login-logo" aria-hidden="true">${document.querySelector(".nq-brand-ic").innerHTML}</div>
      <h1>Questory</h1>
      <p class="muted">Учитесь через квесты: задачи подстраиваются под вас, а за успехи вы получаете опыт, уровни и значки</p>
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
    return { view: parts[0] || "home", id: parts[1], params: new URLSearchParams(query || "") };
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
  const ART = `<svg viewBox="0 0 120 90" aria-hidden="true"><ellipse class="g1" cx="60" cy="78" rx="44" ry="8"/>
    <rect class="g1" x="26" y="14" width="68" height="56" rx="12"/><rect class="g2" x="36" y="26" width="30" height="6" rx="3"/>
    <rect class="g2" x="36" y="38" width="46" height="6" rx="3" opacity=".55"/><rect class="g2" x="36" y="50" width="22" height="6" rx="3" opacity=".35"/>
    <path class="g3" d="M96 10l2.4 5 5.4.6-4 3.7 1.1 5.4L96 22l-4.9 2.7 1.1-5.4-4-3.7 5.4-.6z"/><circle class="g3" cx="18" cy="22" r="3"/></svg>`;
  const emptyArt = (t, s, action) => `<div class="nq-empty-art">${ART}<b>${esc(t)}</b><p>${esc(s)}</p>${action || ""}</div>`;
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
  const TITLES = { analytics: "Аналитика", cabinet: "Личный кабинет", leaderboard: "Рейтинг", group: "Студенты", admin: "Мои курсы",
    enroll: "Семестр", learn: "Учебник", study: "Исследование", semesters: "Семестры", groups: "Группы", users: "Пользователи", catalog: "Каталог курсов",
    plan: "Учебный план", programs: "Образовательные программы" };
  function paintTitle(view) {
    S.view = view;
    document.body.dataset.view = view || "home";
    const c = (S.courses || []).find((x) => x.id === S.course);
    document.getElementById("head-title").textContent = view === "home" || !view
      ? greet(S.profile && S.profile.name) : TITLES[view] || (c ? c.title : "Задания");
    document.title = (view === "home" ? "Главная" : document.getElementById("head-title").textContent) + " · Questory";
  }
  function paintSideUser() {
    const p = S.profile, el = document.getElementById("side-user");
    if (!p || !el) return;
    const name = p.name || p.user_id;
    const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    el.innerHTML = `<a class="nq-side-me" href="#/cabinet"><span class="nq-avatar sm" aria-hidden="true">${esc(initials || "?")}</span>
      <span style="min-width:0"><span class="nq-side-name">${esc(name)}</span><span class="nq-sub">${ROLE[AUTH.on ? p.role : S.role] || ROLE.student}${p.gamified && roleNow() === "student" ? ` · ур. ${p.level}` : ""}</span></span></a>
      ${AUTH.on ? '<button class="btn btn-ghost btn-sm" type="button" id="side-logout" title="Выйти">Выйти</button>' : ""}`;
    const lo = document.getElementById("side-logout");
    if (lo) lo.onclick = logout;
  }
  function paintStats(p) {
    const el = document.getElementById("head-stats");
    if (!el) return;
    if (!p || !p.gamified || roleNow() !== "student") { el.innerHTML = ""; return; }
    el.innerHTML = `<a class="nq-stat fire${p.streak ? "" : " off"}" href="#/analytics" title="Серия дней подряд">${ICON.fire}${p.streak}</a>
      <a class="nq-stat xp" href="#/cabinet" title="Опыт">${ICON.bolt}${n(p.xp)}</a>
      <a class="nq-stat lvl" href="#/cabinet" title="Уровень">${ICON.gem}${p.level}</a>`;
  }
  function paintHead() {
    const p = S.profile;
    if (!p) return;
    paintStats(p);
    const span = p.level_to - p.level_from, done = p.xp - p.level_from;
    const w = span > 0 ? Math.min(100, (done / span) * 100) : 100;
    const c = (S.courses || []).find((x) => x.id === S.course);
    const intro = c && c.id !== "python" ? `${c.title}: ${c.tasks} ${plural(c.tasks, "задача", "задачи", "задач")}${p.adaptive ? " с адаптивным подбором сложности" : ""}`
      : p.adaptive ? "Задачи «что выведет программа» с адаптивным подбором сложности" : "Задачи «что выведет программа» по возрастанию сложности";
    if (!p.gamified) {   // условие К: без игрового слоя
      const cq = (p.courses || []).find((x) => x.id === S.course) || { solved: p.solved, total: p.total_tasks };
      $sub.textContent = cq.solved ? `Решено ${cq.solved} из ${cq.total}` : intro;
      $meta.hidden = true;
      return;
    }
    const cp = (p.courses || []).find((x) => x.id === S.course) || { solved: p.solved, total: p.total_tasks };
    $sub.textContent = cp.solved
      ? `Решено ${cp.solved} из ${cp.total} · ${p.rank ? `место ${p.rank} из ${p.users_total}` : "ещё нет в рейтинге"}${p.streak ? ` · серия ${p.streak} ${plural(p.streak, "день", "дня", "дней")}` : ""}`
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
  // ---------- теория: простая разметка глав ----------
  function md(src) {
    const blocks = [];
    let t = String(src || "").replace(/\r/g, "").replace(/```[^\n]*\n([\s\S]*?)```/g, (_, c) => { blocks.push(c.replace(/\n$/, "")); return `\u0000${blocks.length - 1}\u0000`; });
    const inline = (x) => esc(x).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/\*([^*\s][^*]*)\*/g, "<i>$1</i>");
    return t.split(/\n{2,}/).map((para) => {
      const p = para.trim();
      if (!p) return "";
      const m = p.match(/^\u0000(\d+)\u0000$/);
      if (m) return `<pre class="nq-code"><code>${highlight(blocks[+m[1]])}</code></pre>`;
      const parts = p.split(/\n/);
      if (/^## /.test(parts[0])) return `<h3>${inline(parts[0].slice(3))}</h3>` + (parts.length > 1 ? md(parts.slice(1).join("\n")) : "");
      if (parts.every((l) => /^- /.test(l))) return `<ul>${parts.map((l) => `<li>${inline(l.slice(2))}</li>`).join("")}</ul>`;
      if (parts.every((l) => /^\d+[.)] /.test(l))) return `<ol>${parts.map((l) => `<li>${inline(l.replace(/^\d+[.)] /, ""))}</li>`).join("")}</ol>`;
      if (/\u0000\d+\u0000/.test(p)) return p.split(/\n/).map((l) => { const k = l.match(/^\u0000(\d+)\u0000$/); return k ? `<pre class="nq-code"><code>${highlight(blocks[+k[1]])}</code></pre>` : l.trim() ? `<p>${inline(l)}</p>` : ""; }).join("");
      return `<p>${parts.map(inline).join("<br>")}</p>`;
    }).join("");
  }
  const LESSONS = {};
  async function loadLessons(cid, fresh) {
    if (!LESSONS[cid] || fresh) LESSONS[cid] = await api(`/api/courses/${enc(cid)}/lessons`);
    return LESSONS[cid];
  }
  const readKey = (cid) => `nq.read.${S.user}.${cid}`;
  const readSet = (cid) => new Set(JSON.parse(localStorage.getItem(readKey(cid)) || "[]"));
  function markRead(cid, topic) { const r = readSet(cid); r.add(topic); localStorage.setItem(readKey(cid), JSON.stringify([...r])); }

  async function viewLearn(params, rid) {
    $view.innerHTML = loading("учебник");
    const courses = await loadCourses().catch(() => []);
    if (rid !== S.renderId) return;
    const cid = params.get("c") && courses.some((c) => c.id === params.get("c")) ? params.get("c") : S.course;
    if (cid !== S.course) setCourse(cid);
    let L;
    try { L = await loadLessons(cid); } catch (e) { if (rid === S.renderId) errorBlock($view, "учебник", e, () => viewLearn(params, rid)); return; }
    if (rid !== S.renderId) return;
    const chs = L.chapters;
    const want = params.get("t");
    const cur = chs.find((x) => x.topic === want) || chs.find((x) => x.has_theory && !readSet(cid).has(x.topic)) || chs.find((x) => x.has_theory) || chs[0];
    if (cur && cur.has_theory) markRead(cid, cur.topic);
    const read = readSet(cid);
    const i = chs.indexOf(cur);
    const nextT = chs.slice(i + 1).find((x) => x.has_theory);
    const prevT = chs.slice(0, Math.max(0, i)).reverse().find((x) => x.has_theory);
    const href = (x) => `#/learn?c=${enc(cid)}&t=${enc(x.topic)}`;
    const pickCourse = courses.length > 1 ? `<div class="nq-course-pick"><label for="l-course" class="muted">Курс</label>
        <select class="select" id="l-course">${courses.map((c) => `<option value="${esc(c.id)}"${c.id === cid ? " selected" : ""}>${esc(c.title)}</option>`).join("")}</select></div>` : "";
    const done = chs.filter((x) => x.has_theory && read.has(x.topic)).length;
    $view.innerHTML = `${pickCourse}
      <div class="nq-learn">
        <nav class="card nq-toc" aria-label="Оглавление">
          <div class="card-h">Оглавление <span class="muted num" style="text-transform:none;letter-spacing:0">${done} из ${L.with_theory}</span></div>
          <div class="nq-bar" style="margin:0 0 10px"><span style="width:${L.with_theory ? (done / L.with_theory) * 100 : 0}%"></span></div>
          <ol>${chs.map((x) => `<li><a href="${href(x)}" class="${x === cur ? "active" : ""}${x.has_theory ? "" : " empty"}"${x === cur ? ' aria-current="page"' : ""}>
            <span class="nq-toc-n${x.has_theory && read.has(x.topic) ? " read" : ""}">${x.has_theory && read.has(x.topic) ? "✓" : x.n}</span>
            <span><b>${esc(x.title)}</b><span class="nq-sub">${x.has_theory ? `${x.minutes} мин чтения` : "теории пока нет"} · ${x.tasks.length} ${plural(x.tasks.length, "задача", "задачи", "задач")}</span></span></a></li>`).join("")}</ol>
        </nav>
        ${cur ? `<article class="card nq-lesson">
          <div class="nq-eyebrow">Глава ${cur.n} · ${esc(cur.topic)}</div>
          <h2>${esc(cur.title)}</h2>
          ${cur.has_theory ? `<div class="nq-sub" style="margin-bottom:14px">${cur.minutes} мин чтения</div><div class="nq-prose">${md(cur.body)}</div>`
            : `<div class="nq-sub" style="margin:12px 0">Преподаватель ещё не добавил теорию к этой теме. Можно сразу перейти к задачам.</div>`}
          <div class="nq-lesson-foot">
            ${cur.tasks.length ? `<a class="btn btn-primary" href="#/tasks?topic=${enc(cur.topic)}" data-go="${esc(cid)}" style="text-decoration:none">${ICON.next} Решать задачи темы · ${cur.tasks.length}</a>` : ""}
            <span style="flex:1"></span>
            ${prevT ? `<a class="btn btn-ghost btn-sm" href="${href(prevT)}" style="text-decoration:none">← ${esc(prevT.title)}</a>` : ""}
            ${nextT ? `<a class="btn btn-secondary btn-sm" href="${href(nextT)}" style="text-decoration:none">Дальше: ${esc(nextT.title)} →</a>` : ""}
          </div></article>` : emptyArt("Глав пока нет", "В этом курсе ещё нет теории")}
      </div>`;
    const sel = document.getElementById("l-course");
    if (sel) sel.onchange = () => { setCourse(sel.value); go(`#/learn?c=${enc(sel.value)}`); };
    $view.querySelectorAll("[data-go]").forEach((a) => a.onclick = () => setCourse(a.dataset.go));
    window.scrollTo(0, 0);
  }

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

  const KIND = { output: "Что выведет программа?", choice: "Выберите верный вариант", short: "Впишите ответ", arena: "Код-арена" };
  async function viewTask(id, rid, params) {
    const src = ["recommended", "explore"].includes(params.get("src")) ? params.get("src") : "list";
    $view.innerHTML = loading("задание");
    let t;
    try { t = await api(`/api/tasks/${enc(id)}?user=${enc(S.user)}`); } catch (e) {
      if (rid === S.renderId) errorBlock($view, "задание", e, () => viewTask(id, rid, params));
      return;
    }
    if (rid !== S.renderId) return;
    const cs = await loadCourses().catch(() => []);
    if (rid !== S.renderId) return;
    if (t.course !== S.course && cs.some((c) => c.id === t.course)) setCourse(t.course);
    paintTitle("task");
    if (t.kind === "arena") return viewArena(t, src, rid);
    const closed = t.status === "solved" || t.status === "revealed";
    $view.innerHTML = `
      <a class="btn btn-ghost btn-sm" href="${S.lastList}" style="text-decoration:none;margin-left:-10px">${ICON.back} К списку</a>
      <div class="nq-task-h"><span class="mono muted">${t.id}</span><h2>${esc(t.title)}</h2><span id="t-status">${statusChip(t.status)}</span></div>
      <div class="nq-task" style="margin-top:12px">
        <div class="card">
          <div class="card-h"><span>${t.kind === "output" ? esc(t.question) : KIND[t.kind]}</span><span class="row" style="gap:8px"><span id="t-theory"></span><span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(t.topic)}</span></span></div>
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

    loadLessons(t.course).then((L) => {
      const ch = L.chapters.find((x) => x.topic === t.topic && x.has_theory);
      const box = document.getElementById("t-theory");
      if (ch && box && rid === S.renderId) box.innerHTML = `<a class="chip chip-blue nq-theory-link" href="#/learn?c=${enc(t.course)}&t=${enc(t.topic)}" title="${esc(ch.title)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">${NI.learn}</svg>Теория</a>`;
    }).catch(() => {});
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

  // ---------- «Код-арена»: код управляет роботом или змейкой ----------
  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  function arenaPainter(canvas, game, level) {
    const ctx = canvas.getContext("2d");
    const grid = game === "robot" ? level.grid : null;
    const cols = game === "robot" ? grid[0].length : level.size[0];
    const rows = game === "robot" ? grid.length : level.size[1];
    let cell = 40;
    function fit() {
      const w = canvas.parentElement.clientWidth || 480;
      cell = Math.max(18, Math.min(56, Math.floor(w / cols)));
      const dpr = window.devicePixelRatio || 1;
      canvas.width = cols * cell * dpr; canvas.height = rows * cell * dpr;
      canvas.style.width = cols * cell + "px"; canvas.style.height = rows * cell + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    const C = {};
    function colors() {
      ["floor", "floor-2", "wall", "wall-top", "board", "board-2", "snake", "snake-head", "apple", "leaf", "robot", "robot-2", "eye", "pupil", "flag", "star"]
        .forEach((k) => { C[k] = cssVar("--q-" + k); });
    }
    function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
    function star(cx, cy, R, fill) {
      ctx.beginPath();
      for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + (i * Math.PI) / 5, r = i % 2 ? R * 0.45 : R;
        ctx.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a));
      }
      ctx.closePath(); ctx.fillStyle = fill; ctx.fill();
    }
    const ANG = { up: -Math.PI / 2, right: 0, down: Math.PI / 2, left: Math.PI };
    function drawRobot(f, prev, t) {
      for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
        const c = grid[y][x];
        if (c === "#") {
          ctx.fillStyle = C.wall; rr(x * cell + 1, y * cell + 1, cell - 2, cell - 2, cell * 0.18); ctx.fill();
          ctx.fillStyle = C["wall-top"]; rr(x * cell + 3, y * cell + 3, cell - 6, cell * 0.35, cell * 0.14); ctx.fill();
        } else {
          ctx.fillStyle = (x + y) % 2 ? C.floor : C["floor-2"]; ctx.fillRect(x * cell, y * cell, cell, cell);
        }
        if (c === "F") {
          const px = x * cell + cell * 0.32, py = y * cell + cell * 0.18;
          ctx.fillStyle = C.wall; ctx.fillRect(px, py, cell * 0.07, cell * 0.66);
          ctx.fillStyle = C.flag; ctx.beginPath(); ctx.moveTo(px + cell * 0.07, py);
          ctx.lineTo(px + cell * 0.5, py + cell * 0.14); ctx.lineTo(px + cell * 0.07, py + cell * 0.3); ctx.fill();
        }
      }
      const pulse = 1 + 0.08 * Math.sin(performance.now() / 220);
      (f.stars || []).forEach(([x, y]) => star(x * cell + cell / 2, y * cell + cell / 2, cell * 0.3 * pulse, C.star));
      const a = prev || f;
      const k = prev ? t : 1;
      const x = (a.x + (f.x - a.x) * k + 0.5) * cell, y = (a.y + (f.y - a.y) * k + 0.5) * cell;
      let a0 = ANG[a.dir], a1 = ANG[f.dir];
      if (a1 - a0 > Math.PI) a0 += 2 * Math.PI; if (a0 - a1 > Math.PI) a1 += 2 * Math.PI;
      const ang = a0 + (a1 - a0) * k;
      const shake = f.crashed ? Math.sin(performance.now() / 30) * cell * 0.05 : 0;
      ctx.save(); ctx.translate(x + shake, y); ctx.rotate(ang);
      const s = cell * 0.36;
      const g = ctx.createLinearGradient(-s, -s, s, s);
      g.addColorStop(0, f.crashed ? C.apple : C["robot-2"]); g.addColorStop(1, f.crashed ? C.flag : C.robot);
      ctx.fillStyle = g; rr(-s, -s, 2 * s, 2 * s, s * 0.45); ctx.fill();
      [-1, 1].forEach((side) => {
        ctx.fillStyle = C.eye; ctx.beginPath(); ctx.arc(s * 0.35, side * s * 0.38, s * 0.26, 0, 7); ctx.fill();
        ctx.fillStyle = C.pupil; ctx.beginPath(); ctx.arc(s * 0.45, side * s * 0.38, s * 0.12, 0, 7); ctx.fill();
      });
      ctx.fillStyle = C.star; ctx.beginPath(); ctx.arc(-s * 0.55, 0, s * 0.14, 0, 7); ctx.fill();
      ctx.restore();
    }
    function drawSnake(f) {
      for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
        ctx.fillStyle = (x + y) % 2 ? C.board : C["board-2"]; ctx.fillRect(x * cell, y * cell, cell, cell);
      }
      (level.walls || []).forEach(([x, y]) => {
        ctx.fillStyle = C.wall; rr(x * cell + 1, y * cell + 1, cell - 2, cell - 2, cell * 0.2); ctx.fill();
      });
      if (f.food) {
        const [fx, fy] = f.food, b = 1 + 0.07 * Math.sin(performance.now() / 180);
        ctx.fillStyle = C.apple; ctx.beginPath(); ctx.arc((fx + 0.5) * cell, (fy + 0.55) * cell, cell * 0.32 * b, 0, 7); ctx.fill();
        ctx.fillStyle = C.leaf; ctx.beginPath(); ctx.ellipse((fx + 0.62) * cell, (fy + 0.2) * cell, cell * 0.13, cell * 0.07, -0.6, 0, 7); ctx.fill();
      }
      const body = f.body, L = body.length;
      for (let i = L - 1; i >= 0; i--) {
        const [x, y] = body[i], pad = cell * (0.08 + 0.1 * (i / Math.max(1, L)));
        ctx.globalAlpha = 1 - 0.35 * (i / Math.max(1, L));
        ctx.fillStyle = i === 0 ? C["snake-head"] : C.snake;
        rr(x * cell + pad, y * cell + pad, cell - 2 * pad, cell - 2 * pad, cell * 0.3); ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (L) {
        const [hx, hy] = body[0];
        const [nx, ny] = L > 1 ? body[1] : [hx - 1, hy];
        const dx = Math.sign(hx - nx), dy = Math.sign(hy - ny);
        [-1, 1].forEach((side) => {
          const ex = (hx + 0.5 + dx * 0.18 - dy * side * 0.2) * cell, ey = (hy + 0.5 + dy * 0.18 + dx * side * 0.2) * cell;
          ctx.fillStyle = C.eye; ctx.beginPath(); ctx.arc(ex, ey, cell * 0.11, 0, 7); ctx.fill();
          ctx.fillStyle = C.pupil; ctx.beginPath(); ctx.arc(ex + dx * cell * 0.04, ey + dy * cell * 0.04, cell * 0.055, 0, 7); ctx.fill();
        });
      }
    }
    let frames = null, idx = 0, t0 = 0, speed = 1, raf = 0, onDone = null, idle = null;
    const step = () => (game === "robot" ? 330 : 95) / speed;
    function draw(now) {
      if (!canvas.isConnected) return;
      ctx.clearRect(0, 0, cols * cell, rows * cell);
      if (frames) {
        let t = (now - t0) / step();
        while (t >= 1 && idx < frames.length - 1) { idx++; t0 += step(); t -= 1; }
        const f = frames[idx];
        if (game === "robot") drawRobot(f, idx > 0 && idx < frames.length ? frames[idx - 1] : null, Math.min(1, t));
        else drawSnake(f);
        if (idx >= frames.length - 1 && t >= 1 && onDone) { const cb = onDone; onDone = null; cb(); }
        if (cb2) cb2(f);
      } else if (idle) {
        game === "robot" ? drawRobot(idle, null, 1) : drawSnake(idle);
      }
      raf = requestAnimationFrame(draw);
    }
    let cb2 = null;
    colors(); fit();
    new MutationObserver(colors).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    window.addEventListener("resize", fit);
    raf = requestAnimationFrame(draw);
    return {
      idle(f) { frames = null; idle = f; },
      play(fr, done, tick) { frames = fr; idx = 0; t0 = performance.now(); onDone = done; cb2 = tick; },
      speed(k) { speed = k; },
      stop() { cancelAnimationFrame(raf); },
    };
  }
  function arenaStart(game, level) {
    if (game === "robot") {
      let st = { x: 0, y: 0, dir: level.dir || "right", stars: [], crashed: false };
      level.grid.forEach((row, y) => [...row].forEach((c, x) => {
        if (c === "R") { st.x = x; st.y = y; }
        if (c === "*") st.stars.push([x, y]);
      }));
      return st;
    }
    return { body: level.body, food: null, score: 0, dead: "" };
  }

  async function viewArena(t, src, rid) {
    const A = t.arena, closed = t.status === "solved" || t.status === "revealed";
    const key = `nq.code.${S.user}.${t.id}`;
    const saved = localStorage.getItem(key);
    const [goal, api_] = t.question.split("\n\n");
    const apiHtml = esc(api_ || "").replace(/(\w+\([^)]*\))/g, "<code>$1</code>");
    const scoreIco = A.game === "robot" ? ICON.star : ICON.apple;
    const total = A.game === "robot" ? A.level.grid.join("").split("*").length - 1 : A.level.goal;
    $view.innerHTML = `
      <a class="btn btn-ghost btn-sm" href="${S.lastList}" style="text-decoration:none;margin-left:-10px">${ICON.back} К списку</a>
      <div class="nq-task-h"><span class="chip chip-blue" style="text-transform:none;letter-spacing:0">${A.game === "robot" ? "Робот" : "Змейка"}</span><h2>${esc(t.title)}</h2><span id="t-status">${statusChip(t.status)}</span>
        ${gamified() && t.xp ? `<span class="nq-stat xp" style="height:30px">${ICON.bolt}+${n(t.xp)}</span>` : ""}</div>
      <div class="nq-arena" style="margin-top:12px">
        <section class="card nq-stage" aria-label="Игровое поле">
          <div class="nq-stage-top"><span class="nq-sub">${A.game === "robot" ? "Поле робота" : `Поле ${A.level.size[0]}×${A.level.size[1]}`}</span>
            ${total ? `<span class="nq-score" style="color:var(--${A.game === "robot" ? "q-amber" : "q-apple"})">${scoreIco}<span id="ar-score">0</span>&nbsp;/ ${total}</span>` : ""}</div>
          <div class="nq-canvas-box"><canvas id="ar-canvas" role="img" aria-label="Анимация: ${esc(goal)}"></canvas><div class="nq-overlay" id="ar-ov"></div></div>
          <div class="nq-controls">
            <button class="btn btn-go" type="button" id="ar-run">${ICON.play} Запустить</button>
            <button class="btn btn-secondary btn-sm" type="button" id="ar-reset">${ICON.refresh} Сброс поля</button>
            <span class="spacer"></span>
            <div class="nq-speed" role="group" aria-label="Скорость">${[1, 2, 4].map((k) => `<button type="button" data-sp="${k}" class="${k === 1 ? "on" : ""}">×${k}</button>`).join("")}</div>
          </div>
          <div id="t-out" aria-live="polite"></div>
        </section>
        <section class="card">
          <p class="nq-goal">${esc(goal)}</p>
          <p class="nq-api">${apiHtml}</p>
          <div class="nq-editor"><pre class="nq-gutter" id="ar-gutter" aria-hidden="true"></pre>
            <textarea id="ar-code" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Ваш код на Python">${esc(saved || t.code)}</textarea></div>
          <div class="row" style="margin-top:8px;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <span class="nq-hint-k">Ctrl+Enter — запустить · Tab — отступ 4 пробела</span>
            <div class="row" style="gap:6px;flex-wrap:wrap">
              <button class="btn btn-ghost btn-sm" type="button" id="ar-restore">Вернуть заготовку</button>
              ${closed ? "" : '<button class="btn btn-ghost btn-sm" type="button" id="btn-giveup">Показать решение</button>'}</div>
          </div>
          <div id="ar-log"></div>
          <div id="t-confirm"></div>
          <div id="ar-sol"></div>
        </section>
      </div>`;
    const $code = document.getElementById("ar-code"), $gut = document.getElementById("ar-gutter");
    const $out = document.getElementById("t-out"), $log = document.getElementById("ar-log"), $ov = document.getElementById("ar-ov");
    const $run = document.getElementById("ar-run"), $score = document.getElementById("ar-score");
    const painter = arenaPainter(document.getElementById("ar-canvas"), A.game, A.level);
    const start = arenaStart(A.game, A.level);
    painter.idle(start);
    const gutter = () => { $gut.textContent = Array.from({ length: $code.value.split("\n").length }, (_, i) => i + 1).join("\n"); $gut.scrollTop = $code.scrollTop; };
    gutter();
    $code.addEventListener("scroll", () => { $gut.scrollTop = $code.scrollTop; });
    $code.addEventListener("input", () => { gutter(); localStorage.setItem(key, $code.value); });
    $code.addEventListener("keydown", (e) => {
      if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); document.execCommand("insertText", false, "    "); }
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $run.click(); }
    });
    $view.querySelectorAll("[data-sp]").forEach((b) => b.onclick = () => {
      $view.querySelectorAll("[data-sp]").forEach((x) => x.classList.toggle("on", x === b)); painter.speed(+b.dataset.sp);
    });
    document.getElementById("ar-reset").onclick = () => { painter.idle(start); $ov.innerHTML = ""; if ($score) $score.textContent = "0"; };
    document.getElementById("ar-restore").onclick = () => { $code.value = t.code; localStorage.removeItem(key); gutter(); };
    let state = t.status;
    $run.onclick = async () => {
      $run.disabled = true; $ov.innerHTML = ""; $out.innerHTML = ""; $log.innerHTML = "";
      let r;
      try { r = await api(`/api/tasks/${enc(t.id)}/run`, { code: $code.value }); }
      catch (e) { $run.disabled = false; $out.innerHTML = `<div class="toast nq-result error" role="alert">Не удалось запустить: ${esc(e.message)}</div>`; return; }
      if (r.log) $log.innerHTML = `<div class="nq-log" aria-label="Вывод print">${esc(r.log)}</div>`;
      if (r.error) $log.insertAdjacentHTML("beforeend", `<div class="nq-log err" role="alert">${esc(r.error)}</div>`);
      painter.play(r.frames, async () => {
        $run.disabled = false;
        $ov.innerHTML = `<div class="${r.ok ? "win" : "fail"}">${esc(r.ok ? "Уровень пройден!" : r.message)}</div>`;
        if (!r.ok) {
          $out.innerHTML = `<div class="toast nq-result error nq-pop" role="status">${esc(r.message)}. Поправьте код и запустите снова: неудачные запуски опыт не уменьшают.</div>`;
          return;
        }
        if (state === "solved" || state === "revealed") {
          $out.innerHTML = `<div class="toast success nq-result nq-pop" role="status">${esc(r.message)}. Задача уже закрыта, опыт не начисляется.</div>`;
          return;
        }
        try {
          const a = await api(`/api/tasks/${enc(t.id)}/answer`, { user_id: S.user, answer: $code.value, source: src });
          if (!a.correct) throw new Error("проверка не прошла");
          state = "solved";
          document.getElementById("t-status").innerHTML = statusChip("solved");
          const gb = document.getElementById("btn-giveup"); if (gb) gb.remove();
          const res = a.result, extras = [];
          if (res.level_up) extras.push(`<span class="chip chip-blue">Новый уровень: ${res.level}</span>`);
          res.new_badges.forEach((b) => extras.push(`<span class="chip chip-green">Значок «${esc(b.title)}»</span>`));
          $out.innerHTML = `<div class="toast success nq-result nq-pop" role="status"><b>${esc(r.message)}!</b>${gamified() ? ` +${n(res.xp_gained)} XP, всего ${n(res.xp_total)} XP.` : ""}
            ${extras.length && gamified() ? `<div class="row">${extras.join("")}</div>` : ""}
            <div class="row"><a class="btn btn-primary btn-sm" href="#/task/${res.next_task}?src=recommended" style="text-decoration:none">Следующий уровень ${ICON.next}</a></div></div>`;
          loadProfile(true).catch(() => {});
        } catch (e) {
          $out.innerHTML = `<div class="toast nq-result error" role="alert">Не удалось засчитать решение: ${esc(e.message)}</div>`;
        }
      }, (f) => { if ($score) $score.textContent = A.game === "robot" ? total - (f.stars || []).length : f.score; });
    };
    const showSol = (code, why) => {
      document.getElementById("ar-sol").innerHTML = `<div style="margin-top:14px"><div class="nq-sub" style="margin-bottom:6px">${why}</div>
        <pre class="nq-code"><code>${highlight(code)}</code></pre>
        <button class="btn btn-secondary btn-sm" type="button" id="ar-use" style="margin-top:8px">Вставить в редактор</button>
        ${t.explanation ? `<div class="nq-explain">${esc(t.explanation)}</div>` : ""}</div>`;
      document.getElementById("ar-use").onclick = () => { $code.value = code; gutter(); $code.focus(); };
    };
    if (closed && t.answer) showSol(t.answer, t.status === "solved" ? "Уровень пройден. Эталонное решение:" : "Эталонное решение:");
    const $gu = document.getElementById("btn-giveup");
    if ($gu) $gu.onclick = () => {
      const $c = document.getElementById("t-confirm");
      $c.innerHTML = `<div class="wx-panel nq-confirm" style="margin-top:12px" role="group" aria-label="Подтверждение">
        <p>Показать решение? ${gamified() ? "Опыт за уровень начислить уже не получится" : "Задача будет закрыта"}.</p>
        <div class="row"><button class="btn btn-secondary btn-sm" type="button" data-no>Ещё попробую</button>
        <button class="btn btn-danger btn-sm" type="button" data-yes>Показать решение</button></div></div>`;
      $c.querySelector("[data-no]").onclick = () => { $c.innerHTML = ""; };
      $c.querySelector("[data-yes]").onclick = async (ev) => {
        ev.target.disabled = true;
        try {
          const r = await api(`/api/tasks/${enc(t.id)}/give-up`, { user_id: S.user, source: src });
          $c.innerHTML = ""; $gu.remove(); state = "revealed";
          document.getElementById("t-status").innerHTML = statusChip("revealed");
          showSol(r.answer, "Эталонное решение:");
          loadProfile(true).catch(() => {});
        } catch (err) { ev.target.disabled = false; $c.insertAdjacentHTML("beforeend", `<div class="toast error" role="alert">${esc(err.message)}</div>`); }
      };
    };
  }

  // ---------- вкладка «Рейтинг» ----------
  async function viewLeaderboard(params, rid) {
    const page = Math.max(1, +params.get("page") || 1);
    $view.innerHTML = `<div class="card card-table nq-lb-card">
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
        $lb.innerHTML = emptyArt("В рейтинге пока никого", "Решите первую задачу и займите первое место",
          '<a class="btn btn-secondary btn-sm" href="#/tasks" style="text-decoration:none">К заданиям</a>');
        return;
      }
      const best = Math.max(1, ...data.items.map((r) => r.xp_week || 0));
      const ini = (name) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";
      $lb.innerHTML = `<ol class="nq-lb" aria-label="Рейтинг">${data.items.map((r) => `<li class="nq-lb-row${r.user_id === S.user ? " nq-me" : ""}">
          <span class="nq-lb-rank">${medal(r.rank)}</span>
          <span class="nq-avatar sm" aria-hidden="true">${esc(ini(r.name))}</span>
          <span class="nq-lb-who"><span class="nq-title">${esc(r.name)}${r.user_id === S.user ? ' <span class="chip chip-blue">Вы</span>' : ""}</span>
            <span class="nq-lb-facts">
              <span title="Решено задач">${ICON.check} ${r.solved}</span>
              <span title="Серия дней подряд" class="${r.streak ? "on" : ""}">${ICON.fire} ${r.streak}</span>
              <span title="Значков">${ICON.gem} ${r.badges}</span></span></span>
          <span class="nq-lb-level" title="Уровень ${r.level}: ${r.level_pct} % до следующего">
            <span class="nq-lvl">${r.level}</span><span class="nq-bar"><span style="width:${r.level_pct}%"></span></span></span>
          <span class="nq-lb-week" title="Опыт за последние 7 дней">
            <span class="nq-spark"><span style="width:${Math.round(100 * (r.xp_week || 0) / best)}%"></span></span>
            <span class="num ${r.xp_week ? "up" : "muted2"}">${r.xp_week ? "+" + n(r.xp_week) : "0"}</span></span>
          <span class="nq-lb-xp num">${n(r.xp)}<small> XP</small></span></li>`).join("")}</ol>
        <div class="nq-lb-legend nq-sub">${ICON.fire} серия дней · ${ICON.gem} значки · полоска — путь до следующего уровня · <b>+XP</b> — опыт за 7 дней</div>
        ${pager(page, data.size, data.total, (i) => hashWith("#/leaderboard", { page: i }))}`;
    };
    document.getElementById("lb-refresh").onclick = load;
    await load();
  }

  // ---------- вкладка «Личный кабинет» ----------
  const medal = (rank) => rank <= 3 ? `<span class="nq-medal m${rank}">${rank}</span>` : `<span class="nq-rank">${rank}</span>`;
  const ROLE = { student: "Студент", teacher: "Преподаватель", admin: "Администратор" };
  function personCard(p) {
    const name = p.name || p.user_id;
    const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    return `<div class="card nq-profile"><div class="nq-profile-cover"><svg viewBox="0 0 180 80" aria-hidden="true">
      <circle class="g1" cx="140" cy="40" r="36"/><circle class="g1" cx="60" cy="70" r="22"/>
      <path class="st" d="M100 12l2.6 5.3 5.9.7-4.3 4 1.1 5.8-5.3-2.9-5.3 2.9 1.1-5.8-4.3-4 5.9-.7z"/><circle class="st" cx="170" cy="14" r="3"/></svg></div>
      <div class="nq-person">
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
    if (roleNow() !== "student") return staffCabinet(rid);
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
    const tile = (ico, cls, value, label) => `<div class="card nq-tile"><span class="nq-kpi-ico ${cls}">${ico}</span><div><b>${value}</b><span>${label}</span></div></div>`;
    $view.innerHTML = `${personCard(p)}
      <div class="nq-tiles">
        ${p.gamified ? tile(ICON.gem, "", `${p.level} <small class="muted" style="font-size:var(--fs-2);font-weight:500">ур.</small>`, `${n(p.xp)} XP · до следующего ${n(p.level_to - p.xp)}`) : ""}
        ${tile(ICON.check, "green", `${p.solved} <small class="muted" style="font-size:var(--fs-2);font-weight:500">из ${p.total_tasks}</small>`, "задач решено")}
        ${tile(ICON.target, "sky", p.first_try, "с первой попытки")}
        ${gamified() ? tile(ICON.fire, "warm", p.streak, plural(p.streak, "день подряд", "дня подряд", "дней подряд")) : tile(ICON.book, "warm", p.revealed, "ответ показан")}
      </div>
      ${p.gamified ? `<div class="card" style="margin-bottom:16px"><div class="card-h">Уровень ${p.level}<span class="muted num" style="text-transform:none;letter-spacing:0">${n(p.xp)} XP</span></div>
        <div class="nq-bar wide" style="margin:4px 0 8px"><span style="width:${span > 0 ? Math.min(100, done / span * 100) : 100}%"></span></div>
        <div class="nq-sub">До ${p.level + 1}-го уровня осталось ${n(p.level_to - p.xp)} XP. Опыт даётся за каждую решённую задачу, больше за сложные и с первой попытки.</div></div>` : ""}
      ${coursesCard(p)}
      <div class="nq-grid">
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
      $h.innerHTML = emptyArt("Ваша история начинается здесь", "Решите первую задачу: здесь появятся решения, опыт и попытки",
        '<a class="btn btn-primary btn-sm" href="#/home" style="text-decoration:none">Решить первую задачу</a>');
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
  // полные названия условий эксперимента: «К / СГ / АГ» без расшифровки непонятны
  const COND_FULL = { control: "Контрольная", static: "Статическая", adaptive: "Адаптивная" };
  const COND_HINT = {
    control: "Контрольная группа: только задачи и вердикт, без опыта, уровней, значков и рейтинга. Задачи по порядку сложности.",
    static: "Статическая геймификация: фиксированный опыт за задачу, уровни, значки, рейтинг. Задачи по порядку сложности.",
    adaptive: "Адаптивная геймификация: всё из статической, опыт и подбор задач следуют рейтингу Эло (шанс решить ≈ 70 %).",
  };
  const condChip = (c) => `<span class="nq-cond ${c}" title="${esc(COND_HINT[c])}"><i aria-hidden="true"></i>${COND_FULL[c]}<small>${COND[c]}</small></span>`;
  const condLegend = () => `<div class="nq-cond-legend">${Object.keys(COND).map((c) => `<div>${condChip(c)}<span class="nq-sub">${esc(COND_HINT[c].split(": ")[1])}</span></div>`).join("")}</div>`;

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
            ${[["", "Все группы"], ...Object.entries(COND_FULL)].map(([v, l]) =>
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
    loadStudyCard(rid);
    const loadSummary = async () => {
      $sum.innerHTML = loading("сводку");
      let d;
      try { d = await api("/api/teacher/summary"); } catch (e) { if (rid === S.renderId) errorBlock($sum, "сводку", e, loadSummary); return; }
      if (rid !== S.renderId) return;
      const f = (x, k = 2) => (x == null ? "—" : Number(x).toFixed(k).replace(".", ","));
      const r3 = d.rq3.explore;
      $sum.innerHTML = `<div class="nq-grid">${d.conditions.map((c) => `
        <div class="card"><div class="card-h"><span>${condChip(c.condition)}</span></div>
          <div class="nq-sub" style="margin:-6px 0 10px">${esc(COND_HINT[c.condition].split(": ")[1])}</div>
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
      $list.innerHTML = `${condLegend()}<div class="nq-scroll"><table class="tbl"><thead><tr><th>Студент</th><th title="Группа эксперимента">Группа</th>
          <th class="right" title="Индекс вовлечённости за последние 14 дней">EI</th><th class="right">Решено</th>
          <th class="right nq-hide-sm">Активных дней</th><th class="nq-hide-sm">Был</th></tr></thead>
        <tbody>${d.items.map((r) => `<tr>
          <td>${esc(r.user_id)}</td>
          <td><label class="nq-sr" for="c-${esc(r.user_id)}">Условие</label>
            <select class="select nq-cond-sel ${r.condition}" style="padding:4px 8px" id="c-${esc(r.user_id)}" data-u="${esc(r.user_id)}" title="${esc(COND_HINT[r.condition])}">
            ${Object.keys(COND).map((v) => `<option value="${v}"${v === r.condition ? " selected" : ""}>${COND_FULL[v]} (${COND[v]})</option>`).join("")}</select></td>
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
          msg.innerHTML = `<div class="toast success" style="margin:10px 0" role="status">${esc(sel.dataset.u)} переведён в группу «${COND_FULL[sel.value]}». Сводка обновлена.</div>`;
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
  const KIND_SHORT = { output: "Вывод кода", choice: "Выбор", short: "Короткий ответ", arena: "Код-арена" };
  const statusChipCourse = (st) => st === "published" ? '<span class="chip chip-green">Опубликован</span>' : '<span class="chip chip-amber">Черновик</span>';
  const backLink = (href, text) => `<a class="btn btn-ghost btn-sm" href="${href}" style="text-decoration:none;margin-left:-10px">${ICON.back} ${text}</a>`;

  async function viewAdmin(id, params, rid) {
    if (id === "import") return viewImport(params, rid);
    if (id === "new") return viewNewCourse(rid);
    if (id) return viewCourse(id, params, rid);
    $view.innerHTML = `<div class="card card-table">
      <div class="list-filters spread"><span class="muted">${AUTH.on ? "Ваши курсы и встроенные курсы платформы." : "Курсы платформы."} Студенты записываются только на опубликованные.</span>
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
        <th class="right">Задач</th><th class="right">Кредиты</th><th>Статус</th><th class="nq-hide-sm">Изменён</th></tr></thead>
        <tbody>${rows.map((c) => `<tr class="hover-row" data-id="${esc(c.id)}">
          <td><a href="#/admin/${esc(c.id)}" class="nq-title" style="color:inherit;text-decoration:none">${esc(c.title)}</a>
            <div class="nq-sub">${esc((c.topics || []).slice(0, 4).join(", "))}${(c.topics || []).length > 4 ? "…" : ""}</div></td>
          <td class="nq-hide-sm"><span class="chip ${(SOURCE[c.source] || SOURCE.manual)[0]}">${(SOURCE[c.source] || SOURCE.manual)[1]}</span></td>
          <td class="right num">${c.tasks}</td><td class="right num">${c.credits || "—"}</td><td>${statusChipCourse(c.status)}</td>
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
        <label class="nq-field"><span>Кредиты</span><input class="input" name="credits" type="number" min="1" max="15" value="5" required><span class="hint">Сколько кредитов из семестрового лимита студента стоит курс</span></label>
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
        const c = await api("/api/admin/courses", { title: f.title.value, description: f.description.value, credits: +f.credits.value || 5 });
        go(`#/admin/${c.id}?edit=new`);
      } catch (err) {
        b.disabled = false;
        document.getElementById("c-msg").innerHTML = `<div class="toast error" role="alert">Не удалось создать курс: ${esc(err.message)}</div>`;
      }
    };
  }

  function readiness(c) {
    const ts = c.tasks, d = ts.map((t) => +t.difficulty);
    const checks = [
      [!!(c.description || "").trim(), "Есть описание курса"],
      [ts.length >= 5, `Не меньше 5 задач (сейчас ${ts.length})`],
      [new Set(ts.map((t) => t.topic || "Общее")).size >= 2, "Задачи разбиты хотя бы на 2 темы"],
      [d.some((x) => x <= -0.5) && d.some((x) => x >= 0.5), "Есть и лёгкие, и сложные задачи"],
      [new Set(ts.map((t) => t.kind)).size >= 2, "Разные типы задач"],
      [ts.filter((t) => (t.explanation || "").trim()).length >= Math.ceil(ts.length / 2) && ts.length > 0, "Пояснения хотя бы у половины задач"],
      [ts.length > 0 && [...new Set(ts.map((t) => t.topic || "Общее"))].every((tp) => (c.lessons || []).some((x) => x.topic === tp)), "Теория у каждой темы"],
    ];
    const ok = checks.filter((x) => x[0]).length;
    return `<div class="card"><div class="card-h">Готовность курса · ${ok} из ${checks.length}</div>
      <div class="nq-bar wide" style="margin-bottom:12px"><span style="width:${Math.round(100 * ok / checks.length)}%"></span></div>
      <ul class="nq-ready">${checks.map(([on, t]) => `<li class="${on ? "ok" : ""}">${on ? ICON.check : "<i></i>"}${esc(t)}</li>`).join("")}</ul>
      <div class="nq-sub" style="margin-top:8px">Это подсказки, опубликовать можно и раньше.</div></div>`;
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
    const lessons = Object.fromEntries((c.lessons || []).map((x) => [x.topic, x]));
    const byTopic = c.tasks.reduce((g, t) => ((g[t.topic || "Общее"] = g[t.topic || "Общее"] || []).push(t), g), {});
    const groups = [...new Set([...Object.keys(byTopic), ...Object.keys(lessons), ...(c.topics || [])])].map((tp) => [tp, byTopic[tp] || []]);
    const mins = (b) => Math.max(1, Math.round((b.match(/[\p{L}\p{N}_]+/gu) || []).length / 150));
    const theoryBtn = (tp) => lessons[tp]
      ? `<button class="chip chip-green nq-theory-btn" type="button" data-theory="${esc(tp)}"${ro ? " disabled" : ""} title="Открыть главу">${ICON.check} Теория · ${mins(lessons[tp].body)} мин</button>`
      : ro ? "" : `<button class="chip chip-gray nq-theory-btn" type="button" data-theory="${esc(tp)}">+ Теория</button>`;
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
            ${groups.length ? groups.map(([topic, ts]) => `
              <div class="nq-ctopic"><div class="nq-ctopic-h"><b>${esc(topic)}</b><span class="muted num">${ts.length} ${plural(ts.length, "задача", "задачи", "задач")}</span>
                ${theoryBtn(topic)}</div>
                <div data-theory-ed="${esc(topic)}" hidden></div>
              ${ts.map((t) => `<div class="nq-ctask" data-tid="${esc(t.id)}">
                <span class="nq-ctask-ic ${t.kind}" title="${esc(KIND_SHORT[t.kind] || t.kind)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">${(KIND_INFO[t.kind] || KIND_INFO.output)[2]}</svg></span>
                <span class="nq-ctask-body"><span class="nq-title">${esc(t.title)}</span>
                  <span class="nq-sub">${esc(KIND_SHORT[t.kind] || t.kind)} · ${esc((t.question && t.question !== "Что выведет программа?" ? t.question : t.code || "").split("\n")[0].slice(0, 90))}</span></span>
                <span class="nq-diff ${diffCls(+t.difficulty)}" title="Стартовая сложность ${Number(t.difficulty).toFixed(1).replace(".", ",")}">${diffLabel(+t.difficulty)}</span>
                ${ro ? "" : `<span class="nq-ctask-act"><button class="btn btn-ghost btn-sm" type="button" data-edit="${esc(t.id)}">Изменить</button>
                  <button class="btn btn-ghost btn-sm" type="button" data-del="${esc(t.id)}" aria-label="Удалить ${esc(t.title)}">Удалить</button></span>`}
              </div><div data-editor="${esc(t.id)}" hidden></div>`).join("")}</div>`).join("")
              : emptyBlock("В курсе пока нет задач", ro ? "" : "Добавьте задачи вручную или создайте курс из силлабуса")}
            ${ro ? "" : `<div class="nq-ctopic-add"><button class="btn btn-ghost btn-sm" type="button" id="th-new">+ Глава без задач</button>
              <span class="nq-sub">Вводная или обзорная теория, задачи к ней можно добавить позже</span></div>`}
          </div>
          ${ro ? "" : `<div class="card nq-cls-card" id="c-cls">${loading("классификацию")}</div>`}
        </div>
        <aside class="nq-stack">
          ${ro ? `<div class="card"><div class="card-h">Встроенный курс</div><p class="muted" style="line-height:1.5">${esc(c.description)}</p>
            <p class="nq-sub" style="margin-top:10px">Задачи встроенного курса заданы в коде (catalog.py) и здесь не редактируются.</p></div>`
          : `${readiness(c)}<div class="card"><div class="card-h">Публикация</div>
            <label class="row" style="gap:10px;cursor:pointer"><span class="switch"><input type="checkbox" id="c-pub"${c.status === "published" ? " checked" : ""}${c.tasks.length ? "" : " disabled"}><span class="track"></span><span class="thumb"></span></span>
              <span>${c.status === "published" ? "Студенты видят курс" : "Черновик, студенты не видят"}</span></label>
            ${c.tasks.length ? "" : '<div class="nq-sub" style="margin-top:8px">Опубликовать можно, когда есть хотя бы одна задача</div>'}
            <div id="c-pub-msg"></div></div>
          <div class="card"><div class="card-h">О курсе</div>
            <form class="nq-stack" id="c-meta">
              <label class="nq-field"><span>Название</span><input class="input" name="title" value="${esc(c.title)}" required maxlength="120"></label>
              <label class="nq-field"><span>Описание</span><textarea class="textarea" name="description" rows="4" maxlength="2000">${esc(c.description || "")}</textarea></label>
              <label class="nq-field"><span>Кредиты</span><input class="input" name="credits" type="number" min="1" max="15" value="${+c.credits || 5}" required style="max-width:120px"></label>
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
    courseClassCard(cid, document.getElementById("c-cls"));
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
        await api(`/api/admin/courses/${enc(cid)}`, { method: "PUT", data: { title: meta.title.value, description: meta.description.value, credits: +meta.credits.value || 5 } });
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

    const topics = [...new Set([...c.tasks.map((t) => t.topic).filter(Boolean), ...(c.topics || [])])];
    const openEditor = (host, task) => {
      host.hidden = false;
      host.innerHTML = taskForm(task, topics);
      wireTaskForm(host, task, async (data, more) => {
        if (task) await api(`/api/admin/courses/${enc(cid)}/tasks/${enc(task.id)}`, { method: "PUT", data });
        else await api(`/api/admin/courses/${enc(cid)}/tasks`, data);
        S.courses = null;
        reload(task ? "Задача сохранена" : "Задача добавлена", more ? "new" : "");
      }, () => { host.innerHTML = ""; host.hidden = host.id !== "t-editor-new"; });
      host.scrollIntoView({ block: "nearest" });
    };
    document.getElementById("t-add").onclick = () => openEditor(document.getElementById("t-editor-new"), null);
    // ---- теоретическая глава темы: редактор с предпросмотром и черновиком от ИИ ----
    const openTheory = (host, topic, isNew) => {
      const les = lessons[topic] || { title: topic || "", body: "" };
      host.hidden = false;
      host.innerHTML = `<form class="nq-th wx-panel" data-th-form>
        ${isNew ? '<label class="nq-field"><span>Тема главы</span><input class="input" name="topic" maxlength="80" required placeholder="Например: Введение"></label>' : ""}
        <label class="nq-field"><span>Заголовок главы</span><input class="input" name="title" maxlength="120" required value="${esc(les.title)}"></label>
        <div class="nq-th-cols">
          <label class="nq-field"><span>Текст <span class="muted2">· ## подзаголовок, - список, \`код\`, **жирный**, блок кода в \`\`\`</span></span>
            <textarea class="textarea" name="body" rows="16" maxlength="20000" placeholder="Что студенту нужно знать перед задачами этой темы">${esc(les.body)}</textarea></label>
          <div class="nq-field"><span>Так увидит студент</span><div class="card nq-prose nq-th-prev" data-th-prev></div></div>
        </div>
        <div data-th-msg></div>
        <div class="nq-actions"><button class="btn btn-primary btn-sm" type="submit">Сохранить главу</button>
          <button class="btn btn-secondary btn-sm" type="button" data-th-ai>✨ Черновик от ИИ</button>
          ${lessons[topic] ? '<button class="btn btn-ghost btn-sm" type="button" data-th-del>Удалить главу</button>' : ""}
          <button class="btn btn-ghost btn-sm" type="button" data-th-cancel>Отмена</button></div></form>`;
      const f = host.querySelector("[data-th-form]");
      const msgBox = f.querySelector("[data-th-msg]");
      const prev = () => { f.querySelector("[data-th-prev]").innerHTML = f.body.value.trim() ? md(f.body.value) : '<span class="nq-sub">Пока пусто</span>'; };
      f.body.oninput = prev; prev();
      const tp = () => (isNew ? f.topic.value.trim() : topic);
      f.onsubmit = async (e) => {
        e.preventDefault();
        if (!tp() || !f.title.value.trim() || !f.body.value.trim()) { msgBox.innerHTML = '<div class="toast error" role="alert">Заполните тему, заголовок и текст</div>'; return; }
        try { await api(`/api/admin/courses/${enc(cid)}/lessons/${enc(tp())}`, { method: "PUT", data: { title: f.title.value, body: f.body.value } }); delete LESSONS[cid]; reload("Глава сохранена", ""); }
        catch (err) { msgBox.innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
      };
      f.querySelector("[data-th-ai]").onclick = async (e) => {
        if (!tp()) { msgBox.innerHTML = '<div class="toast error" role="alert">Сначала укажите тему</div>'; return; }
        if (f.body.value.trim() && e.currentTarget.dataset.sure !== "1") { e.currentTarget.dataset.sure = "1"; e.currentTarget.textContent = "Заменить текст черновиком?"; return; }
        const b = e.currentTarget; b.disabled = true; b.textContent = "ИИ пишет главу…";
        try { const d = await api(`/api/admin/courses/${enc(cid)}/lessons/${enc(tp())}/draft`, { method: "POST" }); f.title.value = d.title; f.body.value = d.body; prev();
          msgBox.innerHTML = '<div class="toast success" role="status">Черновик готов: прочитайте, поправьте и сохраните</div>'; }
        catch (err) { msgBox.innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
        b.disabled = false; b.dataset.sure = ""; b.textContent = "✨ Черновик от ИИ";
      };
      const del = f.querySelector("[data-th-del]");
      if (del) del.onclick = async () => {
        if (del.dataset.sure !== "1") { del.dataset.sure = "1"; del.textContent = "Точно удалить главу?"; return; }
        try { await api(`/api/admin/courses/${enc(cid)}/lessons/${enc(topic)}`, { method: "DELETE" }); delete LESSONS[cid]; reload("Глава удалена", ""); }
        catch (err) { msgBox.innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
      };
      f.querySelector("[data-th-cancel]").onclick = () => { host.innerHTML = ""; host.hidden = true; };
      (isNew ? f.topic : f.title).focus();
    };
    $view.querySelectorAll("[data-theory]").forEach((b) => b.onclick = () =>
      openTheory($view.querySelector(`[data-theory-ed="${CSS.escape(b.dataset.theory)}"]`), b.dataset.theory, false));
    const thNew = document.getElementById("th-new");
    if (thNew) thNew.onclick = () => { const h = document.getElementById("t-editor-new"); openTheory(h, "", true); h.scrollIntoView({ block: "nearest" }); };
    if (editId === "new") openEditor(document.getElementById("t-editor-new"), null);
    $view.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => {
      openEditor($view.querySelector(`[data-editor="${CSS.escape(b.dataset.edit)}"]`), c.tasks.find((t) => t.id === b.dataset.edit));
    });
    $view.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => {
      const row = $view.querySelector(`[data-editor="${CSS.escape(b.dataset.del)}"]`);
      const t = c.tasks.find((x) => x.id === b.dataset.del);
      row.hidden = false;
      row.innerHTML = `<div class="nq-confirm wx-panel" role="group" aria-label="Подтверждение"><p>Удалить задачу «${esc(t.title)}»?${c.tasks.length === 1 ? " Это последняя задача: курс станет черновиком." : ""}</p>
        <div class="row"><button class="btn btn-secondary btn-sm" type="button" data-no>Оставить</button><button class="btn btn-danger btn-sm" type="button" data-yes>Удалить</button></div></div>`;
      row.querySelector("[data-no]").onclick = () => { row.hidden = true; row.innerHTML = ""; };
      row.querySelector("[data-yes]").onclick = async (ev) => {
        ev.target.disabled = true;
        try { await api(`/api/admin/courses/${enc(cid)}/tasks/${enc(t.id)}`, { method: "DELETE" }); S.courses = null; reload("Задача удалена"); }
        catch (err) { ev.target.disabled = false; row.insertAdjacentHTML("beforeend", `<div class="toast error" role="alert">${esc(err.message)}</div>`); }
      };
    });
  }

  // ---------- конструктор задачи ----------
  const KIND_INFO = {
    choice: ["Выбор варианта", "Студент выбирает один верный вариант из 2–6", '<circle cx="7" cy="7" r="3"/><path d="M13 7h8"/><circle cx="7" cy="17" r="3"/><path d="M13 17h8"/>'],
    short: ["Короткий ответ", "Студент вводит слово или число, можно задать несколько верных", '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 12h6"/>'],
    output: ["Что выведет код", "Студент пишет вывод программы, ответ сервер берёт из запуска", '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>'],
  };
  const diffLabel = (d) => (d <= -1.5 ? "очень легко" : d <= -0.5 ? "легко" : d < 0.5 ? "средне" : d < 1.5 ? "сложно" : "очень сложно");
  const diffCls = (d) => (d <= -0.5 ? "easy" : d < 0.5 ? "mid" : "hard");

  function taskForm(t, topics) {
    t = t || { kind: "choice", title: "", topic: "", question: "", code: "", options: ["", ""], answer: "", accept: [], explanation: "", difficulty: 0 };
    const opts = t.kind === "choice" && t.options && t.options.length ? t.options : ["", ""];
    const q = t.kind === "output" && t.question === "Что выведет программа?" ? "" : t.question || "";
    return `<form class="nq-tf wx-panel" data-task-form novalidate>
      <div class="nq-tf-main">
        <fieldset class="nq-kinds"><legend class="nq-tf-label">Тип задачи</legend>
          ${Object.entries(KIND_INFO).map(([k, [name, hint, ic]]) => `<label class="nq-kind"><input type="radio" name="kind" value="${k}"${t.kind === k ? " checked" : ""}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">${ic}</svg>
            <b>${name}</b><span>${hint}</span></label>`).join("")}</fieldset>
        <div class="nq-tf-row">
          <label class="nq-field"><span>Название</span><input class="input" name="title" value="${esc(t.title)}" maxlength="120" placeholder="Коротко, о чём задача"></label>
          <label class="nq-field"><span>Тема</span><input class="input" name="topic" value="${esc(t.topic || "")}" maxlength="80" list="tf-topics" placeholder="Выберите или впишите новую">
            <datalist id="tf-topics">${topics.map((x) => `<option value="${esc(x)}">`).join("")}</datalist></label>
        </div>
        <label class="nq-field"><span>Вопрос</span><textarea class="textarea" name="question" rows="2" maxlength="2000" placeholder="Что должен ответить студент?">${esc(q)}</textarea>
          <span class="hint" data-for="output">Можно оставить пустым: студент увидит «Что выведет программа?»</span></label>
        <label class="nq-field"><span><span data-for="output">Код программы</span><span data-for="choice short">Код к вопросу (необязательно)</span></span>
          <textarea class="textarea mono" name="code" rows="5" maxlength="4000" spellcheck="false" placeholder="print(2 + 3 * 4)">${esc(t.code || "")}</textarea></label>
        <div data-only="output" class="nq-tf-run"><button class="btn btn-secondary btn-sm" type="button" data-run>${ICON.next} Запустить и взять ответ</button>
          <span class="nq-sub">Верный ответ — фактический вывод, вписывать не нужно.</span><div data-run-out></div></div>
        <div data-only="choice" class="nq-field"><span>Варианты ответа <span class="muted2">· отметьте верный</span></span>
          <div class="nq-optlist" data-opts>${opts.map((o) => optRow(o, o && o === t.answer)).join("")}</div>
          <button class="btn btn-ghost btn-sm" type="button" data-add-opt style="align-self:flex-start">+ Вариант</button></div>
        <div data-only="short" class="nq-tf-row">
          <label class="nq-field"><span>Верный ответ</span><input class="input" name="answer" value="${esc(t.kind === "short" ? t.answer : "")}" maxlength="500"></label>
          <label class="nq-field"><span>Тоже засчитывать <span class="muted2">· через запятую</span></span><input class="input" name="accept" value="${esc((t.accept || []).join(", "))}" maxlength="2000" placeholder="PK, первичный ключ"></label>
        </div>
        <label class="nq-field"><span>Сложность: <b data-diff-label>${diffLabel(+t.difficulty)}</b></span>
          <input class="nq-range" type="range" name="difficulty" min="-3" max="3" step="0.5" value="${Number(t.difficulty)}">
          <span class="nq-range-scale" aria-hidden="true"><span>очень легко</span><span>средне</span><span>очень сложно</span></span>
          <span class="hint">Это стартовая оценка: дальше платформа уточняет сложность по ответам студентов (Эло).</span></label>
        <label class="nq-field"><span>Пояснение после ответа <span class="muted2">· необязательно</span></span><textarea class="textarea" name="explanation" rows="2" maxlength="2000" placeholder="Почему верный ответ именно такой">${esc(t.explanation || "")}</textarea></label>
        <div data-msg></div>
        <div class="nq-actions"><button class="btn btn-primary btn-sm" type="submit">${t.id ? "Сохранить задачу" : "Добавить задачу"}</button>
          ${t.id ? "" : '<button class="btn btn-secondary btn-sm" type="button" data-save-more>Добавить и создать ещё</button>'}
          <button class="btn btn-ghost btn-sm" type="button" data-cancel>Отмена</button></div>
      </div>
      <aside class="nq-tf-preview" aria-label="Как увидит студент"><div class="nq-tf-label">Так увидит студент</div><div class="card" data-preview></div></aside>
    </form>`;
  }
  const optRow = (v, on) => `<div class="nq-optrow"><input type="radio" name="correct" aria-label="Верный вариант"${on ? " checked" : ""}>
    <input class="input" data-opt value="${esc(v)}" maxlength="500" placeholder="Вариант ответа"><button class="btn btn-ghost btn-sm" type="button" data-rm-opt aria-label="Убрать вариант">✕</button></div>`;

  function wireTaskForm(host, task, save, cancel) {
    const f = host.querySelector("[data-task-form]");
    const kind = () => f.querySelector("input[name=kind]:checked").value;
    const optInputs = () => [...f.querySelectorAll("[data-opt]")];
    const preview = () => {
      const k = kind(), d = +f.difficulty.value;
      f.querySelector("[data-diff-label]").textContent = diffLabel(d);
      const q = f.question.value.trim() || (k === "output" ? "Что выведет программа?" : "Текст вопроса");
      const opts = optInputs().map((x) => x.value.trim()).filter(Boolean);
      f.querySelector("[data-preview]").innerHTML = `<div class="nq-sub">${esc(f.topic.value.trim() || "Общее")} · <span class="nq-diff ${diffCls(d)}">${diffLabel(d)}</span></div>
        <div class="nq-title" style="margin:6px 0">${esc(f.title.value.trim() || "Название задачи")}</div><p style="margin:0 0 8px">${esc(q)}</p>
        ${f.code.value.trim() ? `<pre class="nq-code"><code>${highlight(f.code.value)}</code></pre>` : ""}
        ${k === "choice" ? `<div class="nq-options">${(opts.length ? opts : ["Вариант 1", "Вариант 2"]).map((o) => `<label class="nq-option"><input type="radio" disabled><span>${esc(o)}</span></label>`).join("")}</div>`
          : '<input class="input" disabled placeholder="Ответ студента" style="width:100%">'}`;
    };
    const sync = () => {
      const k = kind();
      f.querySelectorAll("[data-only]").forEach((el) => { el.hidden = !el.dataset.only.split(" ").includes(k); });
      f.querySelectorAll("[data-for]").forEach((el) => { el.hidden = !el.dataset.for.split(" ").includes(k); });
      preview();
    };
    sync();
    f.addEventListener("change", sync);
    f.addEventListener("input", preview);
    f.title.focus();
    f.querySelector("[data-cancel]").onclick = cancel;
    const list = f.querySelector("[data-opts]");
    f.querySelector("[data-add-opt]").onclick = () => {
      if (optInputs().length >= 6) return;
      list.insertAdjacentHTML("beforeend", optRow("", false)); list.lastElementChild.querySelector("[data-opt]").focus(); preview();
    };
    list.onclick = (e) => {
      const b = e.target.closest("[data-rm-opt]");
      if (b && optInputs().length > 2) { b.parentElement.remove(); preview(); }
    };
    f.querySelector("[data-run]").onclick = async (e) => {
      const out = f.querySelector("[data-run-out]");
      e.currentTarget.disabled = true;
      try {
        const r = await api("/api/admin/run", { code: f.code.value });
        out.innerHTML = `<div class="nq-sub" style="margin:8px 0 4px">Вывод программы, он и будет верным ответом:</div><div class="nq-reveal">${esc(r.output)}</div>`;
      } catch (err) { out.innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
      finally { f.querySelector("[data-run]").disabled = false; }
    };
    const submit = async (more) => {
      const k = kind(), m = f.querySelector("[data-msg]");
      const rows = [...f.querySelectorAll(".nq-optrow")].map((r) => ({ v: r.querySelector("[data-opt]").value.trim(), on: r.querySelector("input[type=radio]").checked }));
      const opts = rows.map((r) => r.v).filter(Boolean);
      const right = (rows.find((r) => r.on) || {}).v || "";
      const data = { kind: k, title: f.title.value.trim(), topic: f.topic.value.trim(), question: f.question.value.trim(),
        code: f.code.value.replace(/\s+$/, ""), options: k === "choice" ? opts : [],
        answer: k === "choice" ? right : k === "short" ? f.answer.value.trim() : "",
        accept: k === "short" ? f.accept.value.split(/[,\n]/).map((x) => x.trim()).filter(Boolean) : [],
        explanation: f.explanation.value.trim(), difficulty: Math.max(-3, Math.min(3, +f.difficulty.value || 0)) };
      const err = !data.title ? "Укажите название"
        : k === "choice" && opts.length < 2 ? "Нужно минимум два варианта"
        : k === "choice" && !right ? "Отметьте верный вариант кружком слева"
        : k === "short" && !data.answer ? "Укажите верный ответ"
        : k !== "output" && !data.question ? "Напишите вопрос"
        : k === "output" && !data.code.trim() ? "Для «что выведет код» нужна программа" : "";
      if (err) { m.innerHTML = `<div class="toast error" role="alert">${err}</div>`; return; }
      f.querySelectorAll("button[type=submit],[data-save-more]").forEach((b) => b.disabled = true);
      try { await save(data, more); } catch (er) {
        f.querySelectorAll("button[type=submit],[data-save-more]").forEach((b) => b.disabled = false);
        m.innerHTML = `<div class="toast error" role="alert">Не удалось сохранить: ${esc(er.message)}</div>`;
      }
    };
    f.onsubmit = (e) => { e.preventDefault(); submit(false); };
    const more = f.querySelector("[data-save-more]");
    if (more) more.onclick = () => submit(true);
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
    return `<svg class="nq-ring${k >= 1 ? " done" : ""}" viewBox="0 0 76 76" role="img" aria-label="Цель дня: ${Math.min(done, goal)} из ${goal}">
      <circle cx="38" cy="38" r="${r}" class="bg"/><circle cx="38" cy="38" r="${r}" class="fg" stroke-dasharray="${(c * k).toFixed(1)} ${c.toFixed(1)}"/>
      <text x="38" y="43" text-anchor="middle">${Math.min(done, goal)}/${goal}</text></svg>`;
  }

  function weekStrip(days) {
    const max = Math.max(1, ...days.map((d) => d.solved));
    return `<a class="nq-week" href="#/analytics" title="Подробнее в аналитике">
      ${days.map((d, i) => `<span class="nq-week-d${i === days.length - 1 ? " today" : ""}"><span class="nq-week-bar"><span style="height:${d.solved ? Math.max(12, (d.solved / max) * 100) : 0}%"></span></span>
        <span class="nq-week-l">${fmtWd.format(new Date(d.date))}</span><span class="nq-week-n num">${d.solved || ""}</span></span>`).join("")}
      </a>`;
  }
  const HERO_ART = `<svg class="nq-hero-art" viewBox="0 0 250 200" aria-hidden="true">
    <circle class="g1" cx="190" cy="120" r="78"/><circle class="g2" cx="210" cy="60" r="26"/>
    <rect class="g2" x="70" y="96" width="120" height="78" rx="16" transform="rotate(-8 130 135)"/>
    <text class="tx" x="92" y="150" transform="rotate(-8 130 135)">{ }</text>
    <path class="st" d="M60 40l4 8.4 9.2 1.1-6.8 6.3 1.8 9.1L60 60.4l-8.2 4.5 1.8-9.1-6.8-6.3 9.2-1.1z"/>
    <circle class="st" cx="230" cy="20" r="5"/><circle class="st" cx="40" cy="120" r="4"/></svg>`;
  const courseIcon = (c) => c.id === "arena" ? ICON.joy : c.id === "python" ? ICON.code : ICON.book;
  const coverClass = (c, i) => c.id === "python" ? "" : c.id === "arena" ? "c1" : "c" + (2 + (i % 3));
  async function viewHome(params, rid) {
    $view.innerHTML = loading("главную");
    let p, courses, hist, next, lb, an;
    try {
      [p, courses, hist] = await Promise.all([loadProfile(true), loadCourses(true), api(`/api/users/${enc(S.user)}/history?page=1&size=50`)]);
      courses = courses.filter((c) => (p.enrolled || []).includes(c.id));
      if (!courses.length) { if (rid === S.renderId) { homeOnboarding(p); $view.insertAdjacentHTML("afterbegin", studyBanner(p)); } return; }
      if (!courses.some((c) => c.id === S.course)) setCourse(courses[0].id);
      const cur = courses.find((c) => c.id === S.course) || courses[0];
      const rec = await api(`/api/recommend?user=${enc(S.user)}&course=${enc(cur.id)}`).catch(() => null);
      [next, lb, an] = await Promise.all([
        rec ? api(`/api/tasks/${enc(rec.task_id)}?user=${enc(S.user)}`).then((t) => ({ ...t, src: rec.source })).catch(() => null) : null,
        p.gamified ? api(`/api/leaderboard?page=1&size=5&condition=${p.condition}`) : null,
        api(`/api/analytics?user=${enc(S.user)}&course=${enc(cur.id)}`).catch(() => null),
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

    $view.innerHTML = `${studyBanner(p)}<div class="nq-home">
      <div class="nq-stack" style="min-width:0">
        <section class="card nq-hero" aria-labelledby="h-cont">${HERO_ART}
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
          <div class="nq-sec-h"><h2 id="h-courses">Мои курсы</h2><a class="muted" href="#/enroll" style="font-size:var(--fs-2)">${courses.length} ${plural(courses.length, "курс", "курса", "курсов")} · ${p.credits.used} из ${p.credits.limit} кредитов</a></div>
          <div class="nq-course-grid">${courses.map((c, i) => {
            const pr = prog[c.id] || { solved: 0, total: c.tasks };
            const on = c.id === cur.id;
            return `<article class="card nq-course${on ? " current" : ""}">
              <div class="nq-course-cover ${coverClass(c, i)}"><div class="nq-course-ic" aria-hidden="true">${courseIcon(c)}</div>
                <span class="chip">${c.tasks} ${plural(c.tasks, "задача", "задачи", "задач")}</span></div>
              <div class="nq-course-body">
              <h3>${esc(c.title)}</h3>
              <p class="nq-clamp muted">${esc(c.description || "")}</p>
              <div class="nq-topics">${(c.topics || []).slice(0, 3).map((t) => `<span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(t)}</span>`).join("")}</div>
              <div class="nq-course-foot">
                <div style="flex:1;min-width:0"><div class="nq-bar wide"><span style="width:${pctOf(pr)}%"></span></div>
                  <div class="nq-sub num" style="margin-top:6px">${pr.solved} из ${pr.total} · ${pctOf(pr)} %</div></div>
                <button class="btn ${on ? "btn-secondary" : "btn-primary"} btn-sm" type="button" data-open="${esc(c.id)}">${on ? "Открыть" : pr.solved ? "Продолжить" : "Начать"}</button>
              </div></div></article>`;
          }).join("")}
          ${p.credits.used < p.credits.limit ? `<a class="card nq-add-course" href="#/enroll"><span class="nq-kpi-ico">${ICON.enroll}</span>
            <b>Записаться ещё на курс</b><span class="nq-sub">Свободно ${p.credits.limit - p.credits.used} ${plural(p.credits.limit - p.credits.used, "кредит", "кредита", "кредитов")}</span></a>` : ""}</div>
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
          ${an ? weekStrip(an.daily.slice(-7)) : ""}
          ${nextBadge ? `<div class="nq-next-badge"><span class="nq-badge-ic" aria-hidden="true">${esc(nextBadge.mark)}</span>
            <div><div class="nq-badge-t">Следующий значок: ${esc(nextBadge.title)}</div><div class="nq-badge-s">${esc(nextBadge.hint)}</div></div></div>` : ""}
        </section>` : `<section class="card"><div class="card-h">Сегодня</div>
          <div class="nq-sub">Решено сегодня: ${doneToday}. Всего решено: ${p.solved}.</div></section>`}

        ${lb ? `<section class="card card-table"><div class="list-filters spread"><span class="card-h" style="border:0;margin:0;padding:0">Рейтинг</span>
            <a href="#/leaderboard" class="muted" style="font-size:var(--fs-2)">Весь рейтинг</a></div>
          ${lb.items.length ? `<ol class="nq-lb">${lb.items.map((r) => `<li class="${r.user_id === S.user ? "me" : ""}">
            ${medal(r.rank)}<span class="nq-lb-name">${esc(r.user_id)}${r.user_id === S.user ? " · вы" : ""}</span>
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
    $view.querySelectorAll("[data-open-promo]").forEach((a) => a.onclick = () => setCourse(a.dataset.openPromo));
  }

  // ---------- «Аналитика»: личная и по группе ----------
  const fmtDay = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
  const fmtWd = new Intl.DateTimeFormat("ru-RU", { weekday: "short" });
  function delta(cur, prev) {
    if (!prev) return cur ? '<span class="nq-delta up">новое</span>' : "";
    const d = Math.round(((cur - prev) / prev) * 100);
    return `<span class="nq-delta ${d >= 0 ? "up" : "down"}">${d >= 0 ? "+" : "−"}${Math.abs(d)} %</span>`;
  }
  function kpi(label, value, sub, ico, cls) {
    return `<div class="card nq-kpi"><span class="nq-kpi-ico ${cls || ""}">${ico || ICON.bolt}</span><div class="nq-kpi-l">${label}</div><div class="nq-kpi-v num">${value}</div><div class="nq-sub">${sub || "&nbsp;"}</div></div>`;
  }
  // столбики по дням; key — что рисуем, unit — подпись
  function bars(rows, key, unit, label) {
    const W = 480, H = 170, P = 20, max = Math.max(1, ...rows.map((r) => r[key]));
    const bw = (W - 2 * P) / rows.length;
    const total = rows.reduce((s, r) => s + r[key], 0);
    const empty = total ? "" : `<div class="nq-chart-empty">Пока пусто. Решите задачу, и здесь вырастет первый столбик</div>`;
    return `<div class="nq-chart-wrap">${empty}<svg class="nq-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}: всего ${total} ${unit} за ${rows.length} дней">
      <line class="ax" x1="${P}" x2="${W - P}" y1="${H - P}" y2="${H - P}"/>
      ${total ? `<text x="${P}" y="12" class="lbl">${n(max)} ${unit}</text>` : ""}
      ${rows.map((r, i) => {
        const h = (r[key] / max) * (H - 2 * P - 6), x = P + i * bw + 2, y = H - P - h;
        const d = new Date(r.date), last = i === rows.length - 1;
        return `<rect class="${last ? "today" : ""}${r[key] ? "" : " zero"}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(2, bw - 4).toFixed(1)}" height="${Math.max(r[key] ? 2 : 1, h).toFixed(1)}" rx="3"><title>${fmtDay.format(d)}: ${n(r[key])} ${unit}</title></rect>
          ${(rows.length - 1 - i) % 7 === 0 ? `<text x="${(x + bw / 2 - 2).toFixed(1)}" y="${H - 6}" text-anchor="middle" class="lbl">${last ? "сегодня" : fmtDay.format(d)}</text>` : ""}`;
      }).join("")}</svg></div>`;
  }
  // календарь активности: 12 недель, строки — дни недели (пн…вс)
  function heatmap(rows) {
    const cells = rows.slice(-84), C = 16, G = 4;
    const first = new Date(cells[0].date), pad = (first.getDay() + 6) % 7;
    const all = Array(pad).fill(null).concat(cells);
    const cols = Math.ceil(all.length / 7), max = Math.max(1, ...cells.map((r) => r.events));
    const lvl = (v) => (!v ? 0 : v <= max * 0.25 ? 1 : v <= max * 0.5 ? 2 : v <= max * 0.75 ? 3 : 4);
    const W = 26 + cols * (C + G), H = 7 * (C + G);
    return `<svg class="nq-heat" width="${W}" height="${H + 4}" viewBox="0 0 ${W} ${H + 4}" role="img" aria-label="Активность за 12 недель: ${cells.filter((r) => r.events).length} активных дней">
      ${["пн", "ср", "пт"].map((d, i) => `<text x="0" y="${(i * 2) * (C + G) + C - 2}" class="lbl">${d}</text>`).join("")}
      ${all.map((r, i) => r ? `<rect x="${26 + Math.floor(i / 7) * (C + G)}" y="${(i % 7) * (C + G)}" width="${C}" height="${C}" rx="3" class="h${lvl(r.events)}"><title>${fmtDay.format(new Date(r.date))}: ${r.events ? `${r.events} ${plural(r.events, "задача", "задачи", "задач")}` : "нет активности"}</title></rect>` : "").join("")}
    </svg>
    <div class="nq-heat-legend nq-sub">меньше ${[0, 1, 2, 3, 4].map((k) => `<span class="h${k}"></span>`).join("")} больше</div>`;
  }
  function topicBars(topics) {
    return `<div class="nq-topic-list">${topics.map((t) => {
      const s = (t.solved / t.total) * 100, r = (t.revealed / t.total) * 100;
      return `<div class="nq-topic-row"><div class="nq-topic-name">${esc(t.topic)}</div>
        <div class="nq-stack-bar" role="img" aria-label="${esc(t.topic)}: решено ${t.solved} из ${t.total}"><span class="ok" style="width:${s}%"></span><span class="rv" style="width:${r}%"></span></div>
        <div class="num muted nq-topic-n">${t.solved}/${t.total}</div></div>`;
    }).join("")}</div>
    <div class="nq-legend nq-sub"><span><i class="ok"></i>решено</span><span><i class="rv"></i>ответ показан</span><span><i></i>не решено</span></div>`;
  }

  async function viewAnalytics(params, rid) {
    const scope = isStaff() && (params.get("scope") === "group" || (roleNow() === "teacher" && params.get("scope") !== "me")) ? "group" : "me";
    const courses = await loadCourses();
    if (rid !== S.renderId) return;
    const course = params.get("course") || S.course;
    const here = (over) => hashWith("#/analytics", { scope: scope === "group" ? "group" : "", course: course === "python" ? "" : course, ...over });
    $view.innerHTML = `<div class="nq-course-pick">
        ${isStaff() ? `<div class="filter-pills" role="group" aria-label="Чья аналитика">
          <a class="filter-pill${scope === "me" ? " active" : ""}" href="${here({ scope: "" })}" style="text-decoration:none">Моя</a>
          <a class="filter-pill${scope === "group" ? " active" : ""}" href="${here({ scope: "group" })}" style="text-decoration:none">Группа</a></div>` : ""}
        ${courses.length > 1 ? `<label for="a-course" class="muted">Курс</label><select class="select" id="a-course">${courses.map((c) => `<option value="${esc(c.id)}"${c.id === course ? " selected" : ""}>${esc(c.title)}</option>`).join("")}</select>` : ""}
      </div><div id="a-body">${loading("аналитику")}</div>`;
    const sel = document.getElementById("a-course");
    if (sel) sel.onchange = () => go(here({ course: sel.value }));
    const $b = document.getElementById("a-body");
    const load = async () => {
      let d;
      try {
        d = scope === "group" ? await api(`/api/teacher/analytics?course=${enc(course)}`)
          : await api(`/api/analytics?user=${enc(S.user)}&course=${enc(course)}`);
      } catch (e) { if (rid === S.renderId) errorBlock($b, "аналитику", e, load); return; }
      if (rid !== S.renderId) return;
      $b.innerHTML = scope === "group" ? groupAnalytics(d) : myAnalytics(d);
    };
    await load();
  }

  function myAnalytics(d) {
    const k = d.kpi, g = gamified();
    const key = g ? "xp" : "solved", unit = g ? "XP" : "задач";
    return `<div class="nq-kpis">
        ${g ? kpi("Опыт за 7 дней", n(k.xp_7d) + " XP", (k.xp_7d || k.xp_prev_7d) ? delta(k.xp_7d, k.xp_prev_7d) + " к прошлой неделе" : "Начните неделю с одной задачи", ICON.bolt, "amber") : ""}
        ${kpi("Решено за 7 дней", n(k.solved_7d), (k.solved_7d || k.solved_prev_7d) ? delta(k.solved_7d, k.solved_prev_7d) + " к прошлой неделе" : "Цель: 3 задачи в день", ICON.check, "green")}
        ${kpi("Активных дней", `${k.active_days_28} <small>из 28</small>`, k.active_days_28 >= 12 ? "Отличная регулярность" : "Хватит 10 минут в день", ICON.cal, "warm")}
        ${kpi("С первой попытки", k.first_try_rate == null ? "—" : pct(k.first_try_rate), k.avg_attempts ? `в среднем ${String(k.avg_attempts).replace(".", ",")} попытки на задачу` : "Точность появится после решений", ICON.target, "sky")}
      </div>
      <div class="nq-an-grid">
        <div class="card"><div class="card-h">${g ? "Опыт по дням" : "Решено по дням"} <span class="muted num" style="text-transform:none;letter-spacing:0">28 дней</span></div>${bars(d.daily.slice(-28), key, unit, g ? "Опыт по дням" : "Решено по дням")}</div>
        <div class="card"><div class="card-h">Календарь активности</div>${heatmap(d.daily)}</div>
        <div class="card"><div class="card-h">Освоение тем</div>${d.topics.length ? topicBars(d.topics) : emptyBlock("Нет тем", "")}</div>
        ${adaptiveUi() ? `<div class="card"><div class="card-h">Рейтинг навыка θ</div>${spark(d.theta.slice().reverse())}
          <div class="nq-sub">Растёт, когда вы решаете задачи сложнее своего уровня. Пунктир: стартовый уровень.</div></div>` : ""}
      </div>`;
  }

  function groupAnalytics(d) {
    const rates = d.tasks.filter((t) => t.solve_rate != null);
    const avg = rates.length ? rates.reduce((s, t) => s + t.solve_rate, 0) / rates.length : null;
    const KS = { output: "Вывод кода", choice: "Выбор", short: "Ответ", arena: "Арена" };
    return `<div class="nq-kpis">
        ${kpi("Студентов", n(d.students), "в рейтинге курса", ICON.users, "")}
        ${kpi("Активны за 7 дней", n(d.active_7d), d.students ? pct(d.active_7d / d.students) + " группы" : "", ICON.fire, "warm")}
        ${kpi("Задач закрыто за 7 дней", n(d.events_7d), "решено или ответ показан", ICON.check, "green")}
        ${kpi("Средняя доля решений", avg == null ? "—" : pct(avg), "по задачам курса", ICON.target, "sky")}
      </div>
      <div class="nq-an-grid">
        <div class="card"><div class="card-h">Активные студенты по дням <span class="muted num" style="text-transform:none;letter-spacing:0">28 дней</span></div>${bars(d.daily, "active", "чел.", "Активные студенты по дням")}</div>
        <div class="card"><div class="card-h">Доля решений по темам</div>
          <div class="nq-topic-list">${d.topics.map((t) => `<div class="nq-topic-row"><div class="nq-topic-name">${esc(t.topic)}</div>
            <div class="nq-stack-bar"><span class="${t.solve_rate != null && t.solve_rate < 0.6 ? "warn" : "ok"}" style="width:${(t.solve_rate || 0) * 100}%"></span></div>
            <div class="num muted nq-topic-n">${t.solve_rate == null ? "—" : pct(t.solve_rate)}</div></div>`).join("")}</div>
          <div class="nq-sub" style="margin-top:10px">Красным отмечены темы, где решают меньше 60 %: их стоит разобрать на занятии.</div></div>
      </div>
      <div class="card card-table"><div class="list-filters spread"><span class="card-h" style="border:0;margin:0;padding:0">Самые трудные задачи</span>
        <span class="nq-sub">по доле решений и числу попыток</span></div>
        ${d.hardest.length ? `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Задача</th><th class="nq-hide-sm">Тип</th>
          <th class="right">Решили</th><th class="right nq-hide-sm">Сдались</th><th class="right nq-hide-sm">Попыток</th><th class="right nq-hide-sm" title="Сложность по Эло: исходная → по ответам студентов">Сложность</th></tr></thead>
          <tbody>${d.hardest.map((t) => `<tr><td><span class="nq-title">${esc(t.title)}</span><div class="nq-sub">${esc(t.topic)} · ${t.students} ${plural(t.students, "студент", "студента", "студентов")}</div></td>
            <td class="nq-hide-sm"><span class="chip chip-gray">${KS[t.kind] || t.kind}</span></td>
            <td class="right num"><span class="chip ${t.solve_rate < 0.5 ? "chip-red" : t.solve_rate < 0.8 ? "chip-amber" : "chip-green"}">${pct(t.solve_rate)}</span></td>
            <td class="right num nq-hide-sm">${t.gave_up}</td>
            <td class="right num nq-hide-sm">${t.avg_attempts == null ? "—" : String(t.avg_attempts).replace(".", ",")}</td>
            <td class="right num nq-hide-sm">${t.initial.toFixed(1).replace(".", ",")} → ${t.difficulty.toFixed(1).replace(".", ",")}</td></tr>`).join("")}</tbody></table></div>`
        : emptyBlock("Пока нет данных", "Таблица появится, когда студенты начнут решать задачи курса")}
      </div>`;
  }

  async function staffCabinet(rid) {
    let p;
    try { p = await loadProfile(true); } catch (e) { if (rid === S.renderId) errorBlock($view, "профиль", e, () => staffCabinet(rid)); return; }
    if (rid !== S.renderId) return;
    const can = roleNow() === "admin"
      ? ["Создавать группы и задавать лимит кредитов на семестр", "Добавлять студентов в группы и закреплять преподавателей", "Открывать и закрывать запись на курсы", "Смотреть всех пользователей и их активность"]
      : ["Создавать курсы вручную и из силлабуса с помощью ИИ", "Назначать курсу стоимость в кредитах и публиковать его", "Видеть записавшихся студентов, их прогресс и трудные задачи", "Менять условие эксперимента у студентов"];
    $view.innerHTML = `${personCard(p)}<div class="card"><div class="card-h">Что доступно в этом кабинете</div>
      <ul class="nq-plain">${can.map((t) => `<li><span>${t}</span><span class="nq-kpi-ico green" style="width:28px;height:28px;border-radius:8px">${ICON.check}</span></li>`).join("")}</ul></div>`;
    const $lo = document.getElementById("btn-logout");
    if ($lo) $lo.onclick = logout;
  }

  // ---------- студент: запись на курсы по кредитам ----------
  function creditMeter(e, big) {
    const pctUsed = Math.min(100, (e.used / e.limit) * 100);
    return `<div class="nq-credit${big ? " big" : ""}">
      <div class="nq-credit-top"><b class="num">${e.used}<small> / ${e.limit}</small></b><span>${plural(e.limit, "кредит", "кредита", "кредитов")} на семестр</span></div>
      <div class="nq-credit-bar" role="progressbar" aria-label="Использовано кредитов" aria-valuemin="0" aria-valuemax="${e.limit}" aria-valuenow="${e.used}"><span style="width:${pctUsed}%"></span></div>
      <div class="nq-sub">${e.left > 0 ? `Свободно ${e.left} ${plural(e.left, "кредит", "кредита", "кредитов")}` : "Лимит семестра заполнен"}${e.group ? ` · группа ${esc(e.group.name)}${e.group.semester ? ", " + esc(e.group.semester) : ""}` : ""}</div></div>`;
  }
  function homeOnboarding(p) {
    $view.innerHTML = `<section class="card nq-hero nq-onboard">${HERO_ART}
        <div class="nq-eyebrow">Новый семестр</div>
        <h2 class="nq-hero-t">Выберите курсы, которые хотите пройти</h2>
        <div class="nq-sub" style="max-width:520px">У вас ${p.credits.limit} ${plural(p.credits.limit, "кредит", "кредита", "кредитов")} на семестр. Каждый курс стоит несколько кредитов: соберите набор, который вам интересен.</div>
        <div class="nq-actions" style="margin-top:18px"><a class="btn btn-primary" href="#/enroll" style="text-decoration:none">Перейти к записи ${ICON.next}</a></div>
      </section>
      <div class="nq-steps-row">
        ${[["1", "Выберите курсы", "Смотрите описание, преподавателя и стоимость в кредитах"], ["2", "Решайте задания", "Сложность подстраивается под вас, шанс решить около 70 %"],
          ["3", "Растите", "Опыт, уровни, значки и серия дней подряд"]].map(([k, t, d]) => `<div class="card nq-step"><span class="nq-step-n">${k}</span><b>${t}</b><span class="nq-sub">${d}</span></div>`).join("")}
      </div>`;
  }
  // ---------- студент: семестр и регистрация на предметы ----------
  const dRu = (d) => d ? new Date(d + "T00:00:00").toLocaleDateString("ru-RU", { day: "numeric", month: "long" }) : "—";
  const dSh = (d) => d ? new Date(d + "T00:00:00").toLocaleDateString("ru-RU", { day: "numeric", month: "short" }).replace(".", "") : "…";
  const PHASE_CHIP = { open: "chip-green", soon: "chip-gray", registration: "chip-green", change: "chip-amber", locked: "chip-blue", finished: "chip-gray" };
  const phaseChip = (ph) => `<span class="chip ${PHASE_CHIP[ph.code] || "chip-gray"}">${esc(ph.label)}</span>`;
  function semTimeline(s) {
    const ph = s.phase;
    if (ph.code === "open") return "";
    const at = { soon: -1, registration: 0, change: 1, locked: 2, finished: 4 }[ph.code];
    const steps = [["Регистрация", `${dSh(s.reg_from)} – ${dSh(s.reg_to)}`, "выбираете предметы"],
      ["Неделя замены", `до ${dSh(s.change_to)}`, "можно заменить предмет"],
      ["Обучение", s.starts ? `${dSh(s.starts)} – ${dSh(s.ends)}` : "после замены", "набор зафиксирован"],
      ["Итоги", s.ends ? `после ${dSh(s.ends)}` : "в конце семестра", "оценки и сертификат"]];
    return `<ol class="nq-timeline" aria-label="Этапы семестра">${steps.map(([t, d, h], i) =>
      `<li class="${i < at ? "done" : i === at ? "now" : ""}"${i === at ? ' aria-current="step"' : ""}><span class="nq-tl-dot">${i < at ? "✓" : i + 1}</span>
        <b>${t}</b><span class="nq-tl-date num">${d}</span><span class="nq-sub">${h}</span></li>`).join("")}</ol>`;
  }
  async function viewEnroll(params, rid) {
    let filter = ["mine", "open", "all", "term"].includes(params.get("f")) ? params.get("f") : "";
    const F = { q: params.get("q") || "", k: params.get("k") || "", cat: params.get("cat") || "", lvl: params.get("lvl") || "", sort: params.get("sort") || "plan" };
    $view.innerHTML = loading("семестр");
    let e, sm;
    const load = async () => {
      try { [e, sm] = await Promise.all([api(`/api/enrollment?user=${enc(S.user)}`), api(`/api/semesters?user=${enc(S.user)}`)]); }
      catch (err) { if (rid === S.renderId) errorBlock($view, "семестр", err, load); return; }
      if (rid !== S.renderId) return;
      paint();
    };
    function switcher(selId) {
      if (sm.items.length < 2) return "";
      return `<div class="nq-sem-switch" role="tablist" aria-label="Семестры">${sm.items.map((x) =>
        `<a role="tab" aria-selected="${x.id === selId}" class="nq-sem-tab${x.id === selId ? " active" : ""}" href="#/enroll${x.current ? "" : "?s=" + enc(x.id)}">
          <b>${esc(x.name)}</b><span>${x.current ? esc(x.phase.label) : `${x.courses.length} ${plural(x.courses.length, "курс", "курса", "курсов")} · ${x.credits} кр.`}</span></a>`).join("")}</div>`;
    }
    function paintPast(x) {
      $view.innerHTML = `${switcher(x.id)}
        <section class="card nq-sem-card"><div class="nq-sem-top"><div><div class="nq-eyebrow">Семестр</div><h2>${esc(x.name)}</h2></div>${phaseChip(x.phase)}</div>
          ${semTimeline(x)}<div class="nq-sub">${esc(x.phase.note)}</div></section>
        <div class="nq-sec-h"><h2>Пройденные предметы</h2><span class="muted num">${x.credits} ${plural(x.credits, "кредит", "кредита", "кредитов")}</span></div>
        ${x.courses.length ? `<div class="nq-course-grid wide">${x.courses.map((c, i) => `<article class="card nq-course">
          <div class="nq-course-cover ${coverClass(c, i)}"><div class="nq-course-ic" aria-hidden="true">${courseIcon(c)}</div><span class="chip">${c.credits} кр.</span></div>
          <div class="nq-course-body"><h3>${esc(c.title)}</h3><div class="nq-course-foot"><span class="chip chip-gray nq-foot-start">Пройден</span>
            <a class="btn btn-secondary btn-sm" href="#/tasks" data-go="${esc(c.id)}" style="text-decoration:none">Открыть задания</a></div></div></article>`).join("")}</div>`
          : emptyArt("Здесь пусто", "В этом семестре у вас не было предметов")}`;
      $view.querySelectorAll("[data-go]").forEach((a) => a.onclick = () => setCourse(a.dataset.go));
    }
    function paint(msg) {
      const sel = params.get("s");
      const past = sel && sm.items.find((x) => x.id === sel && !x.current);
      if (past) return paintPast(past);
      const sem = e.semester, ph = sem.phase;
      if (!filter || (filter === "term" && !e.program)) filter = e.program ? "term" : "all";
      const base = e.courses.filter((c) => filter === "mine" ? c.is_enrolled : filter === "open" ? !c.is_enrolled && !c.past_term && c.open
        : filter === "term" ? c.this_term || c.is_enrolled : true);
      const reserved = e.budget ? e.budget.reserved : 0;
      const lockedNote = ph.code === "soon" ? "Регистрация ещё не открыта" : ph.code === "locked" || ph.code === "finished" ? "Набор зафиксирован" : "";
      $view.innerHTML = `${switcher(sm.current)}
        <section class="card nq-sem-card ${ph.code}"><div class="nq-sem-top"><div><div class="nq-eyebrow">${e.group ? `Группа ${esc(e.group.name)}` : "Без группы"}</div>
            <h2>${esc(sem.name || "Текущий семестр")}</h2></div>${phaseChip(ph)}</div>
          ${semTimeline(sem)}
          <div class="nq-sem-note${ph.code === "change" ? " warn" : ""}">${ICON.next}<span>${esc(ph.note)}</span></div></section>
        ${programBanner(e, ph)}
        <div class="nq-enroll-head">
          <div class="card nq-enroll-meter">${creditMeter(e, true)}</div>
          <div class="card nq-enroll-mine"><div class="card-h">Мои предметы <span class="muted num" style="text-transform:none;letter-spacing:0">${e.enrolled.length} ${plural(e.enrolled.length, "курс", "курса", "курсов")}</span></div>
            ${e.enrolled.length ? `<div class="nq-mine-list">${e.courses.filter((c) => c.is_enrolled).map((c) => `<span class="nq-mine-chip">${esc(c.title)}<b>${c.credits}</b></span>`).join("")}</div>`
              : `<div class="nq-sub">${ph.can_add ? "Пока пусто. Нажмите «Записаться» у курса ниже." : "Вы не записаны ни на один предмет."}</div>`}</div>
        </div>
        <div class="list-filters" style="padding:0;margin:4px 0 14px;border:0;background:none">
          <div class="filter-pills" role="group" aria-label="Какие курсы показать">
            ${[...(e.program ? [["term", `Мой ${e.term_no || ""}-й семестр`]] : []), ["all", e.program ? "Весь каталог" : "Все курсы"], ["open", "Можно записаться"], ["mine", "Мои"]].map(([k, t]) =>
              `<a class="filter-pill${k === filter ? " active" : ""}" href="#/enroll?f=${k}" style="text-decoration:none">${t}</a>`).join("")}</div>
        </div>
        ${catalogFilters(F, base)}
        <div id="en-msg">${msg || ""}</div>
        <div id="en-grid"></div>`;
      const paintGrid = () => {
        const rows = applyFilters(F, base);
        const any = F.q || F.k || F.cat || F.lvl;
        document.getElementById("en-grid").innerHTML = rows.length ? `<div class="nq-course-grid wide">${rows.map((c, i) => {
          const reqLock = c.kind === "required" && c.this_term;
          const room = reqLock ? e.left : e.left - reserved;
          const can = ph.can_add && c.open && c.credits <= room && !(c.blocked_by || []).length;
          return `<article class="card nq-course${c.is_enrolled ? " current" : ""}${c.kind === "required" && c.this_term ? " req" : ""}">
            <div class="nq-course-cover ${catCover(c, i)}"><div class="nq-course-ic" aria-hidden="true">${catIcon(c)}</div>
              <span class="chip">${c.credits} ${plural(c.credits, "кредит", "кредита", "кредитов")}</span>
              ${c.is_enrolled ? `<span class="nq-cover-tag">${ICON.check} Вы записаны</span>` : c.past_term ? `<span class="nq-cover-tag">Пройден · ${esc(c.past_term)}</span>` : ""}</div>
            <div class="nq-course-body">
              <div class="nq-course-tags">${kindBadge(c)}${catChip(c.category)}${levelChip(c.level)}</div>
              <h3>${esc(c.title)}</h3>
              <div class="nq-sub">${esc(c.teacher || "Questory")} · ${c.tasks} ${plural(c.tasks, "задача", "задачи", "задач")} · записано ${c.enrolled}</div>
              <p class="nq-clamp muted">${esc(c.description || "")}</p>
              ${skillTags(c.skills)}${prereqLine(c)}
              <div class="nq-course-foot">
                ${c.is_enrolled ? `${ph.can_drop && !reqLock ? `<button class="btn btn-ghost btn-sm nq-foot-start" type="button" data-drop="${esc(c.id)}">${ph.code === "change" ? "Заменить" : "Отписаться"}</button>` : reqLock ? '<span class="nq-sub nq-foot-start">Обязательный в этом семестре</span>' : ""}
                  <a class="btn btn-primary btn-sm nq-foot-end" href="#/tasks" data-go="${esc(c.id)}" style="text-decoration:none">Учиться ${ICON.next}</a>`
                : c.past_term ? `<a class="btn btn-secondary btn-sm nq-foot-end" href="#/tasks" data-go="${esc(c.id)}" style="text-decoration:none">Задания</a>`
                : !c.open ? '<span class="chip chip-gray">Запись на курс закрыта</span>'
                : !ph.can_add ? `<span class="chip chip-gray">${lockedNote}</span>`
                : `${(c.blocked_by || []).length ? `<span class="nq-sub nq-foot-start">🔒 Сначала пререквизит</span>` : can ? "" : c.credits <= e.left ? `<span class="nq-sub nq-foot-start" title="Сначала обязательные предметы семестра">Место занято обязательными</span>` : `<span class="nq-sub nq-foot-start">Не хватает ${c.credits - e.left} ${plural(c.credits - e.left, "кредита", "кредитов", "кредитов")}</span>`}
                  <button class="btn btn-primary btn-sm nq-foot-end" type="button" data-enroll="${esc(c.id)}"${can ? "" : " disabled"}>${ICON.plus} Записаться</button>`}
              </div></div></article>`;
        }).join("")}</div>` : emptyArt(any ? "Ничего не нашлось" : "Здесь пусто", any ? "Попробуйте убрать часть фильтров" : filter === "mine" ? "Вы ещё не записались ни на один курс" : filter === "term" ? "В плане этого семестра нет предметов. Посмотрите весь каталог" : "Все доступные курсы уже выбраны",
          any ? '<button class="btn btn-secondary btn-sm" type="button" id="f-reset">Сбросить фильтры</button>' : "");
        const rs = document.getElementById("f-reset");
        if (rs) rs.onclick = () => { Object.assign(F, { q: "", k: "", cat: "", lvl: "" }); paint(); };
        wire();
      };
      const act = async (fn, okText) => {
        try { e = await fn(); S.profile = null; await loadProfile(true); paint(`<div class="toast success nq-pop" role="status" style="margin-bottom:12px">${okText}</div>`); }
        catch (err) { document.getElementById("en-msg").innerHTML = `<div class="toast error" role="alert" style="margin-bottom:12px">${esc(err.message)}</div>`; }
      };
      function wire() {
      $view.querySelectorAll("[data-enroll]").forEach((b) => b.onclick = () => { b.disabled = true; act(() => api("/api/enrollment", { course: b.dataset.enroll, user_id: S.user }), "Вы записаны на курс"); });
      $view.querySelectorAll("[data-drop]").forEach((b) => b.onclick = () => { b.disabled = true; act(() => api(`/api/enrollment/${enc(b.dataset.drop)}?user=${enc(S.user)}`, { method: "DELETE" }),
        ph.code === "change" ? "Предмет освобождён: выберите вместо него другой до конца недели замены" : "Вы отписались от курса. Прогресс по задачам сохранён."); });
      $view.querySelectorAll("[data-go]").forEach((a) => a.onclick = () => setCourse(a.dataset.go));
      }
      const fq = document.getElementById("f-q");
      fq.oninput = () => { F.q = fq.value; paintGrid(); };
      $view.querySelectorAll("[data-fk]").forEach((b) => b.onclick = () => { F.k = b.dataset.fk; paint(); });
      $view.querySelectorAll("[data-fc]").forEach((b) => b.onclick = () => { F.cat = b.dataset.fc; paint(); });
      document.getElementById("f-lvl").onchange = (ev) => { F.lvl = ev.target.value; paintGrid(); };
      document.getElementById("f-sort").onchange = (ev) => { F.sort = ev.target.value; paintGrid(); };
      const rq = document.getElementById("en-req");
      if (rq) rq.onclick = () => { rq.disabled = true; act(async () => { const r = await api(`/api/enrollment/required?user=${enc(S.user)}`, { method: "POST", data: {} });
        if (r.skipped.length) setTimeout(() => errToast(document.getElementById("en-msg"), r.skipped.map((x) => `${x.title}: ${x.reason}`).join(". ")), 0);
        return r.enrollment; }, "Вы записаны на обязательные предметы семестра"); };
      paintGrid();
    }
    await load();
  }

  // ---------- преподаватель: главная ----------
  async function viewTeacherHome(params, rid) {
    $view.innerHTML = loading("главную");
    let d, g;
    try { [d, g] = await Promise.all([api("/api/teacher/overview"), api("/api/teacher/analytics?course=python").catch(() => null)]); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "главную", e, () => viewTeacherHome(params, rid)); return; }
    if (rid !== S.renderId) return;
    const studs = d.courses.reduce((s, c) => s + c.students, 0), act = d.courses.reduce((s, c) => s + c.active_7d, 0);
    const pub = d.courses.filter((c) => c.status === "published").length;
    $view.innerHTML = `<section class="card nq-hero">${HERO_ART}
        <div class="nq-eyebrow">Кабинет преподавателя</div>
        <h2 class="nq-hero-t">${d.courses.length ? `${d.courses.length} ${plural(d.courses.length, "курс", "курса", "курсов")}, ${studs} ${plural(studs, "запись", "записи", "записей")} студентов` : "Создайте первый курс"}</h2>
        <div class="nq-sub">${d.courses.length ? `Опубликовано ${pub}, активны за неделю ${act}` : "Опишите тему вручную или загрузите силлабус, и ИИ предложит задания"}</div>
        <div class="nq-actions" style="margin-top:16px"><a class="btn btn-primary" href="#/admin/import" style="text-decoration:none">Курс из силлабуса</a>
          <a class="btn btn-secondary" href="#/admin/new" style="text-decoration:none">Новый курс вручную</a></div></section>
      <div class="nq-tiles" style="margin-top:16px">
        ${[[ICON.book, "", d.courses.length, "курсов"], [ICON.users, "green", studs, "записей студентов"], [ICON.fire, "warm", act, "активны за 7 дней"],
          [ICON.groups || ICON.users, "sky", d.groups.length, plural(d.groups.length, "группа", "группы", "групп")]].map(([i, c, v, l]) => `<div class="card nq-tile"><span class="nq-kpi-ico ${c}">${i}</span><div><b>${v}</b><span>${l}</span></div></div>`).join("")}
      </div>
      <div class="nq-home">
        <section style="min-width:0"><div class="nq-sec-h"><h2>Мои курсы</h2><a class="muted" href="#/admin" style="font-size:var(--fs-2)">Все курсы</a></div>
          ${d.courses.length ? `<div class="nq-course-grid">${d.courses.map((c, i) => `<article class="card nq-course">
            <div class="nq-course-cover ${coverClass(c, i)}"><div class="nq-course-ic" aria-hidden="true">${courseIcon(c)}</div><span class="chip">${c.credits} ${plural(c.credits, "кредит", "кредита", "кредитов")}</span></div>
            <div class="nq-course-body"><h3>${esc(c.title)}</h3>
              <div class="row" style="gap:6px;flex-wrap:wrap">${statusChipCourse(c.status)}<span class="chip chip-gray">${c.tasks} ${plural(c.tasks, "задача", "задачи", "задач")}</span>${c.open ? "" : '<span class="chip chip-amber">Запись закрыта</span>'}</div>
              <dl class="nq-facts" style="margin:4px 0 0"><dt>Записано</dt><dd>${c.students}</dd><dt>Активны за неделю</dt><dd>${c.active_7d}</dd>
                <dt>Средний прогресс</dt><dd>${c.progress == null ? "—" : pct(c.progress)}</dd></dl>
              <div class="nq-course-foot"><span style="flex:1"></span><a class="btn btn-secondary btn-sm" href="#/admin/${esc(c.id)}" style="text-decoration:none">Редактировать</a></div>
            </div></article>`).join("")}</div>` : emptyArt("Курсов пока нет", "Создайте курс, и студенты смогут на него записаться", '<a class="btn btn-primary btn-sm" href="#/admin/import" style="text-decoration:none">Создать из силлабуса</a>')}
        </section>
        <aside class="nq-stack">
          <section class="card"><div class="card-h">Мои группы</div>
            ${d.groups.length ? `<ul class="nq-plain">${d.groups.map((x) => `<li><b>${esc(x.name)}</b><span class="muted num">${x.members} ${plural(x.members, "студент", "студента", "студентов")}</span></li>`).join("")}</ul>`
              : '<div class="nq-sub">Администратор ещё не закрепил за вами группы</div>'}</section>
          ${g && g.hardest.length ? `<section class="card"><div class="card-h">Где студентам трудно</div><ul class="nq-plain">
            ${g.hardest.slice(0, 5).map((t) => `<li><span>${esc(t.title)}<span class="nq-sub" style="display:block">${esc(t.topic)}</span></span><span class="chip ${t.solve_rate < 0.5 ? "chip-red" : "chip-amber"}">${pct(t.solve_rate)}</span></li>`).join("")}</ul>
            <a class="muted" href="#/analytics?scope=group" style="font-size:var(--fs-2)">Вся аналитика группы</a></section>` : ""}
        </aside>
      </div>`;
  }

  // ---------- администратор ----------
  const ROLE_CHIP_CLS = { admin: "chip-red", teacher: "chip-amber", student: "chip-blue" };
  const ago = (iso) => {
    if (!iso) return "—";
    const m = Math.round((Date.now() - new Date(iso)) / 60000);
    return m < 2 ? "только что" : m < 60 ? `${m} мин назад` : m < 1440 ? `${Math.round(m / 60)} ч назад` : `${Math.round(m / 1440)} дн назад`;
  };
  async function viewAdminHome(params, rid) {
    $view.innerHTML = loading("обзор");
    let o;
    try { o = await api("/api/campus/overview"); } catch (e) { if (rid === S.renderId) errorBlock($view, "обзор", e, () => viewAdminHome(params, rid)); return; }
    if (rid !== S.renderId) return;
    const max = Math.max(1, ...o.top_courses.map((c) => c.enrolled));
    $view.innerHTML = `<section class="card nq-hero">${HERO_ART}
        <div class="nq-eyebrow">Администрирование</div>
        <h2 class="nq-hero-t">${o.users} ${plural(o.users, "пользователь", "пользователя", "пользователей")} в ${o.groups} ${plural(o.groups, "группе", "группах", "группах")}</h2>
        <div class="nq-sub">Активны за неделю: ${o.active_7d}. Записей на курсы: ${o.enrollments}.</div>
        <div class="nq-actions" style="margin-top:16px"><a class="btn btn-primary" href="#/groups/new" style="text-decoration:none">${ICON.plus} Новая группа</a>
          <a class="btn btn-secondary" href="#/users" style="text-decoration:none">Пользователи</a></div></section>
      <div class="nq-kpis" style="margin-top:16px">
        ${kpi("Студенты", n(o.roles.student), o.without_group ? `<span class="nq-delta down">${o.without_group} без группы</span>` : "все распределены по группам", ICON.users, "")}
        ${kpi("Преподаватели", n(o.roles.teacher), `администраторов: ${o.roles.admin}`, ICON.book, "warm")}
        ${kpi("Курсы", n(o.courses), `опубликовано ${o.published}, черновиков ${o.drafts}`, ICON.enroll, "green")}
        ${kpi("Активны за 7 дней", n(o.active_7d), o.users ? pct(o.active_7d / o.users) + " пользователей" : "", ICON.fire, "sky")}
      </div>
      <div class="nq-an-grid">
        <div class="card"><div class="card-h">Популярные курсы <span class="muted" style="text-transform:none;letter-spacing:0">записей</span></div>
          <div class="nq-topic-list">${o.top_courses.map((c) => `<div class="nq-topic-row"><div class="nq-topic-name">${esc(c.title)}</div>
            <div class="nq-stack-bar"><span class="ok" style="width:${(c.enrolled / max) * 100}%"></span></div><div class="num muted nq-topic-n">${c.enrolled}</div></div>`).join("")}</div></div>
        <div class="card"><div class="card-h">Что можно сделать</div>
          <div class="nq-quick">
            <a href="#/programs">Образовательные программы и согласование предметов</a>
            <a href="#/groups/new">Создать группу и задать лимит кредитов</a>
            <a href="#/users?role=student">Распределить студентов по группам</a>
            <a href="#/catalog">Открыть или закрыть запись на курсы</a>
            <a href="${AUTH.on ? esc(AUTH.cfg.issuer.replace(/\/realms\/.*/, "/admin")) : "#/users"}"${AUTH.on ? ' target="_blank" rel="noopener"' : ""}>Завести аккаунт или выдать роль в Keycloak</a></div></div>
      </div>`;
  }

  // ---------- администратор: семестры и сроки регистрации ----------
  async function viewSemesters(id, rid) {
    $view.innerHTML = loading("семестры");
    let list;
    try { list = await api("/api/campus/semesters"); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "семестры", e, () => viewSemesters(id, rid)); return; }
    if (rid !== S.renderId) return;
    if (id) { const sid = decodeURIComponent(id); return semesterForm(sid === "new" ? null : list.find((x) => x.id === sid)); }
    $view.innerHTML = `<div class="nq-sec-h"><h2>Семестры</h2><a class="btn btn-primary btn-sm" href="#/semesters/new" style="text-decoration:none">${ICON.plus} Новый семестр</a></div>
      <div class="nq-sub" style="margin:-4px 0 12px">Студент записывается на предметы в окно регистрации. После него ещё неделю можно заменить предмет, потом набор фиксируется.</div>
      ${list.length ? `<div class="card card-table"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Семестр</th><th>Статус</th><th>Регистрация</th><th class="nq-hide-sm">Замена до</th><th class="nq-hide-sm">Обучение</th><th>Группы</th><th></th></tr></thead><tbody>
        ${list.map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${phaseChip(x.phase)}</td>
          <td class="num">${x.reg_to ? `${dSh(x.reg_from)} – ${dSh(x.reg_to)}` : '<span class="muted2">не задана</span>'}</td>
          <td class="num nq-hide-sm">${x.change_to ? dSh(x.change_to) : "—"}</td><td class="num nq-hide-sm">${x.starts ? `${dSh(x.starts)} – ${dSh(x.ends)}` : "—"}</td>
          <td>${x.groups.length ? esc(x.groups.join(", ")) : '<span class="muted2">—</span>'}</td>
          <td class="right"><a class="btn btn-secondary btn-sm" href="#/semesters/${enc(x.id)}" style="text-decoration:none">Сроки</a></td></tr>`).join("")}</tbody></table></div></div>`
        : emptyArt("Семестров пока нет", "Создайте семестр и задайте окно регистрации", '<a class="btn btn-primary btn-sm" href="#/semesters/new" style="text-decoration:none">Создать семестр</a>')}`;
  }
  function semesterForm(x) {
    const v = (k) => esc(x && x[k] ? x[k] : "");
    const dateF = (k, label, hint) => `<label class="nq-field"><span>${label}</span><input class="input" type="date" name="${k}" value="${v(k)}">${hint ? `<span class="hint">${hint}</span>` : ""}</label>`;
    $view.innerHTML = `${backLink("#/semesters", "К семестрам")}
      <div class="card" style="margin-top:8px;max-width:820px"><div class="card-h">${x ? esc(x.name) : "Новый семестр"} ${x ? phaseChip(x.phase) : ""}</div>
      <form class="nq-form" id="s-form">
        <label class="nq-field full"><span>Название</span><input class="input" name="name" required maxlength="40" value="${v("name")}" placeholder="Весна 2027"></label>
        ${dateF("reg_from", "Регистрация открывается")}${dateF("reg_to", "Регистрация закрывается", "Включительно")}
        ${dateF("change_to", "Замена предмета до", "Пусто — через 7 дней после регистрации")}<span></span>
        ${dateF("starts", "Начало обучения")}${dateF("ends", "Конец семестра")}
        <div class="full" id="s-preview"></div>
        <div class="nq-actions full"><button class="btn btn-primary" type="submit">${x ? "Сохранить сроки" : "Создать семестр"}</button>
          ${x ? '<button class="btn btn-secondary" type="button" id="s-close">Закрыть регистрацию сейчас</button>' : ""}
          <a class="btn btn-ghost" href="#/semesters" style="text-decoration:none">Отмена</a></div>
        <div id="s-msg" class="full"></div></form></div>`;
    const f = document.getElementById("s-form");
    const data = () => Object.fromEntries(["name", "reg_from", "reg_to", "change_to", "starts", "ends"].map((k) => [k, f[k].value || null]));
    const preview = () => {
      const d = data();
      if (d.reg_to && !d.change_to) { const t = new Date(d.reg_to + "T00:00:00"); t.setDate(t.getDate() + 7); d.change_to = t.toLocaleDateString("sv-SE"); }
      const code = !d.reg_to ? "open" : "registration";
      document.getElementById("s-preview").innerHTML = d.reg_to ? semTimeline({ ...d, phase: { code } }) : '<div class="nq-sub">Пока окно регистрации не задано, студенты могут записываться в любое время.</div>';
    };
    f.oninput = preview; preview();
    const save = async (d) => {
      try {
        if (x) await api(`/api/campus/semesters/${enc(x.id)}`, { method: "PUT", data: d }); else await api("/api/campus/semesters", d);
        go("#/semesters");
      } catch (err) { document.getElementById("s-msg").innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
    };
    f.onsubmit = (e) => { e.preventDefault(); save(data()); };
    const cl = document.getElementById("s-close");
    if (cl) cl.onclick = () => {
      // регистрация закрыта со вчерашнего дня: с сегодня идёт неделя замены
      const t = new Date(); t.setDate(t.getDate() - 1); const y = t.toLocaleDateString("sv-SE"); t.setDate(t.getDate() + 7);
      const d = data(); d.reg_to = y; d.change_to = t.toLocaleDateString("sv-SE");
      if (!d.reg_from || d.reg_from > y) d.reg_from = y;
      save(d);
    };
  }

  async function viewGroups(id, params, rid) {
    if (id === "new") return groupForm(null, rid);
    $view.innerHTML = loading("группы");
    let groups, users;
    try { [groups, users] = await Promise.all([api("/api/campus/groups"), api("/api/campus/users")]); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "группы", e, () => viewGroups(id, params, rid)); return; }
    if (rid !== S.renderId) return;
    if (id) {
      const g = groups.find((x) => x.id === id);
      if (!g) { $view.innerHTML = emptyArt("Группа не найдена", "Возможно, её удалили", '<a class="btn btn-secondary btn-sm" href="#/groups">К группам</a>'); return; }
      return groupDetail(g, users, rid);
    }
    $view.innerHTML = `<div class="nq-sec-h"><h2>Группы</h2><a class="btn btn-primary btn-sm" href="#/groups/new" style="text-decoration:none">${ICON.plus} Новая группа</a></div>
      ${groups.length ? `<div class="nq-course-grid wide">${groups.map((g, i) => `<a class="card nq-group-card" href="#/groups/${esc(g.id)}">
        <div class="nq-group-top"><span class="nq-kpi-ico ${["", "warm", "green", "sky"][i % 4]}">${ICON.users}</span>
          <div><b>${esc(g.name)}</b><span class="nq-sub">${esc(g.semester || "семестр не указан")}</span></div></div>
        ${g.program_row ? `<div class="nq-sub">🎓 ${esc(g.program_row.code)} · ${esc(g.program_row.name)}${g.term_no ? `, ${g.term_no} семестр` : ""}</div>` : ""}
        <div class="nq-avatars">${g.member_rows.slice(0, 6).map((m) => `<span class="nq-avatar sm" title="${esc(m.name)}">${esc(m.name.slice(0, 1).toUpperCase())}</span>`).join("")}${g.members.length > 6 ? `<span class="nq-avatar sm more">+${g.members.length - 6}</span>` : ""}</div>
        <dl class="nq-facts" style="margin:0"><dt>Студентов</dt><dd>${g.members.length}</dd><dt>Лимит на семестр</dt><dd>${g.credit_limit} кредитов</dd>
          <dt>Преподаватели</dt><dd>${g.teacher_rows.map((t) => esc(t.name)).join(", ") || "—"}</dd></dl></a>`).join("")}</div>`
      : emptyArt("Групп пока нет", "Создайте группу, задайте лимит кредитов и добавьте студентов", `<a class="btn btn-primary btn-sm" href="#/groups/new" style="text-decoration:none">Создать группу</a>`)}`;
  }

  function groupForm(g, rid, users) {
    const teachers = (users || []).filter((u) => u.role === "teacher");
    const html = `<form class="nq-form" id="g-form">
        <label class="nq-field"><span>Название</span><input class="input" name="name" required maxlength="60" value="${esc(g ? g.name : "")}" placeholder="Например: ИС-23"></label>
        <label class="nq-field"><span>Семестр</span><input class="input" name="semester" maxlength="40" list="g-sems" value="${esc(g ? g.semester || "" : "")}" placeholder="Весна 2027"><datalist id="g-sems"></datalist>
          <span class="hint">Сроки регистрации задаются в разделе <a href="#/semesters">Семестры</a></span></label>
        <label class="nq-field"><span>Лимит кредитов на семестр</span><input class="input" name="credit_limit" type="number" min="1" max="90" value="${g ? g.credit_limit : 30}" required></label>
        <label class="nq-field"><span>Образовательная программа</span><select class="select" name="program" data-cur="${esc(g && g.program || "")}"><option value="">Без программы</option></select>
          <span class="hint">Определяет обязательные предметы и учебный план. <a href="#/programs">Программы</a></span></label>
        <label class="nq-field"><span>Семестр обучения</span><input class="input" name="term_no" type="number" min="1" max="12" value="${g && g.term_no ? g.term_no : ""}" placeholder="например, 2"><span class="hint">Какой по счёту семестр сейчас у группы</span></label>
        ${teachers.length ? `<label class="nq-field"><span>Преподаватель группы</span><select class="select" name="teacher"><option value="">Не назначен</option>
          ${teachers.map((t) => `<option value="${esc(t.id)}"${g && (g.teachers || []).includes(t.id) ? " selected" : ""}>${esc(t.name)}</option>`).join("")}</select></label>` : ""}
        <div class="nq-actions full"><button class="btn btn-primary" type="submit">${g ? "Сохранить" : "Создать группу"}</button>
          ${g ? '<span class="spacer"></span><button class="btn btn-danger btn-sm" type="button" id="g-del">Удалить группу</button>' : '<a class="btn btn-ghost" href="#/groups" style="text-decoration:none">Отмена</a>'}</div>
        <div id="g-msg" class="full"></div></form>`;
    if (g) return html;
    $view.innerHTML = `${backLink("#/groups", "К группам")}<div class="card" style="margin-top:8px;max-width:760px"><div class="card-h">Новая группа</div>${html}</div>`;
    api("/api/campus/users?role=teacher").then((ts) => {
      if (!ts.length || rid !== S.renderId) return;
      const f = document.getElementById("g-form");
      f.querySelector(".nq-actions").insertAdjacentHTML("beforebegin", `<label class="nq-field"><span>Преподаватель группы</span><select class="select" name="teacher"><option value="">Не назначен</option>${ts.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("")}</select></label>`);
    }).catch(() => {});
    wireGroupForm(null);
  }
  function wireGroupForm(g) {
    const f = document.getElementById("g-form");
    api("/api/campus/semesters").then((ls) => { const dl = document.getElementById("g-sems"); if (dl) dl.innerHTML = ls.map((x) => `<option value="${esc(x.name)}">`).join(""); }).catch(() => {});
    api("/api/campus/programs").then((ps) => { const ps2 = f.program; if (ps2) ps2.insertAdjacentHTML("beforeend", ps.map((x) => `<option value="${esc(x.id)}"${x.id === ps2.dataset.cur ? " selected" : ""}>${esc(x.code)} · ${esc(x.name)}</option>`).join("")); }).catch(() => {});
    f.onsubmit = async (e) => {
      e.preventDefault();
      const data = { name: f.name.value, semester: f.semester.value, credit_limit: +f.credit_limit.value || 30,
        teachers: f.teacher && f.teacher.value ? [f.teacher.value] : [], program: f.program.value || (g ? "" : null), term_no: +f.term_no.value || (g ? 0 : null) };
      try {
        const r = g ? await api(`/api/campus/groups/${enc(g.id)}`, { method: "PUT", data }) : await api("/api/campus/groups", data);
        if (g) route(); else go(`#/groups/${r.id}`);
      } catch (err) { document.getElementById("g-msg").innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
    };
    const del = document.getElementById("g-del");
    if (del) del.onclick = async () => {
      if (del.dataset.sure !== "1") { del.dataset.sure = "1"; del.textContent = "Точно удалить? Студенты останутся без группы"; return; }
      try { await api(`/api/campus/groups/${enc(g.id)}`, { method: "DELETE" }); go("#/groups"); }
      catch (err) { document.getElementById("g-msg").innerHTML = `<div class="toast error" role="alert">${esc(err.message)}</div>`; }
    };
  }
  function groupDetail(g, users, rid) {
    const free = users.filter((u) => u.role === "student" && !(u.group && u.group.id === g.id));
    const byId = Object.fromEntries(users.map((u) => [u.id, u]));
    $view.innerHTML = `${backLink("#/groups", "К группам")}
      <div class="nq-task-h"><h2>${esc(g.name)}</h2><span class="chip chip-blue">${g.members.length} ${plural(g.members.length, "студент", "студента", "студентов")}</span><span class="chip chip-gray">${g.credit_limit} кредитов</span></div>
      <div class="nq-home" style="margin-top:12px">
        <div class="card card-table" style="min-width:0"><div class="list-filters spread"><span class="card-h" style="border:0;margin:0;padding:0">Участники</span></div>
          ${g.members.length ? `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Студент</th><th class="right nq-hide-sm">Курсов</th><th class="right nq-hide-sm">Кредиты</th><th class="right nq-hide-sm">Опыт</th><th></th></tr></thead>
            <tbody>${g.member_rows.map((m) => { const u = byId[m.id] || {}; return `<tr><td><span class="nq-title">${esc(m.name)}</span><div class="nq-sub">${esc(m.id)}</div></td>
              <td class="right num nq-hide-sm">${u.courses ?? "—"}</td><td class="right num nq-hide-sm">${u.credits ?? 0} / ${g.credit_limit}</td><td class="right num nq-hide-sm">${n(u.xp || 0)}</td>
              <td class="right"><button class="btn btn-ghost btn-sm" type="button" data-rm="${esc(m.id)}" title="Убрать из группы">${ICON.x}</button></td></tr>`; }).join("")}</tbody></table></div>`
          : emptyArt("В группе пока никого", "Добавьте студентов справа")}
        </div>
        <aside class="nq-stack">
          <section class="card"><div class="card-h">Добавить студентов</div>
            ${free.length ? `<input class="input" id="g-search" placeholder="Поиск по имени" style="width:100%;margin-bottom:8px">
              <div class="nq-pick" id="g-pick">${free.map((u) => `<label class="nq-pick-row" data-q="${esc((u.name + " " + u.id).toLowerCase())}"><input type="checkbox" value="${esc(u.id)}"><span>${esc(u.name)}<span class="nq-sub" style="display:block">${u.group ? "сейчас в " + esc(u.group.name) : "без группы"}</span></span></label>`).join("")}</div>
              <button class="btn btn-primary btn-sm" type="button" id="g-add" style="margin-top:10px">${ICON.plus} Добавить отмеченных</button>
              <div class="nq-sub" style="margin-top:8px">Студент состоит в одной группе: при добавлении он выйдет из прежней.</div>`
              : '<div class="nq-sub">Все студенты уже в этой группе. Новые появятся здесь после первого входа на платформу.</div>'}
            <div id="g-add-msg"></div></section>
          <section class="card"><div class="card-h">Настройки группы</div>${groupForm(g, rid, users)}</section>
        </aside></div>`;
    wireGroupForm(g);
    $view.querySelectorAll("[data-rm]").forEach((b) => b.onclick = async () => {
      b.disabled = true;
      try { await api(`/api/campus/groups/${enc(g.id)}/members/${enc(b.dataset.rm)}`, { method: "DELETE" }); route(); } catch (e) { b.disabled = false; }
    });
    const s = document.getElementById("g-search");
    if (s) s.oninput = () => $view.querySelectorAll(".nq-pick-row").forEach((r) => { r.hidden = !r.dataset.q.includes(s.value.trim().toLowerCase()); });
    const add = document.getElementById("g-add");
    if (add) add.onclick = async () => {
      const ids = [...$view.querySelectorAll("#g-pick input:checked")].map((x) => x.value);
      if (!ids.length) { document.getElementById("g-add-msg").innerHTML = '<div class="nq-sub" style="margin-top:8px">Отметьте хотя бы одного студента</div>'; return; }
      add.disabled = true;
      try { await api(`/api/campus/groups/${enc(g.id)}/members`, { user_ids: ids }); route(); }
      catch (e) { add.disabled = false; document.getElementById("g-add-msg").innerHTML = `<div class="toast error" role="alert">${esc(e.message)}</div>`; }
    };
  }

  async function viewUsers(params, rid) {
    const role = ["student", "teacher", "admin"].includes(params.get("role")) ? params.get("role") : "";
    const q = params.get("q") || "";
    $view.innerHTML = loading("пользователей");
    let users, groups;
    try { [users, groups] = await Promise.all([api(`/api/campus/users?${role ? "role=" + role + "&" : ""}q=${enc(q)}`), api("/api/campus/groups")]); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "пользователей", e, () => viewUsers(params, rid)); return; }
    if (rid !== S.renderId) return;
    const here = (o) => hashWith("#/users", { role, q, ...o });
    $view.innerHTML = `<div class="card card-table">
      <div class="list-filters">
        <div class="filter-pills" role="group" aria-label="Роль">${[["", "Все"], ["student", "Студенты"], ["teacher", "Преподаватели"], ["admin", "Администраторы"]].map(([k, t]) => `<a class="filter-pill${k === role ? " active" : ""}" href="${here({ role: k })}" style="text-decoration:none">${t}</a>`).join("")}</div>
        <form id="u-q" style="display:flex;gap:6px;margin-left:auto"><input class="input" name="q" value="${esc(q)}" placeholder="Имя, логин или почта"><button class="btn btn-secondary btn-sm" type="submit">${ICON.search}</button></form>
      </div>
      ${users.length ? `<div class="nq-scroll"><table class="tbl"><thead><tr><th>Пользователь</th><th>Роль</th><th>Группа</th><th class="right nq-hide-sm">Курсы</th><th class="right nq-hide-sm">Опыт</th><th class="nq-hide-sm">Был</th></tr></thead>
        <tbody>${users.map((u) => `<tr><td><span class="nq-title">${esc(u.name)}</span><div class="nq-sub">${esc(u.id)}${u.email ? " · " + esc(u.email) : ""}</div></td>
          <td><span class="chip ${ROLE_CHIP_CLS[u.role]}">${ROLE[u.role]}</span></td>
          <td>${u.role === "student" ? `<select class="select nq-sel-sm" data-u="${esc(u.id)}" aria-label="Группа ${esc(u.name)}"><option value="">Без группы</option>${groups.map((g) => `<option value="${esc(g.id)}"${u.group && u.group.id === g.id ? " selected" : ""}>${esc(g.name)}</option>`).join("")}</select>` : '<span class="muted2">—</span>'}</td>
          <td class="right num nq-hide-sm">${u.role === "student" ? `${u.courses} · ${u.credits} кр.` : "—"}</td>
          <td class="right num nq-hide-sm">${u.role === "student" ? n(u.xp) : "—"}</td>
          <td class="muted nq-hide-sm">${ago(u.last_seen)}</td></tr>`).join("")}</tbody></table></div>`
      : emptyArt("Никого не нашли", "Измените фильтр или запрос")}
      <div class="nq-sub" style="padding:12px 18px">Аккаунты и роли заводятся в Keycloak. Пользователь появляется здесь после первого входа.</div></div>`;
    const f = document.getElementById("u-q");
    f.onsubmit = (e) => { e.preventDefault(); go(here({ q: f.q.value.trim() })); };
    $view.querySelectorAll("select[data-u]").forEach((sel) => sel.onchange = async () => {
      const uid = sel.dataset.u, was = users.find((u) => u.id === uid).group;
      sel.disabled = true;
      try {
        if (sel.value) await api(`/api/campus/groups/${enc(sel.value)}/members`, { user_ids: [uid] });
        else if (was) await api(`/api/campus/groups/${enc(was.id)}/members/${enc(uid)}`, { method: "DELETE" });
        users.find((u) => u.id === uid).group = sel.value ? { id: sel.value } : null;
      } catch (e) { sel.value = was ? was.id : ""; }
      sel.disabled = false;
    });
  }

  async function viewCatalog(params, rid) {
    $view.innerHTML = loading("каталог");
    let rows;
    try { rows = await api("/api/campus/courses"); } catch (e) { if (rid === S.renderId) errorBlock($view, "каталог", e, () => viewCatalog(params, rid)); return; }
    if (rid !== S.renderId) return;
    $view.innerHTML = `<div class="card card-table"><div class="list-filters spread"><span class="muted">Все курсы платформы. Курсы создают преподаватели, администратор управляет записью.</span></div>
      <div class="nq-scroll"><table class="tbl"><thead><tr><th>Курс</th><th class="nq-hide-sm">Направление</th><th class="nq-hide-sm">Программы</th><th class="nq-hide-sm">Преподаватель</th><th class="right">Кредиты</th><th class="right nq-hide-sm">Задач</th><th class="right">Записано</th><th class="nq-hide-sm">Статус</th><th>Запись</th></tr></thead>
      <tbody>${rows.map((c) => `<tr><td><span class="nq-title">${esc(c.title)}</span><div class="nq-sub">${esc((c.topics || []).slice(0, 3).join(", "))}</div></td>
        <td class="nq-hide-sm">${catChip(c.category) || '<span class="muted2">—</span>'}<div style="margin-top:4px">${levelChip(c.level)}</div></td>
        <td class="nq-hide-sm">${(c.programs || []).map((p) => `<span class="chip chip-gray" title="${esc(p.name)}: ${COMP_T[p.component]}, ${p.term} семестр">${esc(p.code)} · ${COMP[p.component]}</span>`).join(" ") || '<span class="muted2">—</span>'}</td>
        <td class="nq-hide-sm">${esc(c.teacher)}</td><td class="right num">${c.credits}</td><td class="right num nq-hide-sm">${c.tasks}</td><td class="right num">${c.enrolled}</td>
        <td class="nq-hide-sm">${statusChipCourse(c.status)}</td>
        <td><label class="nq-switch"><input type="checkbox" data-open="${esc(c.id)}"${c.open ? " checked" : ""}${c.status !== "published" ? " disabled" : ""}><span></span><b>${c.open ? "открыта" : "закрыта"}</b></label></td></tr>`).join("")}</tbody></table></div></div>`;
    $view.querySelectorAll("[data-open]").forEach((cb) => cb.onchange = async () => {
      cb.disabled = true;
      try { await api(`/api/campus/courses/${enc(cb.dataset.open)}/open`, { method: "PUT", data: { open: cb.checked } }); cb.parentElement.querySelector("b").textContent = cb.checked ? "открыта" : "закрыта"; }
      catch (e) { cb.checked = !cb.checked; }
      cb.disabled = false;
    });
  }


  // ---------- исследование: согласие, входной и итоговый тест, анкеты ----------
  const STUDY_GATE = ["consent", "pretest"];           // без них задания закрыты
  const STUDY_TODO = ["consent", "pretest", "post", "imi", "sus"];
  function studyBanner(p) {
    if (!p || !["post", "imi", "sus"].includes(p.experiment)) return "";
    return `<section class="card nq-study-banner" role="note"><div><b>Итоговый этап исследования</b>
      <div class="nq-sub">Пройдите итоговый тест и ответьте на две короткие анкеты, это около 15 минут.</div></div>
      <a class="btn btn-primary" style="text-decoration:none" href="#/study">Начать ${ICON.next}</a></section>`;
  }
  async function viewStudy(params, rid) {
    $view.innerHTML = loading("исследование");
    let st;
    try { st = await api(`/api/experiment/state?user=${enc(S.user)}`); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "исследование", e, () => viewStudy(params, rid)); return; }
    if (rid !== S.renderId) return;
    const done = async () => { S.profile = null; await loadProfile(true); go("#/study", true); };
    const fail = (box, e) => { box.innerHTML = `<div class="toast error" role="alert">${esc(e.message)}</div>`; };
    const steps = ["Согласие", "Входной тест", "Задания курса", "Итоговый тест", "Анкеты"];
    const at = { consent: 0, pretest: 1, ready: 2, post: 3, imi: 4, sus: 4, done: 5 }[st.stage] ?? 0;
    const stepper = `<ol class="nq-stepper" aria-label="Этапы исследования">${steps.map((t, i) =>
      `<li class="${i < at ? "done" : i === at ? "now" : ""}"${i === at ? ' aria-current="step"' : ""}><span>${i < at ? "✓" : i + 1}</span>${t}</li>`).join("")}</ol>`;

    if (st.stage === "consent") {
      const c = st.consent_text;
      $view.innerHTML = `<div class="nq-study">${stepper}<section class="card nq-study-card">
        <h2 class="nq-hero-t">${esc(c.title)}</h2>${c.paragraphs.map((x) => `<p>${esc(x)}</p>`).join("")}
        <div id="st-msg"></div>
        <div class="nq-actions"><button class="btn btn-primary" type="button" data-agree="1">${esc(c.agree)}</button>
          <button class="btn btn-secondary" type="button" data-agree="0">${esc(c.decline)}</button></div></section></div>`;
      $view.querySelectorAll("[data-agree]").forEach((b) => b.onclick = async () => {
        $view.querySelectorAll("[data-agree]").forEach((x) => x.disabled = true);
        try { await api("/api/experiment/consent", { user_id: S.user, agree: b.dataset.agree === "1" }); await done(); }
        catch (e) { fail(document.getElementById("st-msg"), e); $view.querySelectorAll("[data-agree]").forEach((x) => x.disabled = false); }
      });
      return;
    }
    if (st.stage === "pretest" || st.stage === "post") {
      const kind = st.stage === "pretest" ? "pre" : "post";
      let t;
      try { t = await api(`/api/experiment/test/${kind}?user=${enc(S.user)}`); }
      catch (e) { if (rid === S.renderId) errorBlock($view, "тест", e, () => viewStudy(params, rid)); return; }
      if (rid !== S.renderId) return;
      const started = Date.now();
      $view.innerHTML = `<div class="nq-study">${stepper}<form class="card nq-study-card" id="st-form">
        <h2 class="nq-hero-t">${esc(t.title)}</h2>
        <p class="nq-sub">${t.items.length} вопросов «что выведет программа». Отвечайте сами, без запуска кода: результат не влияет на оценку${kind === "pre" ? ", а задания подстроятся под ваш уровень" : ""}.</p>
        ${t.items.map((it, i) => `<fieldset class="nq-q" aria-labelledby="q-${esc(it.id)}"><div class="nq-q-h" id="q-${esc(it.id)}"><b>${i + 1}.</b> Что выведет программа? <span class="muted2">${esc(it.topic)}</span></div>
          <pre class="nq-code"><code>${highlight(it.code)}</code></pre>
          <div class="nq-options">${it.options.map((o) => `<label class="nq-option"><input type="radio" name="${esc(it.id)}" value="${esc(o)}"><span class="mono">${esc(o)}</span></label>`).join("")}</div></fieldset>`).join("")}
        <div id="st-msg"></div>
        <div class="nq-actions spread"><span class="muted num" id="st-left"></span><button class="btn btn-primary" type="submit" id="st-send" disabled>Отправить ответы</button></div></form></div>`;
      const f = document.getElementById("st-form"), send = document.getElementById("st-send"), left = document.getElementById("st-left");
      const answered = () => t.items.filter((it) => f.querySelector(`input[name="${CSS.escape(it.id)}"]:checked`)).length;
      const upd = () => { const a = answered(); send.disabled = a < t.items.length; left.textContent = `Отвечено ${a} из ${t.items.length}`; };
      f.onchange = upd; upd();
      f.onsubmit = async (e) => {
        e.preventDefault(); send.disabled = true;
        const answers = Object.fromEntries(t.items.map((it) => [it.id, f.querySelector(`input[name="${CSS.escape(it.id)}"]:checked`).value]));
        try {
          const r = await api(`/api/experiment/test/${kind}`, { user_id: S.user, answers, duration_sec: Math.round((Date.now() - started) / 1000) });
          S.studyResult = r; await done();
        } catch (er) { fail(document.getElementById("st-msg"), er); send.disabled = false; }
      };
      return;
    }
    if (st.stage === "imi" || st.stage === "sus") {
      let sv;
      try { sv = await api(`/api/experiment/survey/${st.stage}`); }
      catch (e) { if (rid === S.renderId) errorBlock($view, "анкету", e, () => viewStudy(params, rid)); return; }
      if (rid !== S.renderId) return;
      const scale = Array.from({ length: sv.scale }, (_, i) => i + 1);
      $view.innerHTML = `<div class="nq-study">${stepper}<form class="card nq-study-card" id="st-form">
        <h2 class="nq-hero-t">${esc(sv.title)}</h2>
        <p class="nq-sub">Отметьте, насколько вы согласны с каждым утверждением: 1 — ${esc(sv.low)}, ${sv.scale} — ${esc(sv.high)}. Правильных ответов нет.</p>
        <div class="nq-likert">${sv.items.map((it, i) => `<fieldset class="nq-likert-row" aria-labelledby="l-${esc(it.id)}"><div class="nq-likert-t" id="l-${esc(it.id)}">${i + 1}. ${esc(it.text)}</div>
          <div class="nq-likert-scale">${scale.map((v) => `<label title="${v}"><input type="radio" name="${esc(it.id)}" value="${v}"><span>${v}</span></label>`).join("")}</div></fieldset>`).join("")}</div>
        <div id="st-msg"></div>
        <div class="nq-actions spread"><span class="muted num" id="st-left"></span><button class="btn btn-primary" type="submit" id="st-send" disabled>Отправить</button></div></form></div>`;
      const f = document.getElementById("st-form"), send = document.getElementById("st-send"), left = document.getElementById("st-left");
      const answered = () => sv.items.filter((it) => f.querySelector(`input[name="${CSS.escape(it.id)}"]:checked`)).length;
      const upd = () => { const a = answered(); send.disabled = a < sv.items.length; left.textContent = `Отвечено ${a} из ${sv.items.length}`; };
      f.onchange = upd; upd();
      f.onsubmit = async (e) => {
        e.preventDefault(); send.disabled = true;
        const answers = Object.fromEntries(sv.items.map((it) => [it.id, +f.querySelector(`input[name="${CSS.escape(it.id)}"]:checked`).value]));
        try { await api(`/api/experiment/survey/${st.stage}`, { user_id: S.user, answers }); await done(); }
        catch (er) { fail(document.getElementById("st-msg"), er); send.disabled = false; }
      };
      return;
    }
    const r = S.studyResult; S.studyResult = null;
    const msg = {
      ready: ["Спасибо, входной тест пройден", r ? `Ваш результат: ${r.score} из ${r.max}. Задания курса уже подобраны под ваш уровень.` : "Можно переходить к заданиям курса. Итоговый тест откроет преподаватель в конце семестра."],
      done: ["Спасибо за участие!", "Все этапы исследования пройдены. Платформой можно пользоваться дальше как обычно."],
      excluded: ["Вы не участвуете в исследовании", "Платформой можно пользоваться как обычно, ваши данные в исследование не войдут. Если передумаете, скажите преподавателю."],
      off: ["Исследование сейчас не проводится", "Можно заниматься как обычно."],
    }[st.stage] || ["Готово", ""];
    $view.innerHTML = `<div class="nq-study">${st.stage === "excluded" || st.stage === "off" ? "" : stepper}<section class="card nq-study-card">
      <h2 class="nq-hero-t">${esc(msg[0])}</h2><p>${esc(msg[1])}</p>
      <div class="nq-actions"><a class="btn btn-primary" style="text-decoration:none" href="#/home">На главную ${ICON.next}</a></div></section></div>`;
  }

  async function loadStudyCard(rid) {
    let d;
    try { d = await api("/api/teacher/experiment"); } catch (e) { return; }
    if (rid !== S.renderId || !d.enabled) return;   // карточка появляется, только когда идёт эксперимент
    const box = document.createElement("div");
    $view.prepend(box);
    const f = (x, k = 2) => (x == null ? "—" : Number(x).toFixed(k).replace(".", ","));
    const pc = (x) => (x == null ? "—" : Math.round(x * 100) + " %");
    box.innerHTML = `<div class="card card-table" style="margin-bottom:16px"><div class="list-filters spread">
        <div><b>Исследование</b> <span class="muted">· согласились ${d.consented} из ${d.invited}${d.declined ? `, отказались ${d.declined}` : ""}</span></div>
        <div class="row" style="gap:10px"><label class="nq-switch"><input type="checkbox" id="st-phase"${d.post_open ? " checked" : ""}><span></span><b>Итоговый этап ${d.post_open ? "открыт" : "закрыт"}</b></label>
          <button class="btn btn-secondary btn-sm" type="button" data-csvpath="/api/teacher/experiment/export.csv" data-name="experiment">Тесты и анкеты CSV</button></div></div>
      <div class="nq-scroll"><table class="tbl"><thead><tr><th>Группа</th><th class="right">Участников</th><th class="right nq-hide-sm">Страты н/с/в</th>
        <th class="right">Входной</th><th class="right">Итоговый</th><th class="right">Прирост</th><th class="right nq-hide-sm">IMI интерес</th><th class="right nq-hide-sm">SUS</th></tr></thead>
      <tbody>${Object.entries(d.by_condition).map(([k, c]) => `<tr><td>${condChip(k)}</td>
        <td class="right num">${c.n}</td><td class="right num nq-hide-sm">${c.strata.join(" / ")}</td>
        <td class="right num">${pc(c.pre_mean)}</td><td class="right num">${pc(c.post_mean)} <span class="nq-sub">${c.post_done}/${c.n}</span></td>
        <td class="right num">${c.gain_mean == null ? "—" : (c.gain_mean > 0 ? "+" : "") + Math.round(c.gain_mean * 100) + " п.п."}</td>
        <td class="right num nq-hide-sm">${f(c.imi_interest)}</td><td class="right num nq-hide-sm">${f(c.sus, 1)}</td></tr>`).join("")}</tbody></table></div>
      <div class="nq-sub" style="padding:10px 18px">Группа назначается после входного теста методом минимизации внутри страты (нижняя, средняя, верхняя треть по тесту). Итоговый этап открывает итоговый тест и анкеты IMI и SUS.</div></div>`;
    const ph = document.getElementById("st-phase");
    ph.onchange = async () => {
      ph.disabled = true;
      try { await api("/api/teacher/experiment/phase", { method: "PUT", data: { post_open: ph.checked } }); ph.parentElement.querySelector("b").textContent = `Итоговый этап ${ph.checked ? "открыт" : "закрыт"}`; }
      catch (e) { ph.checked = !ph.checked; }
      ph.disabled = false;
    };
    box.querySelector("[data-csvpath]").onclick = (e) => downloadCsv(e.currentTarget);
  }
  async function downloadCsv(b) {
    b.disabled = true;
    try {
      const headers = {};
      if (AUTH.on) headers.Authorization = "Bearer " + await freshToken();
      if (S.token) headers["X-Teacher-Token"] = S.token;
      const r = await fetch(b.dataset.csvpath, { headers });
      if (!r.ok) throw new Error("ошибка " + r.status);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await r.blob()); a.download = `${b.dataset.name}.csv`; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) { b.insertAdjacentHTML("afterend", `<span class="toast error" role="alert">CSV: ${esc(e.message)}</span>`); }
    finally { b.disabled = false; }
  }

  // ---------- три кабинета: у каждой роли своё меню и свои экраны ----------
  const NI = {
    home: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
    enroll: '<path d="M12 3l9 4.5-9 4.5-9-4.5z"/><path d="M6 9.5V15c0 1.5 2.7 3 6 3s6-1.5 6-3V9.5"/><path d="M21 7.5V13"/>',
    plan: '<rect x="3" y="4" width="7" height="16" rx="2"/><rect x="14" y="4" width="7" height="10" rx="2"/><path d="M14 18h7"/>',
    programs: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
    tasks: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 9h8M8 13h8M8 17h5"/>',
    learn: '<path d="M3 5.5C5.5 4 8.5 4 12 6c3.5-2 6.5-2 9-.5V19c-2.5-1.5-5.5-1.5-9 .5-3.5-2-6.5-2-9-.5z"/><path d="M12 6v13.5"/>',
    leaderboard: '<path d="M8 21V11M12 21V5M16 21v-7"/><path d="M4 21h16"/>',
    analytics: '<path d="M4 19V5"/><path d="M4 19h16"/><path d="M8 15l3-4 3 2 5-6"/>',
    cabinet: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
    group: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18.5 15c1.6.7 2.6 2.4 3 5"/>',
    admin: '<path d="M4 5h11a3 3 0 0 1 3 3v12H7a3 3 0 0 1-3-3z"/><path d="M18 8h2v12M8 9h6M8 13h6"/>',
    import: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
    groups: '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="11" r="2.5"/><path d="M5.5 17c.7-1.8 2-2.7 3.5-2.7s2.8.9 3.5 2.7M14 10h4M14 14h4"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><path d="M17 8v6M14 11h6"/>',
    catalog: '<path d="M4 4h6v16H4zM10 4h4v16h-4z"/><path d="M14.5 5l4-1 2.5 15.5-4 1z"/>',
    semesters: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4M8 14h3M8 17h6"/>',
  };

  // ---------- классификация предметов: направления, уровни, программы, пререквизиты ----------
  let CLS = null;
  async function loadClassifier(force) { if (!CLS || force) CLS = await api("/api/classifier"); return CLS; }
  const LV_N = { beginner: 1, intermediate: 2, advanced: 3 };
  const LV_T = { beginner: "Начальный", intermediate: "Средний", advanced: "Продвинутый" };
  const COMP = { ok: "ОК", vk: "ВК", kv: "КВ" };
  const COMP_T = { ok: "Обязательный компонент", vk: "Вузовский компонент", kv: "Компонент по выбору" };
  const CYC = { ood: "ООД", bd: "БД", pd: "ПД" };
  const CYC_T = { ood: "Общеобразовательные", bd: "Базовые", pd: "Профилирующие" };
  const DEG_T = { bachelor: "Бакалавриат", master: "Магистратура", doctor: "Докторантура" };
  const PKIND = { required: ["Обязательный", "k-req"], elective: ["По выбору", "k-el"], outside: ["Свободный выбор", "k-out"], plan: ["План", "k-plan"] };
  const STATE_CHIP = { proposed: ["На согласовании", "chip-amber"], approved: ["Утверждено", "chip-green"], rejected: ["Отклонено", "chip-red-soft"] };
  const levelChip = (code) => code ? `<span class="nq-level l${LV_N[code]}" title="Уровень: ${LV_T[code]}"><i></i><i></i><i></i>${LV_T[code]}</span>` : "";
  const catChip = (cat) => cat ? `<span class="nq-cat cc-${esc(cat.color || "violet")}"><span aria-hidden="true">${esc(cat.icon || "")}</span>${esc(cat.name)}</span>` : "";
  const catCover = (c, i) => c.category ? "cc-" + c.category.color : coverClass(c, i);
  const catIcon = (c) => c.category && c.category.icon ? `<span class="nq-emoji">${esc(c.category.icon)}</span>` : courseIcon(c);
  // «Обязательный» и «По выбору» — только для предметов текущего семестра студента; остальные предметы программы
  // помечаются нейтрально «План · N сем.», чтобы каталог не выглядел сплошь обязательным
  const kindBadge = (c) => {
    const pl = c.placement;
    const k = pl && !c.this_term ? "plan" : c.kind;
    if (!PKIND[k]) return "";
    const tip = pl ? COMP_T[pl.component] + ", " + CYC_T[pl.cycle].toLowerCase() + " дисциплины, " + pl.term + "-й семестр плана"
      : "Предмет не входит в вашу программу: можно взять как свободный выбор";
    const txt = !pl ? PKIND[k][0] : k === "plan" ? `План · ${pl.term} сем. · ${COMP[pl.component]}` : `${PKIND[k][0]} · ${COMP[pl.component]}`;
    return `<span class="nq-kind ${PKIND[k][1]}" title="${esc(tip)}">${txt}</span>`;
  };
  const skillTags = (sk, max) => (sk || []).length ? `<div class="nq-skills">${sk.slice(0, max || 4).map((s) => `<span>${esc(s.name)}</span>`).join("")}${sk.length > (max || 4) ? `<span class="more">+${sk.length - (max || 4)}</span>` : ""}</div>` : "";
  function prereqLine(c) {
    if (!(c.prereqs || []).length) return "";
    return `<div class="nq-prereq"><span class="nq-pr-l">Пререквизиты</span>${c.prereqs.map((q) => {
      const st = q.passed === undefined ? (q.strict ? "lock" : "") : q.passed ? "ok" : q.strict ? "lock" : "warn";
      const tip = (q.strict ? "Строгий: без него не записаться" : "Рекомендуется пройти раньше") + (q.share != null ? ` · решено ${Math.round(q.share * 100)} %` : "");
      return `<span class="nq-pr ${st}" title="${esc(tip)}">${st === "ok" ? ICON.check : st === "lock" ? "🔒" : st === "warn" ? "!" : "·"} ${esc(q.title)}</span>`;
    }).join("")}</div>`;
  }
  const selHtml = (name, items, cur, empty) => `<select class="select" name="${name}">${empty != null ? `<option value="">${esc(empty)}</option>` : ""}${items.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(cur ?? "") ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  const errToast = (el, e) => { if (el) el.innerHTML = `<div class="toast error" role="alert" style="margin-top:10px">${esc(e.message || e)}</div>`; };
  const okToast = (el, t) => { if (el) el.innerHTML = `<div class="toast success nq-pop" role="status" style="margin-top:10px">${esc(t)}</div>`; };

  // фильтры каталога (студент: «Семестр»)
  function catalogFilters(F, rows) {
    const cats = [...new Map(rows.filter((r) => r.category).map((r) => [r.category.id, r.category])).values()];
    const has = (k) => rows.some((r) => r.kind === k);
    return `<div class="nq-filters" id="en-filters">
      <label class="nq-search">${ICON.search}<input class="input" type="search" id="f-q" placeholder="Название, навык, преподаватель" value="${esc(F.q)}" aria-label="Поиск по каталогу"></label>
      ${has("required") || has("elective") ? `<div class="filter-pills" role="group" aria-label="Тип предмета">${[["", "Все"], ["required", "Обязательные"], ["elective", "По выбору"], ["outside", "Свободный выбор"]]
        .filter(([k]) => !k || has(k)).map(([k, t]) => `<button type="button" class="filter-pill${F.k === k ? " active" : ""}" data-fk="${k}">${t}</button>`).join("")}</div>` : ""}
      <select class="select" id="f-lvl" aria-label="Уровень">${[["", "Любой уровень"], ...Object.entries(LV_T)].map(([k, t]) => `<option value="${k}"${F.lvl === k ? " selected" : ""}>${t}</option>`).join("")}</select>
      <select class="select" id="f-sort" aria-label="Сортировка">${[["plan", "Сначала мой семестр"], ["title", "По названию"], ["credits", "Меньше кредитов"], ["popular", "Популярные"]].map(([k, t]) => `<option value="${k}"${F.sort === k ? " selected" : ""}>${t}</option>`).join("")}</select>
      ${cats.length ? `<div class="nq-cat-row" role="group" aria-label="Направление"><button type="button" class="nq-cat-f${F.cat ? "" : " active"}" data-fc="">Все направления</button>${cats.map((c) => `<button type="button" class="nq-cat-f cc-${esc(c.color)}${F.cat === c.id ? " active" : ""}" data-fc="${esc(c.id)}"><span aria-hidden="true">${esc(c.icon)}</span>${esc(c.name)}</button>`).join("")}</div>` : ""}
    </div>`;
  }
  function applyFilters(F, rows) {
    const q = F.q.trim().toLowerCase();
    let out = rows.filter((c) => (!F.k || c.kind === F.k) && (!F.cat || (c.category && c.category.id === F.cat)) && (!F.lvl || c.level === F.lvl)
      && (!q || [c.title, c.description, c.teacher, ...(c.skills || []).map((s) => s.name), c.category && c.category.name].join(" ").toLowerCase().includes(q)));
    const rank = (c) => (c.is_enrolled ? 0 : 10) + (c.this_term ? (c.kind === "required" ? 0 : 1) : c.kind === "required" ? 2 : c.kind === "elective" ? 3 : 4);
    const by = { plan: (a, b) => rank(a) - rank(b) || a.title.localeCompare(b.title, "ru"), title: (a, b) => a.title.localeCompare(b.title, "ru"),
      credits: (a, b) => a.credits - b.credits || a.title.localeCompare(b.title, "ru"), popular: (a, b) => b.enrolled - a.enrolled };
    return out.sort(by[F.sort] || by.plan);
  }
  function programBanner(e, ph) {
    if (!e.program) return "";
    const miss = e.courses.filter((c) => c.kind === "required" && c.this_term && !c.is_enrolled && !c.past_term);
    const b = e.budget;
    return `<section class="card nq-prog-banner"><div class="nq-prog-ic" aria-hidden="true">🎓</div>
      <div class="nq-prog-txt"><div class="nq-eyebrow">${esc(DEG_T[e.program.degree] || "Программа")} · ${esc(e.program.code)}</div>
        <b>${esc(e.program.name)}</b><span class="nq-sub">${e.term_no ? `${e.term_no}-й семестр обучения. ` : ""}Норма семестра ${b ? b.norm : 30} кредитов: сначала обязательные, остальное выбираете сами.</span>
        ${b ? `<div class="nq-budget" aria-label="Кредиты семестра">
          <span class="nq-budget-bar" aria-hidden="true"><i class="req" style="flex:${b.required}"></i><i class="el" style="flex:${Math.min(b.elective_used, b.elective_budget)}"></i><i class="free" style="flex:${b.elective_left}"></i></span>
          <span class="nq-budget-l"><b class="req">Обязательные ${b.required} кр.</b> · ${b.required_count} ${plural(b.required_count, "предмет", "предмета", "предметов")}</span>
          <span class="nq-budget-l"><b class="el">По выбору ${b.elective_used} из ${b.elective_budget} кр.</b>${b.elective_left ? ` · осталось выбрать ${b.elective_left}` : " · выбор сделан"}${b.elective_options ? ` · вариантов ${b.elective_options}` : ""}</span></div>` : ""}</div>
      <div class="nq-prog-act">${miss.length && ph.can_add ? `<button class="btn btn-primary btn-sm" type="button" id="en-req">${ICON.plus} Обязательные · ${miss.length}</button>` : ""}
        <a class="btn btn-secondary btn-sm" href="#/plan" style="text-decoration:none">Учебный план</a></div></section>`;
  }

  // ---------- студент: учебный план ----------
  const PLAN_ST = { done: ["Пройден", "ok"], enrolled: ["Изучаю", "now"], past: ["Взят ранее", "past"], planned: ["Впереди", "todo"] };
  function planTerms(terms, opts) {
    return `<div class="nq-plan-grid">${terms.map((t) => `<section class="card nq-plan-term${t.current ? " current" : ""}${t.past ? " past" : ""}">
      <div class="nq-plan-th"><b>${t.term ? `${t.term} семестр` : "Без семестра"}</b>${t.current ? '<span class="chip chip-blue">сейчас</span>' : t.past ? '<span class="chip chip-gray">прошёл</span>' : ""}
        <span class="nq-sub num">${t.elective_needed != null ? `${t.credits} обяз. + ${opts.student && (t.current || t.past) ? `${t.elective_taken} из ` : ""}${t.elective_needed} по выбору = ${t.norm} кр.`
          : `${t.credits} кр. обяз.${t.elective_credits ? ` + ${t.elective_credits} по выбору` : ""}`}</span></div>
      <div class="nq-plan-items">${t.items.map((i) => {
        const st = opts.student ? (t.past && i.status === "planned" ? (i.component === "kv" ? ["Не выбран", "todo"] : ["Не взят", "miss"]) : PLAN_ST[i.status]) : null;
        return `<div class="nq-plan-item c-${esc(i.component)}${st ? " s-" + st[1] : ""}">
          <span class="nq-plan-comp" title="${esc(COMP_T[i.component] || "")}">${COMP[i.component] || ""}</span>
          <span class="nq-plan-body"><span class="nq-title">${esc(i.title)}</span>
            <span class="nq-sub">${CYC[i.cycle] || ""} · ${i.credits} кр.${i.category ? " · " + esc(i.category.name) : ""}${opts.student && i.blocked_by && i.blocked_by.length && i.status === "planned" ? " · 🔒 " + esc(i.blocked_by.join(", ")) : ""}</span>
            ${opts.student && i.status !== "planned" ? `<span class="nq-bar wide sm"><span style="width:${Math.round(i.share * 100)}%"></span></span>` : ""}</span>
          ${st ? `<span class="nq-plan-st">${i.status === "done" ? ICON.check : ""}${st[0]}</span>` : ""}
          ${opts.remove ? `<button class="btn btn-ghost btn-sm" type="button" data-unlink="${esc(i.id || i.course)}" title="Убрать из программы" aria-label="Убрать ${esc(i.title)} из программы">${ICON.x}</button>` : ""}
        </div>`; }).join("")}</div></section>`).join("")}</div>`;
  }
  const planLegend = `<div class="nq-plan-legend"><span class="c-ok">ОК · обязательный</span><span class="c-vk">ВК · вузовский</span><span class="c-kv">КВ · по выбору</span>
    <span class="muted">ООД / БД / ПД: общеобразовательные, базовые, профилирующие дисциплины</span></div>`;
  async function viewPlan(params, rid) {
    $view.innerHTML = loading("учебный план");
    let p;
    try { p = await api(`/api/study-plan?user=${enc(S.user)}`); } catch (e) { if (rid === S.renderId) errorBlock($view, "учебный план", e, () => viewPlan(params, rid)); return; }
    if (rid !== S.renderId) return;
    if (!p.program) {
      $view.innerHTML = emptyArt("Учебного плана пока нет", "Он появится, когда администратор привяжет вашу группу к образовательной программе. А пока предметы можно выбирать в разделе «Семестр».",
        '<a class="btn btn-primary btn-sm" href="#/enroll" style="text-decoration:none">Перейти к записи</a>');
      return;
    }
    const T = p.totals, k = T.plan ? (T.done / T.plan) : 0;
    const r = 34, cf = 2 * Math.PI * r;
    $view.innerHTML = `<section class="card nq-hero nq-plan-hero">${HERO_ART}
        <div class="nq-eyebrow">${esc(DEG_T[p.program.degree] || "")} · ${esc(p.program.code)}${p.group ? " · группа " + esc(p.group.name) : ""}</div>
        <h2 class="nq-hero-t">${esc(p.program.name)}</h2>
        <div class="nq-sub" style="max-width:560px">${esc(p.program.description || "")}</div>
        <div class="nq-plan-stats">
          <svg class="nq-ring big" viewBox="0 0 84 84" role="img" aria-label="Пройдено ${T.done} из ${T.plan} кредитов плана"><circle cx="42" cy="42" r="${r}" class="bg"/><circle cx="42" cy="42" r="${r}" class="fg" stroke-dasharray="${(cf * k).toFixed(1)} ${cf.toFixed(1)}"/><text x="42" y="47" text-anchor="middle">${Math.round(k * 100)}%</text></svg>
          <dl><dt>Пройдено</dt><dd class="num">${T.done} кр.</dd><dt>Изучаю сейчас</dt><dd class="num">${T.in_work} кр.</dd>
            <dt>Обязательных в плане</dt><dd class="num">${T.required} кр.</dd><dt>Норма программы</dt><dd class="num">${T.norm || "—"} кр.</dd></dl>
          ${p.term_no ? `<div class="nq-plan-now"><span class="nq-big num">${p.term_no}</span><span>семестр<br>обучения</span></div>` : ""}
        </div></section>
      ${p.warnings.map((w) => `<div class="toast ${w.code === "debt" ? "error" : "warn"} nq-plan-warn" role="status">${esc(w.text)}
        ${w.code === "missing_required" && p.semester.phase.can_add ? '<button class="btn btn-primary btn-sm" type="button" id="pl-req">Записаться на обязательные</button>' : ""}
        ${w.code === "electives" && p.semester.phase.can_add ? '<a class="btn btn-primary btn-sm" href="#/enroll?f=term" style="text-decoration:none">Выбрать предметы</a>' : ""}</div>`).join("")}
      <div id="pl-msg"></div>
      <div class="nq-sec-h"><h2>Предметы по семестрам</h2><a class="btn btn-secondary btn-sm" href="#/enroll" style="text-decoration:none">Выбрать предметы</a></div>
      ${planLegend}
      ${planTerms(p.terms, { student: true })}
      ${p.free.length ? `<div class="nq-sec-h"><h2>Свободный выбор</h2><span class="muted">вне программы</span></div>
        <div class="nq-mine-list">${p.free.map((f) => `<span class="nq-mine-chip">${esc(f.title)}<b>${f.credits}</b></span>`).join("")}</div>` : ""}`;
    const b = document.getElementById("pl-req");
    if (b) b.onclick = async () => {
      b.disabled = true;
      try {
        const r2 = await api(`/api/enrollment/required?user=${enc(S.user)}`, { method: "POST", data: {} });
        S.profile = null; await loadProfile(true);
        if (rid === S.renderId) { await viewPlan(params, rid); okToast(document.getElementById("pl-msg"), r2.added.length ? "Записали: " + r2.added.join(", ") : "Новых записей нет"); }
        if (r2.skipped.length) errToast(document.getElementById("pl-msg"), r2.skipped.map((s) => `${s.title}: ${s.reason}`).join(". "));
      } catch (e) { b.disabled = false; errToast(document.getElementById("pl-msg"), e); }
    };
  }

  // ---------- преподаватель: классификация своего курса ----------
  async function courseClassCard(cid, host) {
    let k, d;
    try { [k, d] = await Promise.all([loadClassifier(true), api(`/api/teacher/courses/${enc(cid)}/classification`)]); }
    catch (e) { host.innerHTML = `<div class="card-h">Классификация</div><div class="nq-sub">${esc(e.message)}</div>`; return; }
    let pre = d.prereqs.map((q) => ({ ...q }));
    const skillSet = new Set(d.skills);
    const progOpts = k.programs.map((p) => [p.id, `${p.code} · ${p.name}`]);
    const paintPre = () => {
      const opts = d.candidates.map((c) => [c.id, c.title]);
      document.getElementById("cl-pre").innerHTML = pre.length ? pre.map((q, i) => `<div class="nq-pre-row">
          ${selHtml("pre" + i, opts, q.course)}
          <label class="nq-check"><input type="checkbox" data-strict="${i}"${q.strict ? " checked" : ""}> строгий</label>
          <button class="btn btn-ghost btn-sm" type="button" data-prerm="${i}" aria-label="Убрать пререквизит">${ICON.x}</button></div>`).join("")
        : '<div class="nq-sub">Пререквизитов нет: курс можно брать без подготовки.</div>';
      host.querySelectorAll("#cl-pre select").forEach((s, i) => s.onchange = () => { pre[i].course = s.value; });
      host.querySelectorAll("[data-strict]").forEach((c) => c.onchange = () => { pre[+c.dataset.strict].strict = c.checked; });
      host.querySelectorAll("[data-prerm]").forEach((b) => b.onclick = () => { pre.splice(+b.dataset.prerm, 1); paintPre(); });
    };
    host.innerHTML = `<div class="card-h">Классификация</div>
      <form class="nq-stack" id="cl-form">
        <label class="nq-field"><span>Направление</span>${selHtml("category", k.categories.map((c) => [c.id, `${c.icon} ${c.name}`]), d.category, "Не выбрано")}</label>
        <div class="nq-field"><span>Уровень</span><div class="nq-seg" role="radiogroup" aria-label="Уровень">${k.levels.map((l) => `<label title="${esc(l.hint)}"><input type="radio" name="level" value="${l.code}"${d.level === l.code ? " checked" : ""}><span>${levelChip(l.code)}</span></label>`).join("")}</div></div>
        <div class="nq-field"><span>Навыки <small class="muted">что студент научится делать</small></span><div class="nq-skill-pick">${k.skills.map((s) => `<button type="button" class="nq-skill-t${skillSet.has(s.id) ? " on" : ""}" data-sk="${esc(s.id)}" aria-pressed="${skillSet.has(s.id)}">${esc(s.name)}</button>`).join("")}</div></div>
        <div class="nq-field"><span>Пререквизиты <small class="muted">строгий: без него студент не запишется</small></span><div id="cl-pre"></div>
          <button class="btn btn-ghost btn-sm" type="button" id="cl-pre-add" style="align-self:flex-start">${ICON.plus} Добавить пререквизит</button></div>
        <div class="nq-actions"><button class="btn btn-secondary btn-sm" type="submit">Сохранить классификацию</button></div>
        <div id="cl-msg"></div>
      </form>
      <div class="nq-divider"></div>
      <div class="nq-field"><span>Образовательные программы</span>
        ${d.programs.length ? `<div class="nq-stack" style="gap:8px">${d.programs.map((x) => `<div class="nq-link-row"><div><b>${esc(x.program_code || "")}</b> <span class="muted">${esc(x.program_name || "")}</span>
            <div class="nq-sub">${COMP[x.component]} · ${CYC[x.cycle]} · ${x.term} семестр</div>${x.state === "rejected" && x.note ? `<div class="nq-note">💬 ${esc(x.note)}</div>` : ""}</div>
            <span class="chip ${STATE_CHIP[x.state][1]}">${STATE_CHIP[x.state][0]}</span>
            ${x.state !== "approved" || S.role === "admin" || (S.profile && S.profile.role === "admin") ? `<button class="btn btn-ghost btn-sm" type="button" data-wd="${esc(x.program)}" aria-label="Отозвать">${ICON.x}</button>` : ""}</div>`).join("")}</div>`
          : '<div class="nq-sub">Курс пока не входит ни в одну программу. Предложите включение: администратор проверит и утвердит.</div>'}
      </div>
      ${progOpts.length ? `<form class="nq-form nq-propose" id="cl-prop">
        <label class="nq-field full"><span>Программа</span>${selHtml("program", progOpts, "")}</label>
        <label class="nq-field"><span>Компонент</span>${selHtml("component", k.components.map((c) => [c.code, `${c.short} · ${c.name}`]), "kv")}</label>
        <label class="nq-field"><span>Цикл</span>${selHtml("cycle", k.cycles.map((c) => [c.code, `${c.short} · ${c.name}`]), "bd")}</label>
        <label class="nq-field"><span>Семестр по плану</span><input class="input" type="number" name="term" min="1" max="12" value="1" required></label>
        <div class="nq-actions full"><button class="btn btn-primary btn-sm" type="submit">Предложить включение</button></div>
        <div id="cl-prop-msg" class="full"></div></form>` : '<div class="nq-sub">Образовательных программ ещё нет: их заводит администратор.</div>'}`;
    paintPre();
    host.querySelectorAll("[data-sk]").forEach((b) => b.onclick = () => {
      const on = !skillSet.has(b.dataset.sk);
      if (on) skillSet.add(b.dataset.sk); else skillSet.delete(b.dataset.sk);
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
    });
    document.getElementById("cl-pre-add").onclick = () => {
      const free = d.candidates.find((c) => !pre.some((q) => q.course === c.id));
      if (free) { pre.push({ course: free.id, strict: false }); paintPre(); }
    };
    const f = document.getElementById("cl-form");
    f.onsubmit = async (e) => {
      e.preventDefault();
      const lv = f.querySelector("input[name=level]:checked");
      try {
        await api(`/api/teacher/courses/${enc(cid)}/classification`, { method: "PUT", data: { category: f.category.value || null, level: lv ? lv.value : null, skills: [...skillSet], prereqs: pre } });
        okToast(document.getElementById("cl-msg"), "Классификация сохранена: студенты увидят её в каталоге");
      } catch (err) { errToast(document.getElementById("cl-msg"), err); }
    };
    const pf = document.getElementById("cl-prop");
    if (pf) pf.onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api(`/api/teacher/courses/${enc(cid)}/programs`, { program: pf.program.value, component: pf.component.value, cycle: pf.cycle.value, term: +pf.term.value });
        await courseClassCard(cid, host);
        okToast(document.getElementById("cl-prop-msg") || document.getElementById("cl-msg"), "Предложение отправлено администратору");
      } catch (err) { errToast(document.getElementById("cl-prop-msg"), err); }
    };
    host.querySelectorAll("[data-wd]").forEach((b) => b.onclick = async () => {
      b.disabled = true;
      try { await api(`/api/teacher/courses/${enc(cid)}/programs/${enc(b.dataset.wd)}`, { method: "DELETE" }); await courseClassCard(cid, host); }
      catch (err) { b.disabled = false; errToast(document.getElementById("cl-msg"), err); }
    });
  }

  // ---------- администратор: программы, согласование, направления и навыки ----------
  async function viewPrograms(id, params, rid) {
    if (id === "new") return programForm(null);
    $view.innerHTML = loading("программы");
    let list, q, k;
    try { [list, q, k] = await Promise.all([api("/api/campus/programs"), api("/api/campus/program-courses"), loadClassifier(true)]); }
    catch (e) { if (rid === S.renderId) errorBlock($view, "программы", e, () => viewPrograms(id, params, rid)); return; }
    if (rid !== S.renderId) return;
    if (id) return programDetail(decodeURIComponent(id), params, rid);
    $view.innerHTML = `${q.length ? `<section class="card nq-queue"><div class="card-h">На согласовании <span class="chip chip-amber">${q.length}</span></div>
        <div class="nq-sub" style="margin:-4px 0 10px">Преподаватели предлагают включить свои курсы в программы. Проверьте компонент, цикл и семестр.</div>
        ${q.map((x) => `<div class="nq-q-row" data-q="${esc(x.program)}|${esc(x.course)}">
          <div class="nq-q-main"><b>${esc(x.title)}</b> ${catChip(x.category)} ${levelChip(x.level)}
            <div class="nq-sub">в программу <b>${esc(x.program_code)}</b> ${esc(x.program_name)} · предложил ${esc(x.proposed_by_name || "—")} · ${x.credits} кр.${x.status !== "published" ? " · курс ещё черновик" : ""}</div>
            ${prereqLine(x)}</div>
          <div class="nq-q-edit">${selHtml("component", Object.entries(COMP), x.component)}${selHtml("cycle", Object.entries(CYC), x.cycle)}
            <label class="nq-term">сем. <input class="input" type="number" name="term" min="1" max="12" value="${x.term}"></label></div>
          <div class="nq-q-act"><button class="btn btn-primary btn-sm" type="button" data-ok>${ICON.check} Утвердить</button>
            <button class="btn btn-ghost btn-sm" type="button" data-no>Отклонить</button></div>
          <div class="nq-q-note" hidden><input class="input" name="note" maxlength="500" placeholder="Почему отклонено: преподаватель увидит комментарий"><button class="btn btn-danger btn-sm" type="button" data-no2>Отклонить</button></div>
          <div class="nq-q-msg"></div></div>`).join("")}</section>` : ""}
      <div class="nq-sec-h"><h2>Образовательные программы</h2><a class="btn btn-primary btn-sm" href="#/programs/new" style="text-decoration:none">${ICON.plus} Новая программа</a></div>
      ${list.length ? `<div class="nq-course-grid wide">${list.map((p) => `<a class="card nq-prog-card" href="#/programs/${enc(p.id)}">
          <div class="nq-prog-top"><span class="nq-prog-code num">${esc(p.code)}</span><span class="chip chip-gray">${esc(DEG_T[p.degree] || p.degree)}</span>${p.pending ? `<span class="chip chip-amber">${p.pending} на согл.</span>` : ""}</div>
          <b class="nq-prog-name">${esc(p.name)}</b>
          <div class="nq-credit-bar" role="progressbar" aria-label="Кредиты в плане" aria-valuemin="0" aria-valuemax="${p.total_credits}" aria-valuenow="${p.plan_credits}"><span style="width:${Math.min(100, p.plan_credits / Math.max(1, p.total_credits) * 100)}%"></span></div>
          <dl class="nq-facts" style="margin:0"><dt>Предметов</dt><dd>${p.courses}</dd><dt>Кредитов в плане</dt><dd>${p.plan_credits} из ${p.total_credits}</dd>
            <dt>Семестров</dt><dd>${p.terms}</dd><dt>Группы</dt><dd>${esc(p.groups.join(", ") || "—")}</dd></dl></a>`).join("")}</div>`
        : emptyArt("Программ пока нет", "Создайте образовательную программу и привяжите к ней группы", '<a class="btn btn-primary btn-sm" href="#/programs/new" style="text-decoration:none">Создать программу</a>')}
      <div class="nq-sec-h"><h2>Направления и навыки</h2></div>
      <div class="nq-an-grid">
        <section class="card"><div class="card-h">Направления <span class="muted" style="text-transform:none;letter-spacing:0">${k.categories.length}</span></div>
          <div class="nq-cat-row">${k.categories.map((c) => `<span class="nq-cat-f cc-${esc(c.color)} static"><span aria-hidden="true">${esc(c.icon)}</span>${esc(c.name)}<button type="button" data-delcat="${esc(c.id)}" aria-label="Удалить направление ${esc(c.name)}">${ICON.x}</button></span>`).join("")}</div>
          <form class="nq-inline-form" id="cat-form"><input class="input" name="icon" value="📘" maxlength="8" aria-label="Значок" style="width:64px;text-align:center">
            <input class="input" name="name" required minlength="2" maxlength="60" placeholder="Новое направление">
            ${selHtml("color", k.colors.map((c) => [c, { violet: "Фиолетовый", blue: "Синий", teal: "Бирюзовый", green: "Зелёный", amber: "Янтарный", orange: "Оранжевый", pink: "Розовый", red: "Красный" }[c] || c]), "violet")}
            <button class="btn btn-secondary btn-sm" type="submit">${ICON.plus} Добавить</button></form><div id="cat-msg"></div></section>
        <section class="card"><div class="card-h">Навыки <span class="muted" style="text-transform:none;letter-spacing:0">${k.skills.length}</span></div>
          <div class="nq-skills big">${k.skills.map((s) => `<span>${esc(s.name)}<button type="button" data-delsk="${esc(s.id)}" aria-label="Удалить навык ${esc(s.name)}">${ICON.x}</button></span>`).join("")}</div>
          <form class="nq-inline-form" id="sk-form"><input class="input" name="name" required minlength="2" maxlength="60" placeholder="Например: Docker"><button class="btn btn-secondary btn-sm" type="submit">${ICON.plus} Добавить</button></form><div id="sk-msg"></div></section>
      </div>`;
    const again = () => viewPrograms(id, params, rid);
    $view.querySelectorAll(".nq-q-row").forEach((row) => {
      const [pid, cid] = row.dataset.q.split("|");
      const decide = async (state, note) => {
        const v = (n) => row.querySelector(`[name=${n}]`).value;
        try { await api(`/api/campus/program-courses/${enc(pid)}/${enc(cid)}`, { method: "PUT", data: { state, note: note || "", component: v("component"), cycle: v("cycle"), term: +v("term") } }); again(); }
        catch (e) { errToast(row.querySelector(".nq-q-msg"), e); }
      };
      row.querySelector("[data-ok]").onclick = () => decide("approved");
      row.querySelector("[data-no]").onclick = () => { row.querySelector(".nq-q-note").hidden = false; row.querySelector("[name=note]").focus(); };
      row.querySelector("[data-no2]").onclick = () => decide("rejected", row.querySelector("[name=note]").value);
    });
    const cf = document.getElementById("cat-form");
    cf.onsubmit = async (e) => { e.preventDefault(); try { await api("/api/campus/categories", { name: cf.name.value, icon: cf.icon.value || "📘", color: cf.color.value }); again(); } catch (err) { errToast(document.getElementById("cat-msg"), err); } };
    const sf = document.getElementById("sk-form");
    sf.onsubmit = async (e) => { e.preventDefault(); try { await api("/api/campus/skills", { name: sf.name.value }); again(); } catch (err) { errToast(document.getElementById("sk-msg"), err); } };
    $view.querySelectorAll("[data-delcat]").forEach((b) => b.onclick = async () => { try { await api(`/api/campus/categories/${enc(b.dataset.delcat)}`, { method: "DELETE" }); again(); } catch (err) { errToast(document.getElementById("cat-msg"), err); } });
    $view.querySelectorAll("[data-delsk]").forEach((b) => b.onclick = async () => { try { await api(`/api/campus/skills/${enc(b.dataset.delsk)}`, { method: "DELETE" }); again(); } catch (err) { errToast(document.getElementById("sk-msg"), err); } });
  }
  async function programDetail(pid, params, rid) {
    let p;
    try { p = await api(`/api/campus/programs/${enc(pid)}`); } catch (e) { if (rid === S.renderId) errorBlock($view, "программу", e, () => programDetail(pid, params, rid)); return; }
    if (rid !== S.renderId) return;
    if (params.get("edit")) return programForm(p);
    const approved = p.items.filter((i) => i.state === "approved");
    const terms = [];
    for (let t = 1; t <= p.terms; t++) {
      const items = approved.filter((i) => i.term === t).map((i) => ({ ...i, id: i.course })).sort((a, b) => "ok vk kv".indexOf(a.component) - "ok vk kv".indexOf(b.component) || a.title.localeCompare(b.title, "ru"));
      const req = items.filter((i) => i.component !== "kv");
      terms.push({ term: t, items, credits: req.reduce((s, i) => s + i.credits, 0), elective_credits: items.filter((i) => i.component === "kv").reduce((s, i) => s + i.credits, 0) });
    }
    const other = p.items.filter((i) => i.state !== "approved");
    $view.innerHTML = `${backLink("#/programs", "К программам")}
      <div class="nq-task-h"><h2>${esc(p.code)} · ${esc(p.name)}</h2><span class="chip chip-gray">${esc(DEG_T[p.degree] || "")}</span>
        <a class="btn btn-secondary btn-sm" href="#/programs/${enc(p.id)}?edit=1" style="text-decoration:none;margin-left:auto">Изменить</a></div>
      <div class="nq-sub" style="max-width:720px">${esc(p.description || "")}</div>
      <div class="nq-kpis" style="margin-top:14px">
        ${kpi("Предметов", n(p.courses), `${p.pending} на согласовании`, ICON.book, "")}
        ${kpi("Кредитов в плане", `${p.plan_credits}`, `норма программы ${p.total_credits}`, ICON.enroll, "warm")}
        ${kpi("Обязательных", `${p.required_credits}`, "ОК и ВК", ICON.check, "green")}
        ${kpi("Группы", n(p.groups.length), esc(p.groups.join(", ") || "не привязаны"), ICON.users, "sky")}
      </div>
      <div class="nq-sec-h"><h2>Учебный план</h2><span class="muted">курс добавляет преподаватель на странице курса, а вы утверждаете</span></div>
      ${planLegend}${(terms.some((t) => t.items.length) ? planTerms(terms.filter((t) => t.items.length), { remove: true }) : emptyArt("План пуст", "Преподаватели предлагают курсы на странице курса, а утверждённые появятся здесь"))}
      ${other.length ? `<div class="nq-sec-h"><h2>Не утверждено</h2></div><div class="card card-table"><table class="tbl"><tbody>${other.map((i) => `<tr><td>${esc(i.title)}</td><td>${COMP[i.component]} · ${CYC[i.cycle]} · ${i.term} сем.</td>
        <td><span class="chip ${STATE_CHIP[i.state][1]}">${STATE_CHIP[i.state][0]}</span></td><td class="muted">${esc(i.note || "")}</td></tr>`).join("")}</tbody></table></div>` : ""}
      <div id="pd-msg"></div>`;
    $view.querySelectorAll("[data-unlink]").forEach((b) => b.onclick = async () => {
      if (b.dataset.sure !== "1") { b.dataset.sure = "1"; b.classList.add("btn-danger"); b.title = "Нажмите ещё раз, чтобы убрать"; return; }
      try { await api(`/api/campus/program-courses/${enc(p.id)}/${enc(b.dataset.unlink)}`, { method: "DELETE" }); programDetail(pid, params, rid); }
      catch (e) { errToast(document.getElementById("pd-msg"), e); }
    });
  }
  function programForm(p) {
    const v = (key, d) => esc(p ? p[key] ?? d : d);
    $view.innerHTML = `${backLink(p ? `#/programs/${enc(p.id)}` : "#/programs", p ? "К программе" : "К программам")}
      <div class="card" style="margin-top:8px;max-width:820px"><div class="card-h">${p ? "Изменить программу" : "Новая образовательная программа"}</div>
      <form class="nq-form" id="p-form">
        <label class="nq-field"><span>Шифр</span><input class="input" name="code" required maxlength="20" value="${v("code", "")}" placeholder="6B06102"${p ? " readonly" : ""}><span class="hint">Как в реестре образовательных программ</span></label>
        <label class="nq-field"><span>Уровень</span>${selHtml("degree", Object.entries(DEG_T), p ? p.degree : "bachelor")}</label>
        <label class="nq-field full"><span>Название</span><input class="input" name="name" required maxlength="120" value="${v("name", "")}" placeholder="Информационные системы"></label>
        <label class="nq-field full"><span>Описание</span><textarea class="textarea" name="description" rows="3" maxlength="1000">${v("description", "")}</textarea></label>
        <label class="nq-field"><span>Кредитов за всё обучение</span><input class="input" type="number" name="total_credits" min="1" max="400" value="${v("total_credits", 240)}"><span class="hint">Бакалавриат 240, магистратура 120 (ECTS)</span></label>
        <label class="nq-field"><span>Семестров</span><input class="input" type="number" name="terms" min="1" max="12" value="${v("terms", 8)}"></label>
        <div class="nq-actions full"><button class="btn btn-primary" type="submit">${p ? "Сохранить" : "Создать программу"}</button>
          ${p ? '<span class="spacer"></span><button class="btn btn-danger btn-sm" type="button" id="p-del">Удалить программу</button>' : ""}</div>
        <div id="p-msg" class="full"></div></form></div>`;
    const f = document.getElementById("p-form");
    f.degree.onchange = () => { const d = { bachelor: [240, 8], master: [120, 4], doctor: [180, 6] }[f.degree.value]; if (d && !p) { f.total_credits.value = d[0]; f.terms.value = d[1]; } };
    f.onsubmit = async (e) => {
      e.preventDefault();
      const data = { code: f.code.value.trim(), name: f.name.value.trim(), degree: f.degree.value, description: f.description.value, total_credits: +f.total_credits.value, terms: +f.terms.value };
      try { const r = p ? await api(`/api/campus/programs/${enc(p.id)}`, { method: "PUT", data }) : await api("/api/campus/programs", data); go(`#/programs/${enc(r.id)}`); }
      catch (err) { errToast(document.getElementById("p-msg"), err); }
    };
    const del = document.getElementById("p-del");
    if (del) del.onclick = async () => {
      if (del.dataset.sure !== "1") { del.dataset.sure = "1"; del.textContent = "Точно удалить? План программы пропадёт"; return; }
      try { await api(`/api/campus/programs/${enc(p.id)}`, { method: "DELETE" }); go("#/programs"); } catch (err) { errToast(document.getElementById("p-msg"), err); }
    };
  }

  const NAVS = {
    student: [["home", "Главная"], ["enroll", "Семестр"], ["plan", "Учебный план"], ["learn", "Учебник"], ["tasks", "Задания"], ["leaderboard", "Рейтинг"],
      ["analytics", "Аналитика"], ["cabinet", "Личный кабинет"]],
    teacher: [["home", "Главная"], ["admin", "Мои курсы"], ["import", "Курс из силлабуса", "#/admin/import"],
      ["group", "Студенты"], ["analytics", "Аналитика", "#/analytics?scope=group"], ["cabinet", "Личный кабинет"]],
    admin: [["home", "Обзор"], ["semesters", "Семестры"], ["programs", "Программы"], ["groups", "Группы"], ["users", "Пользователи"], ["catalog", "Каталог курсов"],
      ["cabinet", "Личный кабинет"]],
  };
  const ROLE_CHIP = { student: "Кабинет студента", teacher: "Кабинет преподавателя", admin: "Администрирование" };
  const roleNow = () => (AUTH.on && S.profile ? S.profile.role : S.role) || "student";
  function paintNav() {
    const role = roleNow();
    document.body.dataset.role = role;
    document.getElementById("brand-role").textContent = ROLE_CHIP[role];
    const items = NAVS[role].filter(([k]) => k !== "leaderboard" || !S.profile || S.profile.gamified);
    const href = (k, h) => h || `#/${k}`;
    document.getElementById("side-nav").innerHTML = items.map(([k, t, h]) => `<a class="nq-nav" href="${href(k, h)}" data-tab="${k}">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${NI[k]}</svg><span>${t}</span></a>`).join("");
    document.getElementById("tabs").innerHTML = items.map(([k, t, h]) => `<a class="hr-tab" href="${href(k, h)}" data-tab="${k}">${t}</a>`).join("");
  }
  const VIEWS = {
    student: ["home", "enroll", "plan", "learn", "tasks", "task", "leaderboard", "analytics", "cabinet", "study"],
    teacher: ["home", "admin", "group", "analytics", "cabinet", "task", "tasks"],
    admin: ["home", "semesters", "programs", "groups", "users", "catalog", "cabinet"],
  };

  // ---------- маршрутизация ----------
  async function route() {
    const rid = ++S.renderId;
    if (AUTH.on && !AUTH.tok) return showLogin(AUTH.error);
    $login.hidden = true; $shell.hidden = false;
    let { view, id, params } = parseHash();
    if (view === "progress") view = "cabinet";   // старые ссылки
    post({ type: "navigate", path: location.hash || "#/home" });
    if (!S.profile) {
      paintNav();
      $view.innerHTML = loading("профиль");
      try { await loadProfile(); } catch (e) {
        if (rid === S.renderId) errorBlock($view, "профиль", e, route);
        return;
      }
      if (rid !== S.renderId) return;
    }
    const role = roleNow();
    if (!VIEWS[role].includes(view || "home") || (view === "leaderboard" && !S.profile.gamified)) view = "home";
    paintNav();
    const tab = view === "task" ? (role === "teacher" ? "admin" : "tasks") : view === "admin" && id === "import" ? "import"
      : view === "tasks" && role === "teacher" ? "admin" : view || "home";
    document.querySelectorAll(".hr-tab, .nq-nav").forEach((a) => {
      const on = a.dataset.tab === tab;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    // одно главное действие на экран: в карточке задачи главная кнопка «Проверить»
    $next.classList.toggle("btn-primary", view !== "task");
    $next.classList.toggle("btn-secondary", view === "task");
    $next.style.display = role === "student" && (view === "tasks" || view === "task") ? "" : "none";   // у .btn свой display
    paintStats(S.profile);
    paintTitle(view);
    paintSideUser();
    if (role === "admin") {
      if (view === "semesters") return viewSemesters(id, rid);
      if (view === "programs") return viewPrograms(id, params, rid);
      if (view === "groups") return viewGroups(id, params, rid);
      if (view === "users") return viewUsers(params, rid);
      if (view === "catalog") return viewCatalog(params, rid);
      if (view === "cabinet") return viewCabinet(params, rid);
      return viewAdminHome(params, rid);
    }
    if (role === "teacher") {
      if (view === "admin") return viewAdmin(id, params, rid);
      if (view === "group") return viewGroup(params, rid);
      if (view === "analytics") return viewAnalytics(params, rid);
      if (view === "cabinet") return viewCabinet(params, rid);
      if (view === "task" && id) return viewTask(id, rid, params);
      if (view === "tasks") return viewTasks(params, rid);
      return viewTeacherHome(params, rid);
    }
    // исследование: пока нет согласия и входного теста, вместо заданий — экран исследования
    if (view === "study" || (STUDY_GATE.includes(S.profile.experiment) && view !== "cabinet")) {
      paintTitle("study");
      return viewStudy(params, rid);
    }
    if (view === "enroll") return viewEnroll(params, rid);
    if (view === "plan") return viewPlan(params, rid);
    if (view === "learn") return viewLearn(params, rid);
    if (view === "task" && id) return viewTask(id, rid, params);
    if (view === "leaderboard") return viewLeaderboard(params, rid);
    if (view === "cabinet") return viewCabinet(params, rid);
    if (view === "analytics") return viewAnalytics(params, rid);
    if (view === "tasks") return viewTasks(params, rid);
    return viewHome(params, rid);
  }

  window.addEventListener("hashchange", route);
  if (qs.get("user")) localStorage.setItem("nq.user", qs.get("user"));
  initAuth().then(route);
})();
