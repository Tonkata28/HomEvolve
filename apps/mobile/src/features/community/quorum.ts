/** Quorum and majorities by ideal parts, kept free of the API client so it can be tested alone. */
export type Majority = 'ALL_100' | 'MIN_75' | 'MIN_51' | 'OVER_50_ALL' | 'OVER_50_PRESENT';
export type Vote = 'FOR' | 'AGAINST' | 'ABSTAIN';
export type AttendanceMode = 'IN_PERSON' | 'PROXY' | 'ONLINE';
export type Round = 'FIRST' | 'AFTER_HOUR' | 'NEXT_DAY';
export const MAJORITIES: Majority[] = [
  'OVER_50_PRESENT',
  'OVER_50_ALL',
  'MIN_51',
  'MIN_75',
  'ALL_100',
];

/**
 * ЗУЕС чл. 15 и 17, the same sums as the server (app/meetings/quorum.py), for the live hints.
 * `shares` maps a unit id to its ideal parts in %.
 */
export function quorumOf(
  shares: Record<string, number>,
  present: string[],
  round: Round,
  dominant: boolean,
) {
  const represented = present.reduce((sum, id) => sum + (shares[id] ?? 0), 0);
  const needed = round === 'NEXT_DAY' ? 0 : round === 'AFTER_HOUR' ? 26 : dominant ? 75 : 51;
  return { represented, needed, reached: represented >= needed - 1e-9 };
}

const MAJORITY_RULES: Record<Majority, [number, 'all' | 'present', boolean]> = {
  ALL_100: [100, 'all', false],
  MIN_75: [75, 'all', false],
  MIN_51: [51, 'all', false],
  OVER_50_ALL: [50, 'all', true],
  OVER_50_PRESENT: [50, 'present', true],
};

export function tallyOf(
  shares: Record<string, number>,
  present: string[],
  votes: Record<string, Vote>,
  majority: Majority,
) {
  const sum = (choice: Vote) =>
    Object.entries(votes)
      .filter(([id, v]) => v === choice && present.includes(id))
      .reduce((total, [id]) => total + (shares[id] ?? 0), 0);
  const [needed, base, strictly] = MAJORITY_RULES[majority];
  const whole =
    base === 'all'
      ? Object.values(shares).reduce((a, b) => a + b, 0)
      : present.reduce((a, id) => a + (shares[id] ?? 0), 0);
  const forShare = whole > 0 ? (sum('FOR') / whole) * 100 : 0;
  return {
    for: sum('FOR'),
    against: sum('AGAINST'),
    abstain: sum('ABSTAIN'),
    passes: strictly ? forShare > needed : forShare >= needed - 1e-9,
  };
}
