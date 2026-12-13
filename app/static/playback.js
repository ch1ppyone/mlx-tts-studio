let current = null;

export function pausePlayback() {
  current?.pause();
  current = null;
}

export async function playExclusive(audio) {
  if (current !== audio) pausePlayback();
  current = audio;
  try {
    await audio.play();
  } catch (error) {
    if (current === audio && audio.paused) current = null;
    if (error.name !== 'AbortError') throw error;
  }
}
