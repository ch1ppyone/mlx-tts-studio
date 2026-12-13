import { playExclusive } from './playback.js';
import { S } from './state.js';
import { $, esc } from './dom.js';
import { t } from './i18n.js';
import { switchEngine, setType } from './engine-ui.js';
import { updateDiaEditor, updateDiaPreview } from './dia.js';
import { icon } from './icons.js';
import { saveDraft } from './settings.js';

const HISTORY_KEY = 'tts-history';
const MAX_HISTORY = 50;



export function getHistoryScope(engineId, modelId) {
  return `${engineId || ''}::${modelId || ''}`;
}

function getCurrentScope() {
  const modelId = ($('#sel-model') || {}).value || '';
  return getHistoryScope(S.currentEngine, modelId);
}

function getScopedHistory() {
  const scope = getCurrentScope();
  return S.genHistory.filter(h => {
    const s = h.settings || {};
    return getHistoryScope(s.engine, s.model) === scope;
  });
}

export async function loadHistory() {
  try {
    S.genHistory = JSON.parse(localStorage.getItem(HISTORY_KEY)) || [];
  } catch (_) {
    S.genHistory = [];
  }
  try {
    const response = await fetch('/api/history');
    if (!response.ok) throw new Error('History unavailable');
    const { items } = await response.json();
    const ids = new Set(items.map(item => item.id));
    // Only pre-1.1 IDs belong to browser-only history. Server deletions must
    // not resurrect newer entries from another tab's localStorage snapshot.
    S.resultByScope = {};
    S.genHistory = [...items, ...S.genHistory.filter(item => /^[a-f0-9]{16}$/.test(item.id) && !ids.has(item.id))];
    S.genHistory.sort((a, b) => b.ts - a.ts);
    for (const item of S.genHistory) {
      const scope = getHistoryScope(item.settings?.engine, item.settings?.model);
      if (!S.resultByScope[scope] && ids.has(item.id) && item.available !== false) {
        S.resultByScope[scope] = { audioId: item.id, stats: item.stats };
      }
    }
  } catch (_) { /* Cached metadata remains usable when the server is unavailable. */ }

}

export function saveHistory() {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(S.genHistory.slice(0, MAX_HISTORY)));
  } catch (_) {}
}

function collectSettings() {
  const eng = S.CFG.engines[S.currentEngine];
  const cap = eng.capabilities || {};
  const s = {
    engine: S.currentEngine,
    model: ($('#sel-model') || {}).value || '',
    voice: ($('#sel-voice') || {}).value || '',
    text: ($('#text') || {}).value || '',
    ts: Date.now(),
  };
  if (cap.type_cards && cap.type_cards.length > 0) s.type = S.currentType;
  const langEl = $('#sel-lang');
  if (langEl) s.lang_code = langEl.value;
  for (const pid of (eng.params || [])) {
    const el = document.getElementById('param-' + pid);
    if (el) s[pid] = parseFloat(el.value);
  }
  const instrEl = document.getElementById('instruct');
  if (instrEl && instrEl.value.trim()) s.instruct = instrEl.value.trim();
  const emotionEl = $('#emotion');
  if (emotionEl && emotionEl.value.trim()) s.emotion = emotionEl.value.trim();
  return s;
}

export function addToHistory(audioId, stats, settingsOverride = null) {
  const s = settingsOverride || collectSettings();
  S.genHistory.unshift({
    id: audioId,
    ts: Date.now(),
    settings: s,
    stats: stats || {},
  });
  saveHistory();
  renderHistory();
}

