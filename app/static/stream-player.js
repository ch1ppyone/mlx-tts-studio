// Schedule mono PCM chunks on one clock to avoid gaps between HTTP messages.
export class StreamPlayer {
  constructor() {
    this.context = null;
    this.nextTime = 0;
    this.sources = new Set();
    this.finished = false;
  }

  start() {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) return;
    this.context = new AudioContextClass();
    this.context.resume().catch(() => {});
  }

  append(encoded, sampleRate) {
    if (!this.context || this.finished) return;
    const raw = atob(encoded);
    const bytes = Uint8Array.from(raw, ch => ch.charCodeAt(0));
    const view = new DataView(bytes.buffer);
    const buffer = this.context.createBuffer(1, bytes.length / 2, sampleRate);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
    const source = this.context.createBufferSource();
    source.buffer = buffer;
    source.connect(this.context.destination);
    this.sources.add(source);
    source.onended = () => {
      this.sources.delete(source);
      if (this.finished && !this.sources.size) this.close();
    };
    const when = Math.max(this.context.currentTime + 0.06, this.nextTime);
    source.start(when);
    this.nextTime = when + buffer.duration;
  }

  finish() {
    this.finished = true;
    if (!this.sources.size) this.close();
  }

  close() {
    this.finished = true;
    for (const source of this.sources) {
      try { source.stop(); } catch (_) {}
    }
    this.sources.clear();
    if (this.context) this.context.close().catch(() => {});
    this.context = null;
  }
}
