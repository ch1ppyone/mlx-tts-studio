import { pausePlayback } from './playback.js';
import { S } from './state.js';
import { $, $$, esc } from './dom.js';
import { t } from './i18n.js';
import { icon } from './icons.js';
import { switchEngine, setType } from './engine-ui.js';
import { fetchCacheStatus, updateCacheBadge } from './status.js';
import { loadHistory, renderHistory } from './history.js';
import { refreshActiveResult, setSplit } from './generate.js';
import { transferBatch, percentage } from './transfers.js';

let current = 'studio';
let refreshTimer;
let busyModel = '';
const checked = new Map();
const tracked = new Set();
let refreshId = 0;
let catalogKey = '';
const samples = [];
const size = bytes => bytes >= 1e12 ? (bytes/1e12).toFixed(2) + ' TB' : bytes >= 1e9 ? (bytes/1e9).toFixed(2) + ' GB' : (bytes/1e6).toFixed(1) + ' MB';

function openModel(engine, repo) {
  switchEngine(engine);
  const type = S.CFG.engines[engine].capabilities.type_cards?.find(tc => repo.includes(tc.id));
  if (type) setType(type.id);
  $('#sel-model').value = repo;
  $('#sel-model').dispatchEvent(new Event('change'));
  showView('studio');
}

function drawArchive() {
  const list = $('#archive-list');
  const query = $('#history-search').value.toLowerCase().trim();
  list.replaceChildren();
  const matches = S.genHistory.filter(h => [h.settings?.text, h.settings?.model, h.settings?.voice].join(' ').toLowerCase().includes(query));
  let shown = 0;
  function more() {
    for (const h of matches.slice(shown, shown + 30)) {
      const row = document.createElement('article');
      const s = h.settings || {};
      row.className = 'archive-row';
      const supported = S.CFG.engines[s.engine]?.models.some(m => m.id === s.model);
      row.innerHTML = `<div class="row-title"><strong>${esc(S.CFG.engines[s.engine]?.label || s.engine || '')}</strong>
        <span>${esc(s.voice || '')}</span><time>${new Date(h.ts).toLocaleString()}</time></div>
        <p>${esc((s.text || '').slice(0, 360))}</p>
        <div class="row-controls">${h.available !== false ? `<clip-player src="/api/audio/${encodeURIComponent(h.id)}"></clip-player><a href="/api/audio/${encodeURIComponent(h.id)}" download>WAV</a>` : esc(t('hist_expired'))}
        ${supported ? `<button class="minor use">${t('hist_refill')}</button>` : ''}
        <button class="minor del">${t('delete')}</button></div>`;
      const use = row.querySelector('.use');
      if (use) use.onclick = () => {
        if (S.lastTextByEngine[s.engine] && S.lastTextByEngine[s.engine] !== s.text && !confirm(t('replace_draft'))) return;
        openModel(s.engine, s.model);
        setSplit(false);
        $('#text').value = s.text;
        $('#text').dispatchEvent(new Event('input'));
        if (S.CFG.engines[s.engine].capabilities.dialogue_editor) setSplit(false);
      };
      row.querySelector('.del').onclick = async () => {
        if (!confirm(t('delete_audio'))) return;
        const response = await fetch('/api/audio/' + encodeURIComponent(h.id), {method:'DELETE'});
        if (!response.ok) return alert(response.statusText);
        S.genHistory = S.genHistory.filter(item => item.id !== h.id);
        for (const [k,v] of Object.entries(S.resultByScope)) if (v.audioId === h.id) delete S.resultByScope[k];
        try { localStorage.setItem('tts-history',JSON.stringify(S.genHistory.slice(0,50))); } catch (_) {}
        drawArchive();
        window.dispatchEvent(new CustomEvent('tts:model-scope-change'));
      };
      list.append(row);
    }
    shown += 30;
    if (shown < matches.length) {
      const next = document.createElement('button');
      next.className = 'minor';
      next.textContent = t('more');
      next.onclick = () => { next.remove(); more(); };
      list.append(next);
    }
  }
  more();
  if (!matches.length) list.textContent = t('hist_empty');
}

function message(text, error = false) {
  $('#model-message').textContent = text;
  $('#model-message').classList.toggle('failed', error);
}

