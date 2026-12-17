const api=()=>window.pywebview.api;
const ICONS={home:'M3 11 12 4l9 7M5 10v10h14V10',presets:'M12 3l9 5-9 5-9-5ZM3 13l9 5 9-5',tweaks:'M4 7h10M18 7h2M4 17h2M10 17h10M16 4v6M8 14v6',
smart:'M3 12h4l3-8 4 16 3-8h4',drivers:'M7 7h10v10H7ZM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4',clean:'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
history:'M4 12a8 8 0 1 0 3-6L4 8M4 3v5h5M12 8v5l3 2',folder:'M3 6h6l2 2h10v11H3Z',file:'M6 3h8l4 4v14H6ZM14 3v5h4',chev:'M9 6l6 6-6 6',open:'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6'};
const icon=n=>`<svg class="i" viewBox="0 0 24 24"><path d="${ICONS[n]}"/></svg>`;
const PAGES=[['home','Обзор','Overview'],['presets','Конфиги','Presets'],['tweaks','Твики','Tweaks'],['smart','Анализ ПК','PC analysis'],['drivers','Драйверы','Drivers'],['clean','Очистка','Cleanup'],['history','История','History']];
let S=null, page='home', cat='all', query='', picked=new Set(), busy=0, timer=0;
let drivers=[], dfilter='all', dquery='', tree=null, marked=new Map(), mode='light', report=null;
const view=$('#view');

function toast(text){const t=document.createElement('div');t.className='toast';t.setAttribute('role','status');t.textContent=text;document.querySelectorAll('.toast').forEach(x=>x.remove());document.body.append(t);setTimeout(()=>{t.classList.add('out');setTimeout(()=>t.remove(),400)},4200)}
async function task(fn){busy++;$('.busy').classList.add('on');try{return await fn()}catch(e){modal(L('Не получилось','That did not work'),e.message||String(e))}finally{if(!--busy)$('.busy').classList.remove('on')}}
function modal(title,text,{ok,checks=[],danger}={}){return new Promise(done=>{
  const v=document.createElement('div');v.className='veil';
  v.innerHTML=`<div class="modal" role="dialog" aria-modal="true"><h2>${esc(title)}</h2><div class="body">${esc(text)}</div>
  ${checks.map((c,i)=>`<label><input type="checkbox" data-c="${i}" ${c.on?'checked':''}>${esc(c.text)}</label>`).join('')}
  <div class="row">${ok?`<button class="btn" data-no>${L('Отмена','Cancel')}</button>`:''}<button class="btn primary" data-yes>${esc(ok||L('Понятно','Got it'))}</button></div></div>`;
  document.body.append(v);
  const yes=$('[data-yes]',v), boxes=[...v.querySelectorAll('[data-c]')];
  const gate=()=>yes.disabled=boxes.some((b,i)=>checks[i].required&&!b.checked);
  boxes.forEach(b=>b.onchange=gate);gate();
  const close=r=>{v.remove();removeEventListener('keydown',key);done(r)};
  const key=e=>e.key==='Escape'&&close(null);addEventListener('keydown',key);
  yes.onclick=()=>close(boxes.map(b=>b.checked));
  if(ok)$('[data-no]',v).onclick=()=>close(null);
  (ok?$('[data-no]',v):yes).focus();
})}
const byId=id=>S.tweaks.find(t=>t.id===id);
async function refresh(){S=await api().state();LANG=S.lang}
function head(title,sub,actions=''){return `<div class="head"><div><h1>${title}</h1><p>${sub}</p></div><div class="row">${actions}</div></div>`}

