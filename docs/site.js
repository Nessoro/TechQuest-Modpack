document.addEventListener("DOMContentLoaded", function(){
/* TechQuest static community hub — no backend, no credentials stored. */
'use strict';
const REPO = 'Nessoro/TechQuest-Modpack';
const GH = `https://github.com/${REPO}`;
const ISSUES = `${GH}/issues`;
const DEFAULT_CATEGORY = 'all';
const LABELS = {bug:'bug', mod:'enhancement'};
const mods = Array.isArray(window.TQ_MODS) ? window.TQ_MODS : [];
let selectedCategory = DEFAULT_CATEGORY;
let query = '';
let expanded = false;

function create(tag, className, textValue) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (textValue != null) node.textContent = textValue;
  return node;
}

function initLinks() {
  document.querySelectorAll('[data-repo-link]').forEach(a=>a.href=GH);
  document.querySelectorAll('[data-issues-link]').forEach(a=>a.href=ISSUES);
  document.querySelector('#mod-counter').textContent = String(mods.length);
  const pack = window.TQ_PACK || {};
  document.querySelectorAll('[data-pack-version]').forEach(node => node.textContent = pack.version || 'alpha');
  document.querySelectorAll('[data-minecraft]').forEach(node => node.textContent = `Java ${pack.minecraft || '1.21.1'}`);
  document.querySelectorAll('[data-neoforge]').forEach(node => node.textContent = `NeoForge ${pack.neoforge || '21.1.264'}`);
}
function filteredMods() {
  return mods.filter(mod=>{
    const categoryMatch = selectedCategory === 'all' ||
      (selectedCategory === 'other' ? !['Технологии','RPG','Мобы','Мир'].includes(mod.group) : mod.group === selectedCategory);
    return categoryMatch && (mod.name + ' ' + mod.group + ' ' + mod.description).toLowerCase().includes(query.toLowerCase());
  });
}
function renderMods() {
  const grid = document.querySelector('#mods-grid');
  grid.replaceChildren();
  const filtered = filteredMods();
  const limited = !expanded && !query && selectedCategory === 'all';
  for (const mod of limited ? filtered.slice(0, 6) : filtered) {
    const card = create('article','mod-card');
    const top = create('div','mod-card-top');
    top.append(create('span','category',mod.group));
    top.append(create('span','required'+(mod.required?'':' optional'),mod.required?'ОСНОВА':'КОМПОНЕНТ / КАНДИДАТ'));
    card.append(top,create('h3','',mod.name),create('p','',mod.description||'Совместимость будет проверена перед включением в релиз.'));
    if(mod.url){const link=create('a','', 'Страница проекта →');link.href=mod.url;link.target='_blank';link.rel='noopener noreferrer';card.append(link)}
    grid.append(card);
  }
  if(!filtered.length) grid.append(create('p','empty','Ничего не найдено. Попробуй другой запрос.'));
  document.querySelector('#mod-counter').textContent = String(filtered.length);
  const more = document.querySelector('#show-all-mods');
  more.classList.toggle('hide', !limited || filtered.length <= 6);
  more.textContent = `Показать все ${mods.length} позиций ↓`;
}
function setupSearch() {
  document.querySelector('#mod-search').addEventListener('input',e=>{query=e.target.value.trim();renderMods()});
  document.querySelectorAll('[data-category]').forEach(button=>button.addEventListener('click',()=>{
    selectedCategory=button.dataset.category;
    document.querySelectorAll('[data-category]').forEach(b=>{
      b.classList.toggle('active',b===button);
      b.setAttribute('aria-pressed',String(b===button));
    });
    renderMods();
  }));
  document.querySelector('#show-all-mods').addEventListener('click',()=>{expanded=true;renderMods()});
}
function safeField(form, name){return String(new FormData(form).get(name)||'').trim()}
function issueDraft(title, body, label){
  const params = new URLSearchParams({title, body, labels:label});
  return `${ISSUES}/new?${params.toString()}`;
}
function setupForms(){
  const bug = document.querySelector('#bug-form');
  const mod = document.querySelector('#mod-form');
  bug.addEventListener('submit',e=>{
    e.preventDefault();
    if(!bug.reportValidity())return;
    const title=safeField(bug,'title');
    const body=[
      '## Описание ошибки',safeField(bug,'details'),'',
      '## Затронутый мод',safeField(bug,'mod')||'Неизвестно','',
      '## Версия / ссылка на лог',safeField(bug,'logs')||'Не указано','',
      '## Окружение','Minecraft 1.21.1 / NeoForge — TechQuest','',
      '> Перед публикацией удалите из логов пароли, токены, IP-адреса и личные данные.'
    ].join('\n');
    window.open(issueDraft(`[Баг] ${title}`,body,LABELS.bug),'_blank','noopener,noreferrer');
  });
  mod.addEventListener('submit',e=>{
    e.preventDefault();
    if(!mod.reportValidity())return;
    const title=safeField(mod,'title');
    const link=safeField(mod,'url');
    const body=['## Название',title,'','## Ссылка на мод',link||'Не указана','','## Почему стоит добавить',safeField(mod,'details'),'','## Совместимость',safeField(mod,'compat')||'Неизвестно','','> Запрос — предложение, добавление мода не гарантируется.'].join('\n');
    window.open(issueDraft(`[Мод] ${title}`,body,LABELS.mod),'_blank','noopener,noreferrer');
  });
}
function relativeDate(iso){
  const d=new Date(iso);
  if(Number.isNaN(d.getTime()))return '';
  return d.toLocaleDateString('ru-RU',{year:'numeric',month:'short',day:'numeric'});
}
async function renderIssues(){
  const feed=document.querySelector('#issues-feed');
  try{
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),8000);
    let response;
    try{response=await fetch(`https://api.github.com/repos/${REPO}/issues?state=open&per_page=15`,{signal:controller.signal,headers:{Accept:'application/vnd.github+json'}})}
    finally{clearTimeout(timeout)}
    if(!response.ok)throw new Error(`GitHub API: ${response.status}`);
    const issues=(await response.json()).filter(issue=>!issue.pull_request).slice(0,5);
    feed.replaceChildren();
    if(!issues.length){feed.append(create('div','issue-placeholder','Пока нет открытых обращений. Можешь создать первое!'));return}
    for(const issue of issues){
      const row=create('div','issue-row');
      const dot=create('div','issue-marker','◉');
      const main=create('div','issue-main');
      const link=create('a','',issue.title||`Обращение #${issue.number}`);
      link.href=issue.html_url;link.target='_blank';link.rel='noopener noreferrer';
      main.append(link,create('div','issue-meta',`#${issue.number} · ${relativeDate(issue.created_at)}`));
      row.append(dot,main);
      if(Array.isArray(issue.labels)&&issue.labels.length){row.append(create('span','issue-label',issue.labels[0].name||'обсуждение'))}
      feed.append(row);
    }
  }catch(err){
    feed.replaceChildren(create('div','issue-placeholder','Обращения пока недоступны. Открой GitHub Issues, чтобы посмотреть их напрямую.'));
  }
}
async function githubJSON(url) {
  const controller = new AbortController();
  const timeout = setTimeout(()=>controller.abort(), 8000);
  try {
    const response = await fetch(url, {signal:controller.signal,headers:{Accept:'application/vnd.github+json'}});
    if(!response.ok) throw new Error(`GitHub API: ${response.status}`);
    return await response.json();
  } finally { clearTimeout(timeout); }
}

