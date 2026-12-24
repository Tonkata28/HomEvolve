import { useDesktop } from '../../lib/use-desktop';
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
  CornerUpLeft,
  EyeOff,
  FileText,
  Image as ImageIcon,
  Info,
  Mail,
  Megaphone,
  MessageCircle,
  MoreVertical,
  Pencil,
  Phone,
  Pin,
  PinOff,
  Plus,
  Search,
  SendHorizontal,
  X,
  LogOut,
  Trash2,
} from 'lucide-react';
import {
  ChangeEvent,
  createContext,
  FormEvent,
  Fragment,
  ReactNode,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { ChatList } from './ChatList';
import { createPortal } from 'react-dom';
import { Navigate, useNavigate, useParams } from 'react-router';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import backdrop from '../../assets/brand/chat-backdrop.jpg';
import { fieldErrorMessage, errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import {
  Attachment,
  attachmentUrl,
  chatKey,
  clearConversation,
  Contact,
  deleteMessage,
  editMessage,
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
  pinMessage,
  Quote,
  REACTIONS,
  reactToMessage,
  type Mention,
  type Reaction,
  searchMessages,
  sendDirect,
  sendMessage,
  setBlocked,
  updateState,
  uploadAttachment,
  setGroupPhoto,
} from './chat-api';
import { ContactSheet } from './ContactsScreens';
import {
  canReact,
  copyToClipboard,
  messageActions,
  type MessageAction,
  type MessageRights,
} from './message-actions';
import { Avatar, ConfirmDialog, MenuItem, Popover, useToast } from './ui';
import { sendTyping, useTyping } from '../../lib/realtime';
import {
  EVERYONE,
  insertMention,
  matchMembers,
  mentionQuery,
  splitMentions,
  type Mentionable,
} from './mentions';

const PAGE = 50;

/** The composer answers a message, or changes the text of one of mine. */
type Draft = { kind: 'reply' | 'edit'; message: Message };

/** The words for a message without text: what kind of file it carries. */
function fileLabel(kind: Attachment['kind'] | null | undefined): string {
  return kind === 'IMAGE' ? t.chat.photo : kind === 'VIDEO' ? t.chat.video : t.chat.document;
}

/** Puts a changed message (edited, reacted to) in place of the old one in the loaded pages. */
function replaceMessage(queryClient: ReturnType<typeof useQueryClient>, message: Message) {
  queryClient.setQueryData<InfiniteData<Message[]>>(
    [...conversationKey(message.conversationId), 'messages'],
    (data) =>
      data && {
        ...data,
        pages: data.pages.map((page) => page.map((m) => (m.id === message.id ? message : m))),
      },
  );
}

/** Scrolls to a message, if it is loaded, and marks it for a moment. */
function jumpTo(id: string) {
  const el = document.getElementById(`m-${id}`);
  if (!el) return;
  el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  el.setAttribute('data-hit', 'current');
  window.setTimeout(
    () => el.getAttribute('data-hit') === 'current' && el.removeAttribute('data-hit'),
    1400,
  );
}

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
          <Skeleton />
        )}
      </Frame>
    );
  }
  // Nothing exists yet: the first message creates the chat (CHAT02), then we move to its address.
  return (
    <ChatDesk buildingId={buildingId}>
      <Conversation buildingId={buildingId} draftFor={direct.data.contact} />
    </ChatDesk>
  );
}

/** /buildings/:buildingId/chat/:conversationId */
export function ConversationScreen() {
  const { buildingId = '', conversationId = '' } = useParams();
  return (
    <ChatDesk buildingId={buildingId} conversationId={conversationId}>
      <Conversation key={conversationId} buildingId={buildingId} conversationId={conversationId} />
    </ChatDesk>
  );
}

