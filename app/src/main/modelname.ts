import fs from 'node:fs';
import path from 'node:path';
import { resolveInside } from './files';

/**
 * A name to suggest when a model is saved the first time. Every new model is called "New model" until then, which made
 * every first save offer "New model.soma". The model itself usually says what it is: the agent describes it in the
 * docstring of model.py, and the parts have names. Nothing here is written anywhere, the user sees it in the save dialog
 * and can change it there.
 */

/** Names a model has before anyone named it (older models: the German one). Same list as DEFAULT_MODEL_NAMES in soma's cli.py. */
export const DEFAULT_MODEL_NAMES = ['New model', 'Neues Modell'];
export const isDefaultModelName = (n: string | undefined | null) => !n || DEFAULT_MODEL_NAMES.includes(n.trim());

const MAX_LEN = 60;

/** First line of a Python module's docstring, or null. Comments, blank lines and a shebang may come before it. */
export function moduleDocstring(source: string): string | null {
  const m = /^(?:[ \t]*(?:#[^\n]*)?\r?\n)*[ \t]*[rRuU]?("""|''')([\s\S]*?)\1/.exec(source.replace(/^\uFEFF/, ''));
  if (!m) return null;
  const line = m[2].split(/\r?\n/).map((l) => l.trim()).find((l) => l);
  return line ?? null;
}

/**
 * A docstring's first line as a name: its first phrase ("Phone stand: holds a phone at 60°" → "Phone stand"), without a
 * leading article or a final period, at most MAX_LEN characters, cut at a word.
 */
export function nameFromDocstring(line: string): string | null {
  let n = line.split(/: | - | – | — |\. |\(|;/)[0].trim().replace(/[.:,]+$/, '').trim();
  n = n.replace(/^(?:a|an|the)\s+/i, '');
  if (n.length > MAX_LEN) {
    const cut = n.slice(0, MAX_LEN + 1);
    n = cut.includes(' ') ? cut.slice(0, cut.lastIndexOf(' ')) : cut.slice(0, MAX_LEN);
    n = n.replace(/[\s,;:–—-]+$/, '');
  }
  if (!/\p{L}/u.test(n) || isDefaultModelName(n)) return null;
  return n.charAt(0).toUpperCase() + n.slice(1);
}

interface MapPart { name?: unknown; role?: unknown; group?: unknown }

/**
 * A name from the parts of the last build: the top groups and the ungrouped parts, in the model's order. Reference parts
 * (a board the case is built around) are left out, so are standard parts (screws) unless there is nothing else.
 * "Bracket", "Body and Lid", "Base, Arm and 3 more".
 */
export function nameFromParts(parts: MapPart[]): string | null {
  const own = parts.filter((p) => p.role !== 'reference');
  const chosen = own.some((p) => p.role !== 'hardware') ? own.filter((p) => p.role !== 'hardware') : own;
  const names: string[] = [];
  for (const p of chosen) {
    const top = typeof p.group === 'string' && p.group ? p.group.split('/')[0] : typeof p.name === 'string' ? p.name : '';
    const n = top.replace(/\s+/g, ' ').trim();
    if (n && !names.includes(n)) names.push(n);
  }
  if (!names.length) return null;
  const n = names.length === 1 ? names[0]
    : names.length === 2 ? `${names[0]} and ${names[1]}`
      : `${names[0]}, ${names[1]} and ${names.length - 2} more`;
  return n.length > MAX_LEN ? `${names[0].slice(0, MAX_LEN - 9).trim()} and more` : n;
}

const readText = (file: string) => { try { return fs.readFileSync(file, 'utf8'); } catch { return null; } };

/**
 * The suggestion for a model in `dir`: the docstring of its script when the agent (or the user) wrote one, otherwise its
 * parts, otherwise null (the caller keeps the model's name). The template's own docstring describes the starter box, not
 * the user's model, so it does not count. Every file may be missing or broken: then the next source is tried.
 */
export function suggestModelName(dir: string, entry = 'model.py', templateScript?: string): string | null {
  let script: string | null = null;
  try { script = readText(resolveInside(dir, entry)); } catch { /* an entry outside the model: not read */ }
  const doc = script ? moduleDocstring(script) : null;
  const templateDoc = templateScript ? moduleDocstring(templateScript) : null;
  if (doc && doc !== templateDoc) {
    const n = nameFromDocstring(doc);
    if (n) return n;
  }
  try {
    const map = JSON.parse(readText(path.join(dir, '.soma', 'model.map.json')) ?? 'null') as { parts?: unknown } | null;
    if (map && Array.isArray(map.parts)) return nameFromParts(map.parts.filter((p): p is MapPart => !!p && typeof p === 'object'));
  } catch { /* no build yet or a broken map */ }
  return null;
}

/** `stem.soma` in `dir`, or `stem 2.soma`, `stem 3.soma` … when that file is taken: the first save should not offer to replace another model. */
export function freeFileName(dir: string, stem: string, ext: string): string {
  let name = `${stem}${ext}`;
  for (let n = 2; n < 1000 && fs.existsSync(path.join(dir, name)); n++) name = `${stem} ${n}${ext}`;
  return name;
}
