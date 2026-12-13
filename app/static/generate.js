import { pausePlayback, playExclusive } from './playback.js';
import { S } from './state.js';
import { $, esc } from './dom.js';
import { t } from './i18n.js';
import { loadWaveform, startWaveAnim, stopWaveAnim, drawWave, fmtTime } from './waveform.js';
import { addToHistory, getHistoryScope } from './history.js';
import { getActiveModel, getActiveVoice, getParamValue } from './engine-ui.js';
import { clearLogs, setLogs, showTerminal } from './terminal.js';
import { saveDraft } from './settings.js';
import { icon } from './icons.js';
import { splitText, clipKey, events } from './segments.js';
import { fetchCacheStatus, updateCacheBadge } from './status.js';
import { updateDiaEditor, updateDiaPreview } from './dia.js';
import { StreamPlayer } from './stream-player.js';

let isSplit = false;
let clips = [];
let stopped = false;
let clipScope = '';
const scope = () => getHistoryScope(S.currentEngine, getActiveModel());
const hasRef = () => !$('#vs-base').classList.contains('collapsed') && S.refId;

let activeJobId = null;
let livePlayer = null;

export function cancelGenerate() {
  stopped = true;
  if (!activeJobId) return;
  if (livePlayer) livePlayer.close();
  fetch('/api/cancel', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: activeJobId }),
  }).then(resp => { if (!resp.ok) throw new Error(t('cancel_failed')); })
    .catch(err => showError(err.message));
}

function requestFor(text) {
  const eng = S.CFG.engines[S.currentEngine];
  const cap = eng.capabilities || {};
  const body = {

    stream: !isSplit && !!$('#stream-audio')?.checked && !$('#stream-audio')?.disabled,
    engine: S.currentEngine,
    model: getActiveModel(),
    text: text,
    voice: getActiveVoice(),
  };

  const langEl = $('#sel-lang');
  if (langEl) body.lang_code = langEl.value;
  if (S.currentEngine === 'kokoro' && body.voice) {
    const voices = (eng.voices || []);
    const v = voices.find(x => x.id === body.voice);
    if (v && v.lang) body.lang_code = v.lang;
  }

  for (const pid of (eng.params || [])) {
    const v = getParamValue(pid);
    if (v !== null) body[pid] = v;
  }

  if (cap.instruct) {
    const emotionEl = $('#emotion');
    const emotion = cap.emotion && !$('#emotion-wrap').classList.contains('collapsed') && emotionEl ? emotionEl.value.trim() : '';
    const hasTypes = cap.type_cards && cap.type_cards.length > 0;
    const activeType = hasTypes ? cap.type_cards.find(tc => tc.id === S.currentType) : null;
    if (activeType && activeType.shows.includes('voice_design')) {
      const vdEl = $('#voice-desc');
      if (vdEl && vdEl.value.trim()) body.instruct = vdEl.value.trim();
    } else {
      const instrEl = document.getElementById('instruct');
      let instruct = instrEl ? instrEl.value.trim() : '';
      if (emotion) instruct = instruct ? emotion + '. ' + instruct : emotion;
      if (instruct) body.instruct = instruct;
    }
  }

  if (hasRef()) {
    body.ref_id = S.refId;
  }
  const refTextEl = $('#ref-text');
  if (S.currentEngine === 'moss' && $('#moss-ref').value) body.ref_id_2 = $('#moss-ref').value;
  if (S.currentEngine !== 'moss' && body.ref_id && refTextEl && refTextEl.value.trim()) body.ref_text = refTextEl.value.trim();

  const settings = buildHistorySettings(body, eng);
  if (settings.type) body.type = settings.type;
  if (settings.emotion) body.emotion = settings.emotion;
  return body;
}

function remember() {
  try {
    localStorage.setItem('tts-parts:' + clipScope, JSON.stringify({
      clips, gap: $('#gap').value, source: $('#text').value.trim(),
    }));
  } catch (_) { /* Large drafts still work in memory. */ }
}

function syncText() {
  const text = clips.map(c => c.text).join('\n');
  $('#text').value = text;
  saveDraft(text);
  $('#char-count').textContent = text.length;
  remember();
}

function ready(clip) {
  return clip.id && clip.key === clipKey(requestFor(clip.text.trim()));
}