/** On a computer-sized window the list of conversations stays open to the left of the messages. */
function ChatDesk({
  buildingId,
  conversationId,
  children,
}: {
  buildingId: string;
  conversationId?: string;
  children: ReactNode;
}) {
  if (!useDesktop()) return children;
  return (
    <div className="app-column app-wide flex h-dvh min-h-0 overflow-hidden">
      <div className="flex w-[360px] shrink-0 flex-col overflow-y-auto border-r border-border-strong px-[18px]">
        <ChatList buildingId={buildingId} openId={conversationId ?? null} />
      </div>
      <div className="min-w-0 flex-1">
        <InPane value={true}>{children}</InPane>
      </div>
    </div>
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
 * In the dark theme --chat-backdrop-tint darkens it (styles/tokens.css).
 */
const InPane = createContext(false);

function Frame({
  children,
  embedded: inMeeting = false,
}: {
  children: ReactNode;
  embedded?: boolean;
}) {
  const inPane = useContext(InPane);
  const embedded = inMeeting || inPane;
  return (
    <div
      className={`${embedded ? 'h-full w-full' : 'app-column h-dvh'} relative flex min-h-0 flex-col overflow-hidden bg-bg bg-cover bg-bottom`}
      style={{ backgroundImage: `var(--chat-backdrop-tint), url(${backdrop})` }}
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
  const [removing, setRemoving] = useState<Message | null>(null);
  // The menu of one held (or right-clicked) message, next to its bubble.
  const [held, setHeld] = useState<{ message: Message; rect: DOMRect } | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const back = `/buildings/${buildingId}/community`;
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: conversationKey(conversationId!) });
    queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
  };
  const hide = useMutation({
    mutationFn: (id: string) => hideMessage(id),
    onSuccess: () => {
      setModerate(null);
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteMessage(id),
    onSuccess: () => {
      setRemoving(null);
      refresh();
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

  const pin = useMutation({
    mutationFn: (messageId: string | null) => pinMessage(conversationId!, messageId),
    onSuccess: (data, messageId) => {
      queryClient.setQueryData(conversationKey(conversationId!), data);
      showToast(messageId ? t.chat.pinnedToast : t.chat.unpinnedToast);
    },
  });
  // My one reaction: the same emoji again takes it back, another one replaces it.
  const reaction = useMutation({
    mutationFn: ({ id, emoji }: { id: string; emoji: string | null }) => reactToMessage(id, emoji),
    onSuccess: (message) => replaceMessage(queryClient, message),
    onError: () => showToast(t.chat.reactFailed),
  });
  function react(message: Message, emoji: string) {
    if (reaction.isPending) return;
    const mine = (message.reactions ?? []).find((r) => r.mine)?.emoji;
    reaction.mutate({ id: message.id, emoji: mine === emoji ? null : emoji });
  }
  const rights: MessageRights = {
    canModerate: Boolean(detail.data?.canModerate),
    canPin: Boolean(detail.data?.canPin),
    blocked: Boolean(detail.data?.blocked),
    pinnedId: detail.data?.pinnedMessage?.id ?? null,
  };
  function act(action: MessageAction, message: Message) {
    if (action === 'reply' || action === 'edit') setDraft({ kind: action, message });
    else if (action === 'copy')
      copyToClipboard(message.text).then(
        () => showToast(t.chat.textCopied),
        () => undefined,
      );
    else if (action === 'pin') pin.mutate(message.id);
    else if (action === 'unpin') pin.mutate(null);
    else if (action === 'delete') setRemoving(message);
    else setModerate(message);
  }

  const conversation = detail.data?.conversation;
  const title = conversation?.title ?? draftFor?.fullName ?? '';
  const group = conversation ? conversation.kind !== 'DIRECT' : false;
  const writers = useTyping(conversationId);
  const first = (name: string) => name.split(' ')[0] || name;
  const typing =
    writers.length === 0
      ? undefined
      : writers.length === 1
        ? t.chat.typingOne(group ? writers[0]! : first(writers[0]!))
        : writers.length === 2
          ? t.chat.typingTwo(first(writers[0]!), first(writers[1]!))
          : t.chat.typingMany;
  const subtitle =
    typing ?? (conversation && group ? t.chat.members(conversation.memberCount) : undefined);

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
                {subtitle && (
                  <span
                    aria-live="polite"
                    className={`type-caption block truncate ${typing ? 'text-action' : 'text-text-muted'}`}
                  >
                    {subtitle}
                  </span>
                )}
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
        {!searchOpen && (
          <PinnedBanner pinned={detail.data?.pinnedMessage ?? null} messages={messages} />
        )}
      </header>

      <MessageList
        messages={messages}
        group={group}
        loadingOlder={pages.isFetchingNextPage}
        hasOlder={Boolean(pages.hasNextPage)}
        onOlder={() => pages.fetchNextPage()}
        empty={!conversationId || (pages.isSuccess && messages.length === 0)}
        rights={rights}
        heldId={held?.message.id}
        onHold={conversationId ? (message, rect) => setHeld({ message, rect }) : undefined}
        onReact={conversationId ? react : undefined}
      />
      {held && (
        <MessageMenu
          message={held.message}
          rect={held.rect}
          actions={messageActions(held.message, rights)}
          onReact={
            canReact(held.message, rights) ? (emoji) => react(held.message, emoji) : undefined
          }
          onClose={() => setHeld(null)}
          onAction={(action) => act(action, held.message)}
        />
      )}
      {removing && (
        <ConfirmDialog
          title={t.chat.deleteMessageTitle}
          text={t.chat.deleteMessageText}
          confirm={t.chat.deleteMessage}
          busy={remove.isPending}
          onConfirm={() => {
            if (draft?.message.id === removing.id) setDraft(null);
            remove.mutate(removing.id);
          }}
          onCancel={() => setRemoving(null)}
        />
      )}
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
          draft={draft}
          members={group ? (detail.data?.members ?? []).filter((m) => !m.me) : undefined}
          canTagEveryone={Boolean(detail.data?.canModerate)}
          onDraftDone={() => setDraft(null)}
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

/**
 * The menu of one message: held on a phone, right-clicked or opened with „⋯“ on a computer.
 * It opens under the bubble, on the bubble's own side.
 */
function MessageMenu({
  message,
  rect,
  actions,
  onClose,
  onAction,
  onReact,
}: {
  message: Message;
  rect: DOMRect;
  actions: MessageAction[];
  onClose: () => void;
  onAction: (action: MessageAction) => void;
  /** The row of reactions on top; absent where one may not react. */
  onReact?: (emoji: string) => void;
}) {
  const mine = (message.reactions ?? []).find((r) => r.mine)?.emoji;
  const anchor = useMemo(
    () => ({ x: message.mine ? rect.right : rect.left, y: rect.bottom + 6 }),
    [message.mine, rect],
  );
  const items: Record<MessageAction, { icon: ReactNode; label: string; danger?: boolean }> = {
    reply: { icon: <CornerUpLeft size={18} />, label: t.chat.reply },
    copy: { icon: <Copy size={18} />, label: t.chat.copyText },
    edit: { icon: <Pencil size={18} />, label: t.chat.editMessage },
    pin: { icon: <Pin size={18} />, label: t.chat.pinMessage },
    unpin: { icon: <PinOff size={18} />, label: t.chat.unpinMessage },
    delete: { icon: <Trash2 size={18} />, label: t.chat.deleteMessage, danger: true },
    hide: { icon: <EyeOff size={18} />, label: t.manageCommunity.hideMessage, danger: true },
  };
  return (
    <Popover
      anchor={anchor}
      onClose={onClose}
      label={t.chat.messageActions}
      align={message.mine ? 'end' : 'start'}
    >
      {onReact && (
        <div
          role="group"
          aria-label={t.chat.react}
          className="mb-1 flex items-center justify-between gap-0.5 border-b border-border px-1.5 pb-1.5"
        >
          {REACTIONS.map((emoji) => (
            <button
              key={emoji}
              type="button"
              aria-label={t.chat.reactWith(emoji)}
              aria-pressed={mine === emoji}
              onClick={() => {
                onClose();
                onReact(emoji);
              }}
              className={`flex size-10 items-center justify-center rounded-pill text-[22px] leading-none transition-transform hover:scale-110 focus-visible:scale-110 ${mine === emoji ? 'bg-action-soft' : ''}`}
            >
              {emoji}
            </button>
          ))}
        </div>
      )}
      {actions.map((action) => (
        <MenuItem
          key={action}
          icon={items[action].icon}
          danger={items[action].danger}
          onClick={() => {
            onClose();
            onAction(action);
          }}
        >
          {items[action].label}
        </MenuItem>
      ))}
    </Popover>
  );
}

/**
 * Holding a finger on something for half a second (a small move is fine, scrolling cancels it),
 * or right-clicking it. Calls `onHold` once, with the element's place on the screen.
 */
function useHold(onHold: ((rect: DOMRect) => void) | undefined) {
  const timer = useRef<number | undefined>(undefined);
  const start = useRef<{ x: number; y: number } | null>(null);
  const fired = useRef(false);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  if (!onHold) return {};
  const cancel = () => {
    window.clearTimeout(timer.current);
    start.current = null;
  };
  return {
    onPointerDown: (event: React.PointerEvent<HTMLElement>) => {
      fired.current = false;
      if (event.button !== 0) return; // the right button opens the menu through contextmenu
      const element = event.currentTarget;
      start.current = { x: event.clientX, y: event.clientY };
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => {
        fired.current = true;
        start.current = null;
        navigator.vibrate?.(12);
        onHold(element.getBoundingClientRect());
      }, 500);
    },
    onPointerMove: (event: React.PointerEvent<HTMLElement>) => {
      const from = start.current;
      if (from && Math.hypot(event.clientX - from.x, event.clientY - from.y) > 10) cancel();
    },
    onPointerUp: cancel,
    onPointerCancel: cancel,
    onPointerLeave: cancel,
    onContextMenu: (event: React.MouseEvent<HTMLElement>) => {
      // A right-click, or the phone's own long-press menu (which would select the text instead).
      event.preventDefault();
      cancel();
      onHold(event.currentTarget.getBoundingClientRect());
    },
    // The tap that ends a hold must not also open the photo or the document under the finger.
    onClickCapture: (event: React.MouseEvent<HTMLElement>) => {
      if (fired.current) {
        event.preventDefault();
        event.stopPropagation();
        fired.current = false;
      }
    },
  };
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
  rights,
  heldId,
  onHold,
  onReact,
}: {
  messages: Message[];
  group: boolean;
  loadingOlder: boolean;
  hasOlder: boolean;
  onOlder: () => void;
  empty: boolean;
  rights: MessageRights;
  heldId?: string;
  onHold?: (message: Message, rect: DOMRect) => void;
  onReact?: (message: Message, emoji: string) => void;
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
                held={message.id === heldId}
                onHold={
                  onHold && messageActions(message, rights).length
                    ? (rect) => onHold(message, rect)
                    : undefined
                }
                onReact={
                  onReact && canReact(message, rights)
                    ? (emoji) => onReact(message, emoji)
                    : undefined
                }
              />
            </Fragment>
          );
        })}
        <div ref={end} />
      </div>
    </div>
  );
}