export function renderHistory() {
  const wrap = $('#history-list');
  if (!wrap) return;
  const recent = getScopedHistory().slice(0, 4);
  $('#clear-history').hidden = !recent.length;
  wrap.replaceChildren();
  if (!recent.length) {
    wrap.innerHTML = `<div class="hist-empty">${icon('history')}${esc(t('hist_empty'))}</div>`;
    return;
  }
  recent.forEach((h,i) => {
    const row = document.createElement('div');
    row.className = 'take';
    const available = h.available !== false && /^[a-f0-9]{32}$/.test(h.id);
    const date = new Date(h.ts).toLocaleString(S.lang,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
    row.innerHTML = `<button class="take-play" ${available ? '' : 'disabled'} aria-label="${t('listen')}">${icon('play')}</button>
      <div class="take-info"><p>${esc(h.settings.text.slice(0,120))}</p><small>${esc(h.settings.voice || S.CFG.engines[S.currentEngine].label)} · ${esc(date)}</small></div>
      <span>${available ? Number(h.stats?.duration || 0).toFixed(1)+' s' : t('hist_expired')}</span>
      <button class="link-btn repeat">${t('repeat')}</button>`;
    if (available) {
      const player = new Audio();
      player.preload = 'none';
      player.src = '/api/audio/' + h.id;
      row.append(player);
      const play = row.querySelector('.take-play');
      play.onclick = () => player.paused ? playExclusive(player).catch(() => { play.title = t('audio_error'); }) : player.pause();
      player.onplay = () => { play.innerHTML = icon('pause'); };
      player.onpause = () => { play.innerHTML = icon('play'); };
    }
    row.querySelector('.repeat').onclick = () => repeatHist(i);
    wrap.append(row);
  });
}

export function repeatHist(i) {
  window.dispatchEvent(new Event('tts:edit-draft'));
  const h = getScopedHistory()[i];
  if (!h) return;
  const s = h.settings || {};
  if (s.engine && S.CFG.engines[s.engine]) {
    switchEngine(s.engine);
    if (s.type) {
      const cap = S.CFG.engines[s.engine].capabilities || {};
      if (cap.type_cards) setType(s.type);
    }
  }
  const modelSel = $('#sel-model');
  if (modelSel && s.model) modelSel.value = s.model;
  const voiceSel = $('#sel-voice');
  if (voiceSel && s.voice) voiceSel.value = s.voice;
  const textEl = $('#text');
  if (textEl && s.text) {
    textEl.value = s.text;
    const cc = $('#char-count');
    if (cc) cc.textContent = s.text.length;
    saveDraft(s.text);
    if (S.CFG.engines[S.currentEngine].capabilities.dialogue_editor) { updateDiaEditor(true); updateDiaPreview(); }
  }
  const langSel = $('#sel-lang');
  if (langSel && s.lang_code) langSel.value = s.lang_code;
  const eng = S.CFG.engines[s.engine];
  if (eng) {
    for (const pid of (eng.params || [])) {
      const el = document.getElementById('param-' + pid);
      if (el && s[pid] !== undefined) {
        el.value = s[pid];
        const valSpan = el.nextElementSibling;
        if (valSpan && valSpan.classList.contains('range-val')) valSpan.textContent = s[pid];
      }
    }
  }
  const instrEl = document.getElementById('instruct');
  if (instrEl) {
    const prefix = s.emotion ? s.emotion + '. ' : '';
    const instruction = s.instruct || '';
    instrEl.value = instruction === s.emotion ? '' : instruction.startsWith(prefix) ? instruction.slice(prefix.length) : instruction;
  }
  const designEl = document.getElementById('voice-desc');
  if (designEl && s.type === 'VoiceDesign') designEl.value = s.instruct || '';
  const emotionEl = $('#emotion');
  if (emotionEl) emotionEl.value = s.emotion || '';
  window.dispatchEvent(new CustomEvent('tts:restore-reference', { detail: s }));
  window.dispatchEvent(new CustomEvent('tts:model-scope-change'));
}

export async function clearAllHist() {
  if (!confirm(t('hist_clear_confirm') + '\n' + $('#sel-model').value)) return;
  const scoped = getScopedHistory();
  try {
    for (const item of scoped) {
      const response = await fetch(`/api/audio/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
      if (!response.ok) throw new Error('Failed to delete audio');
      S.genHistory = S.genHistory.filter(h => h.id !== item.id);
    }
  } catch (error) { window.alert(error.message); saveHistory(); renderHistory(); return; }
  delete S.resultByScope[getCurrentScope()];
  window.dispatchEvent(new CustomEvent('tts:model-scope-change'));
  const scopedIds = new Set(scoped.map(h => `${h.id}:${h.ts}`));
  S.genHistory = S.genHistory.filter(h => !scopedIds.has(`${h.id}:${h.ts}`));

  saveHistory();
  renderHistory();
}
