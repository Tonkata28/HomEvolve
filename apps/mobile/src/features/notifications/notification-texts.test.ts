import { describe, expect, it, vi } from 'vitest';

vi.mock('../../config', () => ({ config: { apiUrl: 'http://localhost:3000/api' } }));
import { en2 } from '../../strings/en-2';
import { monthYear } from '../finance/finance-api';

describe('notification texts', () => {
  it('show a charged period as a month and year, not a raw date', () => {
    expect(monthYear('2026-12-01')).toBe('декември 2026');
    expect(monthYear('2026-01-01')).toBe('януари 2026');
    expect(monthYear('')).toBe('');
  });

  it('use "an" before a vowel in English meeting invitations', () => {
    expect(en2.notifications.meeting('Extraordinary general meeting')).toBe(
      'Invitation to an extraordinary general meeting',
    );
    expect(en2.notifications.meeting('General meeting')).toBe('Invitation to a general meeting');
  });
});
