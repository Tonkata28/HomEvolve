import { api } from '../../lib/api-client';
import { locale, t } from '../../strings';

/** Shapes and calls of the finance endpoints (apps/api/app/finance). Money is always whole cents. */

export type FeeCategory =
  'CLEANING' | 'ELECTRICITY' | 'ELEVATOR' | 'MANAGEMENT' | 'MAINTENANCE' | 'REPAIR_FUND' | 'EXTRA';
export type FeeBasis = 'PER_UNIT' | 'SPLIT_EQUALLY' | 'PER_PERSON' | 'BY_IDEAL_PARTS' | 'CUSTOM';

/** The five ways to split a fee, in the order the form shows them. */
export const BASES: FeeBasis[] = [
  'PER_UNIT',
  'SPLIT_EQUALLY',
  'PER_PERSON',
  'BY_IDEAL_PARTS',
  'CUSTOM',
];

export const CATEGORIES: FeeCategory[] = [
  'CLEANING',
  'ELECTRICITY',
  'ELEVATOR',
  'MANAGEMENT',
  'MAINTENANCE',
  'REPAIR_FUND',
  'EXTRA',
];

export interface ChargeItem {
  id: string;
  category: FeeCategory;
  amountCents: number;
  paidCents: number;
  dueCents: number;
  /** Of a rented unit: who of the two pays it under their lease; null when not shared. */
  payer?: FeePayer | null;
}

/** The two sides of a rented unit (apps/api/app/finance/payers.py). */
export type FeePayer = 'OWNER' | 'TENANT';

export interface FeePayers {
  /** False without both an owner and a tenant in the app: then nothing is split. */
  applies: boolean;
  canEdit: boolean;
  payers: { category: FeeCategory; payer: FeePayer }[];
}

export const feePayersKey = (unitId: string) => ['fee-payers', unitId] as const;

export function fetchFeePayers(unitId: string): Promise<FeePayers> {
  return api<FeePayers>('GET', `/units/${unitId}/fee-payers`);
}

export function saveFeePayers(
  unitId: string,
  payers: { category: FeeCategory; payer: FeePayer }[],
): Promise<FeePayers> {
  return api<FeePayers>('PUT', `/units/${unitId}/fee-payers`, { payers });
}

export interface FinanceMonth {
  period: string; // "2026-11-01"
  dueDate: string;
  overdue: boolean;
  dueCents: number;
  items: ChargeItem[];
}

export interface PaymentRow {
  id: string;
  amountCents: number;
  confirmedAt: string;
  method: 'CARD' | 'CASH';
  /** The months the payment covered, oldest first ("2026-10-01"). */
  periods: string[];
}

export interface UnitFinance {
  unitId: string;
  unitLabel: string;
  condominiumId: string;
  dueCents: number;
  overdueMonths: number;
  months: FinanceMonth[];
  lastPayment: { amountCents: number; confirmedAt: string } | null;
  /** „Плащания и разписки“: the newest first, card and cash alike. */
  payments: PaymentRow[];
  collection: { paidUnits: number; totalUnits: number };
  /** The last six months up to now, oldest first (for the „Месечни такси“ chart). */
  history: { period: string; chargedCents: number }[];
  /** Of a rented unit: my side and my part of dueCents. Without a split mySide is null. */
  mySide?: FeePayer | null;
  myDueCents?: number;
}

export interface CategoryTotal {
  category: FeeCategory;
  chargedCents: number;
  collectedCents: number;
}

export interface UnpaidUnit {
  unitId: string;
  unitNumber: string;
  unitLabel: string;
  months: string[];
  dueCents: number;
  /** „Напомни“ works at most once a day; null when never reminded. */
  lastRemindedAt: string | null;
}

export interface ManagementFinance {
  condominiumId: string;
  condominiums: { id: string; label: string }[];
  period: string;
  dueDate: string | null;
  chargedCents: number;
  collectedCents: number;
  paidUnits: number;
  totalUnits: number;
  categories: CategoryTotal[];
  unpaid: UnpaidUnit[];
  hasRules: boolean;
  nextMonth: string;
  nextMonthCharged: boolean;
  cashBalanceCents: number;
  awaitingController: number;
}

export interface History {
  funds: { fund: 'REPAIR' | 'MAINTENANCE'; balanceCents: number }[];
  months: { period: string; chargedCents: number; collectedCents: number }[];
  /** Where the money is: the cash book, and card payments on the bank account. */
  cashCents: number;
  accountCents: number;
}

export interface Report {
  period: string;
  chargedCents: number;
  collectedCents: number;
  categories: CategoryTotal[];
  expensesCents: number;
  expenses: { category: FeeCategory; amountCents: number }[];
  periods: string[];
}

export interface FeeRule {
  id: string;
  category: FeeCategory;
  basis: FeeBasis;
  amountCents: number;
  dueDay: number;
  starts: string;
  ends: string | null;
  decision: string | null;
  unitAmounts: Record<string, number>;
  countsAnimals: boolean;
}

export interface FeeRuleInput {
  category: FeeCategory;
  basis: FeeBasis;
  amountCents: number;
  dueDay: number;
  starts: string;
  decision?: string | null;
  unitAmounts?: { unitId: string; amountCents: number }[];
}

export interface PaymentStatus {
  id: string;
  status: 'CREATED' | 'CONFIRMED' | 'FAILED';
  amountCents: number;
  unitId: string;
  buildingId: string;
  confirmedAt: string | null;
}