async function apply(ids,title){
  const todo=ids.filter(i=>byId(i)&&!byId(i).on);
  if(!todo.length) return toast(L('Всё из этого списка уже применено','Everything here is already applied'));
  const risky=todo.filter(i=>byId(i).level===2);
  const checks=[{text:L('Сначала создать точку восстановления','Create a restore point first'),on:risky.length>0||todo.length>10}];
  if(risky.length) checks.push({text:L('Я понимаю, что часть функций Windows перестанет работать','I understand some Windows features will stop working'),required:true});
  const list=todo.map(i=>{const t=byId(i);return `${t.level===2?'⚠':'•'} ${t.name}${t.level===2?' — '+t.impact:''}`}).join('\n');
  const r=await modal(title,list,{ok:L(`Применить (${todo.length})`,`Apply (${todo.length})`),checks});
  if(!r) return;
  const res=await task(()=>api().apply(todo,r[0]));
  await refresh(); picked.clear(); render(false);
  if(!res) return;
  res.errors.length?modal(L('Применено не всё','Some changes failed'),res.errors.join('\n')):toast(L('Применено. Часть изменений заработает после перезагрузки.','Applied. Some changes need a reboot.'));
}
async function revert(ids){
  if(!ids.length) return toast(L('Откатывать нечего','Nothing to revert'));
  if(!await modal(L('Вернуть как было?','Undo changes?'),L(`Будет восстановлено настроек: ${ids.length}`,`Settings to restore: ${ids.length}`),{ok:L('Вернуть','Undo')})) return;
  const res=await task(()=>api().revert(ids));
  await refresh(); render(false);
  if(res) res.errors.length?modal(L('Вернулось не всё','Some were not restored'),res.errors.join('\n')):toast(L(`Восстановлено: ${res.count}`,`Restored: ${res.count}`));
}

