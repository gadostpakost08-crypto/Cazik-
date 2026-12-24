"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => Array.from(document.querySelectorAll(s));
const app = $("#app"),
  overlay = $("#layer"),
  bridge = window.club;
const labels = ["10%", "15%", "20%", "25%", "30%", "40%", "50%", "0,5 г", "1 г"];
const title = (p) => (p < 7 ? "Скидка " + labels[p] : "Товар на выбор · " + labels[p]);
const symbols = {
  wheel:
    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="2.5"/><path d="M12 2v7m0 6v7M2 12h7m6 0h7M5 5l5 5m4 4 5 5M5 19l5-5m4-4 5-5"/>',
  spin: '<path d="M20.6 10a9 9 0 1 0-.5 6M16 10h5V5"/>',
  award: '<path d="M4 11v10h16V11M2 7h20v4H2zM12 7v14M12 7C1 8 5-4 12 7c11 1 7-11 0 0Z"/>',
  history: '<path d="M3.5 10a9 9 0 1 1 1 7M3 5v5h5M12 7v5l4 2"/>',
  admin: '<path d="M12 2 3 5v6c0 6 6 10 9 11 3-1 9-5 9-11V5zM8.5 12l2.5 2.5 4.5-5"/>',
  help: '<circle cx="12" cy="12" r="9.5"/><path d="M9.2 8.8a2.9 2.9 0 1 1 4.1 2.6c-1 .5-1.3 1.1-1.3 2.4M12 17h.01" stroke-width="2"/>',
  info: '<circle cx="12" cy="12" r="9.5"/><path d="M12 11v5m0-9h.01" stroke-width="2"/>',
  ticket: '<path d="M2 5h20v4a3 3 0 0 0 0 6v4H2v-4a3 3 0 0 0 0-6V5Z"/><path d="M15.5 6v2m0 3v2m0 3v2"/>',
  purchase: '<path d="M5 7h14l2 14H3L5 7Zm4 2V6a3 3 0 0 1 6 0v3"/>',
  triple: '<path d="M5 7h14l2 14H3L5 7Zm4 2V6a3 3 0 0 1 6 0v3M9 15h6m-3-3v6"/>',
  crown: '<path d="m2 6 5 4 5-7 5 7 5-4-3 12H5ZM5 21h14"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h1"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
  odds: '<path d="M5 20v-6m7 6V4m7 16V9"/>',
  check: '<path d="m4 13 5 5L20 6" stroke-width="2.2"/>',
  profile: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 7 0 0 1 16 0"/>',
  pct: '<path d="M5 19 19 5"/><circle cx="7" cy="7" r="3"/><circle cx="17" cy="17" r="3"/>',
  undo: '<path d="M3 11h11a6 6 0 0 1 0 12M8 6l-5 5 5 5"/>',
};
const icon = (key, size = 22) =>
  `<svg aria-hidden="true" class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${symbols[key] || symbols.award}</svg>`;
const esc = (v) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const dt = (t) =>
  new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Almaty",
  }).format(t);
const num = (n, a, b, c) =>
  n + " " + (n % 100 > 10 && n % 100 < 15 ? c : n % 10 === 1 ? a : [2, 3, 4].includes(n % 10) ? b : c);
const spins = (n) => num(n, "прокрут", "прокрута", "прокрутов");
const op = () =>
  crypto.randomUUID
    ? crypto.randomUUID()
    : Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, "0")).join("");
let state,
  tab = "wheel",
  page = 0,
  used = false,
  ready = false,
  q = "",
  member = null,
  memberPage = "prizes",
  activePrize,
  oddsEdit = false;
let busy = false,
  seq = 0,
  toastTimer,
  searchTimer,
  modalAction,
  focusBefore,
  latest = 0;
const api = bridge.api;
const logo = `<div class="logo">LUCIANO<small>CASINO</small></div>`;
const av = (m, tag = "div") =>
  `<${tag} class="avatar" ${tag === "button" ? 'aria-label="Профиль" data-do="profile"' : ""}>${esc(Array.from(m.name)[0]?.toUpperCase() || "L")}</${tag}>`;
