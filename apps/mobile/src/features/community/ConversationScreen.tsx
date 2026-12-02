import {
  InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  ArrowLeft,
  Ban,
  Bell,
  BellOff,
  Camera,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Copy,
  FileText,
  Image as ImageIcon,
  Info,
  Mail,
  Megaphone,
  MessageCircle,
  MoreVertical,
  Phone,
  Pin,
  Plus,
  Search,
  SendHorizontal,
  X,
  LogOut,
  Trash2,
} from 'lucide-react';
import {
  ChangeEvent,
  FormEvent,
  Fragment,
  ReactNode,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';
import { Navigate, useNavigate, useParams } from 'react-router';
import { FormMessage } from '../../components/FormMessage';
import backdrop from '../../assets/brand/chat-backdrop.jpg';
import { fieldErrorMessage, errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import {
  Attachment,
  attachmentUrl,
  chatKey,
  clearConversation,
  Contact,
  ConversationDetail,
  conversationKey,
  fetchAttachments,
  fetchContacts,
  fetchConversation,
  fetchDirect,
  fetchMessages,
  hideMessage,
  leaveConversation,
  markRead,
  Message,
  Mute,
  newClientId,
  searchMessages,
  sendDirect,
  sendMessage,
  setBlocked,
  updateState,
  uploadAttachment,
  setGroupPhoto,
} from './chat-api';
import { ContactSheet } from './ContactsScreens';
import { Avatar, ConfirmDialog, MenuItem, Popover, useToast } from './ui';

const PAGE = 50;

/** /buildings/:buildingId/chat/direct/:userId — the existing chat with a neighbour, or a new empty one. */
export function DirectChatScreen() {
  const { buildingId = '', userId = '' } = useParams();
  const direct = useQuery({
    queryKey: ['chat', buildingId, 'direct', userId],
    queryFn: () => fetchDirect(buildingId, userId),
  });
  if (direct.data?.conversationId) {
    return <Navigate to={`/buildings/${buildingId}/chat/${direct.data.conversationId}`} replace />;
  }
  if (!direct.data) {
    return (
      <Frame>
        {direct.isError ? (
          <FormMessage kind="error">{errorMessage(direct.error)}</FormMessage>
        ) : (
          <p className="type-body text-text-muted">{t.common.loading}</p>
        )}
      </Frame>
    );
  }
  // Nothing exists yet: the first message creates the chat (CHAT02), then we move to its address.
  return <Conversation buildingId={buildingId} draftFor={direct.data.contact} />;
}

/** /buildings/:buildingId/chat/:conversationId */
export function ConversationScreen() {
  const { buildingId = '', conversationId = '' } = useParams();
  return (
    <Conversation key={conversationId} buildingId={buildingId} conversationId={conversationId} />
  );
}

/** Reuse messages, attachments and composer without navigating away from a meeting. */
export function MeetingConversation({
  buildingId,
  conversationId,
  onClose,
}: {
  buildingId: string;
  conversationId: string;
  onClose: () => void;
}) {
  return <Conversation buildingId={buildingId} conversationId={conversationId} onClose={onClose} />;
}

/**
 * The chat is exactly one screen tall: the header and the composer stay where they are and only
 * the messages scroll (like Viber and WhatsApp). The background is the design's light picture with
 * buildings at the bottom (Figma 600:16810, already blended at its 75 % on white).
 */
function Frame({ children, embedded = false }: { children: ReactNode; embedded?: boolean }) {
  return (
    <div
      className={`${embedded ? 'h-full w-full' : 'app-column h-dvh'} relative flex min-h-0 flex-col overflow-hidden bg-bg bg-cover bg-bottom`}
      style={{ backgroundImage: `url(${backdrop})` }}
    >
      {children}
    </div>
  );
}

function Conversation({
  buildingId,
  conversationId,
  draftFor,
  onClose,
}: {
  buildingId: string;
  conversationId?: string;
  draftFor?: ConversationDetail['contact'];
  onClose?: () => void;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [toast, showToast] = useToast();
  const [menu, setMenu] = useState<{ x: number; y: number } | null>(null);
  const [panel, setPanel] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [moderate, setModerate] = useState<Message | null>(null);
  const back = `/buildings/${buildingId}/community`;
  const hide = useMutation({
    mutationFn: (id: string) => hideMessage(id),
    onSuccess: () => {
      setModerate(null);
      queryClient.invalidateQueries({ queryKey: conversationKey(conversationId!) });
    },
  });

  const detail = useQuery({
    queryKey: conversationKey(conversationId ?? 'draft'),
    queryFn: () => fetchConversation(conversationId!),
    enabled: Boolean(conversationId),
  });
  const pages = useInfiniteQuery({
    queryKey: [...conversationKey(conversationId ?? 'draft'), 'messages'],
    queryFn: ({ pageParam }) => fetchMessages(conversationId!, pageParam, PAGE),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => (last.length === PAGE ? last[0]!.createdAt : undefined),
    enabled: Boolean(conversationId),
  });
  const messages = useMemo(() => [...(pages.data?.pages ?? [])].reverse().flat(), [pages.data]);

  // Opening the chat, and every new message while it is open, marks it read.
  const newest = messages.at(-1)?.id;
  useEffect(() => {
    if (!conversationId || !newest) return;
    markRead(conversationId).then(() =>
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) }),
    );
  }, [conversationId, newest, buildingId, queryClient]);

  const conversation = detail.data?.conversation;
  const title = conversation?.title ?? draftFor?.fullName ?? '';
  const group = conversation ? conversation.kind !== 'DIRECT' : false;
  const subtitle = conversation && group ? t.chat.members(conversation.memberCount) : undefined;

  const state = useMutation({
    mutationFn: (mute: Mute) => updateState(conversationId!, { mute }),
    onSuccess: (_, mute) => {
      queryClient.invalidateQueries({ queryKey: conversationKey(conversationId!) });
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
      showToast(mute === 'off' ? t.chat.unmutedToast : t.chat.mutedToast);
    },
  });

  if (detail.isError) {
    return (
      <Frame embedded={Boolean(onClose)}>
        <div className="p-6">
          {onClose && (
            <button className="type-link mb-4 text-action" onClick={onClose}>
              {t.videoMeeting.closeChat}
            </button>
          )}
          <FormMessage kind="error">{errorMessage(detail.error)}</FormMessage>
        </div>
      </Frame>
    );
  }

  return (
    <Frame embedded={Boolean(onClose)}>
      <header className="relative z-20 shrink-0 px-[18px] pt-[max(16px,calc(env(safe-area-inset-top)+8px))] pb-2">
        {searchOpen && conversationId ? (
          <SearchBar
            conversationId={conversationId}
            messages={messages}
            loadOlder={() => pages.fetchNextPage()}
            hasOlder={Boolean(pages.hasNextPage)}
            onClose={() => setSearchOpen(false)}
          />
        ) : (
          <div className="flex items-center gap-3 rounded-[24px] bg-surface px-3 py-2.5">
            <button
              type="button"
              aria-label={onClose ? t.videoMeeting.closeChat : t.chat.back}
              onClick={() => (onClose ? onClose() : navigate(back))}
              className="p-1.5 text-action"
            >
              {onClose ? <X size={22} /> : <ArrowLeft size={22} strokeWidth={2} />}
            </button>
            <button
              type="button"
              disabled={!conversationId || Boolean(onClose)}
              onClick={() => setPanel(true)}
              className="flex min-w-0 flex-1 items-center gap-3 text-left"
            >
              <Avatar name={title} photoId={conversation?.photoId} group={group} size={40} />
              <span className="min-w-0">
                <span className="type-body-strong block truncate text-[17px] text-text">
                  {title}
                </span>
                {subtitle && <span className="type-caption block text-text-muted">{subtitle}</span>}
              </span>
            </button>
            {conversation?.muted && (
              <BellOff size={16} className="text-text-muted" aria-label={t.chat.mutedLabel} />
            )}
            {conversationId && !onClose && (
              <button
                type="button"
                aria-label={t.chat.more}
                aria-haspopup="menu"
                onClick={(event) => {
                  const rect = event.currentTarget.getBoundingClientRect();
                  setMenu({ x: rect.right, y: rect.bottom + 6 });
                }}
                className="p-1.5 text-action"
              >
                <MoreVertical size={22} />
              </button>
            )}
          </div>
        )}
        {!searchOpen && <PinnedAnnouncement messages={messages} />}
      </header>

      <MessageList
        messages={messages}
        group={group}
        loadingOlder={pages.isFetchingNextPage}
        hasOlder={Boolean(pages.hasNextPage)}
        onOlder={() => pages.fetchNextPage()}
        empty={!conversationId || (pages.isSuccess && messages.length === 0)}
        onModerate={detail.data?.canModerate ? setModerate : undefined}
      />
      {moderate && (
        <ConfirmDialog
          title={t.manageCommunity.hideTitle}
          text={t.manageCommunity.hideText}
          confirm={t.manageCommunity.hideMessage}
          busy={hide.isPending}
          onConfirm={() => hide.mutate(moderate.id)}
          onCancel={() => setModerate(null)}
        />
      )}

      {detail.data?.blocked ? (
        <p className="type-caption mx-[18px] mb-[max(16px,env(safe-area-inset-bottom))] rounded-lg bg-surface p-3 text-center text-text-muted">
          {t.chat.blockedNote}
        </p>
      ) : (
        <Composer
          buildingId={buildingId}
          conversationId={conversationId}
          draftUserId={draftFor?.userId}
          onCreated={(id) => navigate(`/buildings/${buildingId}/chat/${id}`, { replace: true })}
        />
      )}

      {menu && conversation && (
        <OverflowMenu
          anchor={menu}
          muted={conversation.muted}
          onClose={() => setMenu(null)}
          onMute={(mute) => state.mutate(mute)}
          onSearch={() => setSearchOpen(true)}
          onInfo={() => setPanel(true)}
        />
      )}
      {panel && detail.data && (
        <InfoPanel
          detail={detail.data}
          buildingId={buildingId}
          onClose={() => setPanel(false)}
          onToast={showToast}
          onGone={() => navigate(back, { replace: true })}
        />
      )}
      {toast}
    </Frame>
  );
}

