let path = "",
  opts = { desktop: true, start: true, auto: false };
const api = () => window.pywebview.api;
const step = (html) => {
  const s = $("#step");
  s.classList.remove("enter");
  void s.offsetWidth;
  s.innerHTML = html;
  s.classList.add("enter");
};
$("#side").innerHTML = '<div class="brand"><img src="icon.png" alt=""><h2>NovaOptimizer</h2></div>';

async function update() {
  const d = await api().defaults();
  LANG = d.lang;
  path = d.path;
  step(
    `<h1>${L("Обновление", "Updating")} ${esc(d.version)}</h1><div class="bar"><span id="fill"></span></div><p id="what"></p>`,
  );
  try {
    await api().install(path, {}, LANG);
  } catch (e) {
    return step(`<h1>${L("Не получилось", "That did not work")}</h1><p>${esc(e.message || String(e))}</p>`);
  }
  const poll = async () => {
    const s = await api().status();
    if (s.error) return step(`<h1>${L("Не получилось", "That did not work")}</h1><p>${esc(s.error)}</p>`);
    $("#fill").style.setProperty("--v", s.progress);
    $("#what").textContent = s.step;
    s.done ? api().finish(true) : setTimeout(poll, 200);
  };
  poll();
}
function language() {
  step(
    `<h1>Выберите язык</h1><p>Choose your language</p><div class="big"><button class="btn" data-l="ru">Русский</button><button class="btn" data-l="en">English</button></div>`,
  );
  document.querySelectorAll("[data-l]").forEach(
    (b) =>
      (b.onclick = () => {
        LANG = b.dataset.l;
        options();
      }),
  );
}
async function options(error) {
  if (!path) path = (await api().defaults()).path;
  const check = (k, t, off) =>
    `<label><input type="checkbox" data-o="${k}" ${k === "app" || opts[k] ? "checked" : ""} ${off ? "disabled" : ""}>${t}</label>`;
  step(`<h1>${L("Куда установить", "Where to install")}</h1>${error ? `<div class="card">${esc(error)}</div>` : ""}
  <div class="row" style="flex-wrap:nowrap"><input type="text" id="path" value="${esc(path)}" aria-label="path"><button class="btn" id="browse">${L("Обзор", "Browse")}</button></div>
  <p id="space"></p>
  ${check("app", L("Приложение NovaOptimizer", "NovaOptimizer app"), true)}${check("desktop", L("Ярлык на Рабочем столе", "Desktop shortcut"))}
  ${check("start", L("Ярлык в меню «Пуск»", "Start menu shortcut"))}${check("auto", L("Запускать при входе (только из Program Files)", "Run at sign-in (Program Files only)"))}
  <div class="row foot"><button class="btn" id="back">${L("Назад", "Back")}</button><button class="btn primary" id="go">${L("Установить", "Install")}</button></div>`);
  const space = async () => {
    const s = await api().space(path);
    $("#space").textContent = `${L("Свободно", "Free")} ${size(s.free)}, ${L("нужно", "needed")} ${size(s.need)}`;
    $("#go").disabled = s.free < s.need;
  };
  $("#path").onchange = (e) => {
    path = e.target.value;
    space();
  };
  $("#browse").onclick = async () => {
    const p = await api().browse();
    if (p) {
      path = $("#path").value = p;
      space();
    }
  };
  document.querySelectorAll("[data-o]").forEach((c) => (c.onchange = () => (opts[c.dataset.o] = c.checked)));
  $("#back").onclick = language;
  $("#go").onclick = install;
  space();
}
async function install() {
  path = $("#path").value;
  try {
    await api().install(path, opts, LANG);
  } catch (e) {
    return options(e.message || String(e));
  }
  step(`<h1>${L("Устанавливаю", "Installing")}</h1><div class="bar"><span id="fill"></span></div><p id="what"></p>`);
  const poll = async () => {
    const s = await api().status();
    if (s.error) return options(s.error);
    $("#fill").style.setProperty("--v", s.progress);
    $("#what").textContent = s.step;
    s.done ? setTimeout(finish, 700) : setTimeout(poll, 200);
  };
  poll();
}
function finish() {
  step(`<h1>${L("Готово", "All set")}</h1><p>${L("NovaOptimizer установлен в", "NovaOptimizer is installed in")} ${esc(path)}</p>
  <label><input type="checkbox" id="run" checked>${L("Запустить NovaOptimizer", "Launch NovaOptimizer")}</label>
  <div class="row foot"><button class="btn primary" id="end">${L("Завершить", "Finish")}</button></div>`);
  $("#end").onclick = () => api().finish($("#run").checked);
}
ready(async () => {
  (await api().defaults()).update ? update() : language();
});
