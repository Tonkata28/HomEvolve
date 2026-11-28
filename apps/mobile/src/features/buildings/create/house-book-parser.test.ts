import { describe, expect, it } from 'vitest';
import { fixLookAlikes, parseHouseBook } from './house-book-parser';

describe('house book parser', () => {
  it('reads apartment, floor and owner from a typical row', () => {
    const entries = parseHouseBook('1. Ап. 12, ет. 3 — Иван Петров Иванов 2,450%', ['А']);
    expect(entries).toEqual([
      { entrance: 'А', number: '12', owners: ['Иван Петров Иванов'], certain: true },
    ]);
  });

  it('keeps co-owners together and uses entrance headings', () => {
    const text = ['Вход Б', 'ап. 3  ет. 2  Калоян Киков, Мария Кикова'].join('\n');
    const [entry] = parseHouseBook(text, ['А', 'Б']);
    expect(entry).toEqual({
      entrance: 'Б',
      number: '3',
      owners: ['Калоян Киков', 'Мария Кикова'],
      certain: true,
    });
  });

  it('fixes Latin letters that OCR puts into Cyrillic words', () => {
    expect(fixLookAlikes('Aп. 5 Aнгел Пaнaйотов')).toBe('Ап. 5 Ангел Панайотов');
    const [entry] = parseHouseBook('Aп. 5, вх. A, Aнгел Пaнaйотов', ['А', 'Б']);
    expect(entry).toMatchObject({
      entrance: 'А',
      number: '5',
      owners: ['Ангел Панайотов'],
      certain: true,
    });
  });

  it('understands "An." that OCR makes of "Ап." (real Tesseract output from a photo)', () => {
    const ocr = [
      'An. 1, ет. 1 — Здравко Айвазов',
      'An. 2, ет. 1 — Мария Кикова',
      'An. 3, ет. 2 — Ангел Панайотов',
      '',
    ].join('\n');
    expect(parseHouseBook(ocr, ['А']).map((e) => [e.number, e.owners[0], e.certain])).toEqual([
      ['1', 'Здравко Айвазов', true],
      ['2', 'Мария Кикова', true],
      ['3', 'Ангел Панайотов', true],
    ]);
  });

  it('marks unclear rows for review instead of guessing', () => {
    // A row number without "ап." and only one name word.
    const [entry] = parseHouseBook('4 Иванов', ['А']);
    expect(entry).toMatchObject({ number: '4', owners: [], certain: false });
  });

  it('leaves the entrance open when a building has several and the row does not say', () => {
    const [entry] = parseHouseBook('ап. 7 Здравко Айвазов', ['А', 'Б']);
    expect(entry).toMatchObject({ entrance: null, certain: false, owners: ['Здравко Айвазов'] });
  });

  it('ignores headings and lines without an apartment', () => {
    const text =
      'Домова книга на етажната собственост\nИме Презиме Фамилия Обект Етаж\nап. 1 Мария Иванова';
    expect(parseHouseBook(text, ['А'])).toHaveLength(1);
  });
});