/** Three-dot menu (Figma 536:2500). „Заглуши известията ›“ swaps the menu for the durations. */
function OverflowMenu({
  anchor,
  muted,
  onClose,
  onMute,
  onSearch,
  onInfo,
}: {
  anchor: { x: number; y: number };
  muted: boolean;
  onClose: () => void;
  onMute: (mute: Mute) => void;
  onSearch: () => void;
  onInfo: () => void;
}) {
  const [durations, setDurations] = useState(false);
  const pick = (fn: () => void) => () => {
    onClose();
    fn();
  };
  return (
    <Popover anchor={anchor} onClose={onClose} label={t.chat.more} align="end">
      {durations ? (
        <div className="motion-safe:animate-[fade-in_120ms_ease-out]">
          <button
            type="button"
            role="menuitem"
            onClick={() => setDurations(false)}
            className="type-caption-strong flex min-h-11 w-full items-center gap-2 px-4 text-[14px] text-text-muted"
          >
            <ArrowLeft size={16} aria-hidden="true" />
            {t.chat.muteFor}
          </button>
          {(['8h', '1w', 'forever'] as const).map((value) => (
            <MenuItem
              key={value}
              icon={<span className="block w-[18px]" />}
              onClick={pick(() => onMute(value))}
            >
              {value === '8h' ? t.chat.mute8h : value === '1w' ? t.chat.mute1w : t.chat.muteForever}
            </MenuItem>
          ))}
        </div>
      ) : (
        <>
          {muted ? (
            <MenuItem icon={<Bell size={18} />} onClick={pick(() => onMute('off'))}>
              {t.chat.unmute}
            </MenuItem>
          ) : (
            <MenuItem
              icon={<BellOff size={18} />}
              onClick={() => setDurations(true)}
              trailing={<ChevronRight size={16} />}
            >
              {t.chat.mute}
            </MenuItem>
          )}
          <MenuItem icon={<Search size={18} />} onClick={pick(onSearch)}>
            {t.chat.searchInChat}
          </MenuItem>
          <MenuItem icon={<Info size={18} />} onClick={pick(onInfo)}>
            {t.chat.info}
          </MenuItem>
        </>
      )}
    </Popover>
  );
}

