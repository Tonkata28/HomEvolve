/** Which language the app shows. Saved on this device; the profile also stores it for emails. */
export type Lang = 'bg' | 'en';

const KEY = 'homevolve.lang';

export function currentLang(): Lang {
  try {
    return localStorage.getItem(KEY) === 'en' ? 'en' : 'bg';
  } catch {
    return 'bg';
  }
}

/** True once this device has picked a language itself. */
export function hasSavedLang(): boolean {
  try {
    return localStorage.getItem(KEY) !== null;
  } catch {
    return false;
  }
}

/** Saves the choice and reloads, so every screen is built again in the new language. */
export function switchLang(lang: Lang, reload = true): void {
  try {
    localStorage.setItem(KEY, lang);
  } catch {
    /* private mode: the choice lasts until reload */
  }
  if (reload) window.location.reload();
}
