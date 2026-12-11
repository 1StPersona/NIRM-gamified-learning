/* Квесты по Python: экран приложения для iframe портала Workspace.
   Без библиотек и внешних ресурсов. Адрес экрана живёт в hash: #/tasks?status=open&page=2, #/task/q12 … */
"use strict";

(function () {
  const $view = document.getElementById("view");
  const $sub = document.getElementById("head-sub");
  const $meta = document.getElementById("head-meta");
  const $next = document.getElementById("btn-next");
  const inFrame = window.parent !== window;
  const qs = new URLSearchParams(location.search);
  const fmt = new Intl.NumberFormat("ru-RU");

  const S = {
    user: qs.get("user") || localStorage.getItem("nq.user") || "demo",
    profile: null,
    recommended: null,
    lastList: "#/tasks",
    renderId: 0,
    // роль задаёт портал (init); без портала: ?role=teacher. Токен нужен, только если задан TEACHER_TOKEN
    role: qs.get("role") === "teacher" ? "teacher" : "student",
    token: qs.get("token") || sessionStorage.getItem("nq.token") || "",
  };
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
    if (m.type === "init" && (m.role === "teacher" || m.role === "student") && m.role !== S.role) {
      S.role = m.role; if (m.teacherToken) S.token = m.teacherToken; route();
    }
    if (m.type === "init" && m.user && /^[\w.@-]{1,64}$/u.test(m.user) && m.user !== S.user) {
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

  async function api(path, body) {
    const headers = body ? { "Content-Type": "application/json" } : {};
    if (S.token && path.startsWith("/api/teacher")) headers["X-Teacher-Token"] = S.token;
    const opt = body ? { method: body.method || "POST", headers, body: JSON.stringify(body.data || body) } : { headers };
    let r;
    try { r = await fetch(path, opt); } catch (e) { throw new Error("нет связи с сервером"); }
    if (!r.ok) {
      let msg = "ошибка сервера " + r.status;
      try { const j = await r.json(); if (typeof j.detail === "string") msg = j.detail; } catch (e) { /* не JSON */ }
      throw new Error(msg);
    }
    return r.json();
  }
  const enc = encodeURIComponent;

  function parseHash() {
    const h = location.hash.replace(/^#/, "") || "/tasks";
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
    S.profile = await api(`/api/users/${enc(S.user)}`);
    paintHead();
    return S.profile;
  }
  function paintHead() {
    const p = S.profile;
    if (!p) return;
    const span = p.level_to - p.level_from, done = p.xp - p.level_from;
    const w = span > 0 ? Math.min(100, (done / span) * 100) : 100;
    const intro = p.adaptive ? "Задачи «что выведет программа» с адаптивным подбором сложности" : "Задачи «что выведет программа» по возрастанию сложности";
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
      const r = await api(`/api/recommend?user=${enc(S.user)}`);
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

    $view.innerHTML = `<div class="card card-table">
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

    const $list = document.getElementById("list");
    const load = async () => {
      $list.innerHTML = loading("задания");
      let data;
      try {
        data = await api(`/api/tasks?user=${enc(S.user)}&status=${st}&page=${page}` + (topic ? `&topic=${enc(topic)}` : "") + (q ? `&q=${enc(q)}` : ""));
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
          <div class="card-h"><span>${esc(t.question)}</span><span class="chip chip-gray" style="text-transform:none;letter-spacing:0">${esc(t.topic)}</span></div>
          <pre class="nq-code" aria-label="Код программы"><code>${highlight(t.code)}</code></pre>
          <form class="nq-answer" id="answer-form" autocomplete="off">
            <label class="nq-sr" for="answer">Ваш ответ</label>
            <input class="input" id="answer" name="answer" placeholder="Точный вывод программы, например: 3 1" maxlength="2000" required>
            <button class="btn btn-primary" type="submit" id="btn-check">Проверить</button>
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
            : "Пробелы и вид кавычек в ответе не важны. «Показать ответ» закрывает задачу."}
          </div>
        </aside>
      </div>`;

    const $out = document.getElementById("t-out");
    const $form = document.getElementById("answer-form");
    const $inp = document.getElementById("answer");
    const $btn = document.getElementById("btn-check");
    if (closed) showReveal(t.answer, t.status);
    $inp.focus({ preventScroll: true });
    $inp.oninput = () => post({ type: "unsaved", value: !!$inp.value.trim() });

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
      loadProfile(true).catch(() => {});
    }

    function showReveal(answer, status) {
      $out.insertAdjacentHTML("beforeend", `<div style="margin-top:14px"><div class="nq-sub" style="margin-bottom:6px">${status === "solved" ? "Задача решена. Правильный ответ:" : "Правильный ответ:"}</div>
        <div class="nq-reveal">${esc(answer)}</div></div>`);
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
          showReveal(r.answer, "revealed");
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

  // ---------- вкладка «Мой прогресс» ----------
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

  async function viewProgress(params, rid) {
    const page = Math.max(1, +params.get("page") || 1);
    $view.innerHTML = loading("прогресс");
    let p, hist, trend;
    try {
      [p, hist, trend] = await Promise.all([
        loadProfile(true),
        api(`/api/users/${enc(S.user)}/history?page=${page}`),
        api(`/api/users/${enc(S.user)}/history?page=1&size=40`),
      ]);
    } catch (e) { if (rid === S.renderId) errorBlock($view, "прогресс", e, () => viewProgress(params, rid)); return; }
    if (rid !== S.renderId) return;
    const span = p.level_to - p.level_from, done = p.xp - p.level_from;
    const earned = p.badges.filter((b) => b.earned).length;
    $view.innerHTML = `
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
      ${pager(page, hist.size, hist.total, (i) => hashWith("#/progress", { page: i }))}`;
  }

  // ---------- вкладка преподавателя «Группа» ----------
  const COND = { control: "К", static: "СГ", adaptive: "АГ" };
  const COND_NAME = { control: "без игрового слоя", static: "статическая геймификация", adaptive: "адаптивная геймификация" };

  async function viewGroup(params, rid) {
    const cond = params.get("condition") || "", q = params.get("q") || "";
    const page = Math.max(1, +params.get("page") || 1);
    const here = (over) => hashWith("#/group", { condition: cond, q, page, ...over });
    const tok = S.token ? `?token=${enc(S.token)}` : "";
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
          <a class="btn btn-secondary btn-sm" style="text-decoration:none" href="/api/teacher/export/students.csv${tok}" download>Студенты CSV</a>
          <a class="btn btn-secondary btn-sm" style="text-decoration:none" href="/api/teacher/export/events.csv${tok}" download>События CSV</a>
        </div>
        <div id="g-list">${loading("студентов")}</div>
      </div>`;
    const $q = document.getElementById("g-q");
    let t;
    $q.oninput = () => { clearTimeout(t); t = setTimeout(() => go(here({ q: $q.value.trim(), page: 1 }), true), 300); };
    $view.querySelectorAll("[data-c]").forEach((b) => b.onclick = () => go(here({ condition: b.dataset.c, page: 1 })));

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

  // ---------- маршрутизация ----------
  async function route() {
    const rid = ++S.renderId;
    const { view, id, params } = parseHash();
    const tab = view === "task" ? "tasks" : view;
    document.querySelectorAll(".hr-tab").forEach((a) => {
      const on = a.dataset.tab === tab;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    // одно главное действие на экран: в карточке задачи главная кнопка «Проверить»
    $next.classList.toggle("btn-primary", view !== "task");
    $next.classList.toggle("btn-secondary", view === "task");
    post({ type: "navigate", path: location.hash || "#/tasks" });
    document.querySelector('[data-tab="group"]').hidden = S.role !== "teacher";
    if (!S.profile) {
      $view.innerHTML = loading("профиль");
      try { await loadProfile(); } catch (e) {
        if (rid === S.renderId) errorBlock($view, "профиль", e, route);
        return;
      }
      if (rid !== S.renderId) return;
    }
    document.querySelector('[data-tab="leaderboard"]').hidden = !S.profile.gamified;
    if (view === "group" && S.role === "teacher") return viewGroup(params, rid);
    if (view === "task" && id) return viewTask(id, rid, params);
    if (view === "leaderboard" && S.profile.gamified) return viewLeaderboard(params, rid);
    if (view === "progress") return viewProgress(params, rid);
    return viewTasks(params, rid);
  }
  window.addEventListener("hashchange", route);
  if (qs.get("user")) localStorage.setItem("nq.user", qs.get("user"));
  route();
})();