/**
 * Under the header: the message pinned in this chat, or else the newest announcement of the
 * management (tap: jump to it; ✕ closes it until something else is pinned).
 */
function PinnedBanner({ pinned, messages }: { pinned: Message | null; messages: Message[] }) {
  const [closed, setClosed] = useState<string | null>(null);
  const shown =
    pinned ?? [...messages].reverse().find((m) => m.kind === 'ANNOUNCEMENT' && !m.hidden);
  if (!shown || closed === shown.id) return null;
  return (
    <div className="mt-2 flex items-center gap-2.5 rounded-[16px] bg-surface/95 px-3 py-2 shadow-sm">
      <span className="flex size-8 shrink-0 items-center justify-center rounded-[10px] bg-action-soft text-action">
        <Pin size={16} aria-hidden="true" />
      </span>
      <button type="button" onClick={() => jumpTo(shown.id)} className="min-w-0 flex-1 text-left">
        <span className="type-micro block font-semibold text-action">
          {pinned ? t.chat.pinnedMessage : t.chat.pinnedAnnouncement}
          {pinned && ` · ${pinned.senderName}`}
        </span>
        <span className="block truncate text-[13px] text-text">
          {shown.text || fileLabel(shown.attachment?.kind)}
        </span>
      </button>
      <button
        type="button"
        onClick={() => setClosed(shown.id)}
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
  held,
  onHold,
  onReact,
}: {
  message: Message;
  group: boolean;
  showName: boolean;
  /** Its menu is open: the bubble stands out a little. */
  held: boolean;
  /** Opens the message's menu; absent when there is nothing to offer. */
  onHold?: (rect: DOMRect) => void;
  /** Tapping a reaction under the bubble adds mine or takes it back; absent where one may not. */
  onReact?: (emoji: string) => void;
}) {
  const hold = useHold(onHold);
  const bubble = useRef<HTMLDivElement>(null);
  // Two quick taps on a phone: 👍 (like the reaction menu, but faster). Never takes a reaction back.
  const lastTap = useRef(0);
  const doubleTap = (event: React.MouseEvent<HTMLElement>) => {
    if (!onReact || !window.matchMedia('(pointer: coarse)').matches) return;
    if ((event.target as HTMLElement).closest('button, a, video')) return;
    const now = Date.now();
    if (now - lastTap.current > 350) {
      lastTap.current = now;
      return;
    }
    lastTap.current = 0;
    if ((message.reactions ?? []).find((r) => r.mine)?.emoji !== '👍') onReact('👍');
  };
  // On a phone the finger must not start selecting text or open the browser's own menu.
  const holdable = onHold
    ? 'pointer-coarse:select-none [-webkit-touch-callout:none] cursor-default'
    : '';
  const ring = held ? 'ring-2 ring-action/40' : '';
  // On a computer a small „⋯“ appears beside the bubble under the mouse (or with Tab).
  const more = onHold && (
    <button
      type="button"
      aria-label={t.chat.messageMore}
      aria-haspopup="menu"
      onClick={() => bubble.current && onHold(bubble.current.getBoundingClientRect())}
      className={`hidden size-7 shrink-0 items-center justify-center self-center rounded-pill bg-surface/90 text-text-muted shadow-sm group-focus-within:opacity-100 group-hover:opacity-100 hover:text-action focus-visible:opacity-100 pointer-fine:flex ${held ? 'opacity-100' : 'opacity-0'}`}
    >
      <MoreVertical size={16} aria-hidden="true" />
    </button>
  );
  const time = new Date(message.createdAt).toLocaleTimeString(locale, {
    hour: '2-digit',
    minute: '2-digit',
  });
  if (message.kind === 'ANNOUNCEMENT') {
    if (message.hidden) return <HiddenNote message={message} />;
    return (
      <div className="group my-2.5 flex items-center justify-center gap-1.5">
        <div
          id={`m-${message.id}`}
          ref={bubble}
          {...hold}
          onClick={doubleTap}
          className={`max-w-[88%] touch-manipulation rounded-[14px] border border-action/15 bg-surface/95 px-3 py-2 text-center shadow-sm data-[hit=current]:ring-2 data-[hit=current]:ring-action ${holdable} ${ring}`}
        >
          <p className="type-micro flex items-center justify-center gap-1 font-semibold text-action">
            <Megaphone size={12} aria-hidden="true" />
            {t.chat.announcement} · {message.senderName} · {time}
            {message.edited && ` · ${t.chat.edited}`}
          </p>
          <p className="mt-0.5 text-[14px] leading-[19px] whitespace-pre-wrap text-text">
            <MessageText
              text={message.text}
              mentions={message.mentions ?? []}
              everyone={message.mentionsAll}
              mine={false}
            />
          </p>
          <Reactions reactions={message.reactions ?? []} mine={false} onReact={onReact} />
        </div>
        {more}
      </div>
    );
  }
  const mine = message.mine;
  if (message.hidden) return <HiddenNote message={message} />;
  return (
    <div className={`group flex gap-2 ${mine ? 'justify-end' : ''} ${showName ? 'mt-3' : 'mt-1'}`}>
      {!mine && group && (
        <span className="w-8 shrink-0">
          {showName && <Avatar name={message.senderName} size={32} />}
        </span>
      )}
      {mine && more}
      <div className={`flex max-w-[78%] flex-col ${mine ? 'items-end' : 'items-start'}`}>
        {!mine && group && showName && (
          <span className="type-micro mb-1 text-action">{message.senderName}</span>
        )}
        <div
          id={`m-${message.id}`}
          ref={bubble}
          {...hold}
          onClick={doubleTap}
          data-mentions-me={message.mentionsMe || undefined}
          className={`relative touch-manipulation rounded-[16px] px-3 pt-1.5 pb-1.5 transition-shadow data-[hit=current]:ring-2 data-[hit=current]:ring-warning data-[hit=yes]:ring-1 data-[hit=yes]:ring-warning/60 ${holdable} ${ring || (message.mentionsMe ? 'ring-1 ring-action/45' : '')} ${
            mine
              ? 'rounded-br-[6px] bg-action text-action-text'
              : 'rounded-bl-[6px] bg-surface text-text'
          }`}
        >
          {message.replyTo && <QuoteView quote={message.replyTo} mine={mine} />}
          {message.attachment && <AttachmentView attachment={message.attachment} mine={mine} />}
          {message.text ? (
            <p className="text-[15px] leading-[20px] break-words whitespace-pre-wrap">
              <MessageText
                text={message.text}
                mentions={message.mentions ?? []}
                everyone={message.mentionsAll}
                mine={mine}
              />
              {/* Room for the time on the last line; the time itself is placed over it. */}
              <span
                className={`inline-block ${message.edited ? 'w-[104px]' : 'w-11'}`}
                aria-hidden="true"
              />
            </p>
          ) : (
            <span className="block h-3" aria-hidden="true" />
          )}
          <span
            className={`absolute right-2.5 bottom-1 text-[11px] leading-none ${mine ? 'text-action-text/75' : 'text-text-muted'}`}
          >
            {message.edited && `${t.chat.edited} `}
            {time}
          </span>
        </div>
        <Reactions reactions={message.reactions ?? []} mine={mine} onReact={onReact} />
      </div>
      {!mine && more}
    </div>
  );
}