// Release assets can be downloaded directly by anonymous visitors. Workflow
// artifacts, even successful ones, still require GitHub authentication.
const PUBLIC_FALLBACK_TAG = 'v0.3.3-micro2-preview';
const INSTALLER_ASSET = /^TechQuest(?:Installer|_\d+\.\d+\.\d+(?:\.\d+)?(?:[-_][A-Za-z0-9.]+)?)\.exe$/i;

function directReleaseAssetUrl(tag, filename) {
  if (!/^v\d+\.\d+\.\d+(?:[-.][A-Za-z0-9.-]+)?$/.test(tag) ||
      !/^[A-Za-z0-9._-]+$/.test(filename)) return null;
  return GH + '/releases/download/' + tag + '/' + filename;
}

function updatePublicInstaller(release) {
  if (!release || release.draft || !Array.isArray(release.assets)) return false;
  const modern = /^v0\.3\.3\.[1-9][0-9]*$/.test(release.tag_name);
  if (!modern && !release.prerelease && release.tag_name !== PUBLIC_FALLBACK_TAG) return false;
  const uploaded = (name, minSize = 1) => release.assets.find(asset => asset.name === name &&
    asset.size >= minSize && asset.state === 'uploaded' &&
    asset.browser_download_url === directReleaseAssetUrl(release.tag_name, name));
  const stem = modern ? 'TechQuest_' + release.tag_name.slice(1) : '';
  const installer = modern ? uploaded(stem + '.exe', 10000001) :
    release.assets.find(asset => INSTALLER_ASSET.test(asset.name) && uploaded(asset.name, 10000001));
  const checksum = uploaded('SHA256SUMS.txt');
  const pack = modern ? uploaded(stem + '.mrpack') : null;
  const sha512 = modern ? uploaded('SHA512SUMS.txt') : null;
  if (!installer || !checksum || (modern && (!pack || !sha512 ||
      !uploaded('techquest-release.json') || !uploaded('techquest-release.sig')))) return false;
  if (pack) {
    document.querySelector('#package-link').href = pack.browser_download_url;
    document.querySelector('#sha512-link').href = sha512.browser_download_url;
    document.querySelector('#modern-assets').hidden = false;
  }
  document.querySelectorAll('[data-direct-installer]').forEach(link => {
    link.href = installer.browser_download_url;
    link.setAttribute('aria-label', 'Скачать ' + installer.name + ' (' + release.tag_name + ') напрямую');
  });
  document.querySelector('#checksum-link').href = checksum.browser_download_url;
  document.querySelector('#download-version').textContent = release.tag_name;
  const fallback = release.tag_name === PUBLIC_FALLBACK_TAG;
  document.querySelector('#download-note').textContent = fallback
    ? 'Прямая загрузка без аккаунта GitHub. Это предыдущий публичный выпуск ' +
      release.tag_name + '; новый Launcher из PR #46 пока не опубликован.'
    : 'Прямая загрузка ' + installer.name +
      ' без аккаунта GitHub и без перехода на страницу GitHub. Версия: ' + release.tag_name + '.';
  document.querySelector('#build-status').textContent = fallback
    ? 'Публичный предрелиз ' + release.tag_name + ' от ' + relativeDate(release.published_at) +
      '. Это не новый Launcher PR #46.'
    : 'Публичный выпуск ' + release.tag_name + ' от ' + relativeDate(release.published_at) +
      '. Перед обновлением сохрани резервную копию важных миров.';
  return true;
}

