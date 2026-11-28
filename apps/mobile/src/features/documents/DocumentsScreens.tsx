import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Briefcase,
  ChevronRight,
  FileText,
  FolderOpen,
  Lock,
  LucideIcon,
  Plus,
  ReceiptText,
  ScrollText,
  Search,
  Trash2,
  Wrench,
} from 'lucide-react';
import { FormEvent, ReactNode, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { RoundButton } from '../../components/RoundButton';
import { TextField } from '../../components/TextField';
import { apiFile } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet, ConfirmDialog } from '../community/ui';
import { receiptNumber, uploadDocument } from '../finance/cash-api';
import { dayMonth, euro, parseEuro } from '../finance/finance-api';
import { BackButton } from '../home/HelpScreen';
import {
  addOffer,
  addToShelf,
  chooseOffer,
  createTopic,
  fetchLibrary,
  fetchOffers,
  fetchShelf,
  Library,
  LibraryItem,
  libraryKey,
  Offer,
  OfferTopic,
  isUploadShelf,
  removeFromShelf,
  removeOffer,
  Shelf,
  SHELVES,
  UPLOAD_SHELVES,
  UploadShelf,
} from './documents-api';

/**
 * "Документи" from the "Още" menu (Figma 719:5723, empty 722:6637) and "Оферти" (719:5763).
 * One hub over every file of the building: protocols, invoices and receipts come from their own
 * modules; rules, technical papers and offers are put up here by the manager.
 */

const ICONS: Record<Shelf, LucideIcon> = {
  PROTOCOLS: FileText,
  FINANCE: ReceiptText,
  OFFERS: Briefcase,
  RULES: ScrollText,
  TECHNICAL: Wrench,
  MINE: Lock,
};

