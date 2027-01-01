import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronRight, ShieldAlert, ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BackButton, Group } from '../home/HelpScreen';
import {
  decideExpense,
  disputeExpense,
  Expense,
  ExpenseRow,
  fetchAwaiting,
  fetchController,
  fetchExpense,
  openDocument,
  reverseRecord,
  saveController,
} from './cash-api';
import { ReverseButton } from './CashScreens';
import { day, dayMonth, euro, financeKey } from './finance-api';
import { FinanceLayout, InfoRow } from './FinanceLayout';
import { PromptSheet } from '../community/ui';

/** "Разход" (Figma 740:1635): the same screen for owners, the controller and the manager. */
export function ExpenseScreen() {
  const { buildingId = '', expenseId = '' } = useParams();
  const queryClient = useQueryClient();
  const [openError, setOpenError] = useState<unknown>(null);
  const query = useQuery({
    queryKey: ['expense', expenseId],
    queryFn: () => fetchExpense(expenseId),
  });
  const refresh = (expense?: Expense) => {
    if (expense) queryClient.setQueryData(['expense', expenseId], expense);
    else queryClient.invalidateQueries({ queryKey: ['expense', expenseId] });
    queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
  };
  const [asking, setAsking] = useState(false);
  const dispute = useMutation({
    mutationFn: (text: string) => disputeExpense(expenseId, text),
    onSuccess: refresh,
  });
  const decide = useMutation({
    mutationFn: (approve: boolean) => decideExpense(expenseId, approve),
    onSuccess: refresh,
  });
  const reverse = useMutation({
    mutationFn: (reason: string) => reverseRecord({ expenseId }, reason),
    onSuccess: () => refresh(),
  });
  const expense = query.data;
  const error = dispute.error ?? decide.error ?? reverse.error ?? openError;

  return (
    <FinanceLayout
      buildingId={buildingId}
      title={t.cash.expenseDetail}
      back={`/buildings/${buildingId}/finance`}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {expense && (
        <div className="flex flex-1 flex-col gap-3.5">
          <section className="rounded-xl bg-surface p-4">
            <p className="type-caption text-text-muted">{t.finance.categories[expense.category]}</p>
            <div className="mt-1 flex items-center justify-between gap-3">
              <p
                className={`type-display ${expense.reversedReason ? 'text-text-muted line-through' : 'text-text'}`}
              >
                {euro(expense.amountCents)}
              </p>
              <span className="type-caption-strong rounded-pill bg-action-soft px-3 py-1 text-action">
                {t.cash.paidFromValues[expense.paidFrom]}
              </span>
            </div>
            <dl className="mt-3 border-t border-border pt-3">
              <InfoRow label={t.cash.rows.supplier}>{expense.supplier}</InfoRow>
              {expense.eik && <InfoRow label={t.cash.rows.eik}>{expense.eik}</InfoRow>}
              {expense.noDocument ? (
                <>
                  <InfoRow label={t.cash.rows.reason}>
                    <span className="text-warning">{expense.noDocumentReason}</span>
                  </InfoRow>
                  <InfoRow label={t.cash.rows.phone}>{expense.craftsmanPhone}</InfoRow>
                </>
              ) : (
                <InfoRow label={t.cash.rows.document}>
                  {t.cash.document(
                    expense.documentNo,
                    day(expense.spentOn).toLocaleDateString(locale),
                  )}
                </InfoRow>
              )}
              {expense.assemblyDecision && (
                <InfoRow label={t.cash.rows.decision}>{expense.assemblyDecision}</InfoRow>
              )}
              <InfoRow label={t.cash.rows.createdBy}>
                {expense.createdBy} · {dayMonth(expense.createdAt.slice(0, 10))}
              </InfoRow>
              <InfoRow label={t.cash.rows.description}>{expense.description}</InfoRow>
            </dl>
          </section>

          {expense.document && (
            <section className="flex items-center gap-4 rounded-xl bg-surface p-4">
              <div className="min-w-0 flex-1">
                <p className="type-body-strong truncate text-text">{expense.document.filename}</p>
                <p className="type-caption text-text-muted">{expense.supplier}</p>
                <p className="type-caption text-text-muted">
                  {t.cash.uploaded(
                    dayMonth(expense.document.createdAt.slice(0, 10)),
                    `${(expense.document.size / 1024 / 1024).toFixed(1).replace('.', ',')} MB`,
                  )}
                </p>
              </div>
              <button
                type="button"
                className="type-link shrink-0 text-action"
                onClick={() => openDocument(expense.document!.id).catch(setOpenError)}
              >
                {t.cash.openDocument}
              </button>
            </section>
          )}

          <Status expense={expense} />
          {expense.disputes.length > 0 && (
            <ul className="flex flex-col gap-2">
              {expense.disputes.map((d) => (
                <li key={d.createdAt} className="rounded-lg bg-warning-bg px-4 py-3">
                  <p className="type-caption-strong text-warning">
                    {d.author} · {dayMonth(d.createdAt.slice(0, 10))}
                  </p>
                  <p className="type-body text-text">{d.text}</p>
                </li>
              ))}
            </ul>
          )}
          {error ? <FormMessage kind="error">{fieldErrorMessage(error)}</FormMessage> : null}

          <div className="mt-auto flex flex-col gap-3 pt-4">
            {expense.canDecide && (
              <div className="grid grid-cols-2 gap-3">
                <Button loading={decide.isPending} onClick={() => decide.mutate(true)}>
                  {t.cash.approve}
                </Button>
                <Button
                  variant="secondary"
                  loading={decide.isPending}
                  onClick={() => decide.mutate(false)}
                >
                  {t.cash.reject}
                </Button>
              </div>
            )}
            {expense.canDispute && (
              <>
                <p className="type-caption text-text-muted">{t.cash.disputeNote}</p>
                <Button
                  variant="secondary"
                  className="bg-action-soft"
                  loading={dispute.isPending}
                  onClick={() => setAsking(true)}
                >
                  {t.cash.dispute}
                </Button>
                {asking && (
                  <PromptSheet
                    title={t.cash.disputePrompt}
                    confirm={t.cash.dispute}
                    minLength={3}
                    onSubmit={(text) => dispute.mutate(text)}
                    onClose={() => setAsking(false)}
                  />
                )}
              </>
            )}
            {expense.canReverse && (
              <ReverseButton
                pending={reverse.isPending}
                onReason={(reason) => reverse.mutate(reason)}
              />
            )}
          </div>
        </div>
      )}
    </FinanceLayout>
  );
}