/** In-chat search: the header becomes a search field with previous / next (overflow menu §4). */
function SearchBar({
  conversationId,
  messages,
  loadOlder,
  hasOlder,
  onClose,
}: {
  conversationId: string;
  messages: Message[];
  loadOlder: () => Promise<unknown>;
  hasOlder: boolean;
  onClose: () => void;
}) {
  const [query, setQuery] = useState('');
  const [index, setIndex] = useState(0);
  const [debounced, setDebounced] = useState('');
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);
  const hits = useQuery({
    queryKey: [...conversationKey(conversationId), 'search', debounced],
    queryFn: () => searchMessages(conversationId, debounced),
    enabled: debounced.length >= 2,
  });
  const found = useMemo(() => hits.data ?? [], [hits.data]);
  const current = found[index];

  // Mark matches in the visible messages, and bring the current one into view (loading older pages if needed).
  useEffect(() => {
    document.querySelectorAll('[data-hit]').forEach((el) => el.removeAttribute('data-hit'));
    found.forEach((hit) =>
      document
        .getElementById(`m-${hit.id}`)
        ?.setAttribute('data-hit', hit.id === current?.id ? 'current' : 'yes'),
    );
    if (!current) return;
    const el = document.getElementById(`m-${current.id}`);
    if (el) el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    else if (hasOlder) loadOlder();
  }, [found, current, messages, hasOlder, loadOlder]);
  useEffect(
    () => () =>
      document.querySelectorAll('[data-hit]').forEach((el) => el.removeAttribute('data-hit')),
    [],
  );
  useEffect(() => setIndex(0), [debounced]);

  return (
    <div className="rounded-[24px] bg-surface px-3 py-2">
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-label={t.chat.close}
          onClick={onClose}
          className="p-1.5 text-action"
        >
          <ArrowLeft size={22} />
        </button>
        <input
          autoFocus
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t.chat.searchPlaceholder}
          aria-label={t.chat.searchPlaceholder}
          className="type-body min-w-0 flex-1 bg-transparent text-[15px] outline-none"
        />
        {query && (
          <button
            type="button"
            aria-label={t.chat.clearSearch}
            onClick={() => setQuery('')}
            className="p-1 text-text-muted"
          >
            <X size={18} />
          </button>
        )}
        <button
          type="button"
          aria-label={t.chat.previous}
          disabled={index >= found.length - 1}
          onClick={() => setIndex((i) => i + 1)}
          className="p-1 text-action disabled:text-text-muted"
        >
          <ChevronUp size={20} />
        </button>
        <button
          type="button"
          aria-label={t.chat.next}
          disabled={index <= 0}
          onClick={() => setIndex((i) => i - 1)}
          className="p-1 text-action disabled:text-text-muted"
        >
          <ChevronDown size={20} />
        </button>
      </div>
      {debounced.length >= 2 && hits.isSuccess && (
        <p role="status" className="type-micro px-2 pb-1 text-text-muted">
          {found.length ? t.chat.resultOf(index + 1, found.length) : t.chat.noMessagesFound}
        </p>
      )}
    </div>
  );
}

function MessageList({
  messages,
  group,
  loadingOlder,
  hasOlder,
  onOlder,
  empty,
  onModerate,
}: {
  messages: Message[];
  group: boolean;
  loadingOlder: boolean;
  hasOlder: boolean;
  onOlder: () => void;
  empty: boolean;
  onModerate?: (message: Message) => void;
}) {
  const end = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  // Whether the reader is at the newest message. While they are, the list stays glued to the
  // bottom, also when its size changes (the pinned notice appears, the keyboard opens, an image
  // loads). Someone reading older messages is never pulled down.
  const atBottom = useRef(true);
  const lastId = messages.at(-1)?.id;
  useLayoutEffect(() => {
    end.current?.scrollIntoView({ block: 'end' });
    atBottom.current = true;
  }, [lastId]);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const glue = () => {
      if (atBottom.current) element.scrollTop = element.scrollHeight;
    };
    const observer = new ResizeObserver(glue);
    observer.observe(element);
    if (element.firstElementChild) observer.observe(element.firstElementChild);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={box}
      onScroll={(event) => {
        const el = event.currentTarget;
        atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
      }}
      className="relative min-h-0 flex-1 overflow-y-auto px-[18px] pb-3"
      aria-live="polite"
    >
      <div>
        {hasOlder && (
          <div className="flex justify-center py-2">
            <button
              type="button"
              disabled={loadingOlder}
              onClick={onOlder}
              className="type-caption-strong rounded-pill bg-surface px-3 py-1.5 text-action"
            >
              {loadingOlder ? t.common.loading : t.chat.olderMessages}
            </button>
          </div>
        )}
        {empty && (
          <p className="type-caption mt-10 text-center text-text-muted">{t.chat.dayStart}</p>
        )}
        {messages.map((message, i) => {
          const previous = messages[i - 1];
          const newDay =
            !previous ||
            new Date(previous.createdAt).toDateString() !==
              new Date(message.createdAt).toDateString();
          const firstOfRun =
            newDay ||
            !previous ||
            previous.senderId !== message.senderId ||
            previous.kind !== message.kind;
          return (
            <Fragment key={message.id}>
              {newDay && <DaySeparator iso={message.createdAt} />}
              <Bubble
                message={message}
                group={group}
                showName={firstOfRun}
                onModerate={onModerate}
              />
            </Fragment>
          );
        })}
        <div ref={end} />
      </div>
    </div>
  );
}