export const financeKey = (buildingId: string) => ['finance', buildingId] as const;

export const fetchMyFinance = (buildingId: string) =>
  // testPayments: Stripe test mode, so the pay screen says no real money moves.
  api<{ units: UnitFinance[]; testPayments: boolean }>(
    'GET',
    `/buildings/${buildingId}/finance/me`,
  );

export const fetchManagement = (buildingId: string, condominiumId?: string) =>
  api<ManagementFinance>(
    'GET',
    `/buildings/${buildingId}/finance/manage${condominiumId ? `?condominiumId=${condominiumId}` : ''}`,
  );

/** „Напомни“: a notification to the people of a late unit (the server allows one a day). */
export const remindUnit = (unitId: string) =>
  api<{ remindedAt: string }>('POST', `/units/${unitId}/remind`);

/** True while the last reminder is less than a day old. */
export function remindedToday(lastRemindedAt: string | null): boolean {
  return lastRemindedAt !== null && Date.now() - Date.parse(lastRemindedAt) < 86_400_000;
}

// Without a condominium in the address the server takes the first one the user manages.
export const fetchHistory = (buildingId: string, condominiumId: string) =>
  api<History>(
    'GET',
    `/buildings/${buildingId}/finance/history${condominiumId ? `?condominiumId=${condominiumId}` : ''}`,
  );

export const fetchReport = (buildingId: string, condominiumId: string, month?: string) =>
  api<Report>(
    'GET',
    `/buildings/${buildingId}/finance/report?condominiumId=${condominiumId}${month ? `&month=${month}` : ''}`,
  );

export const fetchRules = (condominiumId: string) =>
  api<FeeRule[]>('GET', `/condominiums/${condominiumId}/fee-rules`);

export const saveRule = (condominiumId: string, rule: FeeRuleInput) =>
  api<FeeRule>('POST', `/condominiums/${condominiumId}/fee-rules`, rule);

export const stopRule = (ruleId: string) => api<void>('DELETE', `/fee-rules/${ruleId}`);

export const generateMonth = (condominiumId: string, month: string) =>
  api<{ created: number }>('POST', `/condominiums/${condominiumId}/charges/generate`, { month });

/** Starts a payment; the answer is the address of Stripe's payment page. */
export const startPayment = (unitId: string, chargeIds: string[]) =>
  api<{ paymentId: string; checkoutUrl: string }>('POST', '/payments', {
    unitId,
    chargeIds,
    returnOrigin: window.location.origin,
  });

export const fetchPayment = (paymentId: string) =>
  api<PaymentStatus>('GET', `/payments/${paymentId}`);

/** 6867 → "68,67 €" (Bulgarian format: comma, space before the sign, thin groups). */
export function euro(cents: number): string {
  // A real minus sign (−), as in the cash book design, not a hyphen.
  if (cents < 0) return `−${euro(-cents)}`;
  return `${(cents / 100).toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;
}

/** "2026-11-01" → a Date at local midnight (no time-zone shift). */
export function day(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y!, m! - 1, d!);
}

/** "68,67" or "68.67" → 6867; null when it is not a sum of money. */
export function parseEuro(text: string): number | null {
  const clean = text.replace(/\s/g, '').replace('€', '').replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null;
  return Math.round(Number(clean) * 100);
}

/** "2026-11-01" → "ноември"; with `capital`, "Ноември". */
export function monthName(iso: string, capital = false): string {
  const name = t.home.months[day(iso).getMonth()]!;
  return capital ? name[0]!.toUpperCase() + name.slice(1) : name;
}

/** "2026-12-01" → "декември 2026"; anything else is shown as it came. */
export function monthYear(iso: string): string {
  return /^\d{4}-\d{2}/.test(iso) ? `${monthName(iso)} ${iso.slice(0, 4)}` : iso;
}

/** "2026-11-10" → "10 ноември". */
export function dayMonth(iso: string): string {
  return `${day(iso).getDate()} ${monthName(iso)}`;
}

/** Whole days since a due date ("2026-11-27"); 0 when it is today or still ahead. */
export function daysLate(dueDate: string): number {
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const [y, m, d] = dueDate.slice(0, 10).split('-').map(Number);
  return Math.max(0, Math.round((today - Date.UTC(y!, m! - 1, d!)) / 86_400_000));
}

/** The first day of the current month, as the server writes it ("2026-11-01"). */
export function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-01`;
}

/** Whole euros without decimals when they are round: "810 / 1 080 €" as in the design. */
export function euroShort(cents: number): string {
  return cents % 100 === 0 ? `${(cents / 100).toLocaleString(locale)} €` : euro(cents);
}

export function percent(part: number, whole: number): number {
  return whole ? Math.round((part / whole) * 100) : 0;
}

// ── „Общо правило“: one way of splitting for many categories (ЗУЕС чл. 51, ал. 9) ──

export type SplitBasis = Exclude<FeeBasis, 'CUSTOM'>;

export interface BasisChange {
  category: FeeCategory;
  oldBasis: FeeBasis;
  oldAmountCents: number;
  newAmountCents: number;
  starts: string;
  units: { unit: string; amountCents: number }[];
}

export const changeBasis = (
  condominiumId: string,
  body: { basis: SplitBasis; categories: FeeCategory[]; decision: string; apply: boolean },
) =>
  api<{ changes: BasisChange[]; applied: boolean }>(
    'POST',
    `/condominiums/${condominiumId}/fee-rules/basis`,
    body,
  );
