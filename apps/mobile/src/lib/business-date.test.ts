import { describe, expect, it } from 'vitest';
import { businessDate } from './business-date';

describe('Bulgarian business dates', () => {
  it.each([
    ['2026-11-28T22:30:00Z', '2026-11-29'],
    ['2026-06-30T21:30:00Z', '2026-07-01'],
    ['2026-12-31T22:30:00Z', '2027-01-01'],
    ['2026-11-28T21:30:00Z', '2026-11-28'],
    ['2026-11-29T00:30:00+09:00', '2026-11-28'],
  ])('formats %s as %s in Sofia', (instant, expected) => {
    expect(businessDate(new Date(instant))).toBe(expected);
  });
});
