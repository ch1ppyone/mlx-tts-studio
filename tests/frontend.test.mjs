import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { StreamPlayer } from '../app/static/stream-player.js';
import { transferBatch, percentage } from '../app/static/transfers.js';

test('download progress counts bytes, keeps finished files and handles unknown totals', () => {
  const tracked = new Set();
  const first = {model:'a', downloading:true, disk_bytes:90, total_bytes:100};
  const next = {model:'b', downloading:true, disk_bytes:10, total_bytes:900};
  const batch = transferBatch([first, next], tracked);
  assert.equal(percentage(batch.bytes, batch.total), '10%');
  const ready = {...first, revision:'done', downloading:false, disk_bytes:100};
  const later = transferBatch([ready, next], tracked);
  assert.equal(percentage(later.bytes, later.total), '11%');
  assert.equal(percentage(100, 100), '99%');
  assert.equal(percentage(100, 100, true), '100%');
  const unknown = transferBatch([ready, {...next, total_bytes:null}], tracked);
  assert.equal(percentage(unknown.bytes, unknown.total), '');
  assert.equal(transferBatch([ready], tracked), null);
  assert.equal(tracked.size, 0);
});

const stored = new Map([
  ['tts-engine', 'qwen3'], ['tts-draft', 'Saved text'],
  ['tts-draft-by-engine', JSON.stringify({ qwen3: 'Saved text', kokoro: 'Other text' })],
]);
globalThis.localStorage = {
  getItem: key => stored.get(key) ?? null,
  setItem: (key, value) => stored.set(key, value),
  removeItem: key => stored.delete(key),
};
const { S } = await import('../app/static/state.js');
const { saveDraft, saveDraftForEngine } = await import('../app/static/settings.js');

test('drafts restore from storage and stay independent across engines', () => {
  assert.equal(S.lastTextByEngine.qwen3, 'Saved text');
  assert.equal(S.lastTextByEngine.kokoro, 'Other text');
  saveDraft('Updated text');
  saveDraftForEngine('kokoro', '');
  const drafts = JSON.parse(stored.get('tts-draft-by-engine'));
  assert.equal(drafts.qwen3, 'Updated text');
  assert.equal(drafts.kokoro, '');
  assert.equal(stored.get('tts-draft'), 'Updated text');
});

test('PCM is decoded signed little-endian and chunks share a playback clock', () => {
  class FakeContext {
    currentTime = 1;
    buffers = [];
    sources = [];
    resume() { return Promise.resolve(); }
    close() { this.closed = true; return Promise.resolve(); }
    createBuffer(channels, size, rate) {
      const samples = new Float32Array(size);
      const buffer = { duration: size / rate, getChannelData: () => samples };
      this.buffers.push(buffer);
      return buffer;
    }
    createBufferSource() {
      const source = { connect() {}, start(time) { this.time = time; }, stop() { this.stopped = true; } };
      this.sources.push(source);
      return source;
    }
  }
  globalThis.window = { AudioContext: FakeContext };
  const player = new StreamPlayer();
  player.start();
  const context = player.context;
  const pcm = Buffer.from([0, 128, 255, 127]).toString('base64');
  player.append(pcm, 2);
  player.append(pcm, 2);
  assert.equal(context.buffers[0].getChannelData()[0], -1);
  assert.equal(context.buffers[0].getChannelData()[1], 32767 / 32768);
  assert.equal(context.sources[1].time - context.sources[0].time, 1);
  player.finish();
  assert.notEqual(player.context, null); // The final queued audio must finish playing.
  context.sources[0].onended();
  context.sources[1].onended();
  assert.equal(player.context, null);
  assert.equal(context.closed, true);
});

test('cancellation stops scheduled audio immediately', () => {
  const player = new StreamPlayer();
  player.start();
  const context = player.context;
  player.append('AAA=', 24000);
  player.close();
  assert.equal(context.sources[0].stopped, true);
  assert.equal(context.closed, true);
  assert.equal(player.sources.size, 0);
});

test('all browser modules parse successfully', () => {
  for (const file of readdirSync('app/static').filter(file => file.endsWith('.js'))) {
    execFileSync(process.execPath, ['--input-type=module', '--check'], { input: readFileSync(`app/static/${file}`) });
  }
});

test('server history is authoritative and only legacy entries are merged', async () => {
  const { loadHistory } = await import('../app/static/history.js');
  const legacy = { id: 'a'.repeat(16), ts: 1, settings: { engine: 'kokoro', model: 'old' } };
  const deleted = { id: 'b'.repeat(32), ts: 2, settings: { engine: 'kokoro', model: 'old' } };
  const saved = { id: 'c'.repeat(32), ts: 3, settings: { engine: 'qwen3', model: 'current' }, stats: { duration: '1' } };
  stored.set('tts-history', JSON.stringify([deleted, legacy]));
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ items: [saved] }) });
  S.resultByScope = {};
  await loadHistory();
  assert.deepEqual(S.genHistory.map(item => item.id), [saved.id, legacy.id]);
  assert.equal(S.resultByScope['qwen3::current'].audioId, saved.id);
});

test('long text and speaker turns retain Unicode and fit the segment limit', async () => {
  const {splitText,clipKey} = await import('../app/static/segments.js');
  const source = '🌸'.repeat(5000);
  const parts = splitText('[S1] ' + source + '\n[S2] Привет!',true);
  assert.equal(parts.pop(), '[S2] Привет!');
  assert.ok(parts.every(s => s.startsWith('[S1] ') && Array.from(s).length <= 320));
  assert.equal(parts.map(s => s.slice(5)).join(''),source);
  const body = {voice:'af_heart',text:'Hi',speed:1};
  assert.equal(clipKey(body),clipKey({...body,job_id:'new',stream:true}));
  assert.notEqual(clipKey(body),clipKey({...body,speed:1.2}));
});

test('studio icon is built only from the monochrome SVG mark', () => {
  const mark = readFileSync('app/static/studio-mark.svg', 'utf8');
  const svg = readFileSync('app/static/studio-icon.svg', 'utf8');
  assert.ok(svg.includes(mark.match(/<path[^>]+\/>/s)[0]));
  const icns = readFileSync('src-tauri/icons/icon.icns');
  assert.equal(icns.toString('ascii', 0, 4), 'icns');
  assert.equal(icns.readUInt32BE(4),icns.length);
  assert.ok(icns.includes(readFileSync('src-tauri/icons/icon.png')));
});

test('waveform keeps the final peak, negative samples and short clips', async () => {
  const { samplePeaks } = await import('../app/static/waveform.js');
  assert.deepEqual(samplePeaks([-0.5, 0, 0.1, 0, -1], 2), [0.5, 1]);
  assert.deepEqual(samplePeaks([0, -1], 40), [0, 1]);
  assert.deepEqual(samplePeaks([], 2), []);
  assert.deepEqual(samplePeaks([1], 0), []);
});

test('switching tracks stops the previous player, even while play is pending', async () => {
  const { playExclusive, pausePlayback } = await import('../app/static/playback.js');
  let rejectPlay;
  const first = {
    play: () => new Promise((_, reject) => { rejectPlay = reject; }),
    pause: () => rejectPlay(new DOMException('Switched', 'AbortError')),
  };
  const second = {
    play() { this.paused = false; },
    pause() { this.paused = true; },
  };
  const pending = playExclusive(first);
  await playExclusive(second);
  await pending;
  assert.equal(second.paused, false);
  pausePlayback();
  assert.equal(second.paused, true);
  await assert.rejects(playExclusive({ play: async () => { throw Error('Unavailable'); }, paused: true }), /Unavailable/);
});