async function latestPublicInstaller() {
  try {
    const releases = await githubJSON('https://api.github.com/repos/' + REPO + '/releases?per_page=30');
    if (!Array.isArray(releases)) throw new Error('Invalid releases response');
    releases.sort((a, b) => new Date(b.published_at || 0) - new Date(a.published_at || 0));
    for (const release of releases) {
      if (updatePublicInstaller(release)) return;
    }
    // Preserve the static public release and checksum; never advertise expiring
    // Actions artifacts as anonymous downloads.
    document.querySelector('#build-status').textContent =
      'Новый публичный установщик не найден. Доступна ссылка на предыдущий выпуск.';
  } catch {
    document.querySelector('#build-status').textContent =
      'Не удалось проверить публичные выпуски через GitHub API. Сохранена ссылка на предыдущий выпуск.';
  }
}

function revealHashPanel() {
  if (!window.location.hash) return;
  let id;
  try { id = decodeURIComponent(window.location.hash.slice(1)); }
  catch { return; }
  const target = document.getElementById(id);
  const panel = target && target.closest('details.fold');
  if (panel) panel.open = true;
}
window.addEventListener('hashchange', revealHashPanel);
initLinks();renderMods();setupSearch();setupForms();renderIssues();latestPublicInstaller();revealHashPanel();


});
