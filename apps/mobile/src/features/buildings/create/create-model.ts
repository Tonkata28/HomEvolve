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
  return Array.from({ length: units }, (_, i) => ({ number: String(i + 1), floor: Math.floor(i / perFloor) + 1 }));
}

export function totalUnits(entrances: EntranceDraft[]): number {
  return entrances.reduce((sum, entrance) => sum + generateUnits(entrance).length, 0);
}

export function ownerCount(entrances: EntranceDraft[]): number {
  return entrances.reduce(
    (sum, entrance) =>
      sum + generateUnits(entrance).filter((unit) => (entrance.owners[unit.number] ?? '').trim() !== '').length,
    0,
  );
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
  return normalizeIban(value).replace(/(.{4})/g, '$1 ').trim();
}

const ORGANISATION_WORDS = ['ЕС', 'ЕТАЖНА', 'СОБСТВЕНОСТ', 'СДРУЖЕНИЕ', 'ООД', 'ЕООД', 'АД', 'ЕТ', 'ВХ', 'БЛ', 'УЛ', 'БУЛ'];

/**
 * "Иван Петров Иванов" looks like a person; "ЕС бул. Пещерско шосе 100" does not.
 * Only a hint for the warning in the design (747:2725); the person decides.
 */
export function looksPersonal(holder: string): boolean {
  const words = holder.trim().split(/[\s,.]+/).filter(Boolean);
  if (words.length < 2 || words.length > 3) return false;
  if (words.some((word) => ORGANISATION_WORDS.includes(word.toUpperCase()))) return false;
  return words.every((word) => /^[А-ЯA-Z][а-яa-z-]+$/.test(word));
}

export interface CreateBuildingPayload {
  name: string;
  city: string;
  address: string;
  postalCode: string | null;
  managementMode: ManagementMode;
  entrances: { name: string; floors: number; units: { number: string; floor: number; ownerName: string | null }[] }[];
  managedEntrances: string[];
  myUnit: { entrance: string; number: string } | null;
  bankAccount: { holder: string; iban: string; bankName: string };
}

export function toPayload(state: WizardState): CreateBuildingPayload {
  return {
    name: state.name.trim(),
    city: state.city.trim(),
    address: state.address.trim(),
    postalCode: state.postalCode.trim() || null,
    managementMode: state.mode,
    entrances: state.entrances.map((entrance) => ({
      name: entrance.name,
      floors: parseCount(entrance.floors, 100) ?? 1,
      units: generateUnits(entrance).map((unit) => ({
        ...unit,
        ownerName: entrance.owners[unit.number]?.trim() || null,
      })),
    })),
    managedEntrances: state.mode === 'SEPARATE' ? state.managed : [],
    myUnit: state.myEntrance && state.myNumber ? { entrance: state.myEntrance, number: state.myNumber } : null,
    bankAccount: { holder: state.holder.trim(), iban: normalizeIban(state.iban), bankName: state.bankName.trim() },
  };
}