export function DocumentsScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const library = useQuery({
    queryKey: libraryKey(buildingId),
    queryFn: () => fetchLibrary(buildingId),
  });
  const [query, setQuery] = useState('');
  const [uploading, setUploading] = useState(false);
  const removal = useRemoval(buildingId);
  const data = library.data;
  const total = data?.shelves.reduce((sum, s) => sum + s.count, 0) ?? 0;
  const canUpload = Boolean(data?.managed.length);

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}`)} />}
      title={t.documents.title}
      trailing={
        canUpload ? (
          <RoundButton label={t.documents.upload} tone="action" onClick={() => setUploading(true)}>
            <Plus size={22} strokeWidth={2} />
          </RoundButton>
        ) : undefined
      }
    >
      {library.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {library.isError && <FormMessage kind="error">{errorMessage(library.error)}</FormMessage>}
      {data && total === 0 && !canUpload && <Empty />}
      {data && (total > 0 || canUpload) && (
        <>
          <label className="mb-4 flex h-12 items-center gap-3 rounded-pill bg-surface px-4">
            <Search size={20} strokeWidth={1.8} className="text-text-muted" aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.documents.search}
              aria-label={t.documents.search}
              className="type-body min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
            />
          </label>
          {query.trim() ? (
            <SearchResults buildingId={buildingId} query={query} />
          ) : (
            <>
              <Card>
                {data.shelves.map(({ key, count }) => {
                  const Icon = ICONS[key];
                  return (
                    <li key={key}>
                      <button
                        type="button"
                        onClick={() =>
                          navigate(
                            key === 'OFFERS'
                              ? `/buildings/${buildingId}/documents/offers`
                              : `/buildings/${buildingId}/documents/shelf/${key}`,
                          )
                        }
                        className="flex w-full items-center gap-3.5 py-3 text-left"
                      >
                        <Tile>
                          <Icon size={20} strokeWidth={1.7} />
                        </Tile>
                        <div className="min-w-0 flex-1">
                          <p className="type-body-strong text-text">{t.documents.shelves[key]}</p>
                          <p className="type-caption text-text-muted">
                            {t.documents.shelfText[key](count)}
                          </p>
                        </div>
                        <ChevronRight
                          size={20}
                          strokeWidth={2}
                          className="text-action"
                          aria-hidden="true"
                        />
                      </button>
                    </li>
                  );
                })}
              </Card>
              {data.recent.length > 0 && (
                <>
                  <h2 className="type-caption-strong mt-5 mb-2 px-1 text-text-muted">
                    {t.documents.recent}
                  </h2>
                  <Card>
                    {data.recent.map((item) => (
                      <ItemRow
                        key={`${item.shelf}-${item.id}`}
                        item={item}
                        buildingId={buildingId}
                        onRemove={() => removal.ask(item)}
                      />
                    ))}
                  </Card>
                </>
              )}
            </>
          )}
        </>
      )}
      {uploading && data && (
        <UploadSheet buildingId={buildingId} library={data} onClose={() => setUploading(false)} />
      )}
      {removal.dialog}
    </AppLayout>
  );
}

/** Asks before taking a document down; used on a shelf and in "Последно добавени". */
function useRemoval(buildingId: string) {
  const queryClient = useQueryClient();
  const [removing, setRemoving] = useState<LibraryItem | null>(null);
  const remove = useMutation({
    mutationFn: (item: LibraryItem) => removeFromShelf(item.id),
    onSuccess: () => {
      setRemoving(null);
      queryClient.invalidateQueries({ queryKey: libraryKey(buildingId) });
    },
  });
  const dialog = removing && (
    <ConfirmDialog
      title={t.documents.removeTitle}
      text={remove.isError ? errorMessage(remove.error) : t.documents.removeText}
      confirm={t.documents.remove}
      busy={remove.isPending}
      onConfirm={() => remove.mutate(removing)}
      onCancel={() => {
        setRemoving(null);
        remove.reset();
      }}
    />
  );
  return { ask: setRemoving, dialog };
}

function Empty() {
  return (
    <div className="mt-6 flex flex-col items-center text-center">
      <span className="flex size-[72px] items-center justify-center rounded-pill bg-action-soft text-action">
        <FolderOpen size={28} strokeWidth={1.6} aria-hidden="true" />
      </span>
      <h2 className="type-title-3 mt-4 text-text">{t.documents.emptyTitle}</h2>
      <p className="type-body mt-2 max-w-[280px] text-text-muted">{t.documents.emptyText}</p>
    </div>
  );
}

/** Searching loads every shelf once and matches the names. */
function SearchResults({ buildingId, query }: { buildingId: string; query: string }) {
  const shelves = SHELVES.filter((s) => s !== 'OFFERS');
  const results = useQueries({
    queries: shelves.map((shelf) => ({
      queryKey: [...libraryKey(buildingId), shelf],
      queryFn: () => fetchShelf(buildingId, shelf),
    })),
  });
  const offers = useQuery({
    queryKey: [...libraryKey(buildingId), 'offers'],
    queryFn: () => fetchOffers(buildingId),
  });
  const words = query.trim().toLocaleLowerCase('bg-BG').split(/\s+/);
  const items: LibraryItem[] = results.flatMap((r) => r.data ?? []);
  const offerItems: LibraryItem[] = (offers.data ?? []).flatMap((topic) =>
    topic.offers.map((offer) => ({
      id: offer.id,
      shelf: 'OFFERS' as const,
      title: `${topic.title} · ${offer.company}`,
      createdAt: offer.createdAt,
      amountCents: offer.amountCents,
      meetingKind: null,
      meetingStartsAt: null,
      documentId: offer.documentId,
      meetingId: null,
      receiptId: null,
      canRemove: false,
    })),
  );
  const found = [...items, ...offerItems].filter((item) => {
    const name = itemTitle(item).toLocaleLowerCase('bg-BG');
    return words.every((word) => name.includes(word));
  });
  if (results.some((r) => r.isPending))
    return <p className="type-body text-text-muted">{t.common.loading}</p>;
  if (found.length === 0)
    return (
      <p className="type-body rounded-xl bg-surface p-4 text-text-muted">
        {t.documents.nothingFound}
      </p>
    );
  return (
    <Card>
      {found.map((item) => (
        <ItemRow key={`${item.shelf}-${item.id}`} item={item} buildingId={buildingId} />
      ))}
    </Card>
  );
}

/** One shelf: protocols, invoices, rules, technical papers or my receipts. */
export function ShelfScreen() {
  const { buildingId = '', shelf = 'RULES' } = useParams() as { buildingId: string; shelf: Shelf };
  const navigate = useNavigate();
  const items = useQuery({
    queryKey: [...libraryKey(buildingId), shelf],
    queryFn: () => fetchShelf(buildingId, shelf),
  });
  const library = useQuery({
    queryKey: libraryKey(buildingId),
    queryFn: () => fetchLibrary(buildingId),
  });
  const removal = useRemoval(buildingId);
  const [uploading, setUploading] = useState(false);
  const canUpload = isUploadShelf(shelf) && Boolean(library.data?.managed.length);
  const keptElsewhere = items.data?.some(
    (item) => item.meetingId || (shelf === 'FINANCE' && !item.canRemove),
  );

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/documents`)} />}
      title={t.documents.shelves[shelf] ?? t.documents.title}
      trailing={
        canUpload ? (
          <RoundButton label={t.documents.upload} tone="action" onClick={() => setUploading(true)}>
            <Plus size={22} strokeWidth={2} />
          </RoundButton>
        ) : undefined
      }
    >
      {items.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {items.isError && <FormMessage kind="error">{errorMessage(items.error)}</FormMessage>}
      {items.data?.length === 0 && (
        <p className="type-body rounded-xl bg-surface p-4 text-text-muted">
          {t.documents.shelfEmpty}
        </p>
      )}
      {items.data && items.data.length > 0 && (
        <Card>
          {items.data.map((item) => (
            <ItemRow
              key={item.id}
              item={item}
              buildingId={buildingId}
              onRemove={() => removal.ask(item)}
            />
          ))}
        </Card>
      )}
      {canUpload && keptElsewhere && (
        <p className="type-caption mt-4 px-1 text-text-muted">{t.documents.keptNote}</p>
      )}
      {uploading && library.data && isUploadShelf(shelf) && (
        <UploadSheet
          buildingId={buildingId}
          library={library.data}
          initial={shelf}
          onClose={() => setUploading(false)}
        />
      )}
      {removal.dialog}
    </AppLayout>
  );
}

