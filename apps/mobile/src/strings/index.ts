import { bg, type Texts } from './bg';
import { en } from './en';
import { currentLang } from './lang';

type Tree = Record<string, unknown>;

/** Lays the translation over the Bulgarian texts, so a key not yet translated still shows something. */
function overlay(base: Tree, top: Tree): Tree {
  const out: Tree = { ...base };
  for (const [key, value] of Object.entries(top)) {
    const under = base[key];
    const plain = (v: unknown) => v !== null && typeof v === 'object' && !Array.isArray(v);
    out[key] = plain(under) && plain(value) ? overlay(under as Tree, value as Tree) : value;
  }
  return out;
}

export const lang = currentLang();

// Screen readers and hyphenation follow the page language.
if (typeof document !== 'undefined') document.documentElement.lang = lang;

/** The texts of the chosen language. Chosen once at start; changing language reloads the app. */
export const t: Texts = lang === 'en' ? (overlay(bg as Tree, en) as unknown as Texts) : bg;

/** For dates and numbers: Bulgarian or British English formatting. */
export const locale = lang === 'en' ? 'en-GB' : 'bg-BG';