function refreshParts() {
  if (!isSplit) return;
  let count = 0;
  clips.forEach((clip, index) => {
    const row = $('#parts-list').children[index];
    const valid = ready(clip);
    if (valid) count++;
    row.classList.toggle('ready', Boolean(valid));
    row.querySelector('.minor').textContent = t(valid ? 'redo' : 'render_part');
    const player = row.querySelector('clip-player');
    player.hidden = !valid;
    const url = valid ? '/api/audio/' + encodeURIComponent(clip.id) : null;
    if (player.getAttribute('src') !== url) player.src = url;
  });
  $('#parts-count').textContent = t('complete') + ' ' + count + ' / ' + clips.length;
  $('#generate-btn span').textContent = t(count === clips.length ? 'assemble' : 'render_all');
}

function drawParts() {
  const list = $('#parts-list');
  list.replaceChildren();
  clips.forEach((clip, i) => {
    const row = document.createElement('div');
    row.className = 'part';
    row.innerHTML = `<b>${String(i+1).padStart(2,'0')}</b><textarea rows="2"></textarea><button class="minor"></button><clip-player segment="${i+1}" hidden></clip-player>`;
    const field = row.querySelector('textarea');
    field.value = clip.text;
    field.setAttribute('aria-label', t('fragments') + ' ' + (i+1));
    field.oninput = () => { clip.text = field.value; syncText(); refreshParts(); };
    row.querySelector('.minor').onclick = () => doGenerate(i);
    list.append(row);
  });
  refreshParts();
}

export function setSplit(enabled) {
  if (S.busy) return;
  if (enabled) {
    const source = $('#text').value.trim();
    if (!source) { showError(t('need_text')); $('#text').focus(); return; }
    clipScope = scope();
    let saved;
    try { saved = JSON.parse(localStorage.getItem('tts-parts:' + clipScope)); } catch (_) {}
    if (saved?.source === source && saved.clips?.length) {
      clips = saved.clips;
      $('#gap').value = saved.gap;
      const available = new Set(S.genHistory.filter(h => h.available !== false).map(h => h.id));
      for (const c of clips) if (!available.has(c.id)) c.id = null;
    } else {
      const parts = splitText(source, S.CFG.engines[S.currentEngine].capabilities.dialogue_editor);
      if (!parts.length || parts.length > 1000) { showError(t('chapter_limit')); return; }
      clips = parts.map(text => ({text}));
    }
  }
  if (!enabled) $('#parts-list').replaceChildren();
  isSplit = enabled;
  $('#writing').hidden = enabled;
  $('#segments').hidden = !enabled;
  $('#write-tab').setAttribute('aria-pressed',String(!enabled));
  $('#split-tab').setAttribute('aria-pressed',String(enabled));
  $('#write-tab').classList.toggle('selected', !enabled);
  $('#split-tab').classList.toggle('selected', enabled);
  $('.stream-option').hidden = enabled;
  $('#generate-btn span').textContent = t('generate');
  if (enabled) { drawParts(); remember(); }
  else if (S.CFG.engines[S.currentEngine].capabilities.dialogue_editor) { updateDiaEditor(true); updateDiaPreview(); }
}

export function initSegments() {
  window.addEventListener('tts:edit-draft', () => setSplit(false));
  $('#write-tab').onclick = () => setSplit(false);
  $('#split-tab').onclick = () => { if (!isSplit) setSplit(true); };
  $('#gap').onchange = remember;
  $('.inspector').addEventListener('input', refreshParts);
  $('.inspector').addEventListener('change', refreshParts);
  window.addEventListener('tts:reference', refreshParts);
  window.addEventListener('tts:model-scope-change', () => {
    if (isSplit && scope() !== clipScope) setSplit(false);
    else if (isSplit) {
      for (const c of clips) if (!S.genHistory.some(h => h.id === c.id)) c.id = null;
      refreshParts();
    }
  });
  $('#import-text').onclick = () => $('#text-file').click();
  $('#text-file').onchange = async e => {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file || S.busy) return;
    if (file.size > 2000000) { showError(t('chapter_limit')); return; }
    const value = await file.text();
    if (S.busy || ($('#text').value.trim() && !confirm(t('replace_draft')))) return;
    setSplit(false);
    $('#text').value = value;
    $('#text').dispatchEvent(new Event('input'));
    if (S.CFG.engines[S.currentEngine].capabilities.dialogue_editor) updateDiaEditor(true);
    if (value.length > 320) setSplit(true);
  };
}