const press = (doit, s, cls = "", extra = "") =>
  `<button class="${cls}" data-do="${doit}" ${extra}>${s}</button>`;
function notify(msg) {
  const n = $("#toast");
  clearTimeout(toastTimer);
  n.textContent = msg;
  n.classList.add("show");
  toastTimer = setTimeout(() => n.classList.remove("show"), 3400);
}
function back() {
  bridge.back(
    overlay.firstChild
      ? close
      : tab === "wheel"
        ? null
        : () => navigate(tab === "admin" && (member || oddsEdit) ? "admin" : "wheel"),
  );
}
function close() {
  if (busy) return;
  overlay.replaceChildren();
  app.inert = false;
  document.body.classList.remove("dialog");
  if (focusBefore?.isConnected) focusBefore.focus({ preventScroll: true });
  modalAction = null;
  back();
}
function modal(html, action = null, cls = "") {
  if (!overlay.firstChild) focusBefore = document.activeElement;
  modalAction = action;
  overlay.innerHTML = `<div class="veil"><section class="sheet ${cls}" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    ${press("close", icon("close"), "round x", 'aria-label="Закрыть"')}${html}</section></div>`;
  app.inert = true;
  document.body.classList.add("dialog");
  $(".x").focus({ preventScroll: true });
  back();
}
function header() {
  const tabs = [
    ["wheel", "Рулетка"],
    ["award", "Мои призы"],
    ["history", "История"],
  ];
  if (state.admin) tabs.push(["admin", "Админка"]);
  return `<header><div class="top">${av(state.me, "button")}${logo}
  <div class="tools">${bridge.demo ? '<span class="sample">Демо</span>' : ""}
  ${press("rules", icon("help", 23) + "<span>Правила</span>", "round rules", 'aria-label="Правила и шансы"')}</div>
  </div></header><nav aria-label="Разделы">${tabs.map(([k, t]) => press("tab", `<span class="navIcon">${icon(k, 23)}${k === "award" && state.me.open ? "<b>" + state.me.open + "</b>" : ""}</span>${t}`, tab === k ? "selected" : "", `data-key="${k}" ${tab === k ? 'aria-current="page"' : ""}`)).join("")}</nav>`;
}
function progress(m) {
  const n = m.total - m.issued * 3,
    k = Math.min(n, 3);
  const text = n >= 3 ? "Покупки подтверждены" : "До следующего прокрута";
  return `<div class="progress">
   <div class="progTop">${icon("purchase", 19)}<b>${text}</b><strong>${k} из 3</strong></div>
   <div class="bars">${[0, 1, 2].map((i) => `<i class="${i < k ? "full" : ""}"></i>`).join("")}</div>
   <div class="desc">${n >= 3 ? "Осталось дождаться выдачи администратором." : n === 0 ? "За каждые 3 покупки вы получаете 1 прокрут." : n === 1 ? "Осталось совершить 2 покупки." : "Осталась 1 покупка."}</div></div>`;
}
function controls() {
  let m = state.me,
    n = m.balance;
  return `<div class="payout">
   <div class="eyebrow"><i></i>Клубные подарки<i></i></div>
   <h1>Колесо фортуны</h1>
   <div class="available">${icon("ticket", 21)} Доступно <b>${spins(n)}</b></div>
   ${press(n ? "spin" : "rules", n ? icon("spin", 23) + "<span>Крутить</span>" : "Как получить прокрут", "cta primary")}
   ${progress(m)}
   ${press("rules", icon("info", 17) + "Правила и шансы", "flat chances")}
 </div>`;
}
function game() {
  return `<section class="game"><div class="stage"><div class="cloth"></div>
  ${Wheel.html(labels)}</div>${controls()}</section>`;
}
function profile() {
  const m = state.me;
  modal(`<div class="center">${av(m)}<h2 id="modal-title">${esc(m.name)}</h2><p>${m.username ? "@" + esc(m.username) + " · " : ""}ID ${m.uid}</p></div>
 ${press("copy-id", icon("copy", 19) + "Скопировать ID", "secondary wide")}
 <div class="numbers">${tile(m.total, "Покупки")}${tile(m.balance, "Прокруты")}${tile(m.open, "Призы")}</div>
 ${press("refresh", icon("spin", 18) + " Обновить данные", "secondary wide")}
 ${bridge.demo ? press("reset", "Сбросить демо", "flat wide") : ""}`);
}
function rules() {
  modal(`<h2 id="modal-title">Правила и шансы</h2>
 <p>За каждые 3 подтверждённые покупки администратор выдаёт 1 прокрут. Каждый прокрут даёт один из девяти призов.</p>
 <p>Код хранится в «Моих призах». Покажите его администратору при получении подарка или скидки. Код действует один раз.</p>
 <div class="split"><b>Приз</b><b>Шанс</b></div>
 <div class="rates">${labels.map((_, i) => `<div class="row"><span>${title(i)}</span><strong>${state.chances[i]}%</strong></div>`).join("")}</div>
 <p class="note">Сектора одинакового размера. Вероятности указаны в таблице. Покупка прокрутов, ставки и вывод денег недоступны.</p>
 ${bridge.demo ? '<p class="demoInfo">Демо на этом устройстве. Все участники и призы тестовые. В админке выберите свой профиль, чтобы начислить прокрут.</p>' : ""}
 ${press("close", "Понятно", "primary wide")}`);
}
const tile = (v, t) => `<div><strong>${v}</strong><span>${t}</span></div>`;
const nameBlock = (m) => `<div class="who">${av(m)}<div><b dir="auto">${esc(m.name)}</b>
  <small>${m.username ? "@" + esc(m.username) + " · " : ""}ID ${m.uid}</small></div></div>`;
