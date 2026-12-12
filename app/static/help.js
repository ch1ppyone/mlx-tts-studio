import { S } from './state.js';
import { $, esc } from './dom.js';
import { t } from './i18n.js';
import { getEngineColor } from './engine-ui.js';

export function initHelp() {
  const helpBtn = $('#help-btn');
  const helpModal = $('#help-modal');
  const helpClose = $('#help-close');
  if (!helpBtn || !helpModal) return;

  helpBtn.onclick = () => {
    buildHelpContent();
    helpModal.hidden = false;
  };
  if (helpClose) helpClose.onclick = () => { helpModal.hidden = true; };
  helpModal.onclick = e => { if (e.target === helpModal) helpModal.hidden = true; };
}

function buildHelpContent() {
  const body = $('#help-body');
  if (!body || !S.CFG) return;

  let html = '';

  html += `<div class="help-choose"><h3>${t('help_choose')}</h3>`;
  html += '<div class="help-grid">';
  html += buildQuickPick('help_best_speed', 'kokoro', 'Kokoro');
  html += buildQuickPick('help_best_clone', 'qwen3', 'Qwen3-TTS');
  if (S.CFG.engines.dia2) html += buildQuickPick('help_best_dialogue', 'dia2', 'Dia2');
  html += buildQuickPick('help_best_multilingual', 'qwen3', 'Qwen3-TTS');
  html += '</div></div>';

  for (const [id, eng] of Object.entries(S.CFG.engines)) {
    const color = getEngineColor(id);
    html += `<div class="help-engine">`;
    html += `<h3 style="color:${color}">${eng.icon || ''} ${esc(eng.label)}</h3>`;
    html += `<p class="help-desc">${t('eng_' + id + '_desc')}</p>`;

    const tags = (eng.recommended_for || []).map(tag =>
      `<span class="help-tag" style="color:${color};border-color:${color}">${t('tag_' + tag)}</span>`
    ).join('');
    if (tags) html += `<div class="help-tags">${tags}</div>`;

    const strengths = t('help_' + id + '_strengths');
    const limitations = t('help_' + id + '_limitations');
    const bestFor = t('help_' + id + '_best');

    if (strengths !== 'help_' + id + '_strengths') {
      html += `<div class="help-section"><strong>${t('help_strengths')}</strong><p>${esc(strengths)}</p></div>`;
    }
    if (limitations !== 'help_' + id + '_limitations') {
      html += `<div class="help-section"><strong>${t('help_limitations')}</strong><p>${esc(limitations)}</p></div>`;
    }
    if (bestFor !== 'help_' + id + '_best') {
      html += `<div class="help-section"><strong>${t('help_best_for')}</strong><p>${esc(bestFor)}</p></div>`;
    }

    html += '<dl>';
    html += `<dt>${t('help_models')}</dt><dd>${eng.models.map(m => esc(m.label)).join(', ')}</dd>`;
    if (eng.voices.length) {
      html += `<dt>${t('help_voices')}</dt><dd>${eng.voices.length}</dd>`;
    } else {
      html += `<dt>${t('help_voices')}</dt><dd>${t('help_no_voices')}</dd>`;
    }
    if (eng.features.length) html += `<dt>${t('help_features')}</dt><dd>${eng.features.map(f => esc(f)).join(', ')}</dd>`;
    if (eng.languages.length) html += `<dt>${t('help_languages')}</dt><dd>${eng.languages.map(l => esc(l.label)).join(', ')}</dd>`;
    html += '</dl>';

    html += '</div>';
  }

  body.innerHTML = html;
}

function buildQuickPick(labelKey, engineId, engineLabel) {
  const color = getEngineColor(engineId);
  return `<div class="help-pick" style="border-color:${color}"><span class="help-pick-label">${t(labelKey)}</span><span class="help-pick-engine" style="color:${color}">${esc(engineLabel)}</span></div>`;
}