async function generateClip(body, prefix) {
  activeJobId = body.job_id = crypto.randomUUID();
  const response = await fetch('/api/generate', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body),
  });
  for await (const event of events(response)) {
    if (event.s === 'error') throw new Error(event.m);
    if (event.s === 'cancelled' || stopped) throw new DOMException('Stopped', 'AbortError');
    if (event.s === 'done') return event;
    handleSSE(event);
    if (prefix && event.s !== 'audio_chunk') $('#status-msg').textContent = prefix + ' · ' + $('#status-msg').textContent;
  }
  throw new Error(t('stream_interrupted'));
}

export async function doGenerate(only = null) {
  if (S.busy) return;
  const text = $('#text').value.trim();
  if (!text) { showError(t('need_text')); return; }
  if (S.currentEngine === 'moss' && $('#moss-ref').value && !hasRef()) {
    showError(t('moss_both')); return;
  }
  if (S.CFG.engines[S.currentEngine].runtime) {
    const requestedScope = scope();
    await fetchCacheStatus();
    updateCacheBadge();
    if (S.busy || scope() !== requestedScope || $('#text').value.trim() !== text) return;
    const state = S.cacheStatus[getActiveModel()];
    if (state === 'offline') { showError(t('cache_offline')); return; }
    if (state === 'not_cached') { showError(t('model_pending')); return; }
  }
  if (!isSplit && text.length > 1200) setSplit(true);
  if (text.length > 1200 && !isSplit) return;
  if (isSplit && clips.some((c,i) => (only === null || i === only) && !c.text.trim())) {
    showError(t('need_text')); return;
  }
  saveDraft(text);
  stopped = false;
  S.busy = true;
  pausePlayback();
  updateUI(true);
  clearLogs();
  showTerminal(false);
  livePlayer?.close();
  livePlayer = new StreamPlayer();
  const started = Date.now();
  try {
    if (!isSplit) {
      const body = requestFor(text);
      if (body.stream) livePlayer.start();
      const result = await generateClip(body);
      const stats = {...result.stats, chars_sec: (text.length * 1000 / Math.max(1, Date.now()-started)).toFixed(1)};
      showResult(scope(), result.id, stats, buildHistorySettings(body, S.CFG.engines[S.currentEngine]));
    } else {
      for (const [i, clip] of clips.entries()) {
        if (only === null ? ready(clip) : i !== only) continue;
        const body = requestFor(clip.text.trim());
        const row = $('#parts-list').children[i];
        row.classList.add('rendering');
        try {
          const result = await generateClip(body, (i+1) + ' / ' + clips.length);
          clip.id = result.id;
          clip.key = clipKey(body);
          addToHistory(result.id, result.stats, buildHistorySettings(body, S.CFG.engines[S.currentEngine]));
          remember();
          refreshParts();
        } finally { row.classList.remove('rendering'); }
      }
      if (only === null && !stopped) {
        activeJobId = null;
        $('#status').hidden = false;
        $('#cancel-btn').hidden = true;
        $('#status-msg').textContent = t('assembling');
        const response = await fetch('/api/merge', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({ids:clips.map(c => c.id), pause_ms:Number($('#gap').value)}),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || response.statusText);
        showResult(scope(), result.id, result.stats, result.settings);
      }
    }
  } catch (error) {
    livePlayer.close();
    if (error.name !== 'AbortError') showError(error.message);
  } finally {
    activeJobId = null;
    S.busy = false;
    livePlayer.finish();
    $('#status').hidden = true;
    $('#cancel-btn').hidden = false;
    $('#progress-wrap').hidden = true;
    showTerminal(false);
    updateUI(false);
    refreshActiveResult();
    fetchCacheStatus().then(updateCacheBadge);
  }
}

function handleSSE(ev) {
  const status = $('#status');
  const msg = $('#status-msg');
  const pw = $('#progress-wrap');
  const pf = $('#progress-fill');
  const pd = $('#progress-detail');

  if (ev.s === 'queued') {
    if (status) status.hidden = false;
    if (msg) msg.textContent = t('queued');
    if (pw) pw.hidden = true;
  } else if (ev.s === 'audio_chunk') {
    if (livePlayer) livePlayer.append(ev.pcm, ev.sample_rate);
  } else if (ev.s === 'downloading' || ev.s === 'loading') {
    if (status) status.hidden = false;
    if (msg) msg.textContent = t('boot_loading');
    if (ev.pct != null) {
      if (pw) pw.hidden = false;
      if (pf) pf.style.width = ev.pct + '%';
    }
    if (ev.detail && pd) pd.textContent = ev.detail;
    if (ev.s === 'downloading' && ev.logs && ev.logs.length) {
      showTerminal(true);
      setLogs(ev.logs);
    } else if (ev.s === 'loading') {
      showTerminal(false);
    }
  } else if (ev.s === 'generating') {
    if (status) status.hidden = false;
    if (msg) msg.textContent = t('generating');
    if (pw) pw.hidden = false;
    if (pf) pf.style.width = '100%';
    if (pd) pd.textContent = '';
  }
}

