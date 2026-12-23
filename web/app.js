const api = () => window.pywebview.api;
const ICONS = {
  home: "M3 11 12 4l9 7M5 10v10h14V10",
  presets: "M12 3l9 5-9 5-9-5ZM3 13l9 5 9-5",
  tweaks: "M4 7h10M18 7h2M4 17h2M10 17h10M16 4v6M8 14v6",
  smart: "M3 12h4l3-8 4 16 3-8h4",
  drivers: "M7 7h10v10H7ZM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
  clean: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  history: "M4 12a8 8 0 1 0 3-6L4 8M4 3v5h5M12 8v5l3 2",
  folder: "M3 6h6l2 2h10v11H3Z",
  file: "M6 3h8l4 4v14H6ZM14 3v5h4",
  chev: "M9 6l6 6-6 6",
  open: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6Z",
  undo: "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
};
const icon = (n) => `<svg class="i" viewBox="0 0 24 24"><path d="${ICONS[n]}"/></svg>`;
const PAGES = [
  ["home", "Обзор", "Overview"],
  ["presets", "Конфиги", "Presets"],
  ["tweaks", "Твики", "Tweaks"],
  ["smart", "Анализ ПК", "PC analysis"],
  ["drivers", "Драйверы", "Drivers"],
  ["clean", "Очистка", "Cleanup"],
  ["history", "История", "History"],
];

let S = null;
let page = "home";
let cat = "all";
let query = "";
let picked = new Set();
let busy = 0;
let timer = 0;
let upd = null;
let version = "";
let admin = true;
let drivers = [];
let dfilter = "all";
let dquery = "";
let report = null;
let cleanTab = "junk";
let junk = null;
let junkPicked = new Set();
let drives = [];
let drive = null;
let tree = null;
let marked = new Map();
const view = $("#view");

function toast(text) {
  document.querySelectorAll(".toast").forEach((x) => x.remove());
  const t = document.createElement("div");
  t.className = "toast";
  t.setAttribute("role", "status");
  t.textContent = text;
  document.body.append(t);
  setTimeout(() => {
    t.classList.add("out");
    setTimeout(() => t.remove(), 300);
  }, 3500);
}

async function task(fn) {
  busy++;
  $(".busy").classList.add("on");
  try {
    return await fn();
  } catch (e) {
    modal(L("Не получилось", "That did not work"), e.message || String(e));
  } finally {
    if (!--busy) $(".busy").classList.remove("on");
  }
}

function modal(title, text, { ok, checks = [] } = {}) {
  return new Promise((done) => {
    const v = document.createElement("div");
    v.className = "veil";
    v.innerHTML = `<div class="modal" role="dialog" aria-modal="true"><h2>${esc(title)}</h2><div class="body">${esc(text)}</div>
      ${checks.map((c, i) => `<label><input type="checkbox" data-c="${i}" ${c.on ? "checked" : ""}>${esc(c.text)}</label>`).join("")}
      <div class="row">${ok ? `<button class="btn" data-no>${L("Отмена", "Cancel")}</button>` : ""}
      <button class="btn primary" data-yes>${esc(ok || L("Понятно", "Got it"))}</button></div></div>`;
    document.body.append(v);
    const yes = $("[data-yes]", v);
    const boxes = [...v.querySelectorAll("[data-c]")];
    const gate = () => (yes.disabled = boxes.some((b, i) => checks[i].required && !b.checked));
    boxes.forEach((b) => (b.onchange = gate));
    gate();
    const close = (r) => {
      v.remove();
      removeEventListener("keydown", key);
      done(r);
    };
    const key = (e) => e.key === "Escape" && close(null);
    addEventListener("keydown", key);
    yes.onclick = () => close(boxes.map((b) => b.checked));
    if (ok) $("[data-no]", v).onclick = () => close(null);
    (ok ? $("[data-no]", v) : yes).focus();
  });
}

const byId = (id) => S.tweaks.find((t) => t.id === id);
const notes = (a) => (a.length ? "\n\n" + a.join("\n") : "");

async function refresh() {
  S = await api().state();
  LANG = S.lang;
}

function head(title, sub, actions = "") {
  return `<header class="page"><div><h1>${title}</h1><p>${sub}</p></div><div class="row">${actions}</div></header>`;
}

function errorText(errors) {
  return Object.entries(errors)
    .map(([name, e]) => `${name}: ${e}`)
    .join("\n");
}

async function apply(ids, title) {
  const todo = ids.filter((i) => byId(i) && !byId(i).on);
  if (!todo.length) return toast(L("Всё из этого списка уже включено", "Everything here is already on"));
  const risky = todo.filter((i) => byId(i).level === 2);
  const checks = [
    {
      text: L("Сначала создать точку восстановления", "Create a restore point first"),
      on: risky.length > 0 || todo.length > 10,
    },
  ];
  if (risky.length)
    checks.push({
      text: L(
        "Я понимаю, что часть функций Windows перестанет работать",
        "I understand some Windows features will stop working",
      ),
      required: true,
    });
  const list = todo
    .map((i) => `${byId(i).level === 2 ? "!" : "-"} ${byId(i).name}${byId(i).level === 2 ? ": " + byId(i).impact : ""}`)
    .join("\n");
  const r = await modal(title, list, { ok: L(`Применить (${todo.length})`, `Apply (${todo.length})`), checks });
  if (!r) return;
  const res = await task(() => api().apply(todo, title, r[0]));
  await refresh();
  picked.clear();
  render(false);
  if (!res) return;
  const failed = Object.keys(res.errors).length;
  if (failed)
    modal(
      L(`Применено ${res.applied}, не удалось ${failed}`, `Applied ${res.applied}, failed ${failed}`),
      errorText(res.errors),
    );
  else
    toast(
      L(
        `Применено: ${res.applied}. Отменить можно в «Истории».`,
        `Applied: ${res.applied}. You can undo it in History.`,
      ),
    );
}

