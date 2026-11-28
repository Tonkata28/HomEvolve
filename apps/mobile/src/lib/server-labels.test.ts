import { describe, expect, it } from 'vitest';
import { englishLabel, englishLabels } from './server-labels';

describe('server labels in English', () => {
  it('rewrites exact unit and entrance labels', () => {
    expect(englishLabel('Ап. 12 · Вход А')).toBe('Apt 12 · Entrance А');
    expect(englishLabel('Ап. 7 · Вход Б · ет. 3')).toBe('Apt 7 · Entrance Б · Floor 3');
    expect(englishLabel('Вход А, Б')).toBe('Entrance А, Б');
    expect(englishLabel('Сградата')).toBe('The building');
  });

  it('leaves free text alone', () => {
    expect(englishLabel('Вход А е отворен цял ден')).toBe('Вход А е отворен цял ден');
    expect(englishLabel('Виж Ап. 12 · Вход А утре')).toBe('Виж Ап. 12 · Вход А утре');
  });

  it('walks nested responses', () => {
    expect(englishLabels({ a: [{ unitLabel: 'Ап. 2 · Вход А', n: 1 }], b: null })).toEqual({
      a: [{ unitLabel: 'Apt 2 · Entrance А', n: 1 }],
      b: null,
    });
  });
});
