import type { BookEntry } from './house-book-parser';
import { t } from '../../../strings';

/**
 * The "create a building" wizard as plain data and pure functions.
 * Screens only display this state; everything here can be tested without a browser.
 */

export type ManagementMode = 'TOGETHER' | 'SEPARATE';

export interface EntranceDraft {
  name: string;
  /** Kept as typed text so a half-typed number does not jump around. */
  floors: string;
  units: string;
  /** Owner names from the house book, by apartment number. */
  owners: Record<string, string>;
}

export interface WizardState {
  name: string;
  city: string;
  /** One of the 28 regions (app/providers/regions.py); filled in from a known town. */
  region: string;
  address: string;
  postalCode: string;
  entrances: EntranceDraft[];
  mode: ManagementMode;
  managed: string[];
  /** Entrance of my own apartment; null when I have none in this building. */
  myEntrance: string | null;
  myNumber: string;
  holder: string;
  iban: string;
  bankName: string;
  /** The recognized house book; null when the owners are typed by hand. */
  book: { fileName: string; fileSize: number; processedAt: string } | null;
  /** Apartments whose owner the recognition was not sure about, by entrance. */
  flagged: Record<string, string[]>;
  /** Rows of the house book that match no apartment of the building. */
  unmatched: string[];
}

export interface UnitDraft {
  number: string;
  floor: number;
}

/** Bulgarian entrances are lettered А, Б, В… */
const LETTERS = 'АБВГДЕЖЗИКЛМНОПРСТУФ';

export function nextEntranceName(existing: string[]): string {
  return [...LETTERS].find((letter) => !existing.includes(letter)) ?? String(existing.length + 1);
}

export function emptyWizard(): WizardState {
  return {
    name: '',
    city: '',
    region: '',
    address: '',
    postalCode: '',
    entrances: [{ name: 'А', floors: '', units: '', owners: {} }],
    mode: 'TOGETHER',
    managed: [],
    myEntrance: null,
    myNumber: '',
    holder: '',
    iban: '',
    bankName: '',
    book: null,
    flagged: {},
    unmatched: [],
  };
}

export function parseCount(value: string, max: number): number | null {
  if (!/^\d+$/.test(value.trim())) return null;
  const count = Number(value);
  return count >= 1 && count <= max ? count : null;
}

export function entranceIsValid(entrance: EntranceDraft): boolean {
  return parseCount(entrance.floors, 100) !== null && parseCount(entrance.units, 500) !== null;
}

/**
 * Apartments 1..units spread evenly over the floors, bottom up:
 * 12 apartments on 6 floors gives two per floor.
 */
export function generateUnits(entrance: EntranceDraft): UnitDraft[] {
  const floors = parseCount(entrance.floors, 100);
  const units = parseCount(entrance.units, 500);
  if (floors === null || units === null) return [];
  const perFloor = Math.ceil(units / floors);
  return Array.from({ length: units }, (_, i) => ({
    number: String(i + 1),
    floor: Math.floor(i / perFloor) + 1,
  }));
}

export function totalUnits(entrances: EntranceDraft[]): number {
  return entrances.reduce((sum, entrance) => sum + generateUnits(entrance).length, 0);
}

/** "Калоян Киков, Мария Кикова" → two owners. */
export function splitOwners(text: string | undefined): string[] {
  return (text ?? '')
    .split(/[,;]/)
    .map((name) => name.trim())
    .filter((name) => name.length >= 2);
}

/** Number of owners (people), as the design counts them: co-owners count separately. */
export function ownerCount(entrances: EntranceDraft[]): number {
  return entrances.reduce(
    (sum, entrance) =>
      sum +
      generateUnits(entrance).reduce(
        (n, unit) => n + splitOwners(entrance.owners[unit.number]).length,
        0,
      ),
    0,
  );
}

export function unitsWithOwner(state: WizardState): number {
  return state.entrances.reduce(
    (sum, entrance) =>
      sum +
      generateUnits(entrance).filter((unit) => splitOwners(entrance.owners[unit.number]).length > 0)
        .length,
    0,
  );
}

/** Apartments the person should look at: unsure rows, and with a house book every empty one. */
export function needsReview(state: WizardState, entrance: EntranceDraft, number: string): boolean {
  if (state.flagged[entrance.name]?.includes(number)) return true;
  return state.book !== null && splitOwners(entrance.owners[number]).length === 0;
}

export function reviewCount(state: WizardState): number {
  return state.entrances.reduce(
    (sum, entrance) =>
      sum +
      generateUnits(entrance).filter((unit) => needsReview(state, entrance, unit.number)).length,
    0,
  );
}