async function revert(ids, title) {
  ids = ids.filter((i) => byId(i)?.backed);
  if (!ids.length) return toast(L("Отменять нечего", "Nothing to undo"));
  const names = ids.map((i) => "- " + byId(i).name).join("\n");
  if (
    !(await modal(title || L("Отменить изменения?", "Undo changes?"), names, {
      ok: L(`Отменить (${ids.length})`, `Undo (${ids.length})`),
    }))
  )
    return;
  const res = await task(() => api().revert(ids));
  await refresh();
  picked.clear();
  render(false);
  if (!res) return;
  if (Object.keys(res.errors).length) modal(L("Вернулось не всё", "Some were not restored"), errorText(res.errors));
  else toast(L(`Возвращено: ${res.count}`, `Restored: ${res.count}`));
}

async function undoLast() {
  const h = await api().history();
  if (!h.batches.length) return toast(L("Отменять нечего", "Nothing to undo"));
  const b = h.batches[0];
  revert(
    b.items.map((i) => i.id),
    `${L("Отменить", "Undo")}: ${b.name || b.time}`,
  );
}

const undoButton = () =>
  `<button class="btn" id="undolast">${icon("undo")}${L("Отменить последнее", "Undo last")}</button>`;

const PAGE = {
  home() {
    const quick = [
      [
        "safe",
        icon("shield"),
        L("Применить безопасный конфиг", "Apply the Safe preset"),
        L("Только мягкие изменения", "Gentle changes only"),
      ],
      [
        "restore",
        icon("history"),
        L("Точка восстановления", "Restore point"),
        L("Резервная копия перед правками", "A fallback before changes"),
      ],
      ["junk", icon("clean"), L("Очистить мусор", "Clean junk"), L("Временные файлы и кэши", "Temp files and caches")],
      [
        "update",
        icon("open"),
        L("Проверить обновления", "Check for updates"),
        L("Текущая версия ", "Current version ") + version,
      ],
    ];
    view.innerHTML = `${head(L("Обзор", "Overview"), L("Состояние системы и быстрые действия", "System state and quick actions"))}
    <div class="scroll"><div class="grid" style="gap:14px">
      <div class="grid three">${[
        ["ram", "Память", "Memory"],
        ["cpu", "Процессор", "CPU"],
        ["disk", "Системный диск", "System drive"],
      ]
        .map(
          ([k, ru, en]) =>
            `<div class="card meter"><span class="muted">${L(ru, en)}</span><b id="${k}">-</b><div class="bar"><span id="${k}b"></span></div></div>`,
        )
        .join("")}</div>
      <div class="grid two">
        <div class="card"><h2>${L("Система", "System")}</h2><dl class="specs" id="specs"><dt>${L("Система", "System")}</dt><dd>${L("Читаю...", "Reading...")}</dd></dl></div>
        <div class="card"><h2>${L("Быстрые действия", "Quick actions")}</h2><div class="actions">${quick.map(([k, ic, t, d]) => `<button data-q="${k}">${ic}<span>${t}<small>${d}</small></span></button>`).join("")}</div>
        <p style="margin-top:12px">${L("Активных твиков", "Active tweaks")}: <b id="on"></b></p></div>
      </div></div>`;
    const put = (k, text, v) => {
      const e = $("#" + k);
      if (!e) return;
      e.textContent = text;
      $("#" + k + "b").style.setProperty("--v", v);
    };
    const tick = async () => {
      const d = await api().live();
      if (page !== "home") return;
      put("ram", Math.round(d.ram) + "%", d.ram / 100);
      put("cpu", Math.round(d.cpu) + "%", d.cpu / 100);
      put("disk", Math.round(d.disk) + "%", d.disk / 100);
      $("#on").textContent = `${S.tweaks.filter((t) => t.on).length} / ${S.tweaks.length}`;
    };
    tick();
    timer = setInterval(tick, 2000);
    api()
      .summary()
      .then((i) => {
        const names = {
          OS: L("Система", "System"),
          Build: L("Сборка", "Build"),
          CPU: L("Процессор", "CPU"),
          GPU: L("Видеокарта", "GPU"),
          RAM: L("Память", "Memory"),
          Disk: L("Диск", "Drive"),
        };
        if ($("#specs"))
          $("#specs").innerHTML = Object.entries(i)
            .map(([k, v]) => `<dt>${names[k] || esc(k)}</dt><dd>${esc(v)}</dd>`)
            .join("");
      });
    const actions = {
      safe: () => {
        const p = S.presets.find((x) => x.key === "safe");
        apply(p.ids, p.name);
      },
      restore: restorePoint,
      junk: () => {
        cleanTab = "junk";
        go("clean");
      },
      update: () => checkUpdate(true),
    };
    view.querySelectorAll("[data-q]").forEach((b) => (b.onclick = actions[b.dataset.q]));
  },

  presets() {
    view.innerHTML = `${head(L("Готовые конфиги", "Presets"), L("Перед применением виден весь список изменений. Любой конфиг можно отменить.", "You see every change before it is applied. Any preset can be undone."), undoButton())}
    <div class="scroll"><div class="presets">${S.presets
      .map((p) => {
        const on = p.ids.filter((i) => byId(i).on).length;
        const backed = p.ids.filter((i) => byId(i).backed).length;
        const full = on === p.ids.length;
        return `<div class="card preset"><h2>${esc(p.name)}</h2><p>${esc(p.desc)}</p>
        <div><span class="muted">${L(`Включено ${on} из ${p.ids.length}`, `${on} of ${p.ids.length} on`)}</span><div class="bar" style="margin-top:6px"><span style="--v:${on / p.ids.length}"></span></div></div>
        <div class="foot"><button class="btn ghost" data-view="${p.key}">${L("Состав", "Contents")}</button><div class="row">
        <button class="btn" data-undo="${p.key}" ${backed ? "" : "disabled"}>${L("Отменить", "Undo")}</button>
        <button class="btn primary" data-apply="${p.key}" ${full ? "disabled" : ""}>${full ? L("Применён", "Applied") : L("Применить", "Apply")}</button></div></div></div>`;
      })
      .join("")}</div></div>`;
    const get = (k) => S.presets.find((p) => p.key === k);
    view
      .querySelectorAll("[data-apply]")
      .forEach((b) => (b.onclick = () => apply(get(b.dataset.apply).ids, get(b.dataset.apply).name)));
    view
      .querySelectorAll("[data-undo]")
      .forEach((b) => (b.onclick = () => revert(get(b.dataset.undo).ids, get(b.dataset.undo).name)));
    view.querySelectorAll("[data-view]").forEach(
      (b) =>
        (b.onclick = () =>
          modal(
            get(b.dataset.view).name,
            get(b.dataset.view)
              .ids.map((i) => `${byId(i).on ? "[x]" : "[ ]"} ${byId(i).name}`)
              .join("\n"),
          )),
    );
    $("#undolast").onclick = undoLast;
  },

  tweaks() {
    view.innerHTML = `${head(L("Твики Windows", "Windows tweaks"), L(`Всего ${S.tweaks.length}. Отметьте справа и нажмите кнопку внизу.`, `${S.tweaks.length} total. Tick on the right, then use the buttons below.`), undoButton())}
    <div class="toolbar"><input type="text" id="q" placeholder="${L("Поиск", "Search")}" value="${esc(query)}">
    <div class="tabs">${Object.entries(S.cats)
      .map(
        ([k, n]) =>
          `<button class="tab ${k === cat ? "on" : ""}" data-cat="${k}">${esc(n)}<small>${S.tweaks.filter((t) => k === "all" || t.cat === k).length}</small></button>`,
      )
      .join("")}</div>
    <div class="row" style="margin-left:auto"><button class="btn ghost" id="all">${L("Выбрать всё", "Select all")}</button><button class="btn ghost" id="none">${L("Снять выбор", "Clear")}</button></div></div>
    <div class="scroll"><div class="list" id="list"></div></div><div class="dock" id="dock"></div>`;
    const shown = () =>
      S.tweaks.filter(
        (t) =>
          (cat === "all" || t.cat === cat) &&
          `${t.name} ${t.impact} ${t.id}`.toLowerCase().includes(query.toLowerCase()),
      );
    const dock = () => {
      const sel = [...picked].filter(byId);
      const add = sel.filter((i) => !byId(i).on);
      const undo = sel.filter((i) => byId(i).backed);
      const own = sel.filter((i) => byId(i).on && !byId(i).backed).length;
      $("#dock").innerHTML =
        `<span class="note">${sel.length ? L(`Выбрано: ${sel.length}`, `Selected: ${sel.length}`) + (own ? L(`. Ещё ${own} было включено до программы, их не отменить.`, `. ${own} were on before the app and cannot be undone.`) : "") : L("Ничего не выбрано", "Nothing selected")}</span>
      <div class="row"><button class="btn" id="du" ${undo.length ? "" : "disabled"}>${L("Отменить", "Undo")} (${undo.length})</button><button class="btn primary" id="da" ${add.length ? "" : "disabled"}>${L("Применить", "Apply")} (${add.length})</button></div>`;
      $("#da").onclick = () => apply(add, L("Применить выбранное", "Apply selected"));
      $("#du").onclick = () => revert(undo);
    };
    const list = () => {
      const rows = shown();
      $("#list").innerHTML = rows.length
        ? rows
            .map(
              (
                t,
              ) => `<div class="item ${picked.has(t.id) ? "sel" : ""}" data-id="${t.id}"><div><h3>${esc(t.name)}</h3><p>${esc(t.impact)}</p></div>
          <span class="tag l${t.level}">${esc(t.risk)}</span><span class="state ${t.on ? "on" : ""}">${t.on ? (t.backed ? L("Включено", "On") : L("Включено ранее", "On before")) : L("Выключено", "Off")}</span>
          <input type="checkbox" ${picked.has(t.id) ? "checked" : ""} aria-label="${esc(t.name)}"></div>`,
            )
            .join("")
        : `<p class="empty">${L("Ничего не нашлось. Измените запрос.", "Nothing found. Change the search.")}</p>`;
      view.querySelectorAll(".item").forEach((row) => {
        const box = $("input", row);
        const set = (on) => {
          on ? picked.add(row.dataset.id) : picked.delete(row.dataset.id);
          box.checked = on;
          row.classList.toggle("sel", on);
          dock();
        };
        box.onclick = (e) => {
          e.stopPropagation();
          set(box.checked);
        };
        row.onclick = () => set(!picked.has(row.dataset.id));
      });
    };
    $("#q").oninput = (e) => {
      query = e.target.value;
      list();
    };
    view.querySelectorAll("[data-cat]").forEach(
      (b) =>
        (b.onclick = () => {
          cat = b.dataset.cat;
          view.querySelectorAll("[data-cat]").forEach((x) => x.classList.toggle("on", x === b));
          list();
        }),
    );
    $("#all").onclick = () => {
      shown().forEach((t) => picked.add(t.id));
      list();
      dock();
    };
    $("#none").onclick = () => {
      picked.clear();
      list();
      dock();
    };
    $("#undolast").onclick = undoLast;
    list();
    dock();
  },

  smart() {
    view.innerHTML = `${head(
      L("Анализ ПК", "PC analysis"),
      L(
        "Что сейчас занимает ресурсы и что изменилось после настройки.",
        "What uses resources now and what changed after tuning.",
      ),
      `<button class="btn primary" id="scan">${L("Сканировать", "Scan")}</button><button class="btn" id="cmp">${L("Сравнить до и после", "Compare before and after")}</button>`,
    )}<div class="scroll" id="out"></div>`;
    const compare = (b, a) =>
      b
        ? `<div class="list"><table><tr><th></th><th>${L("До", "Before")} ${esc(b.time)}</th><th>${L("После", "After")} ${esc(a.time)}</th></tr>${[
            ["ram", L("Память, ГБ", "Memory, GB")],
            ["procs", L("Процессы", "Processes")],
            ["plan", L("План питания", "Power plan")],
          ]
            .map(([k, n]) => `<tr><td>${n}</td><td>${esc(b[k])}</td><td>${esc(a[k])}</td></tr>`)
            .join("")}</table></div>`
        : `<p class="empty">${L("Сначала примените конфиг, чтобы было с чем сравнивать.", "Apply a preset first so there is something to compare.")}</p>`;
    const show = () => {
      if (!report || !$("#out")) return;
      const r = report;
      $("#out").innerHTML =
        `<div class="grid three" style="margin-bottom:14px"><div class="card meter"><span class="muted">${L("План питания", "Power plan")}</span><b style="font-size:18px">${esc(r.plan)}</b></div>
        <div class="card meter"><span class="muted">${L("Процессов", "Processes")}</span><b>${r.now.procs}</b></div>
        <div class="card meter"><span class="muted">${L("Память занята, ГБ", "Memory used, GB")}</span><b>${r.now.ram}</b></div></div>
        <div class="list"><table><tr><th>${L("Тяжёлые процессы", "Heavy processes")}</th><th>PID</th><th>MB</th></tr>${r.heavy.map((p) => `<tr><td>${esc(p.name)}</td><td>${p.pid}</td><td>${p.mb}</td></tr>`).join("")}</table></div>
        ${r.laptop ? `<p style="margin-top:12px">${L("Это ноутбук: настройки производительности быстрее разряжают батарею.", "This is a laptop: performance settings drain the battery faster.")}</p>` : ""}
        <div class="row" style="margin-top:14px">${["safe", "optimize", "game", "hard"]
          .map((k) => {
            const p = S.presets.find((x) => x.key === k);
            return `<button class="btn" data-p="${k}">${esc(p.name)}: ${p.ids.filter((i) => !byId(i).on).length}</button>`;
          })
          .join("")}</div>`;
      view.querySelectorAll("[data-p]").forEach(
        (b) =>
          (b.onclick = () => {
            const p = S.presets.find((x) => x.key === b.dataset.p);
            apply(p.ids, p.name);
          }),
      );
    };
    $("#scan").onclick = async () => {
      const r = await task(() => api().analyze());
      if (r) {
        report = r;
        show();
      }
    };
    $("#cmp").onclick = async () => {
      const r = await task(() => api().compare());
      if (r && $("#out")) $("#out").innerHTML = compare(r.before, r.after);
    };
    show();
  },

  drivers() {
    const hw = ["DISPLAY", "NET", "SYSTEM"];
    view.innerHTML = `${head(
      L("Драйверы", "Drivers"),
      L(
        "Старыми считаются сторонние драйверы старше трёх лет.",
        "Third party drivers older than three years count as old.",
      ),
      `<button class="btn primary" id="scan">${L("Сканировать", "Scan")}</button><button class="btn" id="pnp">${L("Найти новые устройства", "Detect new devices")}</button><button class="btn" id="dm">${L("Диспетчер устройств", "Device Manager")}</button>`,
    )}
      <div class="toolbar"><input type="text" id="q" placeholder="${L("Поиск устройства", "Search devices")}" value="${esc(dquery)}">
      <div class="tabs">${[
        ["all", L("Все", "All")],
        ["bad", L("Проблемные и старые", "Problem and old")],
        ["hw", L("Видео, сеть, чипсет", "Video, network, chipset")],
      ]
        .map(([k, n]) => `<button class="tab ${k === dfilter ? "on" : ""}" data-f="${k}">${n}</button>`)
        .join("")}</div>
      <div class="row" style="margin-left:auto">${["NVIDIA", "AMD", "Intel"].map((n) => `<button class="btn ghost" data-v="${n}">${n}</button>`).join("")}</div></div>
      <div class="scroll"><div class="list" id="t"></div></div>`;
    const names = { ok: ["OK", "OK"], bad: ["Проблема", "Problem"], old: ["Старый или нет данных", "Old or no data"] };
    const list = () => {
      const rows = drivers.filter(
        (r) =>
          (dfilter !== "bad" || r.status !== "ok") &&
          (dfilter !== "hw" || hw.includes((r.cls || "").toUpperCase())) &&
          `${r.name} ${r.maker} ${r.cls} ${r.ver}`.toLowerCase().includes(dquery.toLowerCase()),
      );
      $("#t").innerHTML = rows.length
        ? `<table><tr><th>${L("Устройство", "Device")}</th><th>${L("Производитель, класс", "Maker, class")}</th><th>${L("Версия", "Version")}</th><th>${L("Дата", "Date")}</th><th>${L("Статус", "Status")}</th></tr>${rows.map((r) => `<tr><td>${esc(r.name)}</td><td>${esc(r.maker)} ${esc(r.cls)}</td><td>${esc(r.ver)}</td><td>${esc(r.date)}</td><td>${esc(L(...names[r.status]))}</td></tr>`).join("")}</table>`
        : `<p class="empty">${drivers.length ? L("Ничего не нашлось.", "Nothing found.") : L("Нажмите «Сканировать».", "Press Scan.")}</p>`;
    };
    $("#scan").onclick = async () => {
      const r = await task(() => api().drivers());
      if (r) {
        drivers = r;
        list();
      }
    };
    $("#pnp").onclick = async () => {
      const r = await task(() => api().rescan());
      if (r !== undefined) modal(L("Поиск устройств", "Device scan"), r || L("Готово", "Done"));
    };
    $("#dm").onclick = () => task(() => api().device_manager());
    $("#q").oninput = (e) => {
      dquery = e.target.value;
      list();
    };
    view.querySelectorAll("[data-f]").forEach(
      (b) =>
        (b.onclick = () => {
          dfilter = b.dataset.f;
          view.querySelectorAll("[data-f]").forEach((x) => x.classList.toggle("on", x === b));
          list();
        }),
    );
    view.querySelectorAll("[data-v]").forEach((b) => (b.onclick = () => api().vendor(b.dataset.v)));
    list();
  },

  clean() {
    view.innerHTML = `${head(L("Очистка", "Cleanup"), L("Отметьте справа то, что нужно убрать, и нажмите кнопку внизу.", "Tick what to remove on the right, then use the button below."))}
      <div class="toolbar"><div class="tabs"><button class="tab ${cleanTab === "junk" ? "on" : ""}" data-t="junk">${L("Мусор", "Junk")}</button><button class="tab ${cleanTab === "disk" ? "on" : ""}" data-t="disk">${L("Место на диске", "Disk space")}</button></div><div class="row" id="tools" style="margin-left:auto"></div></div>
      <div class="scroll" id="body"></div><div class="dock" id="dock"></div>`;
    view.querySelectorAll("[data-t]").forEach(
      (b) =>
        (b.onclick = () => {
          cleanTab = b.dataset.t;
          PAGE.clean();
        }),
    );
    cleanTab === "junk" ? junkView() : diskView();
  },

  async history() {
    const h = await api().history();
    if (page !== "history") return;
    const empty = !h.batches.length && !h.other.length;
    view.innerHTML = `${head(L("История и отмена", "History and undo"), L("Каждое применение можно отменить целиком или по одному твику.", "Undo a whole application or a single tweak."), undoButton())}
      <div class="scroll">${empty ? `<p class="empty">${L("Пока ничего не менялось.", "Nothing has been changed yet.")}</p>` : ""}
      ${h.batches
        .map(
          (
            b,
          ) => `<div class="card" style="margin-bottom:12px"><div class="row" style="justify-content:space-between;margin-bottom:8px"><div><h2>${esc(b.name || L("Применение", "Application"))}</h2><span class="muted">${esc(b.time)}</span></div>
        <button class="btn" data-b="${b.id}">${L("Отменить всё", "Undo all")}</button></div>
        <table>${b.items.map((i) => `<tr><td>${esc(i.name)}</td><td style="text-align:right"><button class="btn ghost" data-r="${i.id}">${L("Отменить", "Undo")}</button></td></tr>`).join("")}</table></div>`,
        )
        .join("")}
      ${h.other.length ? `<div class="card" style="margin-bottom:12px"><h2>${L("Прочие изменения", "Other changes")}</h2><table>${h.other.map((i) => `<tr><td>${esc(i.name)}</td><td>${esc(i.time)}</td><td style="text-align:right"><button class="btn ghost" data-r="${i.id}">${L("Отменить", "Undo")}</button></td></tr>`).join("")}</table></div>` : ""}
      <h2 style="margin:18px 0 10px">${L("Журнал действий", "Activity log")}</h2><div class="card"><pre>${esc(h.log)}</pre></div></div>`;
    $("#undolast").onclick = undoLast;
    view.querySelectorAll("[data-r]").forEach((b) => (b.onclick = () => revert([b.dataset.r])));
    view.querySelectorAll("[data-b]").forEach(
      (b) =>
        (b.onclick = () => {
          const batch = h.batches.find((x) => x.id === Number(b.dataset.b));
          revert(
            batch.items.map((i) => i.id),
            batch.name,
          );
        }),
    );
  },
};

