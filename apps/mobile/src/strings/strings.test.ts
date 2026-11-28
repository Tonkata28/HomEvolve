import { describe, expect, it } from 'vitest';
import { bg } from './bg';
import { en } from './en';

type Tree = Record<string, unknown>;

/** Every key path of a text tree, with functions and arrays as leaves. */
function paths(tree: Tree, prefix = ''): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    value !== null && typeof value === 'object' && !Array.isArray(value)
      ? paths(value as Tree, `${prefix}${key}.`)
      : [`${prefix}${key}`],
  );
}

function at(tree: Tree, path: string): unknown {
  return path.split('.').reduce<unknown>((node, key) => (node as Tree | undefined)?.[key], tree);
}

describe('English texts', () => {
  it('translate every Bulgarian key', () => {
    const missing = paths(bg as Tree).filter((p) => at(en, p) === undefined);
    expect(missing).toEqual([]);
  });

  it('have no keys Bulgarian does not have', () => {
    const extra = paths(en).filter((p) => at(bg as Tree, p) === undefined);
    expect(extra).toEqual([]);
  });

  it('keep the same kind of value (text, function, list)', () => {
    const kind = (v: unknown) => (Array.isArray(v) ? 'array' : typeof v);
    const differ = paths(bg as Tree).filter((p) => {
      const e = at(en, p);
      return e !== undefined && kind(e) !== kind(at(bg as Tree, p));
    });
    expect(differ).toEqual([]);
  });

  it('contain no Cyrillic except the language name', () => {
    const cyr = paths(en).filter((p) => {
      const v = at(en, p);
      return typeof v === 'string' && /[а-яА-Я]/.test(v) && p !== 'profile.bulgarian';
    });
    expect(cyr).toEqual([]);
  });
});
