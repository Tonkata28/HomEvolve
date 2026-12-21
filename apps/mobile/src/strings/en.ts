import { en1 } from './en-1';
import { en2 } from './en-2';
import { en3 } from './en-3';
import { en4 } from './en-4';
import { en5 } from './en-5';

/** All English texts. A missing key falls back to Bulgarian (see index.ts). */
export const en: Record<string, unknown> = { ...en1, ...en2, ...en3, ...en4, ...en5 };
