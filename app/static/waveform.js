import { $ } from './dom.js';

let waveBuffer = null;
let wavePeaks = [];
let waveAnim = null;
let audioCtx = null;
let sourceId = 0;

export function getWavePeaks() { return wavePeaks; }

export function fmtTime(s) {
  const m = Math.floor(s / 60);
  const ss = Math.floor(s % 60).toString().padStart(2, '0');
  return `${m}:${ss}`;
}

export function sizeCanvas() {
  const c = $('#wave-canvas');
  if (!c) return;
  c.width = c.clientWidth * devicePixelRatio;
  c.height = c.clientHeight * devicePixelRatio;
  if (wavePeaks.length) drawWave(0);
}

export function computePeaks() {
  if (!waveBuffer) return;
  const data = waveBuffer.getChannelData(0);
  const canvas = $('#wave-canvas');
  if (!canvas) return;
  const bars = Math.floor(canvas.width / (devicePixelRatio * 3));
  wavePeaks = samplePeaks(data, bars);
}

export function samplePeaks(data, bars) {
  const count = Math.min(data.length, bars);
  const peaks = [];
  let start = 0;
  for (let i = 1; i <= count; i++) {
    const end = Math.floor(i * data.length / count);
    let peak = 0;
    for (; start < end; start++) peak = Math.max(peak, Math.abs(data[start]));
    peaks.push(peak);
  }
  return peaks;
}

export async function decodeWaveform(url, signal) {
  if (!audioCtx) audioCtx = new AudioContext();
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error(response.statusText);
  return audioCtx.decodeAudioData(await response.arrayBuffer());
}

export function drawWave(progress) {
  const c = $('#wave-canvas');
  if (!c || !wavePeaks.length) return;
  const ctx = c.getContext('2d');
  const W = c.width, H = c.height;
  ctx.clearRect(0, 0, W, H);
  const barW = devicePixelRatio * 2;
  const gap = devicePixelRatio * 1;
  const tot = barW + gap;
  const played = Math.floor(wavePeaks.length * progress);
  const style = getComputedStyle(c);
  const accent = style.getPropertyValue('--wave-on');
  const inactive = style.getPropertyValue('--wave-off');
  const peak = Math.max(.02, ...wavePeaks);
  for (let i = 0; i < wavePeaks.length; i++) {
    const h = Math.max(2, wavePeaks[i] / peak * H * 0.92);
    ctx.fillStyle = i < played ? accent : inactive;
    ctx.fillRect(i * tot, (H - h) / 2, barW, h);
  }
}

export async function loadWaveform(url) {
  const id = ++sourceId;
  waveBuffer = null;
  wavePeaks = [];
  sizeCanvas();
  if (!url) return;
  try {
    const decoded = await decodeWaveform(url);
    if (sourceId !== id) return;
    waveBuffer = decoded;
    computePeaks();
    drawWave(0);
  } catch (_) {}
}

export function stopWaveAnim() {
  if (waveAnim) cancelAnimationFrame(waveAnim);
  waveAnim = null;
}

export function startWaveAnim(audioEl) {
  stopWaveAnim();
  function tick() {
    if (!audioEl.paused && audioEl.duration) {
      drawWave(audioEl.currentTime / audioEl.duration);
    }
    waveAnim = requestAnimationFrame(tick);
  }
  tick();
}