function buildHistorySettings(body, eng) {
  const cap = eng.capabilities || {};
  const settings = {
    engine: body.engine,
    model: body.model,
    voice: body.voice || '',
    text: body.text || '',
    ts: Date.now(),
  };
  if (cap.type_cards && cap.type_cards.length > 0) settings.type = S.currentType;
  if (body.lang_code) settings.lang_code = body.lang_code;
  for (const pid of (eng.params || [])) {
    if (body[pid] !== undefined) settings[pid] = body[pid];
  }
  if (body.instruct) settings.instruct = body.instruct;
  if (body.ref_id) settings.ref_id = body.ref_id;
  if (body.ref_id_2) settings.ref_id_2 = body.ref_id_2;
  if (body.ref_text) settings.ref_text = body.ref_text;
  const emotionEl = $('#emotion');
  if (cap.emotion && !$('#emotion-wrap').classList.contains('collapsed') && emotionEl && emotionEl.value.trim()) settings.emotion = emotionEl.value.trim();
  return settings;
}

function stopActiveResultPlayback() {
  const audio = $('#audio-player');
  if (audio) audio.pause();
  stopWaveAnim();
}

function renderResult(audioId, stats) {
  const res = $('#result');
  if (!res) return;
  const url = `/api/audio/${audioId}`;

  let statsHtml = '';
  if (stats.total) statsHtml += `<span class="k">${t('elapsed')}</span><span class="v">${stats.total}</span>`;
  if (stats.duration) statsHtml += `<span class="k">${t('length')}</span><span class="v">${stats.duration}s</span>`;
  if (stats.rtf) statsHtml += `<span class="k">RTF</span><span class="v">${stats.rtf}</span>`;
  if (stats.mem) statsHtml += `<span class="k">${t('peak')}</span><span class="v">${stats.mem}</span>`;
  if (stats.size) statsHtml += `<span class="k">${t('size')}</span><span class="v">${stats.size}</span>`;
  if (stats.clips) statsHtml += `<span class="k">${t("fragments")}</span><span class="v">${stats.clips}</span>`;
  if (stats.chars_sec) statsHtml += `<span class="k">${t('chars_sec')}</span><span class="v">${stats.chars_sec}</span>`;

  stopActiveResultPlayback();
  const engine = S.CFG.engines[S.currentEngine];
  const entry = S.genHistory.find(h => h.id === audioId);
  const title = entry?.settings?.voice || engine.models.find(m => m.id === getActiveModel())?.label || '';
  res.innerHTML = `<div class="track"><span class="track-icon">${icon(S.currentEngine)}</span><div><b>${esc(engine.label)}</b><small>${esc(title)}</small></div></div><div class="wplayer"><button class="wp-play" id="wp-play" aria-label="${t('listen')}">${icon('play')}</button><div class="wp-wave-wrap" id="wp-wave-wrap"><canvas class="wp-wave" id="wave-canvas"></canvas></div><span class="wp-time" id="wp-time">0:00 / 0:00</span></div><audio id="audio-player" src="${url}" hidden></audio><a class="dl-btn" href="${url}" download="tts_${audioId.substring(0, 8)}.wav" >${icon('download')} WAV</a><div class="stats-grid">${statsHtml}</div>`;
  res.hidden = false;

  const audio = $('#audio-player');
  const playBtn = $('#wp-play');
  const timeEl = $('#wp-time');

  if (playBtn && audio) {
    audio.onloadedmetadata = () => {
      if (timeEl && Number.isFinite(audio.duration)) {
        timeEl.textContent = '0:00 / ' + fmtTime(audio.duration);
      }
    };
    playBtn.onclick = () => {
      if (audio.paused) playExclusive(audio).catch(() => showError(t('audio_error')));
      else audio.pause();
    };
    audio.onplay = () => {
      playBtn.innerHTML = icon('pause');
      startWaveAnim(audio);
    };
    audio.onpause = () => {
      playBtn.innerHTML = icon('play');
      stopWaveAnim();
    };
    audio.ontimeupdate = () => {
      if (timeEl && audio.duration) {
        timeEl.textContent = fmtTime(audio.currentTime) + ' / ' + fmtTime(audio.duration);
      }
    };
    audio.onended = () => {
      playBtn.innerHTML = icon('play');
      stopWaveAnim();
      drawWave(1);
    };
  }

  const waveWrap = $('#wp-wave-wrap');
  if (waveWrap && audio) {
    waveWrap.onclick = (e) => {
      const rect = waveWrap.getBoundingClientRect();
      const pct = (e.clientX - rect.left) / rect.width;
      if (audio.duration) {
        audio.currentTime = pct * audio.duration;
        drawWave(pct);
      }
    };
  }

  if (Number(stats.duration) < 600) loadWaveform(url);
  else {
    loadWaveform(null);
    const seek = document.createElement('input');
    seek.type = 'range'; seek.min = 0; seek.max = 1000; seek.value = 0;
    seek.oninput = () => { if (audio.duration) audio.currentTime = audio.duration * seek.value / 1000; };
    audio.addEventListener('timeupdate', () => { if (audio.duration) seek.value = 1000 * audio.currentTime / audio.duration; });
    waveWrap.onclick = null;
    waveWrap.replaceChildren(seek);
  }
}

