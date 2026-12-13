import { t } from './i18n.js';
import { icon } from './icons.js';
import { playExclusive } from './playback.js';
import { decodeWaveform, fmtTime, samplePeaks } from './waveform.js';

const visible = new IntersectionObserver(entries => {
  for (const { target, isIntersecting } of entries) {
    if (isIntersecting && target.isConnected) target.loadClip();
  }
});

function label(control, key) {
  control.title = t(key);
  control.setAttribute('aria-label', control.title);
}

class ClipPlayer extends HTMLElement {
  static observedAttributes = ['src'];

  set src(url) {
    if (url) this.setAttribute('src', url);
    else this.removeAttribute('src');
  }

  connectedCallback() {
    if (this.hasAttribute('src')) visible.observe(this);
  }

  disconnectedCallback() {
    visible.unobserve(this);
    this.controller?.abort();
    if (this.audio) {
      this.audio.pause();
      this.audio.removeAttribute('src');
      this.audio.load();
      this.audio = null;
    }
    this.replaceChildren();
  }

  attributeChangedCallback() {
    if (!this.isConnected) return;
    this.disconnectedCallback();
    this.connectedCallback();
  }

  loadClip() {
    visible.unobserve(this);
    const url = this.getAttribute('src');
    if (!url || this.audio) return;
    this.controller = new AbortController();
    const { signal } = this.controller;
    this.innerHTML = `
      <button type="button" class="clip-toggle"></button>
      <div class="clip-track">
        <svg viewBox="0 0 1000 28" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 14H1000"/><path d="M0 14H1000"/>
        </svg>
        <input type="range" min="0" max="1" step="0.01" value="0" disabled>
      </div>
      <span class="clip-time">–:––</span>
      <div class="clip-volume">
        <button type="button"></button>
        <div><input type="range" min="0" max="1" step="0.01" value="1"></div>
      </div>
      <audio hidden preload="metadata"></audio>`;
    const audio = this.audio = this.querySelector('audio');
    const toggle = this.querySelector('.clip-toggle');
    const track = this.querySelector('.clip-track');
    const seek = track.querySelector('input');
    const timer = this.querySelector('.clip-time');
    const volume = this.querySelector('.clip-volume input');
    const mute = this.querySelector('.clip-volume button');
    const download = document.createElement('a');
    if (this.hasAttribute('segment')) {
      download.href = url;
      download.download = 'segment-' + this.getAttribute('segment') + '.wav';
      download.innerHTML = icon('download');
      this.append(download);
    }

    const controls = () => {
      const silent = audio.muted || !audio.volume;
      label(toggle, audio.paused ? 'play_audio' : 'pause_audio');
      label(mute, silent ? 'unmute_audio' : 'mute_audio');
      label(volume, 'volume');
      label(seek, 'seek_audio');
      label(download, 'download');
      toggle.innerHTML = icon(audio.paused ? 'play' : 'pause');
      mute.innerHTML = icon(silent ? 'muted' : 'volume');
      volume.value = silent ? 0 : audio.volume;
      volume.style.setProperty('--fill', volume.value * 100 + '%');
    };
    const progress = () => {
      if (!Number.isFinite(audio.duration) || !audio.duration) return;
      seek.disabled = false;
      seek.max = audio.duration;
      seek.value = audio.currentTime;
      const time = fmtTime(audio.currentTime) + ' / ' + fmtTime(audio.duration);
      if (timer.textContent !== time) {
        timer.textContent = time;
        seek.setAttribute('aria-valuetext', time);
      }
      track.style.setProperty('--pos', 100 * audio.currentTime / audio.duration + '%');
    };
    const unavailable = () => {
      timer.textContent = t('audio_error');
      seek.disabled = toggle.disabled = true;
    };
    controls();
    window.addEventListener('tts:language', controls, { signal });
    toggle.onclick = () => {
      if (audio.paused) playExclusive(audio).catch(unavailable);
      else audio.pause();
    };
    mute.onclick = () => {
      audio.muted = audio.volume ? !audio.muted : false;
      if (!audio.volume) audio.volume = 1;
    };
    volume.oninput = () => { audio.muted = false; audio.volume = Number(volume.value); };
    seek.oninput = () => { audio.currentTime = Number(seek.value); progress(); };
    this.oninput = this.onchange = event => event.stopPropagation();
    audio.onvolumechange = controls;
    audio.ontimeupdate = audio.ondurationchange = progress;
    audio.onerror = unavailable;
    let frame;
    const tick = () => {
      progress();
      if (!audio.paused) frame = requestAnimationFrame(tick);
    };
    audio.onplay = () => { controls(); cancelAnimationFrame(frame); tick(); };
    audio.onpause = () => { controls(); cancelAnimationFrame(frame); progress(); };
    audio.onloadedmetadata = async () => {
      progress();
      // Keep native range streaming for long recordings instead of decoding them in full.
      if (!(audio.duration > 0 && audio.duration <= 180)) return;
      try {
        const buffer = await decodeWaveform(url, signal);
        if (signal.aborted) return;
        const peaks = samplePeaks(buffer.getChannelData(0), Math.max(48, Math.round(track.clientWidth / 3)));
        const max = Math.max(0.02, ...peaks);
        const path = peaks.map((value, i) => {
          const x = (i + 0.5) * 1000 / peaks.length;
          const h = Math.round(12 * value / max);
          return `M${x.toFixed(1)} ${14-h}V${14+h}`;
        }).join('');
        for (const bar of track.querySelectorAll('path')) bar.setAttribute('d', path);
      } catch {
        // A flat seek bar still works if Web Audio cannot decode this file.
      }
    };
    audio.src = url;
  }
}

customElements.define('clip-player', ClipPlayer);
