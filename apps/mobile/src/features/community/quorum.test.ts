import { describe, expect, it } from 'vitest';
import { quorumOf, tallyOf } from './quorum';

// The same cases as apps/api/tests/test_quorum.py: the hints must match the protocol.
const SHARES = { a: 40, b: 35, c: 25 };

describe('quorum and majorities by ideal parts', () => {
  it('follows ЗУЕС чл. 15', () => {
    expect(quorumOf(SHARES, ['a'], 'FIRST', false).reached).toBe(false);
    expect(quorumOf(SHARES, ['a', 'c'], 'FIRST', false).reached).toBe(true);
    expect(quorumOf(SHARES, ['a', 'c'], 'FIRST', true).needed).toBe(75);
    expect(quorumOf(SHARES, ['c'], 'AFTER_HOUR', false).reached).toBe(false);
    expect(quorumOf(SHARES, [], 'NEXT_DAY', false).reached).toBe(true);
  });

  it('follows ЗУЕС чл. 17', () => {
    const votes = { a: 'FOR', c: 'AGAINST' } as const;
    expect(tallyOf(SHARES, ['a', 'c'], votes, 'OVER_50_PRESENT').passes).toBe(true);
    expect(tallyOf(SHARES, ['a', 'c'], votes, 'OVER_50_ALL').passes).toBe(false);
    expect(tallyOf(SHARES, ['a'], { b: 'FOR' }, 'OVER_50_PRESENT').for).toBe(0);
  });
});