function showResult(scopeKey, audioId, stats, historySettings) {
  S.resultByScope[scopeKey] = { audioId, stats };
  addToHistory(audioId, stats, historySettings);
}

export function refreshActiveResult() {
  const res = $('#result');
  if (!res) return;
  const scopeKey = getHistoryScope(S.currentEngine, getActiveModel());
  const active = S.resultByScope[scopeKey];
  if (!active) {
    stopActiveResultPlayback();
    res.hidden = true;
    res.innerHTML = '';
    return;
  }
  renderResult(active.audioId, active.stats || {});
}

export function showError(msg) {
  const errBox = $('#error');
  if (errBox) {
    errBox.textContent = t('error') + ': ' + msg;
    errBox.hidden = false;
    setTimeout(() => { errBox.hidden = true; }, 8000);
  }
  const status = $('#status');
  if (status) status.hidden = true;
}

function updateUI(busy) {
  for (const element of document.querySelectorAll('.rail, .engine-tabs, .inspector, .sheet-head, #segments, #writing, #import-text, .history, .lang-toggle')) element.inert = busy;
  const genBtn = $('#generate-btn');
  if (genBtn) {
    genBtn.disabled = busy;
    if (busy) genBtn.classList.add('busy'); else genBtn.classList.remove('busy');
  }
  if (busy) {
    stopActiveResultPlayback();
    const errBox = $('#error');
    if (errBox) errBox.hidden = true;
    const res = $('#result');
    if (res) res.hidden = true;
  }
}

export function buildCLI() {
  const eng = S.CFG.engines[S.currentEngine];
  if (!eng) return '';
  const quote = value => "'" + String(value).replaceAll("'", "'\\''") + "'";
  const model = getActiveModel();
  const voice = getActiveVoice();
  const text = ($('#text') || {}).value || 'Hello world';
  let cmd = `mlx_audio.tts.generate --model ${quote(model)}`;
  if (voice) cmd += ` --voice ${quote(voice)}`;
  cmd += ` --text ${quote(text)}`;
  const refPath = S.refMeta?.processed_path || S.refMeta?.original_path;
  if (hasRef() && refPath) cmd += ` --ref_audio ${quote(refPath)}`;
  const refText = $('#ref-text')?.value.trim();
  if (hasRef() && refText) cmd += ` --ref_text ${quote(refText)}`;
  const lang = $('#sel-lang')?.value;
  if (lang) cmd += ` --lang_code ${quote(lang)}`;
  for (const pid of (eng.params || [])) {
    const value = getParamValue(pid);
    const definition = S.CFG.params[pid];
    if (value !== null && definition && value !== definition.default) {
      const aliases = { inference_timesteps: 'ddpm_steps', cfg_value: 'cfg_scale' };
      if (pid !== 'cfg_weight') cmd += ` --${aliases[pid] || pid} ${value}`;
    }
  }
  return cmd;
}