/** The newest announcement of the management, pinned under the header (tap: jump to it). */
function PinnedAnnouncement({ messages }: { messages: Message[] }) {
  const [closed, setClosed] = useState<string | null>(null);
  const latest = [...messages].reverse().find((m) => m.kind === 'ANNOUNCEMENT' && !m.hidden);
  if (!latest || closed === latest.id) return null;
  return (
    <div className="mt-2 flex items-center gap-2.5 rounded-[16px] bg-surface/95 px-3 py-2 shadow-sm">
      <span className="flex size-8 shrink-0 items-center justify-center rounded-[10px] bg-action-soft text-action">
        <Pin size={16} aria-hidden="true" />
      </span>
      <button
        type="button"
        onClick={() =>
          document
            .getElementById(`m-${latest.id}`)
            ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
        }
        className="min-w-0 flex-1 text-left"
      >
        <span className="type-micro block font-semibold text-action">
          {t.chat.pinnedAnnouncement}
        </span>
        <span className="block truncate text-[13px] text-text">{latest.text}</span>
      </button>
      <button
        type="button"
        onClick={() => setClosed(latest.id)}
        aria-label={t.chat.close}
        className="p-1 text-text-muted"
      >
        <X size={16} aria-hidden="true" />
      </button>
    </div>
  );
}

function DaySeparator({ iso }: { iso: string }) {
  const date = new Date(iso);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  const label =
    date.toDateString() === today.toDateString()
      ? t.chat.today
      : date.toDateString() === yesterday.toDateString()
        ? t.chat.yesterday
        : date.toLocaleDateString(locale, { day: 'numeric', month: 'long' });
  return (
    <p className="my-3 text-center">
      <span className="type-caption rounded-pill bg-surface/80 px-2.5 py-0.5 text-text-muted">
        {label}
      </span>
    </p>
  );
}

function Bubble({
  message,
  group,
  showName,
  onModerate,
}: {
  message: Message;
  group: boolean;
  showName: boolean;
  onModerate?: (message: Message) => void;
}) {
  const press = useRef<number | undefined>(undefined);
  // The management holds (or right-clicks) a message in the building chat to hide it.
  const moderation =
    onModerate && !message.hidden
      ? {
          onContextMenu: (event: React.MouseEvent) => {
            event.preventDefault();
            onModerate(message);
          },
          onPointerDown: () => {
            press.current = window.setTimeout(() => onModerate(message), 600);
          },
          onPointerUp: () => window.clearTimeout(press.current),
          onPointerLeave: () => window.clearTimeout(press.current),
        }
      : {};
  const time = new Date(message.createdAt).toLocaleTimeString(locale, {
    hour: '2-digit',
    minute: '2-digit',
  });
  if (message.kind === 'ANNOUNCEMENT') {
    return (
      <div
        id={`m-${message.id}`}
        className="mx-auto my-2.5 max-w-[88%] rounded-[14px] border border-action/15 bg-surface/95 px-3 py-2 text-center shadow-sm data-[hit=current]:ring-2 data-[hit=current]:ring-action"
      >
        <p className="type-micro flex items-center justify-center gap-1 font-semibold text-action">
          <Megaphone size={12} aria-hidden="true" />
          {t.chat.announcement} · {message.senderName} · {time}
        </p>
        <p className="mt-0.5 text-[14px] leading-[19px] whitespace-pre-wrap text-text">
          {message.text}
        </p>
      </div>
    );
  }
  const mine = message.mine;
  if (message.hidden) {
    return (
      <p id={`m-${message.id}`} className="type-caption my-2 text-center text-text-muted italic">
        {t.manageCommunity.hiddenMessage}
      </p>
    );
  }
  return (
    <div className={`flex gap-2 ${mine ? 'justify-end' : ''} ${showName ? 'mt-3' : 'mt-1'}`}>
      {!mine && group && (
        <span className="w-8 shrink-0">
          {showName && <Avatar name={message.senderName} size={32} />}
        </span>
      )}
      <div className={`flex max-w-[78%] flex-col ${mine ? 'items-end' : 'items-start'}`}>
        {!mine && group && showName && (
          <span className="type-micro mb-1 text-action">{message.senderName}</span>
        )}
        <div
          id={`m-${message.id}`}
          {...moderation}
          className={`relative rounded-[16px] px-3 pt-1.5 pb-1.5 data-[hit=current]:ring-2 data-[hit=current]:ring-warning data-[hit=yes]:ring-1 data-[hit=yes]:ring-warning/60 ${
            mine
              ? 'rounded-br-[6px] bg-action text-action-text'
              : 'rounded-bl-[6px] bg-surface text-text'
          }`}
        >
          {message.attachment && <AttachmentView attachment={message.attachment} mine={mine} />}
          {message.text ? (
            <p className="text-[15px] leading-[20px] break-words whitespace-pre-wrap">
              {message.text}
              {/* Room for the time on the last line; the time itself is placed over it. */}
              <span className="inline-block w-11" aria-hidden="true" />
            </p>
          ) : (
            <span className="block h-3" aria-hidden="true" />
          )}
          <span
            className={`absolute right-2.5 bottom-1 text-[11px] leading-none ${mine ? 'text-action-text/75' : 'text-text-muted'}`}
          >
            {time}
          </span>
        </div>
      </div>
    </div>
  );
}

function useBlobUrl(id: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    if (id)
      attachmentUrl(id)
        .then((value) => alive && setUrl(value))
        .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [id]);
  return url;
}

function AttachmentView({ attachment, mine }: { attachment: Attachment; mine: boolean }) {
  const url = useBlobUrl(attachment.id);
  if (attachment.kind === 'IMAGE') {
    return url ? (
      <a href={url} target="_blank" rel="noreferrer" className="mb-1.5 block">
        <img src={url} alt={attachment.filename} className="max-h-64 rounded-[12px] object-cover" />
      </a>
    ) : (
      <div className="mb-1.5 h-40 w-56 animate-pulse rounded-[12px] bg-action-soft" />
    );
  }
  if (attachment.kind === 'VIDEO') {
    return url ? <video src={url} controls className="mb-1.5 max-h-64 rounded-[12px]" /> : null;
  }
  return (
    <a
      href={url ?? undefined}
      target="_blank"
      rel="noreferrer"
      className={`mb-1.5 flex items-center gap-2.5 rounded-[12px] p-2 ${mine ? 'bg-action-text/15' : 'bg-action-soft'}`}
    >
      <FileText size={22} aria-hidden="true" />
      <span className="min-w-0">
        <span className="type-caption-strong block truncate">{attachment.filename}</span>
        <span className="text-[11px] opacity-75">{formatSize(attachment.size)}</span>
      </span>
    </a>
  );
}