async function act(model, action) {
  if (busyModel) return;
  if (action === 'remove' && !confirm(t('confirm_remove') + '\n' + model + (model.includes('MOSS-TTSD') ? '\n' + t('moss_remove') : ''))) return;
  busyModel = model;
  $('#catalog').inert = true;
  message(t('working') + ' ' + model);
  if (action === 'download' || action === 'update') {
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(renderModels, 3000);
  }
  try {
    const response = await fetch('/api/models', {method:'POST',
      headers:{'Content-Type':'application/json','X-Studio-Action':'models'},
      body:JSON.stringify({model,action})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || response.statusText);
    if (action === 'check') checked.set(model, result);
    else checked.delete(model);
    message(t('done') + ' · ' + model.split('/').pop());
    await fetchCacheStatus();
    updateCacheBadge();
  } catch (e) { message(e.message, true); }
  finally {
    $('#catalog').inert = false;
    busyModel = '';
    if (current === 'models') renderModels();
  }
}

function renderTransfers(items) {
  const panel = $('#transfers');
  const status = $('#transfer-status');
  const batch = transferBatch(items, tracked);
  panel.hidden = status.hidden = !batch;
  if (!batch) {
    samples.length = 0;
    return;
  }
  const {rows, bytes, total, active} = batch;
  const now = performance.now();
  const key = rows.map(r => r.model).join('|');
  if (samples[0]?.key !== key || bytes < samples.at(-1)?.bytes || !active) samples.length = 0;
  while (samples.length && now - samples[0].now > 30000) samples.shift();
  samples.push({key, bytes, now});
  const elapsed = (now - samples[0].now) / 1000;
  const speed = elapsed >= 6 ? (bytes - samples[0].bytes) / elapsed : 0;
  const percent = percentage(bytes, total);
  const volume = [...new Set(rows.map(r => r.volume))].join(' + ');
  const label = active ? t('transfers') : t('cache_partial');
  const overview = [size(bytes) + (total ? ' / ' + size(total) : ''), percent,
    speed > 0 ? (speed/1e6).toFixed(1) + ' MB/s' : ''].filter(Boolean).join(' · ');
  status.innerHTML = icon('download') + esc(label + ' · ' + (percent || size(bytes)));
  status.title = volume + ' · ' + overview;
  if (current !== 'models') return;
  const names = new Map();
  for (const [engine, config] of Object.entries(S.CFG.engines)) {
    for (const m of config.models) names.set(m.id, [engine, config.label]);
  }
  panel.innerHTML = '<header><strong>' + esc(label + ' · ' + volume) + '</strong><span>' + esc(overview) + '</span></header>';
  for (const item of rows) {
    const [engine, name] = names.get(item.model) || ['models', item.model];
    const done = !!item.revision && !item.downloading;
    const row = document.createElement('div');
    row.className = 'transfer-row' + (done ? ' done' : '');
    const pct = percentage(item.disk_bytes, item.total_bytes, done);
    const amount = size(item.disk_bytes) + (item.total_bytes && pct ? ' / ' + size(item.total_bytes) : '');
    row.innerHTML = `<span class="transfer-name">${icon(engine)}${esc(name)}</span>
      <progress aria-label="${esc(name)}"></progress><span class="transfer-size">${esc(amount)}</span>
      <b>${pct || '…'}</b>`;
    if (pct) row.querySelector('progress').value = done ? 1 : Math.min(.999, item.disk_bytes/item.total_bytes);
    if (!done && !item.downloading) row.querySelector('.transfer-name').title = t('cache_partial');
    panel.append(row);
  }
}

async function renderModels() {
  const id = ++refreshId;
  clearTimeout(refreshTimer);
  try {
    const response = await fetch('/api/models');
    if (!response.ok) throw new Error(response.statusText);
    const {items, volumes} = await response.json();
    if (id !== refreshId) return;
    renderTransfers(items);
    const active = busyModel || items.some(item => item.downloading);
    if (active || current === 'models') refreshTimer = setTimeout(() => {
      if (!document.hidden) renderModels();
    }, active ? 4000 : 20000);
    if (current !== 'models') return;
    const cache = new Map(items.map(item => [item.model, item]));
    const count = items.filter(item => item.revision).length;
    $('#disk-summary').textContent = t('installed') + ' ' + count + ' / ' + items.length + '   ·   ' + t('free') + ' ' + Object.entries(volumes).map(([name,n]) => name + ' ' + (n == null ? t('cache_offline') : size(n))).join(' · ');
    const catalog = $('#catalog');
    const key = JSON.stringify([S.lang, ...checked, items.map(i => [i.model, i.revision, i.offline, i.loaded, i.downloading, i.downloading ? null : i.disk_bytes])]);
    if (key === catalogKey) return;
    catalogKey = key;
    catalog.replaceChildren();
    for (const [engine, config] of Object.entries(S.CFG.engines)) {
      const section = document.createElement('section');
      section.innerHTML = `<h2>${icon(engine)} ${esc(config.label)}</h2>`;
      for (const model of config.models) {
        const item = cache.get(model.id);
        const info = checked.get(model.id);
        const row = document.createElement('div');
        row.className = 'catalog-row';
        const state = item.offline ? 'cache_offline' : item.downloading ? 'cache_downloading' : item.loaded ? 'cache_loaded' : item.revision ? 'cache_cached' : item.partial_bytes ? 'cache_partial' : 'cache_not_cached';
        const meta = [item.volume, t(state)];
        if (!item.downloading && item.disk_bytes > 50000) meta.push(size(item.disk_bytes));
        if (item.revision) meta.push(item.revision.slice(0,8));
        if (info) meta.push(item.revision === info.revision && !info.dependency_update ? t('up_to_date') : t('remote') + ' ' + size(info.bytes));
        const latestRun = S.genHistory.find(h => h.settings?.model === model.id && h.stats?.mem && h.stats?.measured);
        if (latestRun) meta.push(t('peak') + ' ' + latestRun.stats.mem);
        row.innerHTML = `<div><b>${esc(model.label)}</b><small>${esc(meta.join(' · '))}</small></div><div class="row-controls"></div>`;
        const button = (label, fn, cls = '') => {
          const btn = document.createElement('button');
          btn.className = 'minor ' + cls;
          btn.textContent = t(label);
          btn.onclick = fn;
          row.lastElementChild.append(btn);
        };
        button('choose', () => openModel(engine, model.id));
        button('check', () => act(model.id,'check'));
        if (item.offline || item.downloading) { section.append(row); continue; }
        if (!item.revision) button(item.partial_bytes ? 'resume_model' : 'download', () => act(model.id,'download'), 'primary');
        else {
          if (info && (info.dependency_update || info.revision !== item.revision)) button('update', () => act(model.id,'update'), 'primary');
          if (item.loaded) button('unload', () => act(model.id,'unload'));
          button('delete', () => act(model.id,'remove'), 'del');
        }
        section.append(row);
      }
      catalog.append(section);
    }
  } catch(e) {
    if (id !== refreshId) return;
    message(e.message, true);
    if (current === 'models' || tracked.size) refreshTimer = setTimeout(renderModels, 12000);
  }
}

export function showView(name) {
  if (S.busy) return;
  current = name;
  $$('.view').forEach(el => { el.hidden = el.id !== name; });
  $$('[data-view]').forEach(b => {
    if (b.dataset.view === name) b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  });
  $('#page-name').dataset.t = name === 'archive' ? 'history' : name;
  $('#page-name').textContent = t($('#page-name').dataset.t);
  $('.crumb').classList.toggle('bare', name !== 'studio');
  if (name === 'models') { catalogKey = ''; renderModels(); }
  if (name === 'archive') loadHistory().then(drawArchive);
  pausePlayback();
  if (name === 'studio') {
    fetchCacheStatus().then(updateCacheBadge);
    refreshActiveResult();
    renderHistory();
  }
  document.querySelector('.desk').scrollTop = 0;
  window.scrollTo(0,0);
}

export function initWorkspace() {
  const sliders = () => document.querySelectorAll('.inspector input[type=range]:not(clip-player input)').forEach(input => {
    input.style.setProperty('--fill', (input.value - input.min) * 100 / (input.max - input.min) + '%');
  });
  const labels = () => $$('.nav-item').forEach(item => {
    item.setAttribute('aria-label', item.textContent.trim());
    item.title = item.textContent.trim();
  });
  window.addEventListener('tts:model-scope-change', () => { sliders(); labels(); });
  $('.inspector').addEventListener('input', sliders);
  $$('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); });
  function panel(recent) {
    $('.history').hidden = !recent;
    $('.voice-controls').hidden = recent;
    for (const [tab, active] of [[$('#recent-tab'),recent],[$('#voice-tab'),!recent]]) {
      tab.classList.toggle('selected',active);
      tab.setAttribute('aria-pressed',String(active));
    }
  }
  $('#voice-tab').onclick = () => panel(false);
  $('#recent-tab').onclick = () => panel(true);
  window.addEventListener('tts:engine-picked', () => panel(false));
  const editor = $('#text');
  const example = $('#example-text');
  function showExample() {
    example.hidden = !!editor.value || S.CFG.engines[S.currentEngine].capabilities.dialogue_mode;
  }
  editor.addEventListener('input',showExample);
  window.addEventListener('tts:model-scope-change', showExample);
  example.onclick = () => {
    if (editor.value) return;
    const phrases = {
      en: 'The studio fell silent. Then, from the other side of the microphone, someone purred.',
      ru: 'В студии стало тихо. И вдруг по ту сторону микрофона кто-то замурлыкал.',
      zh: '录音棚里安静了下来。突然，麦克风的另一边传来了一阵呼噜声。',
    };
    const language = $('#sel-lang')?.value;
    editor.value = phrases[language] || phrases[['kokoro','pocket','voxtral'].includes(S.currentEngine) ? 'en' : S.lang];
    editor.dispatchEvent(new Event('input'));
    editor.focus();
  };
  $('#help-btn').innerHTML = icon('help');
  $('#library-nav').onclick = () => $('#ref-library-btn').click();
  $('#all-history').onclick = () => showView('archive');
  document.addEventListener('visibilitychange', () => { if (!document.hidden) renderModels(); });
  $('#transfer-status').onclick = () => showView('models');
  renderModels();
  $('#refresh-models').onclick = () => { checked.clear(); renderModels(); };
  $('#history-search').oninput = drawArchive;
  $$('[data-view]').forEach(btn => { btn.onclick = () => showView(btn.dataset.view); });
  window.addEventListener('tts:engine-picked', () => { if (current !== 'studio') showView('studio'); });
  window.addEventListener('tts:language', () => showView(current));
}