/** Puts the recognized rows into the apartments of the building. */
export function applyBook(
  state: WizardState,
  entries: BookEntry[],
  book: NonNullable<WizardState['book']>,
): WizardState {
  const owners: Record<string, Record<string, string>> = {};
  const flagged: Record<string, string[]> = {};
  const unmatched: string[] = [];

  for (const entry of entries) {
    const entrance = state.entrances.find((e) => e.name === entry.entrance);
    const exists = entrance && generateUnits(entrance).some((unit) => unit.number === entry.number);
    if (!entrance || !exists) {
      unmatched.push(
        t.extra.unmatchedUnit(entry.number, entry.entrance ?? null, entry.owners.join(', ')),
      );
      continue;
    }
    (owners[entrance.name] ??= {})[entry.number] = entry.owners.join(', ');
    if (!entry.certain || entry.owners.length === 0)
      (flagged[entrance.name] ??= []).push(entry.number);
  }

  return {
    ...state,
    // A new file replaces what an earlier file recognized.
    entrances: state.entrances.map((e) => ({ ...e, owners: owners[e.name] ?? {} })),
    book,
    flagged,
    unmatched,
  };
}

/** The entrances I manage: all of them when the building is managed together. */
export function managedEntrances(state: WizardState): string[] {
  return state.mode === 'TOGETHER' ? state.entrances.map((e) => e.name) : state.managed;
}

export function normalizeIban(value: string): string {
  return value.replace(/\s+/g, '').toUpperCase();
}

/** The international check, the same one the server runs (mod 97 must leave 1). */
export function ibanIsValid(value: string): boolean {
  const iban = normalizeIban(value);
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(iban)) return false;
  const rearranged = iban.slice(4) + iban.slice(0, 4);
  let remainder = 0;
  for (const char of rearranged) {
    // Letters become two digits (A=10 … Z=35); the remainder is kept small digit by digit.
    const digits = /[A-Z]/.test(char) ? String(char.charCodeAt(0) - 55) : char;
    for (const digit of digits) remainder = (remainder * 10 + Number(digit)) % 97;
  }
  return remainder === 1;
}

/** Groups of four, the way IBANs are printed. */
export function formatIban(value: string): string {
  return normalizeIban(value)
    .replace(/(.{4})/g, '$1 ')
    .trim();
}

const ORGANISATION_WORDS = [
  'ЕС',
  'ЕТАЖНА',
  'СОБСТВЕНОСТ',
  'СДРУЖЕНИЕ',
  'ООД',
  'ЕООД',
  'АД',
  'ЕТ',
  'ВХ',
  'БЛ',
  'УЛ',
  'БУЛ',
];

/**
 * "Иван Петров Иванов" looks like a person; "ЕС бул. Пещерско шосе 100" does not.
 * Only a hint for the warning in the design (747:2725); the person decides.
 */
export function looksPersonal(holder: string): boolean {
  const words = holder
    .trim()
    .split(/[\s,.]+/)
    .filter(Boolean);
  if (words.length < 2 || words.length > 3) return false;
  if (words.some((word) => ORGANISATION_WORDS.includes(word.toUpperCase()))) return false;
  return words.every((word) => /^[А-ЯA-Z][а-яa-z-]+$/.test(word));
}

export interface CreateBuildingPayload {
  name: string;
  city: string;
  region: string | null;
  address: string;
  postalCode: string | null;
  managementMode: ManagementMode;
  entrances: {
    name: string;
    floors: number;
    units: { number: string; floor: number; owners: string[] }[];
  }[];
  managedEntrances: string[];
  myUnit: { entrance: string; number: string } | null;
  bankAccount: { holder: string; iban: string; bankName: string };
}

export function toPayload(state: WizardState): CreateBuildingPayload {
  return {
    name: state.name.trim(),
    city: state.city.trim(),
    region: state.region || null,
    address: state.address.trim(),
    postalCode: state.postalCode.trim() || null,
    managementMode: state.mode,
    entrances: state.entrances.map((entrance) => ({
      name: entrance.name,
      floors: parseCount(entrance.floors, 100) ?? 1,
      units: generateUnits(entrance).map((unit) => ({
        ...unit,
        owners: splitOwners(entrance.owners[unit.number]),
      })),
    })),
    managedEntrances: state.mode === 'SEPARATE' ? state.managed : [],
    myUnit:
      state.myEntrance && state.myNumber
        ? { entrance: state.myEntrance, number: state.myNumber }
        : null,
    bankAccount: {
      holder: state.holder.trim(),
      iban: normalizeIban(state.iban),
      bankName: state.bankName.trim(),
    },
  };
}