function showPrize(w, won = false) {
  activePrize = w;
  modal(
    `<div class="medal">${icon(w.p >= 7 ? "award" : "pct", 42)}</div>
 <div class="eyebrow"><i></i>${won ? "Ваш выигрыш" : w.used ? "Приз получен" : "Ваш приз"}<i></i></div>
 <h2 id="modal-title">${title(w.p)}</h2>
 <div class="voucher">${w.used ? `<b>${esc(w.code)}</b>` : press("copy-code", esc(w.code) + icon("copy", 19), "code")}<small>${w.used ? "Использован " + dt(w.used) : "Покажите код администратору"}</small></div>
 <p>${bridge.demo ? "Демоприз остаётся на этом устройстве." : w.used ? "Этот код уже погашен." : "Подарок сохранён в разделе «Мои призы»."}</p>
 ${won ? press("awards", "Мои призы", "primary wide") + press("close", "Вернуться к рулетке", "flat wide") : press("close", "Закрыть", "secondary wide")}`,
    null,
    "winning",
  );
  if (won && !matchMedia("(prefers-reduced-motion:reduce)").matches) {
    const box = $(".veil");
    for (let i = 0; i < 45; i++) {
      const sp = document.createElement("i");
      sp.className = "confetti";
      sp.style.cssText = `left:${Math.random() * 100}%;--drift:${Math.random() * 160 - 80}px;animation-delay:${Math.random() * 0.65}s;animation-duration:${1.2 + Math.random() * 1.6}s`;
      box.appendChild(sp);
    }
  }
}
let visibleWins = [];
function awardRows(items, owner = false) {
  visibleWins = items;
  return items
    .map(
      (w, i) => `<button class="item win" data-do="${owner ? "redeem" : "prize"}" data-key="${i}">
  <span class="badge ${w.p >= 7 ? "premium" : ""}">${icon(w.p >= 7 ? "award" : "pct")}</span>
  <span class="grow"><b>${title(w.p)}</b><small>${esc(w.code)}</small></span>
  <strong class="${w.used ? "muted" : ""}">${w.used ? "Получен" : owner ? "Погасить" : "Код"}</strong></button>`,
    )
    .join("");
}
const kinds = {
  purchase: "Покупка подтверждена",
  undo: "Покупка отменена",
  issue: "Начислен прокрут",
  triple: "3 покупки и 1 прокрут",
  win: "Выигрыш",
  redeem: "Приз получен",
};
function historyRows(items) {
  return items
    .map(
      (
        e,
      ) => `<article class="item"><span class="badge">${icon({ win: "award", redeem: "check", issue: "ticket" }[e.kind] || e.kind)}</span>
  <div class="grow"><b>${kinds[e.kind]}${e.p != null ? " · " + title(e.p) : ""}</b><small>${dt(e.when)}${e.code ? " · " + esc(e.code) : ""}</small></div></article>`,
    )
    .join("");
}
function empty(key, t, msg) {
  return `<div class="empty">${icon(key, 38)}<h3>${t}</h3><p>${msg}</p></div>`;
}
function pager(more) {
  return page || more
    ? `<div class="pages">${press("prev", "Назад", "secondary", !page ? "disabled" : "")}<span>${page + 1}</span>${press("next", "Далее", "secondary", !more ? "disabled" : "")}</div>`
    : "";
}
const segment = (arr, active, action) =>
  `<div class="segments">${arr.map(([v, t]) => press(action, t, active === v ? "on" : "", `data-key="${v}"`)).join("")}</div>`;