function formatSize(bytes: number): string {
  return bytes > 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** [ + ] [ Напиши съобщение... ] [ Send ] — three separate controls (CHAT 13). */
function Composer({
  buildingId,
  conversationId,
  draftUserId,
  onCreated,
}: {
  buildingId: string;
  conversationId?: string;
  draftUserId?: string;
  onCreated: (id: string) => void;
}) {
  const queryClient = useQueryClient();
  const [text, setText] = useState('');
  const [sheet, setSheet] = useState(false);
  const [attachment, setAttachment] = useState<Attachment | null>(null);
  // One id per message being written: pressing Send twice, or retrying, cannot make two messages.
  const [clientId, setClientId] = useState(newClientId);
  const field = useRef<HTMLTextAreaElement>(null);
  const gallery = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const documents = useRef<HTMLInputElement>(null);

  const upload = useMutation({
    mutationFn: (file: File) => uploadAttachment(buildingId, file),
    onSuccess: setAttachment,
  });
  const send = useMutation({
    mutationFn: async () => {
      const body = { clientId, text, attachmentId: attachment?.id ?? null };
      if (conversationId)
        return { conversationId, message: await sendMessage(conversationId, body) };
      return sendDirect(buildingId, draftUserId!, body);
    },
    onSuccess: async (result) => {
      setText('');
      setAttachment(null);
      setClientId(newClientId());
      // A reload of the messages that started before this send (a realtime nudge, marking the chat
      // read) would land after it and overwrite the list without the new message. Cancel it, add
      // the message, then load again: the server has the message by now.
      const messagesKey = [...conversationKey(result.conversationId), 'messages'];
      const reloading = queryClient.isFetching({ queryKey: messagesKey, exact: true }) > 0;
      await queryClient.cancelQueries({ queryKey: messagesKey, exact: true });
      queryClient.setQueryData<InfiniteData<Message[]>>(messagesKey, (data) =>
        data && !data.pages.flat().some((m) => m.id === result.message.id)
          ? { ...data, pages: [[...data.pages[0]!, result.message], ...data.pages.slice(1)] }
          : data,
      );
      if (reloading) void queryClient.invalidateQueries({ queryKey: messagesKey, exact: true });
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
      if (!conversationId) onCreated(result.conversationId);
    },
  });

  // The field grows with the text up to four lines, then scrolls.
  useLayoutEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 4 * 21 + 26)}px`;
  }, [text]);

  const ready = (text.trim() !== '' || attachment !== null) && !upload.isPending;
  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (ready && !send.isPending) send.mutate();
  }
  function picked(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    setSheet(false);
    if (file) upload.mutate(file);
  }

  return (
    <div className="relative z-10 shrink-0 px-[18px] pt-2 pb-[max(14px,env(safe-area-inset-bottom))]">
      {(attachment || upload.isPending) && (
        <div className="mb-2 flex items-center gap-2.5 rounded-lg bg-surface p-2.5">
          <FileText size={20} className="text-action" aria-hidden="true" />
          <span className="type-caption min-w-0 flex-1 truncate text-text">
            {upload.isPending
              ? t.chat.uploading
              : `${attachment!.filename} · ${formatSize(attachment!.size)}`}
          </span>
          {attachment && (
            <button
              type="button"
              aria-label={t.chat.removeAttachment}
              onClick={() => setAttachment(null)}
              className="p-1 text-text-muted"
            >
              <X size={18} />
            </button>
          )}
        </div>
      )}
      {(upload.isError || send.isError) && (
        <div className="mb-2">
          <FormMessage kind="error">
            {upload.isError ? fieldErrorMessage(upload.error) : t.chat.sendFailed}
          </FormMessage>
        </div>
      )}
      <form onSubmit={submit} className="flex items-end gap-2">
        <button
          type="button"
          aria-label={sheet ? t.chat.closeAttach : t.chat.attach}
          aria-expanded={sheet}
          onClick={() => setSheet((open) => !open)}
          className={`flex size-11 shrink-0 items-center justify-center rounded-[15px] ${sheet ? 'bg-surface' : 'bg-action-soft'} text-action`}
        >
          {sheet ? <X size={22} /> : <Plus size={22} />}
        </button>
        <textarea
          ref={field}
          rows={1}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends on a computer; Shift+Enter makes a new line. Phones use the button.
            if (
              event.key === 'Enter' &&
              !event.shiftKey &&
              window.matchMedia('(pointer: fine)').matches
            ) {
              event.preventDefault();
              submit();
            }
          }}
          placeholder={t.chat.write}
          aria-label={t.chat.write}
          className="type-body min-h-12 flex-1 resize-none rounded-[23px] bg-surface px-4 py-[13px] text-[15px] leading-[21px] outline-none placeholder:text-text-muted"
        />
        <button
          type="submit"
          aria-label={t.chat.send}
          disabled={!ready || send.isPending}
          className="flex size-11 shrink-0 items-center justify-center rounded-[15px] bg-action text-action-text disabled:bg-border disabled:text-text-muted"
        >
          <SendHorizontal size={20} />
        </button>
      </form>
      {sheet && (
        <div
          role="group"
          aria-label={t.chat.attachTitle}
          className="mt-3 grid grid-cols-3 gap-2 py-2"
        >
          <SheetAction
            icon={<ImageIcon size={26} />}
            label={t.chat.gallery}
            onClick={() => gallery.current?.click()}
          />
          <SheetAction
            icon={<Camera size={26} />}
            label={t.chat.camera}
            onClick={() => camera.current?.click()}
          />
          <SheetAction
            icon={<FileText size={26} />}
            label={t.chat.document}
            onClick={() => documents.current?.click()}
          />
        </div>
      )}
      <input
        ref={gallery}
        type="file"
        accept="image/*,video/*"
        className="sr-only"
        tabIndex={-1}
        onChange={picked}
      />
      <input
        ref={camera}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        onChange={picked}
      />
      <input
        ref={documents}
        type="file"
        accept="application/pdf,.docx,.xlsx,.txt"
        className="sr-only"
        tabIndex={-1}
        onChange={picked}
      />
    </div>
  );
}

function SheetAction({
  icon,
  label,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex flex-col items-center gap-1.5 py-2 text-action"
    >
      <span aria-hidden="true">{icon}</span>
      <span className="type-body text-text">{label}</span>
    </button>
  );
}

/** Information panel sliding in from the right (chat_information_side_panel.md). */
function InfoPanel({
  detail,
  buildingId,
  onClose,
  onToast,
  onGone,
}: {
  detail: ConversationDetail;
  buildingId: string;
  onClose: () => void;
  onToast: (text: string) => void;
  onGone: () => void;
}) {
  const queryClient = useQueryClient();
  const conversation = detail.conversation;
  const [confirm, setConfirm] = useState<'clear' | 'leave' | null>(null);
  const [allMembers, setAllMembers] = useState(false);
  const [showMute, setShowMute] = useState(false);
  const touch = useRef<number | null>(null);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: conversationKey(conversation.id) });
    queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
  };
  const groupFile = useRef<HTMLInputElement>(null);
  const groupPhoto = useMutation({
    mutationFn: async (picked: File | null) =>
      setGroupPhoto(
        conversation.id,
        picked ? (await uploadAttachment(buildingId, picked)).id : null,
      ),
    onSuccess: refresh,
  });
  const change = useMutation({
    mutationFn: (body: Parameters<typeof updateState>[1]) => updateState(conversation.id, body),
    onSuccess: refresh,
  });
  const block = useMutation({
    mutationFn: (on: boolean) => setBlocked(detail.contact!.userId, on),
    onSuccess: (_, on) => {
      refresh();
      onToast(on ? t.chat.blockedToast : t.chat.unblockedToast);
    },
  });
  const remove = useMutation({
    mutationFn: () =>
      confirm === 'leave' ? leaveConversation(conversation.id) : clearConversation(conversation.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
      onGone();
    },
  });
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);

  const contact = detail.contact;
  const isGroup = conversation.kind !== 'DIRECT';
  const muteValue: Mute = !conversation.muted ? 'off' : conversation.mutedUntil ? '8h' : 'forever';
  const members = allMembers ? detail.members : detail.members.slice(0, 5);
  // A member opens the same contact card as in „Контакти“ (only what they chose to share).
  const neighbours = useQuery({
    queryKey: ['contacts', buildingId, 'all'],
    queryFn: () => fetchContacts(buildingId),
    enabled: isGroup,
  });
  const [openMember, setOpenMember] = useState<Contact | null>(null);

  return createPortal(
    <div className="fixed inset-0 z-40">
      <button
        type="button"
        aria-label={t.chat.close}
        className="absolute inset-0 bg-scrim/60"
        onClick={onClose}
      />
      {/* The drawer lines up with the app column, not the window edge (on a wide screen). */}
      <div className="pointer-events-none relative mx-auto h-full max-w-(--app-max-width)">
        <aside
          role="dialog"
          aria-modal="true"
          aria-label={t.chat.info}
          onTouchStart={(event) => (touch.current = event.touches[0]!.clientX)}
          onTouchEnd={(event) => {
            // Swiping the panel to the right closes it.
            if (touch.current !== null && event.changedTouches[0]!.clientX - touch.current > 70)
              onClose();
            touch.current = null;
          }}
          style={{ backgroundImage: `url(${backdrop})` }}
          className="pointer-events-auto absolute inset-y-0 right-0 flex w-[85%] max-w-[420px] flex-col overflow-y-auto rounded-l-[24px] bg-bg bg-cover bg-local bg-bottom px-4 pt-[max(16px,env(safe-area-inset-top))] pb-[max(24px,env(safe-area-inset-bottom))] shadow-speed-dial motion-safe:animate-[slide-in_180ms_ease-out]"
        >
          {/* Figma 600:16756: the title on the left and X on the right. */}
          <div className="flex items-center justify-between">
            <h2 className="type-body-strong text-text">{t.chat.infoShort}</h2>
            <button
              type="button"
              onClick={onClose}
              aria-label={t.chat.close}
              className="-mr-1 p-1 text-text-muted"
            >
              <X size={22} />
            </button>
          </div>
          <div className="mt-4 flex flex-col items-center text-center">
            {conversation.kind === 'GROUP' ? (
              <>
                {/* Any member may change the group's picture (Figma 600:16756 shows the circle). */}
                <button
                  type="button"
                  onClick={() => groupFile.current?.click()}
                  aria-label={conversation.photoId ? t.chat.changePhoto : t.chat.addPhoto}
                  className="relative rounded-full bg-surface p-1.5 shadow-[0_0_0_6px_rgb(255_255_255/0.5)]"
                >
                  <Avatar
                    name={conversation.title}
                    photoId={conversation.photoId}
                    group
                    size={104}
                  />
                  <span className="absolute right-1 bottom-2 flex size-8 items-center justify-center rounded-pill bg-surface text-action shadow-speed-dial">
                    <Camera size={16} aria-hidden="true" />
                  </span>
                </button>
                <input
                  ref={groupFile}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="sr-only"
                  tabIndex={-1}
                  onChange={(event) => {
                    const picked = event.target.files?.[0];
                    event.target.value = '';
                    if (picked) groupPhoto.mutate(picked);
                  }}
                />
                <div className="mt-2 flex gap-4">
                  <button
                    type="button"
                    onClick={() => groupFile.current?.click()}
                    className="type-caption-strong text-action"
                  >
                    {groupPhoto.isPending
                      ? t.chat.uploading
                      : conversation.photoId
                        ? t.chat.changePhoto
                        : t.chat.addPhoto}
                  </button>
                  {conversation.photoId && !groupPhoto.isPending && (
                    <button
                      type="button"
                      onClick={() => groupPhoto.mutate(null)}
                      className="type-caption-strong text-danger"
                    >
                      {t.chat.removePhoto}
                    </button>
                  )}
                </div>
                {groupPhoto.isError && (
                  <FormMessage kind="error">{fieldErrorMessage(groupPhoto.error)}</FormMessage>
                )}
              </>
            ) : (
              <span className="rounded-full bg-surface p-1.5 shadow-[0_0_0_6px_rgb(255_255_255/0.5)]">
                <Avatar
                  name={conversation.title}
                  photoId={conversation.photoId}
                  group={isGroup}
                  size={104}
                />
              </span>
            )}
            <h3 className="type-title-2 mt-4 text-text">{conversation.title}</h3>
            {isGroup && (
              <p className="type-caption text-text-muted">
                {t.chat.members(conversation.memberCount)}
              </p>
            )}
            {conversation.kind === 'BUILDING' && (
              <p className="type-micro mt-1 text-action">{t.chat.officialChat}</p>
            )}
          </div>

          {contact ? (
            <div className="mt-4 flex justify-center gap-6">
              <Quick
                icon={<MessageCircle size={20} />}
                label={t.chat.messageAction}
                onClick={onClose}
              />
              {contact.phone && (
                <Quick
                  icon={<Phone size={20} />}
                  label={t.chat.call}
                  href={`tel:${contact.phone}`}
                />
              )}
              {contact.email && (
                <Quick
                  icon={<Mail size={20} />}
                  label={t.chat.email}
                  href={`mailto:${contact.email}`}
                />
              )}
            </div>
          ) : null}

          {contact && (contact.phone || contact.email) && (
            <Card>
              {contact.phone && (
                <CopyRow icon={<Phone size={18} />} value={contact.phone} onToast={onToast} />
              )}
              {contact.email && (
                <CopyRow icon={<Mail size={18} />} value={contact.email} onToast={onToast} />
              )}
            </Card>
          )}

          {!isGroup && <Files conversationId={conversation.id} />}

          {contact && contact.units.length > 0 && (
            <Card title={t.chat.units}>
              {contact.units.map((unit) => (
                <p key={unit} className="type-body py-1 text-text">
                  {unit}
                </p>
              ))}
            </Card>
          )}

          {/* One row each, as in Figma; the four choices open under the row only when asked. */}
          <section className="mt-4 rounded-xl bg-surface">
            <button
              type="button"
              aria-expanded={showMute}
              onClick={() => setShowMute((v) => !v)}
              className="flex min-h-14 w-full items-center gap-3 px-4 py-2.5 text-left"
            >
              {muteValue === 'off' ? (
                <Bell size={20} className="text-action" aria-hidden="true" />
              ) : (
                <BellOff size={20} className="text-action" aria-hidden="true" />
              )}
              <span className="min-w-0 flex-1">
                <span className="type-body-strong block text-text">{t.chat.notifications}</span>
                <span className="type-caption block text-text-muted">
                  {t.chat.muteOptions[muteValue]}
                </span>
              </span>
              <ChevronRight
                size={20}
                className={`text-action transition-transform ${showMute ? 'rotate-90' : ''}`}
                aria-hidden="true"
              />
            </button>
            {showMute && (
              <div
                role="radiogroup"
                aria-label={t.chat.notifications}
                className="flex flex-col border-t border-border px-2 py-2"
              >
                {(['off', '8h', '1w', 'forever'] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={muteValue === value}
                    disabled={change.isPending}
                    onClick={() => muteValue !== value && change.mutate({ mute: value })}
                    className="type-body flex min-h-11 items-center justify-between rounded-md px-3 text-left text-text aria-checked:bg-action-soft aria-checked:text-action"
                  >
                    {t.chat.muteOptions[value]}
                    {muteValue === value && <Check size={18} aria-hidden="true" />}
                  </button>
                ))}
                {conversation.mutedUntil && (
                  <p className="type-micro mt-1 px-3 text-text-muted">
                    {t.chat.mutedUntil(
                      new Date(conversation.mutedUntil).toLocaleString(locale, {
                        dateStyle: 'short',
                        timeStyle: 'short',
                      }),
                    )}
                  </p>
                )}
              </div>
            )}
          </section>
          <button
            type="button"
            onClick={() => change.mutate({ pinned: !conversation.pinned })}
            className="mt-3 flex min-h-13 w-full items-center gap-3 rounded-xl bg-surface px-4 text-left"
          >
            <Pin size={20} className="text-action" aria-hidden="true" />
            <span className="type-body-strong text-text">
              {conversation.pinned ? t.chat.unpinConversation : t.chat.pinConversation}
            </span>
          </button>
          {change.isError && (
            <FormMessage kind="error">{fieldErrorMessage(change.error)}</FormMessage>
          )}

          {isGroup && <Files conversationId={conversation.id} />}

          {isGroup && (
            <Card title={`${t.chat.participants} (${detail.members.length})`}>
              <ul>
                {members.map((member) => {
                  const card =
                    !member.me && neighbours.data?.find((c) => c.userId === member.userId);
                  const body = (
                    <>
                      <Avatar name={member.fullName} size={32} />
                      <span className="type-body flex-1 text-left text-text">
                        {member.fullName}
                        {member.me ? ` (${t.chat.you})` : ''}
                      </span>
                      {card && (
                        <ChevronRight size={18} className="text-action" aria-hidden="true" />
                      )}
                    </>
                  );
                  return (
                    <li key={member.userId}>
                      {card ? (
                        <button
                          type="button"
                          onClick={() => setOpenMember(card)}
                          className="flex w-full items-center gap-3 py-1.5"
                        >
                          {body}
                        </button>
                      ) : (
                        <div className="flex items-center gap-3 py-1.5">{body}</div>
                      )}
                    </li>
                  );
                })}
              </ul>
              {detail.members.length > 5 && !allMembers && (
                <button
                  type="button"
                  onClick={() => setAllMembers(true)}
                  className="type-link mt-1 text-action"
                >
                  {t.chat.seeAllParticipants}
                </button>
              )}
            </Card>
          )}

          <div className="mt-3 flex flex-col">
            {contact && (
              <button
                type="button"
                onClick={() => block.mutate(!contact.blockedByMe)}
                className="type-body-strong flex items-center gap-3 px-4 py-3 text-left text-danger"
              >
                <Ban size={20} aria-hidden="true" />
                {contact.blockedByMe ? t.chat.unblock : t.chat.block}
              </button>
            )}
            {detail.canClear && (
              <button
                type="button"
                onClick={() => setConfirm('clear')}
                className="type-body-strong flex items-center gap-3 px-4 py-3 text-left text-danger"
              >
                <Trash2 size={20} aria-hidden="true" />
                {t.chat.removeChat}
              </button>
            )}
            {detail.canLeave && (
              <button
                type="button"
                onClick={() => setConfirm('leave')}
                className="type-body-strong flex items-center gap-3 px-4 py-3 text-left text-danger"
              >
                <LogOut size={20} aria-hidden="true" />
                {t.chat.leave}
              </button>
            )}
          </div>
        </aside>
      </div>
      {confirm && (
        <ConfirmDialog
          title={confirm === 'leave' ? t.chat.leaveTitle : t.chat.deleteTitle}
          text={confirm === 'leave' ? t.chat.leaveText : t.chat.deleteText}
          confirm={confirm === 'leave' ? t.chat.leave : t.chat.removeChat}
          busy={remove.isPending}
          onConfirm={() => remove.mutate()}
          onCancel={() => setConfirm(null)}
        />
      )}
      {openMember && (
        <ContactSheet
          buildingId={buildingId}
          contact={openMember}
          onClose={() => setOpenMember(null)}
        />
      )}
    </div>,
    document.body,
  );
}

function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="mt-4 rounded-xl bg-surface p-4">
      {title && <h3 className="type-body-strong mb-2 text-text">{title}</h3>}
      {children}
    </section>
  );
}

function Quick({
  icon,
  label,
  onClick,
  href,
}: {
  icon: ReactNode;
  label: string;
  onClick?: () => void;
  href?: string;
}) {
  const content = (
    <>
      <span
        className="flex size-12 items-center justify-center rounded-lg bg-action-soft text-action"
        aria-hidden="true"
      >
        {icon}
      </span>
      <span className="type-caption text-text">{label}</span>
    </>
  );
  return href ? (
    <a href={href} className="flex flex-col items-center gap-1.5">
      {content}
    </a>
  ) : (
    <button type="button" onClick={onClick} className="flex flex-col items-center gap-1.5">
      {content}
    </button>
  );
}

function CopyRow({
  icon,
  value,
  onToast,
}: {
  icon: ReactNode;
  value: string;
  onToast: (text: string) => void;
}) {
  return (
    <div className="flex items-center gap-3 py-2">
      <span className="text-action" aria-hidden="true">
        {icon}
      </span>
      <span className="type-body min-w-0 flex-1 break-all text-text">{value}</span>
      <button
        type="button"
        aria-label={`${t.chat.copy} ${value}`}
        onClick={() => navigator.clipboard.writeText(value).then(() => onToast(t.chat.copied))}
        className="p-1 text-action"
      >
        <Copy size={18} />
      </button>
    </div>
  );
}

/** „Снимки и файлове“: media in a grid, documents in a list. */
function Files({ conversationId }: { conversationId: string }) {
  const [tab, setTab] = useState<'media' | 'documents'>('media');
  const [all, setAll] = useState(false);
  const files = useQuery({
    queryKey: [...conversationKey(conversationId), 'files'],
    queryFn: () => fetchAttachments(conversationId),
  });
  const media = files.data?.filter((f) => f.kind !== 'DOCUMENT') ?? [];
  const docs = files.data?.filter((f) => f.kind === 'DOCUMENT') ?? [];
  const shown = (tab === 'media' ? media : docs).slice(
    0,
    all ? undefined : tab === 'media' ? 6 : 3,
  );
  return (
    <Card title={t.chat.files}>
      {files.data && files.data.length === 0 ? (
        <p className="type-caption text-text-muted">{t.chat.noFiles}</p>
      ) : (
        <>
          <div className="mb-3 flex gap-2">
            {(['media', 'documents'] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={tab === value}
                onClick={() => setTab(value)}
                className={`type-caption-strong h-8 rounded-pill px-3 ${tab === value ? 'bg-action-soft text-action' : 'text-text-muted'}`}
              >
                {value === 'media'
                  ? `${t.chat.media} (${media.length})`
                  : `${t.chat.documents} (${docs.length})`}
              </button>
            ))}
          </div>
          {tab === 'media' ? (
            <div className="grid grid-cols-3 gap-1.5">
              {shown.map((file) => (
                <Thumb key={file.id} file={file} />
              ))}
            </div>
          ) : (
            <ul>
              {shown.map((file) => (
                <DocRow key={file.id} file={file} />
              ))}
            </ul>
          )}
          {(tab === 'media' ? media.length > 6 : docs.length > 3) && !all && (
            <button
              type="button"
              onClick={() => setAll(true)}
              className="type-link mt-2 text-action"
            >
              {t.chat.seeAll}
            </button>
          )}
        </>
      )}
    </Card>
  );
}

function Thumb({ file }: { file: Attachment }) {
  const url = useBlobUrl(file.id);
  return (
    <a
      href={url ?? undefined}
      target="_blank"
      rel="noreferrer"
      className="aspect-square overflow-hidden rounded-md bg-action-soft"
    >
      {url && file.kind === 'IMAGE' && (
        <img src={url} alt={file.filename} className="size-full object-cover" />
      )}
      {url && file.kind === 'VIDEO' && <video src={url} className="size-full object-cover" />}
    </a>
  );
}

function DocRow({ file }: { file: Attachment }) {
  const url = useBlobUrl(file.id);
  return (
    <li>
      <a
        href={url ?? undefined}
        target="_blank"
        rel="noreferrer"
        className="flex items-center gap-2.5 py-1.5"
      >
        <FileText size={20} className="text-action" aria-hidden="true" />
        <span className="type-caption min-w-0 flex-1 truncate text-text">{file.filename}</span>
        <span className="type-micro text-text-muted">{formatSize(file.size)}</span>
      </a>
    </li>
  );
}
