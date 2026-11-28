/**
 * Turns the text of a house book (from pdf.js or OCR) into apartments and owners.
 *
 * House books differ in layout, so instead of one fixed format we look for the parts that
 * every row has: an apartment ("ап. 12"), sometimes an entrance ("вх. А") and one or more
 * names ("Иван Петров Иванов"). A row that is not clearly understood is marked for review
 * instead of guessed: the person checks it on the next screen (Figma 714:4177).
 */

export interface BookEntry {
  /** null when the row does not say and the building has more than one entrance. */
  entrance: string | null;
  number: string;
  owners: string[];
  /** false → shown as "за проверка". */
  certain: boolean;
}

/** OCR often reads Cyrillic letters as the Latin letters that look the same. */
const LATIN_TO_CYRILLIC: Record<string, string> = {
  A: 'А',
  B: 'В',
  E: 'Е',
  K: 'К',
  M: 'М',
  H: 'Н',
  O: 'О',
  P: 'Р',
  C: 'С',
  T: 'Т',
  X: 'Х',
  Y: 'У',
  a: 'а',
  e: 'е',
  o: 'о',
  p: 'р',
  c: 'с',
  x: 'х',
  y: 'у',
  k: 'к',
  m: 'м',
  h: 'н',
  t: 'т',
  b: 'в',
};

/** Words that start with a capital letter but are not part of a person's name. */
const NOT_NAMES = new Set([
  'Вход',
  'Вх',
  'Ап',
  'Апартамент',
  'Етаж',
  'Ет',
  'Собственик',
  'Собственици',
  'Обект',
  'Домова',
  'Книга',
  'Етажна',
  'Собственост',
  'Име',
  'Презиме',
  'Фамилия',
  'Идеални',
  'Части',
  'Магазин',
  'Офис',
  'Гараж',
  'Ателие',
]);

const APARTMENT =
  /(?:^|[\s,;(])(?:ап|апт|апартамент|обект)\s*\.?\s*(?:№\s*)?(\d{1,4}[а-яА-Я]?)(?=$|[\s,;).])/i;
const ROW_START_NUMBER = /^\s*№?\s*(\d{1,4})\s*[.)]?\s+/;
const ENTRANCE = /(?:^|[\s,;(])вх(?:од)?\s*\.?\s*([А-ЯA-Z])(?=$|[\s,;).])/i;
const NAME_WORD = /^[А-Я][а-я]+(?:-[А-Я][а-я]+)?$/;

/** Extra look-alikes that are only safe inside an otherwise Bulgarian line ("An." is "Ап."). */
const LATIN_TO_CYRILLIC_IN_BULGARIAN: Record<string, string> = {
  ...LATIN_TO_CYRILLIC,
  n: 'п',
  u: 'и',
  r: 'г',
};

/**
 * Turns Latin look-alikes back into Cyrillic, word by word:
 * - inside a word that is already partly Cyrillic ("Пaнaйотов");
 * - in a Bulgarian line, a whole word made only of look-alikes ("An." → "Ап.", "Bx." → "Вх.").
 */
export function fixLookAlikes(line: string): string {
  const bulgarian = /[А-Яа-я]/.test(line);
  return line.replace(/[A-Za-zА-Яа-я-]+/g, (word) => {
    if (/[А-Яа-я]/.test(word)) return [...word].map((ch) => LATIN_TO_CYRILLIC[ch] ?? ch).join('');
    const onlyLookAlikes = [...word].every((ch) => ch in LATIN_TO_CYRILLIC_IN_BULGARIAN);
    return bulgarian && onlyLookAlikes
      ? [...word].map((ch) => LATIN_TO_CYRILLIC_IN_BULGARIAN[ch]).join('')
      : word;
  });
}

function entranceLetter(raw: string): string {
  const upper = raw.toUpperCase();
  return LATIN_TO_CYRILLIC[upper] ?? upper;
}

/** "Калоян Киков, Мария Кикова" → two names. Single words and long runs are left for review. */
function namesIn(text: string): { names: string[]; clean: boolean } {
  const chunks = text.split(/[,;|/]| и /);
  const names: string[] = [];
  let clean = true;
  for (const chunk of chunks) {
    const words = chunk
      .split(/\s+/)
      .map((w) => w.replace(/[.:]+$/, ''))
      .filter((w) => NAME_WORD.test(w) && !NOT_NAMES.has(w));
    if (words.length === 0) continue;
    if (words.length === 1 || words.length > 3) clean = false;
    if (words.length >= 2) names.push(words.join(' '));
  }
  return { names, clean: clean && names.length > 0 };
}

export function parseHouseBook(text: string, entrances: string[]): BookEntry[] {
  const single = entrances.length === 1 ? entrances[0]! : null;
  let section: string | null = null;
  const found = new Map<string, BookEntry>();

  for (const rawLine of text.split(/\r?\n/)) {
    const line = fixLookAlikes(rawLine.replace(/[–—]/g, '-')).trim();
    if (!line) continue;

    const entranceMatch = line.match(ENTRANCE);
    const apartmentMatch = line.match(APARTMENT);
    const rowNumber = apartmentMatch ? null : line.match(ROW_START_NUMBER);

    // A heading such as "Вход Б" applies to the rows below it.
    if (entranceMatch && !apartmentMatch && !rowNumber) {
      const letter = entranceLetter(entranceMatch[1]!);
      if (entrances.includes(letter)) section = letter;
      continue;
    }

    const number = apartmentMatch?.[1] ?? rowNumber?.[1];
    if (!number) continue;

    const rest = line
      .replace(APARTMENT, ' ')
      .replace(ENTRANCE, ' ')
      .replace(/ет(?:аж)?\s*\.?\s*-?\d+/gi, ' ')
      .replace(/\d+([.,]\d+)?\s*%?/g, ' ');
    const { names, clean } = namesIn(rest);

    let entrance: string | null = single;
    if (entranceMatch) entrance = entranceLetter(entranceMatch[1]!);
    else if (section) entrance = section;
    const knownEntrance = entrance !== null && entrances.includes(entrance);

    const key = `${knownEntrance ? entrance : '?'}|${number}`;
    const previous = found.get(key);
    const owners = [...new Set([...(previous?.owners ?? []), ...names])];
    found.set(key, {
      entrance: knownEntrance ? entrance : null,
      number,
      owners,
      // Sure only with an explicit "ап." number, a known entrance and clearly written names.
      certain: Boolean(apartmentMatch) && knownEntrance && clean && (previous?.certain ?? true),
    });
  }
  return [...found.values()];
}