const PAGE={
home(){
  view.innerHTML=`<div class="hero"><div class="hero-text"><h1>${L('Тихая и быстрая Windows','A calm, quick Windows')}</h1><p>${L('Выберите конфиг или настройте всё вручную. Каждое изменение можно вернуть.','Pick a preset or tune by hand. Every change can be undone.')}</p>
  <div class="row"><button class="btn primary" id="go">${L('Выбрать конфиг','Choose a preset')}</button><button class="btn" id="rp">${L('Точка восстановления','Restore point')}</button></div></div>
  <div class="ring glass" id="ring"><div><b id="ram">—</b><span class="muted">${L('памяти занято','memory in use')}</span></div></div></div>
  <div class="meters">${[['cpu','Процессор','CPU'],['disk','Системный диск','System drive'],['on','Активные твики','Active tweaks']].map(([k,ru,en])=>`<div class="card meter"><span class="muted">${L(ru,en)}</span><br><b id="${k}">—</b><div class="bar"><span id="${k}b"></span></div></div>`).join('')}</div>
  <div class="card"><dl class="specs" id="specs"><dt>${L('Система','System')}</dt><dd>${L('Читаю…','Reading…')}</dd></dl></div>`;
  $('#go').onclick=()=>go('presets');
  $('#rp').onclick=async()=>{if(await modal(L('Точка восстановления','Restore point'),L('Защита системного диска будет включена, если выключена, и создастся точка восстановления.','System protection will be turned on if needed and a restore point created.'),{ok:L('Создать','Create')}))
    if(await task(async()=>{await api().restore_point();return 1})) toast(L('Точка восстановления создана','Restore point created'))};
  const put=(k,text,v)=>{const e=$('#'+k);if(!e)return;e.textContent=text;const b=$('#'+k+'b');if(b)b.style.setProperty('--v',v)};
  const tick=async()=>{const d=await api().live();if(page!=='home')return;put('ram',Math.round(d.ram)+'%');$('#ring').style.setProperty('--p',d.ram);
    put('cpu',Math.round(d.cpu)+'%',d.cpu/100);put('disk',Math.round(d.disk)+'%',d.disk/100);const n=S.tweaks.filter(t=>t.on).length;put('on',`${n} / ${S.tweaks.length}`,n/S.tweaks.length)};
  tick();timer=setInterval(tick,2000);
  api().summary().then(i=>{const names={OS:L('Система','System'),Build:L('Сборка','Build'),CPU:L('Процессор','CPU'),GPU:L('Видеокарта','GPU'),RAM:L('Память','Memory'),Disk:L('Диск','Drive')};
    if($('#specs'))$('#specs').innerHTML=Object.entries(i).map(([k,v])=>`<dt>${names[k]||esc(k)}</dt><dd>${esc(v)}</dd>`).join('')});
},
presets(){
  view.innerHTML=head(L('Готовые конфиги','Presets'),L('Перед применением покажу весь список изменений.','You see the full list of changes before anything happens.'))+
  `<div class="presets">${S.presets.map(p=>{const on=p.ids.filter(i=>byId(i).on).length, backed=p.ids.filter(i=>byId(i).backed).length;return `<div class="card preset ${p.key}">
  <h2>${esc(p.name)}</h2><p>${esc(p.desc)}</p><div><span class="muted">${L(`Включено ${on} из ${p.ids.length}`,`${on} of ${p.ids.length} active`)}</span><div class="bar"><span style="--v:${on/p.ids.length}"></span></div></div>
  <div class="row"><button class="btn primary" data-apply="${p.key}" ${on===p.ids.length?'disabled':''}>${on===p.ids.length?L('Применён','Applied'):L('Применить','Apply')}</button>${backed?`<button class="btn" data-undo="${p.key}">${L('Вернуть','Undo')}</button>`:''}</div></div>`}).join('')}</div>`;
  const get=k=>S.presets.find(p=>p.key===k);
  view.querySelectorAll('[data-apply]').forEach(b=>b.onclick=()=>{const p=get(b.dataset.apply);apply(p.ids,p.name)});
  view.querySelectorAll('[data-undo]').forEach(b=>b.onclick=()=>revert(get(b.dataset.undo).ids.filter(i=>byId(i).backed)));
},
tweaks(){
  view.innerHTML=head(L('Твики Windows','Windows tweaks'),L(`Всего ${S.tweaks.length}. Переключатель применяет сразу.`,`${S.tweaks.length} total. A switch applies at once.`),
    `<button class="btn" id="rec">${L('Отметить рекомендуемые','Select recommended')}</button><button class="btn" id="none">${L('Снять выбор','Clear')}</button>`)+
  `<input type="text" id="q" placeholder="${L('Поиск по названию или описанию','Search by name or description')}" value="${esc(query)}">
  <div class="chips">${Object.entries(S.cats).map(([k,n])=>`<button class="chip ${k===cat?'on':''}" data-cat="${k}">${esc(n)} ${S.tweaks.filter(t=>k==='all'||t.cat===k).length}</button>`).join('')}</div>
  <div class="list"></div><div id="dock"></div>`;
  const dock=()=>{$('#dock').innerHTML=picked.size?`<div class="dock"><span>${L(`Выбрано: ${picked.size}`,`Selected: ${picked.size}`)}</span><button class="btn primary" id="do">${L('Применить выбранное','Apply selected')}</button></div>`:'';
    if(picked.size)$('#do').onclick=()=>apply([...picked],L('Применить выбранное','Apply selected'))};
  const list=()=>{const q=query.toLowerCase();
    $('.list').innerHTML=S.tweaks.filter(t=>(cat==='all'||t.cat===cat)&&`${t.name} ${t.impact} ${t.id}`.toLowerCase().includes(q)).map(t=>
    `<div class="tweak"><input type="checkbox" data-pick="${t.id}" ${picked.has(t.id)?'checked':''} aria-label="${esc(t.name)}"><div><h3>${esc(t.name)}</h3><p>${esc(t.impact)}</p></div>
    <span class="tag l${t.level}">${esc(t.risk)}</span><input type="checkbox" class="switch" data-sw="${t.id}" ${t.on?'checked':''} aria-label="${esc(t.name)}"></div>`).join('')||`<p>${L('Ничего не нашлось. Измените запрос или категорию.','Nothing found. Try another search or category.')}</p>`;
    view.querySelectorAll('[data-pick]').forEach(c=>c.onchange=()=>{c.checked?picked.add(c.dataset.pick):picked.delete(c.dataset.pick);dock()});
    view.querySelectorAll('[data-sw]').forEach(s=>s.onchange=()=>toggle(s));
  };
  $('#q').oninput=e=>{query=e.target.value;list()};
  view.querySelectorAll('[data-cat]').forEach(b=>b.onclick=()=>{cat=b.dataset.cat;view.querySelectorAll('[data-cat]').forEach(x=>x.classList.toggle('on',x===b));list()});
  $('#rec').onclick=()=>{picked=new Set(S.presets[0].ids);list();dock()};
  $('#none').onclick=()=>{picked.clear();list();dock()};
  list();dock();
},
smart(){
  view.innerHTML=head(L('Анализ ПК','PC analysis'),L('Что сейчас занимает ресурсы и что изменилось после настройки.','What uses resources now and what changed after tuning.'),
    `<button class="btn primary" id="scan">${L('Сканировать','Scan')}</button><button class="btn" id="cmp">${L('Замерить «после»','Measure after')}</button>`)+`<div id="out"></div>`;
  const cmp=(b,a)=>b?`<div class="card table"><table><tr><th></th><th>${L('До','Before')} ${esc(b.time)}</th><th>${L('После','After')} ${esc(a.time)}</th></tr>${[['ram',L('Память, ГБ','Memory, GB')],['procs',L('Процессы','Processes')],['plan',L('План питания','Power plan')]].map(([k,n])=>`<tr><td>${n}</td><td>${esc(b[k])}</td><td>${esc(a[k])}</td></tr>`).join('')}</table></div>`:`<p>${L('Замера «до» пока нет. Он делается при первом применении конфига.','No baseline yet. It is taken when you first apply a preset.')}</p>`;
  const show=()=>{if(!report||!$('#out'))return;const r=report;
    $('#out').innerHTML=`<div class="meters"><div class="card meter"><span class="muted">${L('План питания','Power plan')}</span><br><h2>${esc(r.plan)}</h2></div><div class="card meter"><span class="muted">${L('Процессов','Processes')}</span><br><b>${r.now.procs}</b></div><div class="card meter"><span class="muted">${L('Памяти занято, ГБ','Memory used, GB')}</span><br><b>${r.now.ram}</b></div></div>
    <div class="card table"><table><tr><th>${L('Тяжёлые процессы','Heavy processes')}</th><th>PID</th><th>MB</th></tr>${r.heavy.map(p=>`<tr><td>${esc(p.name)}</td><td>${p.pid}</td><td>${p.mb}</td></tr>`).join('')}</table></div>
    ${r.laptop?`<p>${L('Это ноутбук: настройки производительности быстрее разряжают батарею.','This is a laptop: performance settings drain the battery faster.')}</p>`:''}
    <div class="row" style="margin-top:14px">${['safe','optimize','game','hard'].map(k=>{const p=S.presets.find(x=>x.key===k);return `<button class="btn" data-p="${k}">${esc(p.name)}: ${p.ids.filter(i=>!byId(i).on).length}</button>`}).join('')}</div>`;
    view.querySelectorAll('[data-p]').forEach(b=>b.onclick=()=>{const p=S.presets.find(x=>x.key===b.dataset.p);apply(p.ids,p.name)})};
  $('#scan').onclick=async()=>{const r=await task(()=>api().analyze());if(r){report=r;show()}};
  $('#cmp').onclick=async()=>{const r=await task(()=>api().compare());if(r&&$('#out'))$('#out').innerHTML=cmp(r.before,r.after)};
  show();
},
drivers(){
  view.innerHTML=head(L('Драйверы','Drivers'),L('Старыми считаются сторонние драйверы старше трёх лет.','Third party drivers older than three years count as old.'),
    `<button class="btn primary" id="scan">${L('Сканировать','Scan')}</button><button class="btn" id="pnp">${L('Найти новые устройства','Detect new devices')}</button><button class="btn" id="dm">${L('Диспетчер устройств','Device Manager')}</button>`)+
  `<input type="text" id="q" placeholder="${L('Поиск устройства','Search devices')}" value="${esc(dquery)}"><div class="chips">${[['all',L('Все','All')],['bad',L('Проблемные и старые','Problem and old')],['hw',L('Видео, сеть, чипсет','Video, network, chipset')]].map(([k,n])=>`<button class="chip ${k===dfilter?'on':''}" data-f="${k}">${n}</button>`).join('')}
  ${['NVIDIA','AMD','Intel'].map(n=>`<button class="chip" data-v="${n}">${L('Сайт','Site of')} ${n}</button>`).join('')}</div><div class="card table" id="t"></div>`;
  const names={ok:['OK','OK',0],bad:['Проблема','Problem',2],old:['Старый или нет данных','Old or no data',1]};
  const list=()=>{if(!$('#t'))return;const rows=drivers.filter(r=>(dfilter!=='bad'||r.status!=='ok')&&(dfilter!=='hw'||['DISPLAY','NET','SYSTEM'].includes((r.cls||'').toUpperCase()))&&`${r.name} ${r.maker} ${r.cls} ${r.ver}`.toLowerCase().includes(dquery.toLowerCase()));
    $('#t').innerHTML=rows.length?`<table><tr><th>${L('Устройство','Device')}</th><th>${L('Производитель, класс','Maker, class')}</th><th>${L('Версия','Version')}</th><th>${L('Дата','Date')}</th><th>${L('Статус','Status')}</th></tr>${rows.map(r=>`<tr><td>${esc(r.name)}</td><td>${esc(r.maker||'?')}, ${esc(r.cls||'?')}</td><td>${esc(r.ver||'—')}</td><td>${esc(r.date||'—')}</td><td><span class="tag l${names[r.status][2]}">${L(names[r.status][0],names[r.status][1])}</span></td></tr>`).join('')}</table>`:`<p style="padding:12px">${drivers.length?L('Ничего не нашлось.','Nothing found.'):L('Нажмите «Сканировать», чтобы увидеть устройства.','Press Scan to list devices.')}</p>`};
  $('#scan').onclick=async()=>{const r=await task(()=>api().drivers());if(r){drivers=r;list()}};
  $('#pnp').onclick=async()=>{const r=await task(()=>api().rescan());if(r!==undefined)modal('pnputil',r)};
  $('#dm').onclick=()=>task(()=>api().device_manager());
  $('#q').oninput=e=>{dquery=e.target.value;list()};
  view.querySelectorAll('[data-f]').forEach(b=>b.onclick=()=>{dfilter=b.dataset.f;view.querySelectorAll('[data-f]').forEach(x=>x.classList.toggle('on',x===b));list()});
  view.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>api().vendor(b.dataset.v));
  list();
},
clean(){
  const modes=[['light',L('Лёгкая','Light'),L('Старые временные файлы, эскизы, дампы','Old temp files, thumbnails, dumps')],['normal',L('Обычная','Normal'),L('Плюс кэш браузеров и Корзина','Plus browser caches and Recycle Bin')],
    ['aggressive',L('Агрессивная','Aggressive'),L('Плюс кэш обновлений и отмеченное в дереве','Plus update cache and ticked items')],['compress',L('Сжатие','Compress'),L('NTFS-сжатие отмеченного','NTFS compression of ticked items')]];
  view.innerHTML=head(L('Очистка и место','Cleanup and space'),L('Удалённое здесь не восстанавливается.','Anything deleted here is gone for good.'))+
  `<div class="seg">${modes.map(([k,n,d])=>`<button class="card ${k===mode?'on':''}" data-m="${k}"><h3>${n}</h3><p>${d}</p></button>`).join('')}</div>
  <div class="row"><button class="btn primary" id="run">${L('Запустить','Run')}</button><button class="btn" id="est">${L('Оценить объём','Estimate')}</button><button class="btn" id="unc">${L('Разжать отмеченное','Uncompress ticked')}</button></div>
  <div class="head" style="margin:24px 0 10px"><h2>${L('Что занимает место','What takes up space')}</h2><div class="row"><button class="btn" id="sc">${L('Сканировать диск C:','Scan drive C:')}</button><button class="btn" id="pick">${L('Выбрать папку','Pick folder')}</button><button class="btn" id="stop">${L('Остановить','Stop')}</button></div></div>
  <p id="count"></p><div class="card" id="tree"></div>`;
  const row=(n,box)=>{const el=document.createElement('div');
    el.innerHTML=`<div class="node"><button class="chev" aria-label="open" ${n.kids?'':'style="visibility:hidden"'}>${icon('chev')}</button>
    <input type="checkbox" ${n.locked?'disabled':''} ${marked.has(n.path)&&!n.other?'checked':''} aria-label="${esc(n.name)}" title="${n.locked&&!n.other?L('Системный путь защищён','Protected system path'):''}">
    <span class="name" title="${esc(n.path)}">${icon(n.dir?'folder':'file')} ${esc(n.other?L('Мелкие файлы меньше 1 МБ','Small files under 1 MB'):n.name)}</span><span>${size(n.size)}</span>
    <div class="bar" title="${Math.round(n.share*100)}%"><span style="--v:${n.share}"></span></div><button class="ex" title="${L('Показать в Проводнике','Show in Explorer')}">${icon('open')}</button></div><div class="kids" hidden></div>`;
    const chev=$('.chev',el), kids=$('.kids',el);
    const toggle=async()=>{if(!kids.dataset.done){kids.dataset.done=1;(await api().children(n.id)).forEach(c=>row(c,kids))}kids.hidden=!kids.hidden;chev.classList.toggle('open',!kids.hidden)};
    chev.onclick=toggle;$('input',el).onchange=e=>e.target.checked?marked.set(n.path,n.id):marked.delete(n.path);$('.ex',el).onclick=()=>api().explore(n.id);
    box.append(el);if(box.id==='tree'&&n.kids)toggle()};
  const draw=()=>{const t=$('#tree');if(!t)return;t.innerHTML='';tree?row(tree,t):t.innerHTML=`<p>${L('Отсканируйте диск или папку: крупное окажется сверху.','Scan a drive or folder: the biggest items come first.')}</p>`};
  const scan=async root=>{const poll=setInterval(async()=>{const c=$('#count');if(c)c.textContent=L('Просмотрено файлов: ','Files checked: ')+await api().scanned()},300);
    const r=await task(()=>api().scan(root));clearInterval(poll);if($('#count'))$('#count').textContent='';if(r){tree=r;marked.clear();draw()}};
  view.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>{mode=b.dataset.m;view.querySelectorAll('[data-m]').forEach(x=>x.classList.toggle('on',x===b))});
  $('#sc').onclick=()=>scan(null);$('#pick').onclick=async()=>{const p=await api().pick_folder();if(p)scan(p)};$('#stop').onclick=()=>api().cancel();
  const notes=a=>a.length?'\n\n'+a.join('\n'):'';
  const squeeze=async undo=>{if(!marked.size)return toast(L('Отметьте папки или файлы в дереве','Tick folders or files in the tree'));
    if(!await modal(undo?L('Разжать?','Uncompress?'):L('Сжать?','Compress?'),L('Не сжимайте базы данных и диски виртуальных машин.','Avoid databases and virtual machine disks.')+'\n\n'+[...marked.keys()].join('\n'),{ok:L('Продолжить','Continue')}))return;
    const r=await task(()=>api().compress([...marked.values()],undo));
    if(r)modal(L('Готово','Done'),`${L('До','Before')}: ${size(r.before)}\n${L('После','After')}: ${size(r.after)}\n${L('Экономия','Saved')}: ${size(Math.max(r.before-r.after,0))}${notes(r.notes)}`)};
  $('#unc').onclick=()=>squeeze(true);
  $('#est').onclick=async()=>{if(mode==='compress')return toast(L('Экономия видна после сжатия','Savings show after compression'));const n=await task(()=>api().estimate(mode));if(n!==undefined)toast(L('Можно удалить без учёта Корзины: ','Removable, excluding Recycle Bin: ')+size(n))};
  $('#run').onclick=async()=>{if(mode==='compress')return squeeze(false);
    const hard=mode==='aggressive';
    const text={light:L('Удалить старые временные файлы, эскизы и дампы?','Delete old temp files, thumbnails and dumps?'),normal:L('Очистятся временные файлы, кэш браузеров и вся Корзина. Закройте браузеры.','Temp files, browser caches and the whole Recycle Bin will be emptied. Close your browsers.'),
      aggressive:L('Безвозвратно удалится всё из обычного режима, кэш обновлений, старые компоненты и отмеченное:','This permanently deletes everything in Normal, the update cache, old components and:')+'\n'+([...marked.keys()].join('\n')||L('(в дереве ничего не отмечено)','(nothing ticked)'))}[mode];
    if(!await modal(hard?L('Предупреждение','Warning'):L('Очистка','Cleanup'),text,{ok:L('Удалить','Delete'),checks:hard?[{text:L('Я понимаю, что это нельзя отменить','I understand this cannot be undone'),required:true}]:[]}))return;
    const r=await task(()=>api().clean(mode,[...marked.values()],hard));
    if(!r)return;if(hard){tree=null;marked.clear();draw()}
    modal(L('Очистка завершена','Cleanup finished'),`${L('Освобождено файлами','Freed by files')}: ${size(r.freed)}\n${L('Пропущено занятых','Skipped locked files')}: ${r.skipped}${notes(r.notes)}`)};
  draw();
},
async history(){
  const h=await api().history();if(page!=='history')return;
  view.innerHTML=head(L('История и откат','History and undo'),L('Всё, что программа изменила и может вернуть.','Everything the app changed and can restore.'),h.items.length?`<button class="btn" id="all">${L('Вернуть всё','Undo all')}</button>`:'')+
  `<div class="card table">${h.items.length?`<table><tr><th>${L('Твик','Tweak')}</th><th>${L('Применён','Applied')}</th><th></th></tr>${h.items.map(i=>`<tr><td>${esc(i.name)}</td><td>${esc(i.time)}</td><td><button class="btn" data-r="${i.id}">${L('Вернуть','Undo')}</button></td></tr>`).join('')}</table>`:`<p style="padding:12px">${L('Пока пусто. Примените конфиг или твик, и он появится здесь.','Nothing yet. Apply a preset or tweak and it will show up here.')}</p>`}</div>
  <h2 style="margin:20px 0 10px">${L('Журнал действий','Activity log')}</h2><div class="card"><pre>${esc(h.log)}</pre></div>`;
  view.querySelectorAll('[data-r]').forEach(b=>b.onclick=()=>revert([b.dataset.r]));
  if(h.items.length)$('#all').onclick=()=>revert(h.items.map(i=>i.id));
}};

