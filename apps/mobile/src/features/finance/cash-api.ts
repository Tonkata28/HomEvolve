import { api, apiFile } from '../../lib/api-client';
import { FeeCategory, UnitFinance } from './finance-api';

/** Shapes and calls of the cash book (apps/api/app/cash). */

export interface CashUnit {
  unitId: string;
  unitLabel: string;
  payerName: string;
  registered: boolean;
}

export interface Receipt {
  id: string;
  number: number;
  unitLabel: string;
  payerName: string;
  registered: boolean;
  covers: string;
  amountCents: number;
  receivedBy: string;
  createdAt: string;
  reversed: boolean;
  buildingId: string;
  condominiumId: string;
}

export interface BookEntry {
  kind: 'INCOME' | 'EXPENSE' | 'REVERSAL';
  id: string;
  targetId: string | null;
  title: string;
  detail: string;
  amountCents: number;
  createdAt: string;
  noDocument: boolean;
  status: ExpenseStatus | null;
  reversed: boolean;
}

export interface CashBook {
  condominiumId: string;
  balanceCents: number;
  undocumentedThisMonthCents: number;
  entries: BookEntry[];
  nextReceiptNumber: number;
  canRecord: boolean;
}

export type ExpenseStatus = 'RECORDED' | 'AWAITING_CONTROLLER' | 'APPROVED' | 'REJECTED';

/** Cash comes out of the cash book; what is paid by bank transfer or card does not. */
export type PaidFrom = 'CASH' | 'ACCOUNT';

export interface DocumentInfo {
  id: string;
  filename: string;
  contentType: string;
  size: number;
  createdAt: string;
}

export interface Expense {
  id: string;
  condominiumId: string;
  buildingId: string;
  amountCents: number;
  spentOn: string;
  category: FeeCategory;
  paidFrom: PaidFrom;
  supplier: string;
  eik: string | null;
  documentNo: string | null;
  document: DocumentInfo | null;
  description: string;
  noDocument: boolean;
  noDocumentReason: string | null;
  craftsmanPhone: string | null;
  assemblyDecision: string | null;
  createdBy: string;
  createdAt: string;
  status: ExpenseStatus;
  decidedBy: string | null;
  disputes: { author: string; text: string; createdAt: string }[];
  reversedReason: string | null;
  canDispute: boolean;
  canDecide: boolean;
  canReverse: boolean;
}

export interface ExpenseRow {
  id: string;
  supplier: string;
  category: FeeCategory;
  amountCents: number;
  spentOn: string;
  noDocument: boolean;
  status: ExpenseStatus;
  disputed: boolean;
  reversed: boolean;
}

export interface ExpenseInput {
  amountCents: number;
  spentOn: string;
  category: FeeCategory;
  paidFrom: PaidFrom;
  supplier: string;
  eik: string | null;
  documentNo: string | null;
  documentId: string | null;
  description: string;
  noDocument: boolean;
  noDocumentReason: string | null;
  craftsmanPhone: string | null;
  assemblyDecision: string | null;
  confirmDuplicate: boolean;
}

export interface ControllerChoice {
  personId: string;
  name: string;
  units: string;
}

export const cashKey = (buildingId: string) => ['finance', buildingId, 'cash'] as const;

export const fetchBook = (buildingId: string, condominiumId: string) =>
  api<CashBook>('GET', `/buildings/${buildingId}/cash?condominiumId=${condominiumId}`);

export const fetchCashUnits = (condominiumId: string) =>
  api<CashUnit[]>('GET', `/condominiums/${condominiumId}/cash/units`);

export const fetchCashUnit = (condominiumId: string, unitId: string) =>
  api<{ unit: CashUnit; finance: UnitFinance }>(
    'GET',
    `/condominiums/${condominiumId}/cash/units/${unitId}`,
  );

export const recordIncome = (condominiumId: string, unitId: string, chargeIds: string[]) =>
  api<Receipt>('POST', `/condominiums/${condominiumId}/cash/incomes`, { unitId, chargeIds });

export const fetchReceipt = (receiptId: string) =>
  api<Receipt>('GET', `/cash/receipts/${receiptId}`);

export const recordExpense = (condominiumId: string, expense: ExpenseInput) =>
  api<Expense>('POST', `/condominiums/${condominiumId}/expenses`, expense);

export const fetchExpense = (expenseId: string) => api<Expense>('GET', `/expenses/${expenseId}`);

export const fetchExpenses = (buildingId: string, condominiumId: string, month: string) =>
  api<ExpenseRow[]>(
    'GET',
    `/buildings/${buildingId}/expenses?condominiumId=${condominiumId}&month=${month}`,
  );

export const fetchAwaiting = (buildingId: string) =>
  api<ExpenseRow[]>('GET', `/buildings/${buildingId}/expenses/awaiting`);

export const disputeExpense = (expenseId: string, text: string) =>
  api<Expense>('POST', `/expenses/${expenseId}/disputes`, { text });

export const decideExpense = (expenseId: string, approve: boolean) =>
  api<Expense>('POST', `/expenses/${expenseId}/decision`, { approve });

export const reverseRecord = (target: { receiptId?: string; expenseId?: string }, reason: string) =>
  api<void>('POST', '/cash/reversals', { ...target, reason });

export const fetchController = (condominiumId: string) =>
  api<{ current: ControllerChoice | null; candidates: ControllerChoice[] }>(
    'GET',
    `/condominiums/${condominiumId}/controller`,
  );

export const saveController = (condominiumId: string, personId: string | null) =>
  api<{ current: ControllerChoice | null; candidates: ControllerChoice[] }>(
    'PUT',
    `/condominiums/${condominiumId}/controller`,
    { personId },
  );

/** Sends a photo or PDF as base64 inside JSON; the server checks the type by its first bytes. */
export async function uploadDocument(condominiumId: string, file: File): Promise<DocumentInfo> {
  const buffer = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let i = 0; i < buffer.length; i += 0x8000) {
    binary += String.fromCharCode(...buffer.subarray(i, i + 0x8000));
  }
  return api<DocumentInfo>('POST', `/condominiums/${condominiumId}/documents`, {
    filename: file.name,
    contentType: file.type,
    data: btoa(binary),
  });
}

/** Opens an uploaded invoice in a new tab (or the phone's viewer). */
export async function openDocument(documentId: string): Promise<void> {
  const file = await apiFile(`/documents/${documentId}`);
  window.open(URL.createObjectURL(file), '_blank');
}

export const receiptNumber = (n: number) => `№ ${String(n).padStart(6, '0')}`;

// ── „Проверка на касата“ by the controller (ЗУЕС чл. 24, ал. 5) ──

export interface CashCheck {
  id: string;
  checkedOn: string;
  countedCents: number;
  bookCents: number;
  differenceCents: number;
  result: 'OK' | 'VIOLATION';
  findings: string | null;
  authorName: string;
  createdAt: string;
}

export const fetchCashChecks = (condominiumId: string) =>
  api<{ checks: CashCheck[]; canCheck: boolean; bookCents: number }>(
    'GET',
    `/condominiums/${condominiumId}/cash-checks`,
  );
export const addCashCheck = (
  condominiumId: string,
  body: {
    checkedOn: string;
    countedCents: number;
    result: 'OK' | 'VIOLATION';
    findings: string | null;
  },
) => api<CashCheck>('POST', `/condominiums/${condominiumId}/cash-checks`, body);
