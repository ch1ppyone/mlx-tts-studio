// Split at paragraph and sentence boundaries. A long turn keeps its speaker.
export function splitText(text, dialogue = false, limit = 320) {
  const output = [];
  let speaker = '';
  for (const paragraph of text.trim().split(/\n+/)) {
    const turns = dialogue ? paragraph.split(/(?=\[S[12]\])/) : [paragraph];
    for (let turn of turns) {
      turn = turn.trim();
      if (!turn) continue;
      const tag = dialogue && turn.match(/^\[S[12]\]/);
      if (tag) {
        speaker = tag[0] + ' ';
        turn = turn.slice(tag[0].length).trim();
      }
      const width = limit - speaker.length;
      if (width < 1) throw new RangeError('Segment limit too small');
      const chars = Array.from(turn);
      let offset = 0;
      while (offset < chars.length) {
        const chunk = chars.slice(offset, offset + width);
        let cut = chunk.length;
        if (offset + width < chars.length)
        for (const boundary of [/[.!?。！？…]/u, /[,，;:；]/u, /\s/u]) {
          const index = chunk.findLastIndex(c => boundary.test(c));
          if (index >= width / 3) { cut = index + 1; break; }
        }
        output.push(speaker + chunk.slice(0, cut).join('').trimEnd());
        offset += cut;
        while (/\s/u.test(chars[offset] || '')) offset++;
      }
    }
  }
  return output;
}

export function clipKey(body) {
  const {job_id, stream, ...fields} = body;
  return JSON.stringify(fields);
}

export async function* events(response) {
  if (!response.ok) {
    const {detail} = await response.json();
    throw new Error(Array.isArray(detail) ? detail.map(d => d.msg).join(' · ') : detail || response.statusText);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) return;
      const lines = (buffer + value).split('\n');
      buffer = lines.pop();
      for (const line of lines) {
        if (line.startsWith('data: ')) yield JSON.parse(line.slice(6));
      }
    }
  } finally { await reader.cancel(); }
}