async function personal() {
  const awards = tab === "award",
    items = await api(awards ? "prizes" : "history", { page, used });
  return `<section class="panel"><h1>${awards ? "Мои призы" : "История"}</h1>
 ${
   awards
     ? segment(
         [
           ["open", "Активные · " + state.me.open],
           ["used", "Полученные"],
         ],
         used ? "used" : "open",
         "status",
       )
     : '<p class="sub">Покупки, прокруты и выигрыши · время Алматы</p>'
 }
 <div class="list">${
   items.items.length
     ? awards
       ? awardRows(items.items)
       : historyRows(items.items)
     : awards
       ? empty(
           "award",
           used ? "Нет полученных призов" : "Здесь появятся ваши призы",
           used
             ? "После выдачи подарка его код перейдёт сюда."
             : "Поверните колесо, чтобы получить свой подарок.",
         )
       : empty("history", "История пока пуста", "Здесь будут ваши покупки и выигрыши.")
 }</div>
 ${pager(items.more)}</section>`;
}

let selected;
function memberList(r) {
  return `<div class="list">${
    r.items
      .map(
        (m) => `<button class="item customer" data-do="member" data-key="${m.uid}">${nameBlock(m)}
 <b class="tag ${m.total - 3 * m.issued >= 3 ? "ready" : ""}">${m.total - 3 * m.issued >= 3 ? "К выдаче" : m.total - 3 * m.issued + " / 3"}</b></button>`,
      )
      .join("") ||
    empty(
      "search",
      ready && !q ? "Все прокруты выданы" : "Участник не найден",
      "Проверьте ID, @username или код. Участник должен запустить бота.",
    )
  }</div>${pager(r.more)}`;
}
async function management() {
  if (oddsEdit) return editor();
  if (member) {
    const [r, aw] = await Promise.all([
      api("member", { uid: member }),
      api(memberPage, { uid: member, page, used: false }),
    ]);
    selected = r.player;
    const m = selected,
      n = m.total - m.issued * 3;
    return `<section class="panel admin"><div class="split">${press("members", "Все участники", "flat")}${press("refresh", icon("spin", 18), "round", 'aria-label="Обновить"')}</div>
   ${nameBlock(m)}
   <div class="numbers">${tile(m.total, "Покупки")}${tile(m.issued, "Выдано")}${tile(m.balance, "Осталось")}</div>
   <div class="adjust">
   <div class="split"><b>${n >= 3 ? "Можно выдать " + spins(Math.floor(n / 3)) : "Зачтено " + n + " из 3 покупок"}</b>${n ? press("undo", "Отменить одну", "flat") : ""}</div>
   ${n >= 3 ? press("issue", icon("ticket") + "Выдать 1 прокрут", "primary wide") : ""}
   ${press("purchase", icon("purchase", 20) + "Зачесть 1 покупку", n >= 3 ? "secondary wide" : "primary wide")}
   ${!n ? press("triple", "Зачесть сразу 3 и выдать прокрут", "secondary wide") : ""}
   </div>
   ${segment(
     [
       ["prizes", "Призы · " + m.open],
       ["history", "История"],
     ],
     memberPage,
     "detail",
   )}
   <div class="list">${!aw.items.length ? empty("award", "Записей пока нет", "Здесь появятся данные участника.") : memberPage === "prizes" ? awardRows(aw.items, true) : historyRows(aw.items)}</div>${pager(aw.more)}</section>`;
  }
  const r = await api("members", { q, page, ready });
  return `<section class="panel admin"><div class="split"><h1>Админка</h1>${press("odds", icon("odds", 18) + "Шансы", "secondary")}</div>
 <div class="numbers">${tile(r.stats.members, "Участники")}${tile(r.stats.draws, "Прокруты")}${tile(r.stats.open, "Активные призы")}</div>
 <label class="search">${icon("search", 20)}<input id="q" autocomplete="off" type="search" placeholder="Имя, @username, ID или код" aria-label="Поиск участников" value="${esc(q)}" maxlength="80"></label>
 ${segment(
   [
     ["all", "Все"],
     ["ready", "К выдаче · " + r.stats.ready],
   ],
   ready ? "ready" : "all",
   "filter",
 )}
 ${bridge.demo ? '<p class="demoInfo">Демо · Ваш профиль — Александр. Попробуйте зачесть покупку и выдать себе прокрут.</p>' : ""}
 <div id="results">${memberList(r)}</div>
 ${bridge.demo ? press("reset", "Сбросить демо", "flat wide") : ""}</section>`;
}
function editor() {
  return `<section class="panel admin"><div class="split"><h1>Шансы</h1>${press("members", "Отмена", "flat")}</div>
 <p class="sub">Шанс на 0,5 г всегда 10%. Для 1 г можно выбрать от 5 до 7%. Новые значения будут видны всем участникам.</p>
 <div class="editor">${labels.map((v, i) => `<label class="row">${title(i)}<span><input type="number" class="weightEdit" inputmode="numeric" step="1" min="${i === 8 ? 5 : 1}" max="${i === 8 ? 7 : 100}" ${i === 7 ? "disabled" : ""} value="${state.chances[i]}">%</span></label>`).join("")}</div>
 <div class="split sum"><b>Сумма шансов</b><strong id="sum" aria-live="polite">100%</strong></div>
 ${press("save-odds", "Сохранить шансы", "primary wide")}</section>`;
}
function oddsValues() {
  const values = $$(".weightEdit").map((input) => Number(input.value)),
    sum = values.reduce((a, b) => a + b, 0);
  const valid =
    values.length === 9 &&
    values.every((v) => v >= 1 && Number.isInteger(v)) &&
    values[7] === 10 &&
    values[8] >= 5 &&
    values[8] <= 7;
  $("#sum").textContent =
    (Number.isFinite(sum) ? Math.round(sum * 10) / 10 : 0) +
    "%" +
    (!valid ? " · Проверьте числа" : sum !== 100 ? " из 100%" : "");
  $("#sum").classList.toggle("bad", !valid || sum !== 100);
  $('[data-do="save-odds"]').disabled = !valid || sum !== 100;
  return valid && sum === 100 ? values : null;
}
const verb = {
  undo: "Отменить одну покупку",
  purchase: "Зачесть 1 покупку",
  issue: "Выдать прокрут",
  triple: "Зачесть 3 покупки и выдать прокрут",
};
function approve(kind, w) {
  const m = selected,
    n = m.total - 3 * m.issued;
  let detail =
    kind === "purchase"
      ? "Зачтено покупок после подтверждения — " +
        (n + 1) +
        ". " +
        (n + 1 >= 3 ? "Далее можно выдать прокрут." : "")
      : kind === "undo"
        ? "Будет отменена одна покупка из ещё не использованных."
        : kind === "redeem"
          ? `${title(w.p)}<br><b>${esc(w.code)}</b><br>Погасите код только при выдаче. Повторное использование невозможно.`
          : (kind === "triple"
              ? "Подтвердите три уже совершённые покупки. "
              : "Будут использованы 3 подтверждённые покупки. ") +
            "Баланс после выдачи — " +
            spins(m.balance + 1) +
            "." +
            (bridge.demo ? "" : " Бот отправит уведомление участнику.");
  const action = kind === "redeem" ? "Погасить код" : verb[kind];
  const request =
    kind === "redeem" ? { uid: m.uid, code: w.code, op: op() } : { uid: m.uid, kind, v: m.v, op: op() };
  modal(
    `<h2 id="modal-title">${action}?</h2>${nameBlock(m)}<p>${detail}</p>
 ${press("confirm", kind === "redeem" ? "Подтвердить выдачу" : "Подтвердить", "primary wide") + press("close", "Отмена", "flat wide")}`,
    async () => {
      await api(kind === "redeem" ? "redeem" : "adjust", request);
      page = 0;
      return {
        undo: "Покупка отменена",
        purchase: "Покупка зачтена",
        triple: "Прокрут выдан",
        issue: "Прокрут выдан",
        redeem: "Приз выдан",
      }[kind];
    },
  );
}
function errorView(err) {
  const username = document.body.dataset.bot;
  const link = !bridge.available && /^[A-Za-z0-9_]{4,32}$/.test(username) && username !== "__BOT__";
  return `<div class="load">${logo}<p>${esc(err.message)}</p>
 ${link ? `<a class="primary" href="https://t.me/${username}">Открыть в Telegram</a>` : press("retry", "Обновить", "secondary")}</div>`;
}
async function render(reload = true, keep = false) {
  const scroll = window.scrollY,
    id = ++seq;
  clearTimeout(searchTimer);
  try {
    if (reload || !state) {
      const s = await api("state");
      if (id !== seq) return;
      state = s;
      latest = Date.now();
    }
    if (tab === "admin" && !state.admin) tab = "wheel";
    const view = tab === "wheel" ? game() : tab === "admin" ? await management() : await personal();
    if (id !== seq) return;
    app.innerHTML = header() + view;
    document.body.classList.toggle("playing", tab === "wheel");
    window.scrollTo({ top: keep ? scroll : 0, behavior: "instant" });
    back();
  } catch (e) {
    if (id === seq) {
      app.innerHTML = errorView(e);
      bridge.back(null);
    }
  }
}
function navigate(t) {
  if (busy) return;
  close();
  member = null;
  oddsEdit = false;
  ready = false;
  q = "";
  page = 0;
  used = false;
  tab = t;
  memberPage = "prizes";
  render();
}
function lock(value) {
  busy = value;
  document.body.classList.toggle("busy", value);
  if (value) {
    clearTimeout(searchTimer);
    seq++;
  }
}
async function rotate() {
  if (!state.me.balance) return rules();
  lock(true);
  bridge.vibrate("medium");
  const c = $(".cta");
  c.disabled = true;
  c.innerHTML = icon("spin", 22) + "Определяем приз…";
  let result;
  try {
    result = await api("spin", { op: op(), v: state.me.v, rv: state.rv });
    state = result.state;
    c.innerHTML = icon("spin", 22) + "Вращение…";
    await Wheel.spin(result.win.p, () => bridge.vibrate("tick"));
  } catch (e) {
    if (!result) {
      lock(false);
      await render();
      notify(e.message);
      return;
    }
  }
  lock(false);
  $(".payout").outerHTML = controls();
  $("nav").outerHTML = (() => {
    const x = document.createElement("div");
    x.innerHTML = header();
    return x.querySelector("nav").outerHTML;
  })();
  bridge.vibrate("win");
  showPrize(result.win, true);
}
async function copy(s) {
  try {
    await navigator.clipboard.writeText(String(s));
    notify("Скопировано");
  } catch {
    notify("Удерживайте код, чтобы скопировать его вручную.");
  }
}
document.addEventListener("click", async (e) => {
  if (busy) return;
  if (e.target.classList.contains("veil")) {
    close();
    return;
  }
  const b = e.target.closest("[data-do]");
  if (!b || b.disabled) return;
  const k = b.dataset.do,
    x = b.dataset.key;
  if (k !== "spin") bridge.vibrate();
  switch (k) {
    case "spin":
      return rotate();
    case "profile":
      return profile();
    case "copy-id":
      return copy(state.me.uid);
    case "rules":
      return rules();
    case "prize":
      return showPrize(visibleWins[Number(x)]);
    case "copy-code":
      return copy(activePrize.code);
    case "close":
      return close();
    case "refresh":
    case "retry":
      close();
      return render();
    case "tab":
      return navigate(x);
    case "members":
      return navigate("admin");
    case "awards":
      return navigate("award");
    case "status":
      used = x === "used";
      page = 0;
      break;
    case "filter":
      ready = x === "ready";
      page = 0;
      break;
    case "detail":
      memberPage = x;
      page = 0;
      break;
    case "member":
      member = Number(x);
      memberPage = "prizes";
      page = 0;
      break;
    case "next":
      page++;
      break;
    case "prev":
      page = Math.max(0, page - 1);
      break;
    case "odds":
      oddsEdit = true;
      break;
    case "save-odds": {
      const chances = oddsValues();
      if (!chances) return;
      const request = { chances, rv: state.rv, op: op() };
      return modal(
        `<h2 id="modal-title">Изменить шансы?</h2><p>Новые значения применятся со следующего прокрута. Уже выданные призы сохранятся.</p>${press("confirm", "Сохранить", "primary wide") + press("close", "Отмена", "flat wide")}`,
        async () => {
          await api("odds", request);
          oddsEdit = false;
          return "Шансы обновлены";
        },
      );
    }
    case "issue":
    case "purchase":
    case "undo":
    case "triple":
      return approve(k);
    case "redeem":
      return approve(k, visibleWins[Number(x)]);
    case "reset":
      if (bridge.demo)
        return modal(
          `<h2 id="modal-title">Сбросить демо?</h2><p>Начальные покупки и один тестовый прокрут будут восстановлены.</p>${press("confirm", "Сбросить", "primary wide")}`,
          async () => {
            await api("reset");
            tab = "wheel";
            member = null;
            page = 0;
            oddsEdit = false;
            return "Демо сброшено";
          },
        );
      return;
    case "confirm": {
      if (!modalAction) return;
      lock(true);
      b.disabled = true;
      b.textContent = "Сохраняем…";
      let note;
      try {
        note = await modalAction();
      } catch (e) {
        note = e.message;
      }
      lock(false);
      close();
      await render(true, true);
      notify(note);
      return;
    }
    default:
      return;
  }
  await render(false);
});
document.addEventListener("input", (e) => {
  if (e.target.classList.contains("weightEdit")) {
    oddsValues();
    return;
  }
  if (e.target.id !== "q") return;
  q = e.target.value;
  page = 0;
  clearTimeout(searchTimer);
  const id = ++seq;
  $("#results").inert = true;
  $("#results").style.opacity = ".4";
  searchTimer = setTimeout(async () => {
    try {
      const r = await api("members", { q, page: 0, ready });
      if (id === seq && $("#results")) {
        $("#results").innerHTML = memberList(r);
        $("#results").inert = false;
        $("#results").style.opacity = "1";
      }
    } catch (err) {
      if (id === seq) notify(err.message);
    }
  }, 220);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && overlay.firstChild) close();
  if (e.key === "Tab" && overlay.firstChild) {
    const f = $$(".sheet button:not(:disabled)"),
      first = f[0],
      last = f.at(-1);
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last?.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first?.focus();
    }
  }
});
async function sync() {
  if (
    !state ||
    busy ||
    document.hidden ||
    overlay.firstChild ||
    tab !== "wheel" ||
    Date.now() - latest < 4000
  )
    return;
  const id = seq;
  try {
    const s = await api("state");
    if (busy || id !== seq || tab !== "wheel" || overlay.firstChild) return;
    latest = Date.now();
    if (s.me.v !== state.me.v || s.rv !== state.rv) {
      state = s;
      render(false, true);
    }
  } catch {}
}
document.addEventListener("visibilitychange", sync);
setInterval(sync, 20000);
render();
