import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, ChevronDown, ImagePlus, ThumbsUp } from 'lucide-react';
import { FormEvent, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { attachmentUrl, fetchContactFilters, uploadAttachment } from './chat-api';
import {
  addIssueNote,
  ago,
  communityKey,
  confirmIssue,
  fetchIssues,
  Issue,
  reportIssue,
  requestWithdrawal,
  setIssueStatus,
} from './community-api';
import { ChatSubLayout } from './ContactsScreens';
import { PromptSheet } from './ui';

const DOT: Record<Issue['status'], string> = {
  NEW: 'bg-success',
  IN_PROGRESS: 'bg-warning',
  RESOLVED: 'bg-action',
  WITHDRAWN: 'bg-text-muted',
};

/** „Сигнали“ (Figma 684:1405): Активни / Приключили, cards that open, „Подай сигнал“. */
export function SignalsTab({ buildingId }: { buildingId: string }) {
  const [closed, setClosed] = useState(false);
  const active = useQuery({
    queryKey: [...communityKey(buildingId), 'issues', false],
    queryFn: () => fetchIssues(buildingId, false),
  });
  const done = useQuery({
    queryKey: [...communityKey(buildingId), 'issues', true],
    queryFn: () => fetchIssues(buildingId, true),
    enabled: closed,
  });
  const list = closed ? done : active;

  return (
    <section className="mt-5 flex flex-col gap-3.5">
      <div className="grid grid-cols-2 gap-2.5">
        {[false, true].map((value) => (
          <button
            key={String(value)}
            type="button"
            aria-pressed={closed === value}
            onClick={() => setClosed(value)}
            className={`type-body-strong h-10 rounded-pill ${closed === value ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
          >
            {value ? t.signals.closed : t.signals.active(active.data?.length ?? 0)}
          </button>
        ))}
      </div>
      {list.isPending && <Skeleton />}
      {list.isError && <FormMessage kind="error">{errorMessage(list.error)}</FormMessage>}
      {list.data?.length === 0 && (
        <p className="type-body py-4 text-center text-text-muted">
          {closed ? t.signals.noClosed : t.signals.noActive}
        </p>
      )}
      {list.data?.map((issue) => (
        <IssueCard key={issue.id} issue={issue} buildingId={buildingId} />
      ))}
      {!closed && (
        <Link to={`/buildings/${buildingId}/community/signals/new`}>
          <Button tabIndex={-1}>{t.signals.report}</Button>
        </Link>
      )}
    </section>
  );
}

function IssueCard({ issue, buildingId }: { issue: Issue; buildingId: string }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [withdraw, setWithdraw] = useState(false);
  const [asking, setAsking] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: communityKey(buildingId) });
  const confirm = useMutation({
    mutationFn: () => confirmIssue(issue.id, !issue.confirmedByMe),
    onSuccess: refresh,
  });
  const status = useMutation({
    mutationFn: (next: 'IN_PROGRESS' | 'RESOLVED') => setIssueStatus(issue.id, next),
    onSuccess: refresh,
  });
  const note = useMutation({
    mutationFn: (text: string) => addIssueNote(issue.id, text),
    onSuccess: refresh,
  });
  const where = [
    issue.entrance && t.signals.entrance(issue.entrance),
    issue.floor !== null && t.signals.floor(issue.floor),
  ]
    .filter(Boolean)
    .join(' · ');
  const error = confirm.error ?? status.error ?? note.error;

  return (
    <article className="rounded-xl bg-surface px-4 py-3.5">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t.signals.expand(issue.title)}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-start gap-3 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="type-title-3 block text-text">{issue.title}</span>
          {/* The dot is part of the line's text, so it stays with the first word when it wraps. */}
          <span className="type-caption mt-0.5 block text-text-muted">
            <span
              className={`mr-1.5 inline-block size-2 rounded-pill align-middle ${DOT[issue.status]}`}
              aria-hidden="true"
            />
            {t.signals.status[issue.status]}
            {where && ` · ${where}`} · {ago(issue.updatedAt)}
          </span>
        </span>
        {issue.confirmations > 0 && (
          <span className="type-caption-strong mt-0.5 shrink-0 text-action">
            {t.signals.confirmations(issue.confirmations)}
          </span>
        )}
        <ChevronDown
          size={20}
          className={`mt-0.5 shrink-0 text-action transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>
      {open && (
        <div className="mt-3 border-t border-border pt-3">
          <h3 className="type-body-strong text-text">{t.signals.description}</h3>
          <p className="type-body mt-1 whitespace-pre-wrap text-text-muted">{issue.description}</p>
          {issue.photoId && <Photo id={issue.photoId} />}
          {issue.lastUpdate && (
            <>
              <h3 className="type-body-strong mt-3 text-text">{t.signals.lastUpdate}</h3>
              <p className="type-body mt-1 text-text-muted">{issue.lastUpdate}</p>
            </>
          )}
          <p className="type-caption mt-2 text-text-muted">{t.signals.by(issue.authorName)}</p>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <span className="type-caption flex items-center gap-1.5 text-text-muted">
              <CalendarDays size={16} aria-hidden="true" />
              {new Date(issue.createdAt).toLocaleDateString(locale, {
                day: 'numeric',
                month: 'long',
                year: 'numeric',
              })}
            </span>
            {issue.canConfirm && (
              <button
                type="button"
                aria-pressed={issue.confirmedByMe}
                disabled={confirm.isPending}
                onClick={() => confirm.mutate()}
                className={`type-caption-strong flex h-9 items-center gap-1.5 rounded-pill px-3 ${
                  issue.confirmedByMe ? 'bg-action text-action-text' : 'bg-action-soft text-action'
                }`}
              >
                <ThumbsUp size={15} aria-hidden="true" />
                {issue.confirmedByMe ? t.signals.confirmedByMe : t.signals.sameForMe}
              </button>
            )}
            {issue.mine && issue.withdrawal === 'PENDING' && (
              <span className="type-caption-strong rounded-md bg-bg px-3 py-2 text-text-muted">
                {t.signals.withdrawalPending}
              </span>
            )}
            {issue.canWithdraw && (
              <button
                type="button"
                onClick={() => setWithdraw(true)}
                className="type-caption-strong h-9 rounded-pill bg-bg px-3 text-action"
              >
                {t.signals.withdraw}
              </button>
            )}
          </div>
          {issue.mine && issue.withdrawal === 'REJECTED' && issue.canWithdraw && (
            <p className="type-caption mt-2 text-text-muted">{t.signals.withdrawalRejected}</p>
          )}
          {issue.canManage && (
            <div className="mt-3 flex flex-wrap gap-2 border-t border-border pt-3">
              {issue.status === 'NEW' && (
                <button
                  type="button"
                  onClick={() => status.mutate('IN_PROGRESS')}
                  className="type-caption-strong h-9 rounded-pill bg-warning-bg px-3 text-warning"
                >
                  {t.signals.startWork}
                </button>
              )}
              <button
                type="button"
                onClick={() => status.mutate('RESOLVED')}
                className="type-caption-strong h-9 rounded-pill bg-success-bg px-3 text-success"
              >
                {t.signals.resolve}
              </button>
              <button
                type="button"
                onClick={() => setAsking(true)}
                className="type-caption-strong h-9 rounded-pill bg-action-soft px-3 text-action"
              >
                {t.signals.addUpdate}
              </button>
            </div>
          )}
          {error ? (
            <div className="mt-2">
              <FormMessage kind="error">{fieldErrorMessage(error)}</FormMessage>
            </div>
          ) : null}
        </div>
      )}
      {asking && (
        <PromptSheet
          title={t.signals.updatePrompt}
          placeholder={t.signals.updatePlaceholder}
          confirm={t.signals.addUpdate}
          onSubmit={(text) => note.mutate(text)}
          onClose={() => setAsking(false)}
        />
      )}
      {withdraw && (
        <WithdrawDialog issue={issue} onClose={() => setWithdraw(false)} onDone={refresh} />
      )}
    </article>
  );
}

function Photo({ id }: { id: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    attachmentUrl(id)
      .then(setSrc)
      .catch(() => undefined);
  }, [id]);
  return src ? <img src={src} alt="" className="mt-3 max-h-56 rounded-lg object-cover" /> : null;
}

/** ISSUE02 dialog (Figma 361:3942): reason of at least 10 characters, then a confirmation. */
function WithdrawDialog({
  issue,
  onClose,
  onDone,
}: {
  issue: Issue;
  onClose: () => void;
  onDone: () => void;
}) {
  const [reason, setReason] = useState('');
  const field = useRef<HTMLTextAreaElement>(null);
  const send = useMutation({
    mutationFn: () => requestWithdrawal(issue.id, reason.trim()),
    onSuccess: onDone,
  });
  const valid = reason.trim().length >= 10;
  useEffect(() => {
    field.current?.focus();
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid && !send.isPending) send.mutate();
  }
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-scrim px-6">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="withdraw-title"
        aria-describedby="withdraw-text"
        className="w-full max-w-[364px] rounded-[24px] bg-surface p-6"
      >
        {send.isSuccess ? (
          <>
            <h2 id="withdraw-title" className="text-[18px] leading-6 font-semibold text-text">
              {t.signals.sentTitle}
            </h2>
            <p id="withdraw-text" className="mt-2 text-[14px] leading-5 text-text-muted">
              {t.signals.sentText}
            </p>
            <Button className="mt-6" size="regular" onClick={onClose} autoFocus>
              {t.signals.ok}
            </Button>
          </>
        ) : (
          <form onSubmit={submit}>
            <h2 id="withdraw-title" className="text-[18px] leading-6 font-semibold text-text">
              {t.signals.withdrawTitle}
            </h2>
            <p id="withdraw-text" className="mt-2 text-[14px] leading-5 text-text-muted">
              {t.signals.withdrawText}
            </p>
            <label htmlFor="withdraw-reason" className="type-body-strong mt-4 block text-text">
              {t.signals.reason}
            </label>
            <textarea
              id="withdraw-reason"
              ref={field}
              value={reason}
              maxLength={500}
              onChange={(event) => setReason(event.target.value)}
              aria-describedby="withdraw-hint"
              className="type-body mt-2 h-[100px] w-full resize-none rounded-md bg-bg p-3 outline-none focus:ring-1 focus:ring-action"
            />
            <p id="withdraw-hint" className="type-caption mt-2 text-text-muted">
              {t.signals.reasonHint}
            </p>
            {send.isError && (
              <div className="mt-3">
                <FormMessage kind="error">{fieldErrorMessage(send.error)}</FormMessage>
              </div>
            )}
            <div className="mt-5 grid grid-cols-[1fr_1.9fr] gap-3">
              <button
                type="button"
                onClick={onClose}
                className="type-body-strong h-12 rounded-pill bg-bg text-text"
              >
                {t.signals.cancel}
              </button>
              <Button
                type="submit"
                size="regular"
                className="h-12 rounded-pill"
                disabled={!valid}
                loading={send.isPending}
              >
                {t.signals.sendRequest}
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>,
    document.body,
  );
}

/** „Подай сигнал“: title, description, where, and a photo if it helps. */
export function NewSignalScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // The entrances of the building (its structure is not private).
  const filters = useQuery({
    queryKey: ['chat', buildingId, 'filters'],
    queryFn: () => fetchContactFilters(buildingId),
  });
  const [form, setForm] = useState({ title: '', description: '', entrance: '', floor: '' });
  const [photo, setPhoto] = useState<{ id: string; url: string } | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const upload = useMutation({
    mutationFn: (picked: File) => uploadAttachment(buildingId, picked),
    onSuccess: async (attachment) =>
      setPhoto({ id: attachment.id, url: await attachmentUrl(attachment.id) }),
  });
  const send = useMutation({
    mutationFn: () =>
      reportIssue(buildingId, {
        title: form.title,
        description: form.description,
        entrance: form.entrance || null,
        floor: form.floor === '' ? null : Number(form.floor),
        photoId: photo?.id ?? null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: communityKey(buildingId) });
      navigate(`/buildings/${buildingId}/community?tab=signals`, { replace: true });
    },
  });
  const valid = form.title.trim().length >= 3 && form.description.trim().length >= 5;
  const names = filters.data?.entrances ?? [];

  return (
    <ChatSubLayout
      title={t.signals.newTitle}
      back={`/buildings/${buildingId}/community?tab=signals`}
    >
      <form
        className="flex flex-1 flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (valid) send.mutate();
        }}
      >
        <TextField
          label={t.signals.titleLabel}
          placeholder={t.signals.titlePlaceholder}
          maxLength={80}
          value={form.title}
          onChange={(event) => setForm({ ...form, title: event.target.value })}
        />
        <label className="flex flex-col gap-2">
          <span className="type-label text-text">{t.signals.descriptionLabel}</span>
          <textarea
            value={form.description}
            maxLength={1000}
            placeholder={t.signals.descriptionPlaceholder}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
            className="type-input min-h-28 rounded-md border border-border-strong bg-surface p-3.5 text-text outline-none focus:border-action"
          />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-2">
            <span className="type-label text-text">{t.signals.whereEntrance}</span>
            <select
              value={form.entrance}
              onChange={(event) => setForm({ ...form, entrance: event.target.value })}
              className="type-input h-(--control-height) rounded-md border border-border-strong bg-surface px-3 text-text"
            >
              <option value="">{t.signals.wholeBuilding}</option>
              {[...new Set(names)].map((name) => (
                <option key={name} value={name}>
                  {t.signals.entrance(name)}
                </option>
              ))}
            </select>
          </label>
          <TextField
            label={t.signals.whereFloor}
            inputMode="numeric"
            value={form.floor}
            onChange={(event) =>
              setForm({ ...form, floor: event.target.value.replace(/[^\d-]/g, '').slice(0, 3) })
            }
          />
        </div>
        <div>
          <span className="type-label text-text">{t.signals.photo}</span>
          <button
            type="button"
            onClick={() => file.current?.click()}
            className="mt-2 flex w-full items-center gap-3 rounded-lg bg-surface p-3 text-left text-action"
          >
            {photo ? (
              <img src={photo.url} alt="" className="size-14 rounded-md object-cover" />
            ) : (
              <span
                className="flex size-14 items-center justify-center rounded-md bg-action-soft"
                aria-hidden="true"
              >
                <ImagePlus size={24} />
              </span>
            )}
            <span className="type-body-strong">
              {upload.isPending ? t.chat.uploading : t.signals.addPhoto}
            </span>
          </button>
          <input
            ref={file}
            type="file"
            accept="image/*"
            className="sr-only"
            tabIndex={-1}
            aria-label={t.signals.photo}
            onChange={(event) => {
              const picked = event.target.files?.[0];
              event.target.value = '';
              if (picked) upload.mutate(picked);
            }}
          />
        </div>
        {(send.isError || upload.isError) && (
          <FormMessage kind="error">{fieldErrorMessage(send.error ?? upload.error)}</FormMessage>
        )}
        <Button
          type="submit"
          className="mt-auto"
          disabled={!valid || upload.isPending}
          loading={send.isPending}
        >
          {t.signals.send}
        </Button>
      </form>
    </ChatSubLayout>
  );
}