async function junkView() {
  const body = $("#body");
  if (!junk) {
    body.innerHTML = `<p class="empty">${L("Считаю, сколько можно освободить...", "Measuring what can be freed...")}</p>`;
    junk = await task(() => api().junk());
    if (!junk || cleanTab !== "junk" || page !== "clean") return;
    junkPicked = new Set(junk.filter((j) => j.level === 0).map((j) => j.id));
  }
  const levelName = [L("Безопасно", "Safe"), L("Обычно", "Normal"), L("Осторожно", "Careful")];
  $("#tools").innerHTML =
    [
      ["light", L("Лёгкая", "Light"), 0],
      ["normal", L("Обычная", "Normal"), 1],
      ["aggressive", L("Агрессивная", "Aggressive"), 2],
    ]
      .map(([k, n]) => `<button class="btn ghost" data-lv="${k}">${n}</button>`)
      .join("") + `<button class="btn ghost" id="remeasure">${L("Пересчитать", "Remeasure")}</button>`;
  const dock = () => {
    const sel = junk.filter((j) => junkPicked.has(j.id));
    const total = sel.reduce((a, j) => a + (j.size || 0), 0);
    $("#dock").innerHTML =
      `<span class="note">${L("Будет освобождено примерно", "About to free")}: <b>${size(total)}</b></span><button class="btn primary" id="go" ${sel.length ? "" : "disabled"}>${L("Очистить", "Clean")} (${sel.length})</button>`;
    $("#go").onclick = () => run(sel);
  };
  const list = () => {
    body.innerHTML = `<div class="list">${junk
      .map(
        (
          j,
        ) => `<div class="item ${junkPicked.has(j.id) ? "sel" : ""}" data-id="${j.id}" style="grid-template-columns:1fr auto auto 24px"><div><h3>${esc(j.name)}</h3></div>
      <span class="tag l${j.level}">${levelName[j.level]}</span><span class="state" style="color:var(--snow)">${j.size === null ? "-" : size(j.size)}</span><input type="checkbox" ${junkPicked.has(j.id) ? "checked" : ""} aria-label="${esc(j.name)}"></div>`,
      )
      .join("")}</div>`;
    body.querySelectorAll(".item").forEach((row) => {
      const box = $("input", row);
      const set = (on) => {
        on ? junkPicked.add(row.dataset.id) : junkPicked.delete(row.dataset.id);
        box.checked = on;
        row.classList.toggle("sel", on);
        dock();
      };
      box.onclick = (e) => {
        e.stopPropagation();
        set(box.checked);
      };
      row.onclick = () => set(!junkPicked.has(row.dataset.id));
    });
    dock();
  };
  const run = async (sel) => {
    const hard = sel.some((j) => j.level === 2);
    const text =
      sel.map((j) => `- ${j.name}`).join("\n") +
      (hard
        ? "\n\n" +
          L(
            "Часть отмеченного удаляется безвозвратно и может занять несколько минут.",
            "Some of these are removed for good and can take a few minutes.",
          )
        : "");
    const r = await modal(hard ? L("Предупреждение", "Warning") : L("Очистка", "Cleanup"), text, {
      ok: L("Очистить", "Clean"),
      checks: hard
        ? [{ text: L("Я понимаю, что это нельзя отменить", "I understand this cannot be undone"), required: true }]
        : [],
    });
    if (!r) return;
    const res = await task(() =>
      api().clean(
        sel.map((j) => j.id),
        hard,
      ),
    );
    if (!res) return;
    junk = null;
    modal(
      L("Очистка завершена", "Cleanup finished"),
      `${L("Освобождено", "Freed")}: ${size(res.freed)}\n${L("Пропущено занятых файлов", "Skipped locked files")}: ${res.skipped}${notes(res.notes)}`,
    );
    if (cleanTab === "junk" && page === "clean") junkView();
  };
  $("#remeasure").onclick = () => {
    junk = null;
    junkView();
  };
  view.querySelectorAll("[data-lv]").forEach(
    (b) =>
      (b.onclick = () => {
        const max = { light: 0, normal: 1, aggressive: 2 }[b.dataset.lv];
        junkPicked = new Set(junk.filter((j) => j.level <= max).map((j) => j.id));
        list();
      }),
  );
  list();
}

