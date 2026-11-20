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
  kind: 'OPENING' | 'INCOME' | 'EXPENSE' | 'REVERSAL';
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

/** The cash the building had before it started using the app (entered once, reversed if wrong). */
export interface OpeningBalance {
  id: string;
  condominiumId: string;
  amountCents: number;
  asOf: string;
  fund: CashFund;
  note: string | null;
  createdBy: string;
  createdAt: string;
  reversedReason: string | null;
  canReverse: boolean;
}

export type CashFund = 'MAINTENANCE' | 'REPAIR';

export interface CashBook {
  condominiumId: string;
  balanceCents: number;
  openingBalance: OpeningBalance | null;
  undocumentedThisMonthCents: number;
  entries: BookEntry[];
  nextReceiptNumber: number;
  canRecord: boolean;
}

export type ExpenseStatus = 'RECORDED' | 'AWAITING_CONTROLLER' | 'APPROVED' | 'REJECTED';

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
  supplier: string | null;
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
  supplier: string | null;
  description: string;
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
  supplier: string | null;
  eik: string | null;
  documentNo: string | null;
  documentId: string | null;
  description: string;
  noDocument: boolean;
  noDocumentReason: string | null;
  craftsmanPhone: string | null;
  assemblyDecision: string | null;
  confirmDuplicate: boolean;
  confirmLowCash: boolean;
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

export const recordOpeningBalance = (
  condominiumId: string,
  opening: { amountCents: number; asOf: string; fund: CashFund; note: string | null },
) => api<OpeningBalance>('POST', `/condominiums/${condominiumId}/cash/opening-balance`, opening);

export const fetchOpeningBalance = (openingId: string) =>
  api<OpeningBalance>('GET', `/cash/opening-balances/${openingId}`);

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

export const reverseRecord = (
  target: { receiptId?: string; expenseId?: string; openingBalanceId?: string },
  reason: string,
) => api<void>('POST', '/cash/reversals', { ...target, reason });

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
/**
 * Shares the receipt as a PDF file (Viber, e-mail, saving) where the phone can share files;
 * otherwise opens it, from where it is saved or printed.
 */
export async function shareReceiptPdf(receiptId: string, number: number): Promise<void> {
  const blob = await apiFile(`/cash/receipts/${receiptId}/receipt.pdf`);
  const file = new File([blob], `razpiska-${String(number).padStart(6, '0')}.pdf`, {
    type: 'application/pdf',
  });
  if (navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], title: file.name });
      return;
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return; // closed the sheet
    }
  }
  window.open(URL.createObjectURL(file), '_blank');
}

export async function openDocument(documentId: string): Promise<void> {
  const file = await apiFile(`/documents/${documentId}`);
  window.open(URL.createObjectURL(file), '_blank');
}

export const receiptNumber = (n: number) => `№ ${String(n).padStart(6, '0')}`;
