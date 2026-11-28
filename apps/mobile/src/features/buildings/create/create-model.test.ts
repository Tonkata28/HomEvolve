import { describe, expect, it } from 'vitest';
import {
  formatIban,
  generateUnits,
  ibanIsValid,
  looksPersonal,
  nextEntranceName,
} from './create-model';

describe('create-building wizard', () => {
  it('spreads apartments evenly over the floors, bottom up', () => {
    const units = generateUnits({ name: 'А', floors: '6', units: '12', owners: {} });
    expect(units).toHaveLength(12);
    expect(units.slice(0, 3)).toEqual([
      { number: '1', floor: 1 },
      { number: '2', floor: 1 },
      { number: '3', floor: 2 },
    ]);
    expect(units.at(-1)).toEqual({ number: '12', floor: 6 });
  });

  it('makes no apartments from half-typed numbers', () => {
    expect(generateUnits({ name: 'А', floors: '', units: '12', owners: {} })).toEqual([]);
    expect(generateUnits({ name: 'А', floors: '0', units: '12', owners: {} })).toEqual([]);
  });

  it('names entrances with the next free Bulgarian letter', () => {
    expect(nextEntranceName(['А'])).toBe('Б');
    expect(nextEntranceName(['А', 'В'])).toBe('Б');
  });

  it('checks IBAN digits like the bank does', () => {
    expect(ibanIsValid('BG80 BNBG 9661 1020 3456 78')).toBe(true);
    expect(ibanIsValid('BG81 BNBG 9661 1020 3456 78')).toBe(false);
    expect(formatIban('bg80bnbg96611020345678')).toBe('BG80 BNBG 9661 1020 3456 78');
  });

  it('warns about personal accounts, not about the condominium', () => {
    expect(looksPersonal('Иван Петров Иванов')).toBe(true);
    expect(looksPersonal('ЕС бул. Пещерско шосе 100, вх. Б')).toBe(false);
    expect(looksPersonal('Етажна собственост Липа 12')).toBe(false);
  });
});