async function diskView() {
  if (!drives.length) drives = (await api().drives()) || [];
  if (!drive && drives.length) drive = drives[0].path;
  $("#tools").innerHTML =
    `<button class="btn primary" id="sc">${L("Сканировать", "Scan")}</button><button class="btn" id="stop">${L("Стоп", "Stop")}</button>`;
  $("#body").innerHTML =
    `<div class="drives" style="margin-bottom:12px">${drives.map((d) => `<button class="drive ${d.path === drive ? "on" : ""}" data-d="${esc(d.path)}"><b>${esc(d.path)}</b><span class="muted">${L("свободно", "free")} ${size(d.free)} / ${size(d.total)}</span><div class="bar"><span style="--v:${1 - d.free / d.total}"></span></div></button>`).join("")}</div>
    <p id="count"></p><div class="list" id="tree"></div>`;
  const dock = () => {
    const n = marked.size;
    $("#dock").innerHTML =
      `<span class="note">${n ? L(`Выбрано: ${n}`, `Selected: ${n}`) : L("Отметьте файлы и папки справа", "Tick files and folders on the right")}</span>
      <div class="row"><button class="btn ghost" id="clr" ${n ? "" : "disabled"}>${L("Снять выбор", "Clear")}</button><button class="btn" id="unc" ${n ? "" : "disabled"}>${L("Разжать", "Uncompress")}</button><button class="btn" id="cmp" ${n ? "" : "disabled"}>${L("Сжать", "Compress")}</button><button class="btn primary" id="del" ${n ? "" : "disabled"}>${L("Удалить", "Delete")}</button></div>`;
    $("#clr").onclick = () => {
      marked.clear();
      draw();
    };
    $("#cmp").onclick = () => squeeze(false);
    $("#unc").onclick = () => squeeze(true);
    $("#del").onclick = remove;
  };
  const row = (n, box) => {
    const el = document.createElement("div");
    const locked = n.nodelete && n.locked;
    el.innerHTML = `<div class="node"><button class="chev" aria-label="open" ${n.kids ? "" : 'style="visibility:hidden"'}>${icon("chev")}</button>
      <span class="name" title="${esc(n.path)}">${icon(n.dir ? "folder" : "file")} ${esc(n.other ? L("Мелкие файлы меньше 1 МБ", "Small files under 1 MB") : n.name)}</span>
      <span class="size">${size(n.size)}</span><div class="bar" title="${Math.round(n.share * 100)}%"><span style="--v:${n.share}"></span></div>
      <button class="ex" title="${L("Показать в Проводнике", "Show in Explorer")}">${icon("open")}</button>
      <input type="checkbox" ${n.nodelete && n.locked ? "disabled" : ""} ${marked.has(n.path) && !n.other ? "checked" : ""} aria-label="${esc(n.name)}" title="${locked && !n.other ? L("Системный путь защищён", "Protected system path") : ""}"></div><div class="kids" hidden></div>`;
    const chev = $(".chev", el);
    const kids = $(".kids", el);
    const toggle = async () => {
      if (!kids.dataset.done) {
        kids.dataset.done = 1;
        (await api().children(n.id)).forEach((c) => row(c, kids));
      }
      kids.hidden = !kids.hidden;
      chev.classList.toggle("open", !kids.hidden);
    };
    chev.onclick = toggle;
    $("input", el).onchange = (e) => {
      e.target.checked ? marked.set(n.path, n.id) : marked.delete(n.path);
      dock();
    };
    $(".ex", el).onclick = () => api().explore(n.id);
    box.append(el);
    if (box.id === "tree" && n.kids) toggle();
  };
  const draw = () => {
    const t = $("#tree");
    if (!t) return;
    t.innerHTML = "";
    tree
      ? row(tree, t)
      : (t.innerHTML = `<p class="empty">${L("Выберите диск и нажмите «Сканировать»: самое крупное будет сверху.", "Pick a drive and press Scan: the biggest items come first.")}</p>`);
    dock();
  };
  const scan = async () => {
    const poll = setInterval(async () => {
      const c = $("#count");
      if (c) c.textContent = L("Просмотрено файлов: ", "Files checked: ") + (await api().scanned());
    }, 300);
    const r = await task(() => api().scan(drive));
    clearInterval(poll);
    if ($("#count")) $("#count").textContent = "";
    if (r) {
      tree = r;
      marked.clear();
      draw();
    }
  };
  const squeeze = async (undo) => {
    if (
      !(await modal(
        undo ? L("Разжать?", "Uncompress?") : L("Сжать?", "Compress?"),
        L("Не сжимайте базы данных и диски виртуальных машин.", "Avoid databases and virtual machine disks.") +
          "\n\n" +
          [...marked.keys()].join("\n"),
        { ok: undo ? L("Разжать", "Uncompress") : L("Сжать", "Compress") },
      ))
    )
      return;
    const r = await task(() => api().compress([...marked.values()], undo));
    if (r)
      modal(
        L("Готово", "Done"),
        `${L("До", "Before")}: ${size(r.before)}\n${L("После", "After")}: ${size(r.after)}\n${L("Экономия", "Saved")}: ${size(Math.max(r.before - r.after, 0))}${notes(r.notes)}`,
      );
  };
  const remove = async () => {
    const r = await modal(L("Удалить безвозвратно?", "Delete for good?"), [...marked.keys()].join("\n"), {
      ok: L("Удалить", "Delete"),
      checks: [{ text: L("Я понимаю, что это нельзя отменить", "I understand this cannot be undone"), required: true }],
    });
    if (!r) return;
    const res = await task(() => api().delete([...marked.values()], true));
    if (!res) return;
    tree = null;
    marked.clear();
    draw();
    modal(L("Готово", "Done"), `${L("Освобождено", "Freed")}: ${size(res.freed)}${notes(res.notes)}`);
  };
  view.querySelectorAll("[data-d]").forEach(
    (b) =>
      (b.onclick = () => {
        drive = b.dataset.d;
        tree = null;
        marked.clear();
        view.querySelectorAll("[data-d]").forEach((x) => x.classList.toggle("on", x === b));
        draw();
      }),
  );
  $("#sc").onclick = scan;
  $("#stop").onclick = () => api().cancel();
  draw();
}