/** A message's text with the tagged neighbours („@Мария Иванова“) marked. */
function MessageText({
  text,
  mentions,
  everyone = false,
  mine,
}: {
  text: string;
  mentions: Mention[];
  /** „@всички“ from the management counts as a tag too. */
  everyone?: boolean;
  mine: boolean;
}) {
  const pieces = useMemo(
    () => splitMentions(text, [...mentions.map((m) => m.name), ...(everyone ? [EVERYONE] : [])]),
    [text, mentions, everyone],
  );
  return pieces.map((piece, i) =>
    piece.mention ? (
      <span
        key={i}
        data-mention={piece.mention}
        className={`rounded-[5px] px-0.5 font-semibold ${mine ? 'bg-action-text/20' : 'bg-action-soft text-action'}`}
      >
        {piece.text}
      </span>
    ) : (
      <Fragment key={i}>{piece.text}</Fragment>
    ),
  );
}

/**
 * The reactions under a bubble: each emoji with how many chose it; mine stands out. Tapping one adds
 * mine or takes it back. Holding one (a right-click on a computer) lists who reacted with what.
 */
function Reactions({
  reactions,
  mine,
  onReact,
}: {
  reactions: Reaction[];
  mine: boolean;
  onReact?: (emoji: string) => void;
}) {
  const [who, setWho] = useState<DOMRect | null>(null);
  const anchor = useMemo(
    () => who && { x: mine ? who.right : who.left, y: who.bottom + 6 },
    [who, mine],
  );
  if (!reactions.length) return null;
  return (
    <div
      className={`relative z-[1] -mt-1 flex flex-wrap gap-1 ${mine ? 'justify-end pr-1' : 'pl-1'}`}
    >
      {reactions.map((r) => (
        <ReactionPill key={r.emoji} reaction={r} onReact={onReact} onWho={setWho} />
      ))}
      {anchor && (
        <Popover
          anchor={anchor}
          onClose={() => setWho(null)}
          label={t.chat.whoReacted}
          align={mine ? 'end' : 'start'}
        >
          <p className="type-caption-strong px-4 pt-1.5 pb-1 text-text-muted">
            {t.chat.whoReacted}
          </p>
          <ul className="max-h-[50vh] overflow-y-auto pb-1">
            {reactions.flatMap((r) =>
              r.names.map((name, i) => (
                <li
                  key={`${r.emoji}-${i}`}
                  className="flex min-h-10 items-center gap-3 px-4 text-[15px] text-text"
                >
                  <span aria-hidden="true">
                    <Avatar name={name} size={28} />
                  </span>
                  <span className="min-w-0 flex-1 truncate">{name}</span>
                  <span className="text-[18px]">{r.emoji}</span>
                </li>
              )),
            )}
          </ul>
        </Popover>
      )}
    </div>
  );
}