function Status({ expense }: { expense: Expense }) {
  const lines: { text: string; tone: string }[] = [];
  if (expense.reversedReason)
    lines.push({ text: t.cash.reversedBecause(expense.reversedReason), tone: 'text-danger' });
  if (expense.status !== 'RECORDED') {
    const who = expense.decidedBy ? ` · ${expense.decidedBy}` : '';
    lines.push({
      text: t.cash.status[expense.status] + who,
      tone:
        expense.status === 'REJECTED'
          ? 'text-danger'
          : expense.status === 'APPROVED'
            ? 'text-success'
            : 'text-warning',
    });
  }
  if (expense.disputes.length > 0) lines.push({ text: t.cash.disputed, tone: 'text-warning' });
  if (lines.length === 0) lines.push({ text: t.cash.untouched, tone: 'text-text-muted' });
  return (
    <div className="flex flex-col gap-1 px-1">
      {lines.map((line) => (
        <p key={line.text} className={`type-caption flex items-center gap-2 ${line.tone}`}>
          {line.tone === 'text-text-muted' || line.tone === 'text-success' ? (
            <ShieldCheck size={16} className="text-success" aria-hidden="true" />
          ) : (
            <ShieldAlert size={16} aria-hidden="true" />
          )}
          {line.text}
        </p>
      ))}
    </div>
  );
}

/** Expenses waiting for me as controller. Shown at the top of the finance tab; empty for everyone else. */
export function AwaitingCard({ buildingId }: { buildingId: string }) {
  const query = useQuery({
    queryKey: [...financeKey(buildingId), 'awaiting'],
    queryFn: () => fetchAwaiting(buildingId),
  });
  if (!query.data?.length) return null;
  return (
    <section className="mb-3.5 rounded-xl bg-warning-bg px-4 py-2">
      <h2 className="type-body-strong py-2 text-warning">{t.cash.awaitingTitle}</h2>
      <ul>
        {query.data.map((row) => (
          <ExpenseLink key={row.id} row={row} buildingId={buildingId} />
        ))}
      </ul>
    </section>
  );
}

export function ExpenseLink({ row, buildingId }: { row: ExpenseRow; buildingId: string }) {
  return (
    <li className="border-b border-border last:border-b-0">
      <Link
        to={`/buildings/${buildingId}/finance/expenses/${row.id}`}
        className="flex items-center gap-3 py-3"
      >
        <span className="min-w-0 flex-1">
          <span
            className={`type-body-strong block truncate ${row.reversed ? 'text-text-muted line-through' : 'text-text'}`}
          >
            {row.supplier}
          </span>
          <span className="type-caption block text-text-muted">
            {t.finance.categories[row.category]} · {dayMonth(row.spentOn)}
            {row.noDocument && <span className="text-warning"> · {t.cash.noDocument}</span>}
            {row.disputed && <span className="text-warning"> · {t.cash.disputed}</span>}
          </span>
        </span>
        <span className="type-body-strong text-text">{euro(row.amountCents)}</span>
        <ChevronRight size={18} className="text-text-muted" aria-hidden="true" />
      </Link>
    </li>
  );
}

/** Choosing the controller: a registered owner, never the manager themselves. */
export function ControllerScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const condominiumId = params.get('condominium') ?? '';
  const query = useQuery({
    queryKey: ['controller', condominiumId],
    queryFn: () => fetchController(condominiumId),
  });
  const save = useMutation({
    mutationFn: (personId: string | null) => saveController(condominiumId, personId),
    onSuccess: (data) => queryClient.setQueryData(['controller', condominiumId], data),
  });
  const data = query.data;

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/manage`)} />}
      title={t.cash.controllerTitle}
      description={t.cash.controllerHint}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
      {data && (
        <>
          {data.candidates.length === 0 ? (
            <p className="type-body text-text-muted">{t.cash.noCandidates}</p>
          ) : (
            <Group title={t.cash.controller}>
              {data.candidates.map((c) => {
                const selected = data.current?.personId === c.personId;
                return (
                  <li key={c.personId}>
                    <button
                      type="button"
                      aria-pressed={selected}
                      disabled={save.isPending}
                      onClick={() => save.mutate(c.personId)}
                      className="flex w-full items-center gap-3 py-3.5 text-left"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="type-body-strong block text-text">{c.name}</span>
                        <span className="type-caption block text-text-muted">{c.units}</span>
                      </span>
                      {selected && <Check size={20} className="text-action" aria-hidden="true" />}
                    </button>
                  </li>
                );
              })}
            </Group>
          )}
          {data.current && (
            <Button variant="secondary" loading={save.isPending} onClick={() => save.mutate(null)}>
              {t.cash.removeController}
            </Button>
          )}
        </>
      )}
    </AppLayout>
  );
}