async function restorePoint() {
  if (
    !(await modal(
      L("Точка восстановления", "Restore point"),
      L("Будет создана точка восстановления Windows.", "A Windows restore point will be created."),
      { ok: L("Создать", "Create") },
    ))
  )
    return;
  if (
    await task(async () => {
      await api().restore_point();
      return 1;
    })
  )
    toast(L("Точка восстановления создана", "Restore point created"));
}

async function checkUpdate(manual) {
  try {
    upd = await api().check_update();
  } catch (e) {
    if (manual)
      modal(
        L("Обновления", "Updates"),
        L(
          "Не удалось проверить обновления. Проверьте подключение к интернету.",
          "Could not check for updates. Check your internet connection.",
        ),
      );
    return;
  }
  drawStatus();
  if (!upd.available) {
    if (manual) toast(L("Установлена последняя версия", "You have the latest version"));
    return;
  }
  if (manual) showUpdate();
  else if (page !== "history") banner();
}

function banner() {
  document.querySelectorAll(".banner").forEach((b) => b.remove());
  if (!upd?.available) return;
  const b = document.createElement("div");
  b.className = "banner";
  b.innerHTML = `<span>${L("Доступна версия", "Version")} <b>${esc(upd.latest)}</b> ${L("", "is available")}</span><div class="row"><button class="btn ghost" id="bn">${L("Что нового", "What is new")}</button><button class="btn primary" id="bi">${L("Обновить", "Update")}</button></div>`;
  view.prepend(b);
  $("#bn", b).onclick = showUpdate;
  $("#bi", b).onclick = installUpdate;
}

