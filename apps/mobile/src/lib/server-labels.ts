/**
 * The server writes a few place labels in Bulgarian ("Ап. 12 · Вход А · ет. 3", "Вход Б", "Сградата"),
 * and the change history keeps them as saved text. In English they are rewritten here, in one place.
 * Only a whole value that is exactly such a label changes, so chat messages and notes stay as written.
 */
const UNIT = /^Ап\. ([^\s·]+) · Вход ([^·]+?)(?: · ет\. (-?\d+))?$/;
const ENTRANCES = /^Вход ([^\s·]+(?:, [^\s·]+)*)$/;

export function englishLabel(value: string): string {
  const unit = UNIT.exec(value);
  if (unit) return `Apt ${unit[1]} · Entrance ${unit[2]}${unit[3] ? ` · Floor ${unit[3]}` : ''}`;
  const entrances = ENTRANCES.exec(value);
  if (entrances) return `Entrance ${entrances[1]}`;
  return value === 'Сградата' ? 'The building' : value;
}

/** Walks a parsed JSON response and rewrites the labels in place. */
export function englishLabels<T>(data: T): T {
  if (typeof data === 'string') return englishLabel(data) as T;
  if (Array.isArray(data)) return data.map(englishLabels) as T;
  if (data && typeof data === 'object') {
    for (const [k, v] of Object.entries(data)) (data as Record<string, unknown>)[k] = englishLabels(v);
  }
  return data;
}