function itemTitle(item: LibraryItem): string {
  if (item.shelf === 'PROTOCOLS' && item.meetingKind && item.meetingStartsAt) {
    const date = new Date(item.meetingStartsAt).toLocaleDateString(locale, {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });
    return t.documents.protocolTitle(t.meetings.kinds[item.meetingKind], date);
  }
  if (item.shelf === 'MINE') return t.documents.receiptTitle(receiptNumber(Number(item.title)));
  return item.title ?? '';
}

function ItemRow({
  item,
  buildingId,
  onRemove,
}: {
  item: LibraryItem;
  buildingId: string;
  onRemove?: () => void;
}) {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const title = itemTitle(item);
  const opens = Boolean(item.documentId || item.meetingId || item.receiptId);

  async function open() {
    setError(null);
    try {
      if (item.receiptId) {
        navigate(`/buildings/${buildingId}/finance/cash/receipts/${item.receiptId}`);
      } else if (item.meetingId) {
        await openFile(`/meetings/${item.meetingId}/protocol.pdf`);
      } else if (item.documentId) {
        await openFile(`/documents/${item.documentId}`);
      }
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <li className="py-3">
      <div className="flex items-center gap-3.5">
        <button
          type="button"
          disabled={!opens}
          onClick={open}
          aria-label={t.documents.open(title)}
          className="flex min-w-0 flex-1 items-center gap-3.5 text-left"
        >
          <span
            className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-danger-bg text-danger"
            aria-hidden="true"
          >
            <FileText size={20} strokeWidth={1.7} />
          </span>
          <span className="min-w-0 flex-1">
            <span className="type-body-strong block truncate text-text">{title}</span>
            <span className="type-caption block text-text-muted">
              {t.documents.shelves[item.shelf]} · {dayMonth(item.createdAt.slice(0, 10))}
              {item.amountCents ? ` · ${euro(item.amountCents)}` : ''}
            </span>
          </span>
        </button>
        {item.canRemove && onRemove && (
          <RoundButton
            label={`${t.documents.remove}: ${title}`}
            onClick={onRemove}
            className="size-9"
          >
            <Trash2 size={18} strokeWidth={1.8} className="text-danger" />
          </RoundButton>
        )}
      </div>
      {error && <p className="type-caption mt-1 text-danger">{error}</p>}
    </li>
  );
}

/** Opens a file from the API in a new tab (the PDF viewer or the image). */
async function openFile(path: string): Promise<void> {
  const file = await apiFile(path);
  window.open(URL.createObjectURL(file), '_blank');
}

/** A manager puts up a rules or technical document. */
function UploadSheet({
  buildingId,
  library,
  initial = 'RULES',
  onClose,
}: {
  buildingId: string;
  library: Library;
  initial?: UploadShelf;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [shelf, setShelf] = useState<UploadShelf>(initial);
  const [condominiumId, setCondominiumId] = useState(library.managed[0]!.id);
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const save = useMutation({
    mutationFn: async () => {
      const document = await uploadDocument(condominiumId, file!);
      return addToShelf(condominiumId, {
        category: shelf,
        title: title.trim(),
        documentId: document.id,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: libraryKey(buildingId) });
      onClose();
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  return (
    <BottomSheet label={t.documents.uploadTitle} onClose={onClose}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <h2 className="type-title-3 text-text">{t.documents.uploadTitle}</h2>
        <Choice
          label={t.documents.shelf}
          value={shelf}
          options={UPLOAD_SHELVES.map((key): [string, string] => [key, t.documents.shelves[key]])}
          onChange={(v) => setShelf(v as UploadShelf)}
        />
        {library.managed.length > 1 && (
          <Choice
            label={t.documents.forEntrance}
            value={condominiumId}
            options={library.managed.map((m) => [m.id, m.label])}
            onChange={setCondominiumId}
          />
        )}
        <TextField
          label={t.documents.name}
          placeholder={t.documents.namePlaceholder}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onCard
          required
        />
        <FilePicker label={t.documents.file} file={file} onChange={setFile} />
        {save.isError && <FormMessage kind="error">{errorMessage(save.error)}</FormMessage>}
        <button
          type="submit"
          disabled={!file || title.trim().length < 2 || save.isPending}
          className="type-body-strong h-12 rounded-pill bg-action text-action-text disabled:opacity-60"
        >
          {t.documents.save}
        </button>
      </form>
    </BottomSheet>
  );
}

// ── offers ──

export function OffersScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const library = useQuery({
    queryKey: libraryKey(buildingId),
    queryFn: () => fetchLibrary(buildingId),
  });
  const offers = useQuery({
    queryKey: [...libraryKey(buildingId), 'offers'],
    queryFn: () => fetchOffers(buildingId),
  });
  const [adding, setAdding] = useState(false);
  const [picked, setPicked] = useState<{ topic: OfferTopic; offer: Offer } | null>(null);
  const managed = library.data?.managed ?? [];

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/documents`)} />}
      title={t.documents.offers.title}
      description={t.documents.offers.description}
      trailing={
        managed.length > 0 ? (
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="type-body-strong text-action"
          >
            {t.documents.offers.upload}
          </button>
        ) : undefined
      }
    >
      {offers.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {offers.isError && <FormMessage kind="error">{errorMessage(offers.error)}</FormMessage>}
      {offers.data?.length === 0 && (
        <p className="type-body rounded-xl bg-surface p-4 text-text-muted">
          {t.documents.offers.empty}
        </p>
      )}
      <div className="flex flex-col gap-4">
        {offers.data?.map((topic) => (
          <section key={topic.id} className="rounded-xl bg-surface px-4 pt-4 pb-1">
            <h2 className="type-title-3 text-text">{topic.title}</h2>
            <p className="type-caption text-text-muted">
              {t.documents.offers.count(topic.offers.length)}
              {topic.note ? ` · ${topic.note}` : ''}
            </p>
            <ul className="mt-2 divide-y divide-border border-t border-border">
              {topic.offers.map((offer) => (
                <li key={offer.id}>
                  <button
                    type="button"
                    onClick={() => setPicked({ topic, offer })}
                    className="flex w-full items-center gap-3 py-3 text-left"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="type-body-strong block text-text">{offer.company}</span>
                      <span
                        className={`type-caption block ${offer.chosen ? 'text-success' : 'text-text-muted'}`}
                      >
                        {offerLine(offer)}
                      </span>
                    </span>
                    <span
                      className={`type-body-strong ${offer.lowest && !offer.chosen ? 'text-success' : 'text-text'}`}
                    >
                      {euro(offer.amountCents)}
                    </span>
                    <ChevronRight
                      size={18}
                      strokeWidth={2}
                      className="text-text-muted"
                      aria-hidden="true"
                    />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      {offers.data && offers.data.length > 0 && (
        <p className="type-caption mt-4 px-1 text-text-muted">{t.documents.offers.note}</p>
      )}
      {adding && offers.data && (
        <OfferSheet
          buildingId={buildingId}
          managed={managed}
          topics={offers.data.filter((topic) => topic.canManage)}
          onClose={() => setAdding(false)}
        />
      )}
      {picked && (
        <OfferActions
          buildingId={buildingId}
          topic={picked.topic}
          offer={picked.offer}
          onClose={() => setPicked(null)}
        />
      )}
    </AppLayout>
  );
}

function offerLine(offer: Offer): string {
  const parts: string[] = [];
  if (offer.chosen) {
    parts.push(t.documents.offers.chosen);
    if (offer.chosenNote) parts.push(offer.chosenNote);
    return parts.join(' · ');
  }
  if (offer.lowest) parts.push(t.documents.offers.lowest);
  if (offer.validUntil) parts.push(t.documents.offers.validUntil(dayMonth(offer.validUntil)));
  if (offer.documentId) parts.push(t.documents.offers.pdf);
  return parts.join(' · ');
}

/** Tapping an offer: open its file; the manager can also record it as chosen. */
function OfferActions({
  buildingId,
  topic,
  offer,
  onClose,
}: {
  buildingId: string;
  topic: OfferTopic;
  offer: Offer;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState(offer.chosenNote ?? '');
  const [error, setError] = useState<string | null>(null);
  const choose = useMutation({
    mutationFn: () => chooseOffer(offer.id, note.trim() || null),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: libraryKey(buildingId) });
      onClose();
    },
  });
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({
    mutationFn: () => removeOffer(offer.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: libraryKey(buildingId) });
      onClose();
    },
  });
  return (
    <BottomSheet label={offer.company} onClose={onClose}>
      <h2 className="type-title-3 text-text">{offer.company}</h2>
      <p className="type-caption text-text-muted">
        {topic.title} · {euro(offer.amountCents)}
      </p>
      <div className="mt-4 flex flex-col gap-3">
        {offer.documentId && (
          <button
            type="button"
            onClick={() =>
              openFile(`/documents/${offer.documentId}`).catch((e) => setError(errorMessage(e)))
            }
            className="type-body-strong h-12 rounded-pill bg-action-soft text-action"
          >
            {t.documents.offers.openPdf}
          </button>
        )}
        {topic.canManage && (
          <>
            <TextField
              label={t.documents.offers.chooseNote}
              placeholder={t.documents.offers.chooseNotePlaceholder}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={120}
              onCard
            />
            <button
              type="button"
              disabled={choose.isPending}
              onClick={() => choose.mutate()}
              className="type-body-strong h-12 rounded-pill bg-action text-action-text disabled:opacity-60"
            >
              {offer.chosen ? t.documents.offers.chooseSave : t.documents.offers.choose}
            </button>
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="type-body-strong flex h-12 items-center justify-center gap-2 rounded-pill bg-danger-bg text-danger"
            >
              <Trash2 size={18} strokeWidth={1.8} aria-hidden="true" />
              {t.documents.offers.remove}
            </button>
          </>
        )}
        {(error || choose.isError || remove.isError) && (
          <FormMessage kind="error">
            {error ?? errorMessage(choose.isError ? choose.error : remove.error)}
          </FormMessage>
        )}
        {confirming && (
          <ConfirmDialog
            title={t.documents.offers.removeTitle}
            text={t.documents.offers.removeText}
            confirm={t.documents.remove}
            busy={remove.isPending}
            onConfirm={() => remove.mutate()}
            onCancel={() => setConfirming(false)}
          />
        )}
      </div>
    </BottomSheet>
  );
}

/** "+ Качи оферта": to an existing repair job, or a new one. */
function OfferSheet({
  buildingId,
  managed,
  topics,
  onClose,
}: {
  buildingId: string;
  managed: { id: string; label: string }[];
  topics: OfferTopic[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [topicId, setTopicId] = useState<string>(topics[0]?.id ?? 'new');
  const [condominiumId, setCondominiumId] = useState(managed[0]!.id);
  const [topicTitle, setTopicTitle] = useState('');
  const [topicNote, setTopicNote] = useState('');
  const [company, setCompany] = useState('');
  const [amount, setAmount] = useState('');
  const [validUntil, setValidUntil] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const cents = parseEuro(amount);
  const isNew = topicId === 'new';
  const condo = isNew ? condominiumId : topics.find((topic) => topic.id === topicId)!.condominiumId;

  const save = useMutation({
    mutationFn: async () => {
      const topic = isNew
        ? await createTopic(condo, { title: topicTitle.trim(), note: topicNote.trim() || null })
        : { id: topicId };
      const document = file ? await uploadDocument(condo, file) : null;
      return addOffer(topic.id, {
        company: company.trim(),
        amountCents: cents!,
        validUntil: validUntil || null,
        documentId: document?.id ?? null,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: libraryKey(buildingId) });
      onClose();
    },
  });
  const ready =
    company.trim().length >= 2 &&
    cents !== null &&
    cents > 0 &&
    (!isNew || topicTitle.trim().length >= 2);

  return (
    <BottomSheet label={t.documents.offers.newTitle} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
        className="flex max-h-[75dvh] flex-col gap-4 overflow-y-auto pb-1"
      >
        <h2 className="type-title-3 text-text">{t.documents.offers.newTitle}</h2>
        <Choice
          label={t.documents.offers.topic}
          value={topicId}
          options={[
            ...topics.map((topic): [string, string] => [topic.id, topic.title]),
            ['new', t.documents.offers.newTopic],
          ]}
          onChange={setTopicId}
        />
        {isNew && (
          <>
            {managed.length > 1 && (
              <Choice
                label={t.documents.forEntrance}
                value={condominiumId}
                options={managed.map((m) => [m.id, m.label])}
                onChange={setCondominiumId}
              />
            )}
            <TextField
              label={t.documents.offers.topicTitle}
              placeholder={t.documents.offers.topicPlaceholder}
              value={topicTitle}
              onChange={(e) => setTopicTitle(e.target.value)}
              maxLength={120}
              onCard
              required
            />
            <TextField
              label={t.documents.offers.topicNote}
              placeholder={t.documents.offers.topicNotePlaceholder}
              value={topicNote}
              onChange={(e) => setTopicNote(e.target.value)}
              maxLength={120}
              onCard
            />
          </>
        )}
        <TextField
          label={t.documents.offers.company}
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          maxLength={120}
          onCard
          required
        />
        <TextField
          label={t.documents.offers.amount}
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          error={amount && cents === null ? t.documents.offers.amountInvalid : undefined}
          onCard
          required
        />
        <TextField
          label={t.documents.offers.valid}
          type="date"
          value={validUntil}
          onChange={(e) => setValidUntil(e.target.value)}
          onCard
        />
        <FilePicker label={t.documents.offers.fileOptional} file={file} onChange={setFile} />
        {save.isError && <FormMessage kind="error">{errorMessage(save.error)}</FormMessage>}
        <button
          type="submit"
          disabled={!ready || save.isPending}
          className="type-body-strong h-12 shrink-0 rounded-pill bg-action text-action-text disabled:opacity-60"
        >
          {t.documents.offers.save}
        </button>
      </form>
    </BottomSheet>
  );
}

// ── building blocks ──

function Card({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-border rounded-xl bg-surface px-4">{children}</ul>;
}

function Tile({ children }: { children: ReactNode }) {
  return (
    <span
      className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-action-soft text-action"
      aria-hidden="true"
    >
      {children}
    </span>
  );
}

function Choice({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: [string, string][];
  onChange: (value: string) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label}>
      <p className="type-caption-strong mb-2 text-text">{label}</p>
      <div className="flex flex-wrap gap-2">
        {options.map(([key, text]) => (
          <button
            key={key}
            type="button"
            role="radio"
            aria-checked={value === key}
            onClick={() => onChange(key)}
            className="type-caption-strong h-9 rounded-pill bg-action-soft px-4 text-action aria-checked:bg-action aria-checked:text-action-text"
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

function FilePicker({
  label,
  file,
  onChange,
}: {
  label: string;
  file: File | null;
  onChange: (file: File | null) => void;
}) {
  return (
    <label className="flex flex-col gap-2">
      <span className="type-caption-strong text-text">{label}</span>
      <span className="type-body flex h-12 items-center rounded-lg border border-border-strong px-4 text-text-muted">
        <span className="truncate">{file ? file.name : t.documents.chooseFile}</span>
      </span>
      <input
        type="file"
        accept="application/pdf,image/jpeg,image/png"
        className="sr-only"
        onChange={(e) => onChange(e.target.files?.[0] ?? null)}
      />
    </label>
  );
}