async function showUpdate() {
  const r = await modal(
    `${L("Версия", "Version")} ${upd.latest}`,
    upd.notes || L("Описание не указано.", "No release notes."),
    { ok: L("Обновить сейчас", "Update now") },
  );
  if (r) installUpdate();
}

async function installUpdate() {
  const poll = setInterval(async () => {
    const p = await api().update_progress();
    $(".busy").title = Math.round(p * 100) + "%";
  }, 500);
  await task(() => api().install_update());
  clearInterval(poll);
}

function drawStatus() {
  $("#status").innerHTML =
    `<div class="line"><span class="dot ${admin ? "" : "off"}"></span>${admin ? L("Права администратора", "Administrator") : L("Без прав администратора", "Not elevated")}</div>
    <div class="line">v${esc(version)}</div>
    ${upd?.available ? `<button class="link" id="su">${L("Доступно обновление", "Update available")}: ${esc(upd.latest)}</button>` : `<button class="link" id="su">${L("Проверить обновления", "Check for updates")}</button>`}
    <button class="link" id="lang">${L("English", "Русский")}</button>`;
  $("#su").onclick = () => (upd?.available ? showUpdate() : checkUpdate(true));
  $("#lang").onclick = async () => {
    if (busy) return;
    await api().set_lang(LANG === "ru" ? "en" : "ru");
    await refresh();
    tree = null;
    junk = null;
    marked.clear();
    report = null;
    if (upd)
      upd = await api()
        .check_update()
        .catch(() => upd);
    nav();
    render();
  };
}

function nav() {
  $("nav").innerHTML = PAGES.map(([k, ru, en]) => `<button data-page="${k}">${icon(k)}${L(ru, en)}</button>`).join("");
  document.querySelectorAll("[data-page]").forEach((b) => (b.onclick = () => go(b.dataset.page)));
  drawStatus();
}

function render() {
  clearInterval(timer);
  document.querySelectorAll("[data-page]").forEach((b) => b.classList.toggle("on", b.dataset.page === page));
  PAGE[page]();
  if (upd?.available && page !== "history") banner();
}

function go(p) {
  page = p;
  render();
}

ready(async () => {
  await task(refresh);
  version = await api().version();
  admin = await api().admin();
  nav();
  render();
  checkUpdate(false);
});
