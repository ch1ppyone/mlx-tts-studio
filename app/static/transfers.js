// Keep completed members in a batch so that finishing a file cannot make the
// overall percentage drop. Use payload bytes, never the mean of percentages.
export function transferBatch(items, tracked) {
  const pending = items.filter(i => !i.offline && (i.downloading || (!i.revision && i.partial_bytes)));
  if (!pending.length) {
    tracked.clear();
    return null;
  }
  for (const i of pending) tracked.add(i.model);
  const rows = items.filter(i => tracked.has(i.model) && !i.offline && (i.revision || pending.includes(i)));
  const bytes = rows.reduce((n, i) => n + i.disk_bytes, 0);
  const total = rows.every(i => i.total_bytes && i.disk_bytes <= i.total_bytes)
    ? rows.reduce((n, i) => n + i.total_bytes, 0) : 0;
  return {rows, bytes, total, active: pending.some(i => i.downloading)};
}

export function percentage(bytes, total, complete = false) {
  if (complete) return '100%';
  if (!total || bytes > total) return '';
  return Math.min(99, Math.floor(100 * bytes / total)) + '%';
}