async function toggle(s){
  const id=s.dataset.sw, t=byId(id), on=s.checked;
  if(busy){s.checked=!on;return toast(L('Дождитесь окончания задачи','Wait for the current task'))}
  if(on&&t.level===2&&!await modal(t.name,t.impact,{ok:L('Всё равно включить','Turn on anyway')})){s.checked=false;return}
  if(!on&&!t.backed){s.checked=true;return toast(L('Так было ещё до программы, вернуть нечего','This was set before the app, nothing to restore'))}
  const res=await task(()=>on?api().apply([id]):api().revert([id]));
  await refresh();const now=byId(id);s.checked=now.on;
  if(res&&res.errors.length)modal(t.name,res.errors.join('\n'));else if(res)toast(on?L('Включено: ','On: ')+t.name:L('Возвращено: ','Restored: ')+t.name);
}
function nav(){
  $('nav').innerHTML=`<span class="glider"></span>`+PAGES.map(([k,ru,en])=>`<button data-page="${k}">${icon(k)}${L(ru,en)}</button>`).join('');
  document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>go(b.dataset.page));
  $('#lang').textContent=L('English','Русский');
}
function render(animate=true){
  clearInterval(timer);
  const i=PAGES.findIndex(p=>p[0]===page);
  $('.glider').style.transform=`translateY(${i*46}px)`;
  document.querySelectorAll('[data-page]').forEach(b=>b.classList.toggle('on',b.dataset.page===page));
  view.classList.remove('enter');if(animate){void view.offsetWidth;view.classList.add('enter');view.scrollTop=0}
  PAGE[page]();
}
function go(p){page=p;render()}
$('#lang').onclick=async()=>{if(busy)return;await api().set_lang(LANG==='ru'?'en':'ru');await refresh();tree=null;marked.clear();report=null;nav();render()};
ready(async()=>{await task(refresh);nav();render()});