function ReactionPill({
  reaction: r,
  onReact,
  onWho,
}: {
  reaction: Reaction;
  onReact?: (emoji: string) => void;
  onWho: (rect: DOMRect) => void;
}) {
  const hold = useHold(onWho);
  const who = t.chat.reactionBy(r.emoji, r.names.join(', '));
  const look = `flex h-6 items-center gap-1 rounded-pill border px-1.5 text-[13px] leading-none shadow-sm select-none [-webkit-touch-callout:none] ${
    r.mine ? 'border-action/50 bg-action-soft text-action' : 'border-border bg-surface text-text'
  }`;
  const body = (
    <>
      <span aria-hidden="true">{r.emoji}</span>
      {r.count > 1 && <span className="type-micro font-semibold">{r.count}</span>}
    </>
  );
  return onReact ? (
    <button
      type="button"
      title={who}
      aria-label={t.chat.reactionToggle(r.emoji, r.count, r.mine)}
      aria-pressed={r.mine}
      {...hold}
      onClick={() => onReact(r.emoji)}
      className={look}
    >
      {body}
    </button>
  ) : (
    <span title={who} aria-label={who} {...hold} className={look}>
      {body}
    </span>
  );
}

/** The answered message, small, above the answer (tap: jump to it). */
function QuoteView({ quote, mine }: { quote: Quote; mine: boolean }) {
  return (
    <button
      type="button"
      onClick={() => jumpTo(quote.id)}
      aria-label={t.chat.showOriginal}
      className={`mb-1 block w-full min-w-[140px] rounded-[10px] border-l-[3px] px-2 py-1 text-left ${
        mine ? 'border-action-text/70 bg-action-text/15' : 'border-action bg-action-soft'
      }`}
    >
      <span
        className={`type-micro block truncate font-semibold ${mine ? 'text-action-text' : 'text-action'}`}
      >
        {quote.senderName}
      </span>
      <span
        className={`line-clamp-2 text-[13px] leading-[17px] ${mine ? 'text-action-text/85' : 'text-text-muted'} ${quote.hidden ? 'italic' : ''}`}
      >
        {quote.hidden ? t.chat.goneQuote : quote.text || fileLabel(quote.attachmentKind)}
      </span>
    </button>
  );
}

/** A message the management hid, or its author deleted: only a quiet note stays in its place. */
function HiddenNote({ message }: { message: Message }) {
  return (
    <p id={`m-${message.id}`} className="type-caption my-2 text-center text-text-muted italic">
      {message.deleted ? t.chat.deletedMessage : t.manageCommunity.hiddenMessage}
    </p>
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
  draft,
  members,
  canTagEveryone = false,
  onDraftDone,
  onCreated,
}: {
  buildingId: string;
  conversationId?: string;
  draftUserId?: string;
  /** Answering a message, or editing one of mine; null for a plain new message. */
  draft: Draft | null;
  /** Who can be tagged with „@“ (a group or the building chat, without me); none in a direct chat. */
  members?: Mentionable[];
  /** The management of the building chat may also tag „@всички“. */
  canTagEveryone?: boolean;
  onDraftDone: () => void;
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
  const editing = draft?.kind === 'edit' ? draft.message : null;
  // What was being written before an edit started comes back after it.
  const kept = useRef('');
  // „@“ and the start of a name: neighbours to choose from, over the field.
  const [caret, setCaret] = useState(0);
  const [highlight, setHighlight] = useState(0);
  const [mentionClosed, setMentionClosed] = useState<number | null>(null);
  const tag = members?.length ? mentionQuery(text, caret) : null;
  const suggestions: Mentionable[] =
    tag && tag.start !== mentionClosed
      ? [
          ...(canTagEveryone && EVERYONE.startsWith(tag.query.toLocaleLowerCase('bg'))
            ? [{ userId: EVERYONE, fullName: EVERYONE }]
            : []),
          ...matchMembers(members!, tag.query),
        ]
      : [];
  const moveCaret = useRef<number | null>(null);
  useEffect(() => setHighlight(0), [tag?.start, tag?.query]);
  useLayoutEffect(() => {
    const at = moveCaret.current;
    if (at === null || !field.current) return;
    moveCaret.current = null;
    field.current.setSelectionRange(at, at);
    setCaret(at);
  }, [text]);
  function choose(member: Mentionable) {
    if (!tag) return;
    const next = insertMention(text, tag.start, caret, member.fullName);
    moveCaret.current = next.caret;
    setText(next.text);
    field.current?.focus();
  }
  const trackCaret = (event: { currentTarget: HTMLTextAreaElement }) =>
    setCaret(event.currentTarget.selectionStart ?? 0);

  // Editing puts the old text in the field; answering only moves the cursor there.
  const draftId = draft ? `${draft.kind}:${draft.message.id}` : null;
  useEffect(() => {
    if (!draft) return;
    if (draft.kind === 'edit') {
      setText((current) => {
        kept.current = current;
        return draft.message.text;
      });
      setSheet(false);
    }
    field.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when another draft starts
  }, [draftId]);
  function cancelDraft() {
    if (editing) setText(kept.current);
    kept.current = '';
    onDraftDone();
  }

  const save = useMutation({
    mutationFn: () => editMessage(editing!.id, text),
    onSuccess: (message) => {
      replaceMessage(queryClient, message);
      queryClient.invalidateQueries({ queryKey: conversationKey(message.conversationId) });
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
      setText(kept.current);
      kept.current = '';
      onDraftDone();
    },
  });

  const upload = useMutation({
    mutationFn: (file: File) => uploadAttachment(buildingId, file),
    onSuccess: setAttachment,
  });
  const send = useMutation({
    mutationFn: async () => {
      const body = {
        clientId,
        text,
        attachmentId: attachment?.id ?? null,
        replyToId: draft?.kind === 'reply' ? draft.message.id : null,
      };
      if (conversationId)
        return { conversationId, message: await sendMessage(conversationId, body) };
      return sendDirect(buildingId, draftUserId!, body);
    },
    onSuccess: async (result) => {
      setText('');
      setAttachment(null);
      setClientId(newClientId());
      if (draft) onDraftDone();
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

  const ready = editing
    ? text.trim() !== '' && text.trim() !== editing.text
    : (text.trim() !== '' || attachment !== null) && !upload.isPending;
  const busy = send.isPending || save.isPending;
  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!ready || busy) return;
    if (editing) save.mutate();
    else send.mutate();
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
      {draft && (
        <div className="mb-2 flex items-center gap-2.5 rounded-lg bg-surface p-2.5">
          <span className="text-action" aria-hidden="true">
            {editing ? <Pencil size={18} /> : <CornerUpLeft size={18} />}
          </span>
          <span className="min-w-0 flex-1 border-l-[3px] border-action pl-2">
            <span className="type-micro block font-semibold text-action">
              {editing ? t.chat.editing : t.chat.replyingTo(draft.message.senderName)}
            </span>
            <span className="type-caption block truncate text-text-muted">
              {draft.message.text || fileLabel(draft.message.attachment?.kind)}
            </span>
          </span>
          <button
            type="button"
            aria-label={editing ? t.chat.cancelEdit : t.chat.cancelReply}
            onClick={cancelDraft}
            className="p-1 text-text-muted"
          >
            <X size={18} />
          </button>
        </div>
      )}
      {(upload.isError || send.isError || save.isError) && (
        <div className="mb-2">
          <FormMessage kind="error">
            {upload.isError
              ? fieldErrorMessage(upload.error)
              : save.isError
                ? errorMessage(save.error)
                : t.chat.sendFailed}
          </FormMessage>
        </div>
      )}
      {suggestions.length > 0 && (
        <ul
          role="listbox"
          id="mention-suggestions"
          aria-label={t.chat.mentionSuggestions}
          className="mb-2 max-h-[232px] overflow-y-auto rounded-[16px] bg-surface py-1 shadow-speed-dial"
        >
          {suggestions.map((member, i) => (
            <li key={member.userId} role="option" aria-selected={i === highlight}>
              <button
                type="button"
                tabIndex={-1}
                // Keep the keyboard open: the field must not lose focus on a tap.
                onPointerDown={(event) => event.preventDefault()}
                onClick={() => choose(member)}
                className={`flex min-h-11 w-full items-center gap-3 px-3 text-left ${i === highlight ? 'bg-action-soft' : ''}`}
              >
                <span aria-hidden="true">
                  <Avatar name={member.fullName} group={member.userId === EVERYONE} size={28} />
                </span>
                <span className="type-body min-w-0 flex-1 truncate text-[15px] text-text">
                  {member.userId === EVERYONE ? `@${EVERYONE}` : member.fullName}
                </span>
                {member.userId === EVERYONE && (
                  <span className="type-caption shrink-0 text-text-muted">
                    {t.chat.mentionEveryone}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={submit} className="flex items-end gap-2">
        <button
          type="button"
          aria-label={sheet ? t.chat.closeAttach : t.chat.attach}
          aria-expanded={sheet}
          disabled={Boolean(editing)}
          onClick={() => setSheet((open) => !open)}
          className={`flex size-11 shrink-0 items-center justify-center rounded-[15px] ${sheet ? 'bg-surface' : 'bg-action-soft'} text-action disabled:opacity-40`}
        >
          {sheet ? <X size={22} /> : <Plus size={22} />}
        </button>
        <textarea
          ref={field}
          rows={1}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            trackCaret(event);
            if (conversationId && !editing && event.target.value.trim()) sendTyping(conversationId);
          }}
          onSelect={trackCaret}
          onClick={trackCaret}
          role={members?.length ? 'combobox' : undefined}
          aria-expanded={members?.length ? suggestions.length > 0 : undefined}
          aria-controls={suggestions.length ? 'mention-suggestions' : undefined}
          aria-autocomplete={members?.length ? 'list' : undefined}
          onKeyDown={(event) => {
            if (suggestions.length) {
              if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                const step = event.key === 'ArrowDown' ? 1 : -1;
                setHighlight((i) => (i + step + suggestions.length) % suggestions.length);
                return;
              }
              if (event.key === 'Enter' || event.key === 'Tab') {
                event.preventDefault();
                choose(suggestions[highlight] ?? suggestions[0]!);
                return;
              }
              if (event.key === 'Escape') {
                event.preventDefault();
                setMentionClosed(tag!.start);
                return;
              }
            }
            if (event.key === 'Escape' && draft) {
              event.preventDefault();
              cancelDraft();
              return;
            }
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
          aria-label={editing ? t.chat.saveEdit : t.chat.send}
          disabled={!ready || busy}
          className="flex size-11 shrink-0 items-center justify-center rounded-[15px] bg-action text-action-text disabled:bg-border disabled:text-text-muted"
        >
          {editing ? <Check size={20} /> : <SendHorizontal size={20} />}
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
      <div className="pointer-events-none relative ml-auto h-full max-w-(--app-max-width) sm:mx-auto lg:mr-0">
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
          style={{ backgroundImage: `var(--chat-backdrop-tint), url(${backdrop})` }}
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
                  className="relative rounded-full bg-surface p-1.5 shadow-[0_0_0_6px_color-mix(in_srgb,var(--color-surface)_50%,transparent)]"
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
              <span className="rounded-full bg-surface p-1.5 shadow-[0_0_0_6px_color-mix(in_srgb,var(--color-surface)_50%,transparent)]">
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
