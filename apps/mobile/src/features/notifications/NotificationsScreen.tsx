import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BellRing,
  Bell,
  Building2,
  CalendarDays,
  CalendarX,
  CheckCircle2,
  FileText,
  Home,
  ListChecks,
  LucideIcon,
  Megaphone,
  MessageCircle,
  UserPlus,
  Wallet,
  Wrench,
  BookUser,
  Calculator,
  FileCheck,
  FilePlus2,
  Handshake,
  ShieldCheck,
  Users,
  AtSign,
  SmilePlus,
  Video,
  Vote,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { RoundButton } from '../../components/RoundButton';
import { Skeleton } from '../../components/Skeleton';
import { errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { receiptNumber } from '../finance/cash-api';
import { euro, monthYear } from '../finance/finance-api';
import { BackButton } from '../home/HelpScreen';
import {
  AppNotification,
  fetchNotifications,
  markAllRead,
  markRead,
  NotificationKind,
  notificationsKey,
} from './notifications-api';
import { PushInvite } from './push-ui';

/**
 * "Известия" (Figma 740:1715, empty 722:6523): what happened in my buildings, newest first,
 * split into today and earlier. Tapping one marks it read and opens the place it is about.
 * Every notification here is also sent as push to the devices where it is on (push-ui.tsx);
 * the card at the top offers to switch it on for this device.
 */
export function NotificationsScreen() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: notificationsKey, queryFn: fetchNotifications });
  const readAll = useMutation({
    mutationFn: markAllRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: notificationsKey }),
  });
  const items = list.data?.items ?? [];
  const today = items.filter((n) => isToday(n.createdAt));
  const earlier = items.filter((n) => !isToday(n.createdAt));
  const severalBuildings = new Set(items.map((n) => n.buildingId)).size > 1;

  return (
    <AppLayout
      leading={
        <BackButton
          onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/home'))}
        />
      }
      title={t.notifications.title}
      trailing={
        list.data && list.data.unread > 0 ? (
          <button
            type="button"
            disabled={readAll.isPending}
            onClick={() => readAll.mutate()}
            className="type-body-strong text-action disabled:opacity-60"
          >
            {t.notifications.markAll}
          </button>
        ) : undefined
      }
    >
      <PushInvite />
      {list.isPending && <Skeleton />}
      {list.isError && <FormMessage kind="error">{errorMessage(list.error)}</FormMessage>}
      {list.data && items.length === 0 && (
        <div className="mt-6 flex flex-col items-center text-center">
          <span className="flex size-[72px] items-center justify-center rounded-pill bg-action-soft text-action">
            <Bell size={28} strokeWidth={1.6} aria-hidden="true" />
          </span>
          <h2 className="type-title-3 mt-4 text-text">{t.notifications.emptyTitle}</h2>
          <p className="type-body mt-2 max-w-[280px] text-text-muted">
            {t.notifications.emptyText}
          </p>
          <Link to="/profile/notifications" className="type-body-strong mt-5 text-action">
            {t.notifications.settings}
          </Link>
        </div>
      )}
      {today.length > 0 && (
        <Group title={t.notifications.today} items={today} showBuilding={severalBuildings} />
      )}
      {earlier.length > 0 && (
        <Group title={t.notifications.earlier} items={earlier} showBuilding={severalBuildings} />
      )}
    </AppLayout>
  );
}

function Group({
  title,
  items,
  showBuilding,
}: {
  title: string;
  items: AppNotification[];
  showBuilding: boolean;
}) {
  return (
    <section className="mb-5">
      <h2 className="type-caption-strong mb-2 px-1 text-text-muted">{title}</h2>
      <ul className="divide-y divide-border rounded-xl bg-surface px-4">
        {items.map((item) => (
          <Row key={item.id} item={item} showBuilding={showBuilding} />
        ))}
      </ul>
    </section>
  );
}

const ICONS: Record<NotificationKind, LucideIcon> = {
  CHAT_MESSAGE: MessageCircle,
  POLL: ListChecks,
  POLL_DEADLINE: ListChecks,
  ISSUE_CREATED: Wrench,
  FEE_CHARGED: Wallet,
  MEETING: CalendarDays,
  MEETING_CANCELLED: CalendarX,
  PROTOCOL: FileText,
  ISSUE_STATUS: Wrench,
  WITHDRAWAL_DECIDED: Wrench,
  JOIN_REQUEST: UserPlus,
  JOIN_DECIDED: Home,
  ANNOUNCEMENT: Megaphone,
  CASH_RECEIPT: Wallet,
  PAYMENT: CheckCircle2,
  BUILDING_DELETED: Building2,
  HOUSE_BOOK_DUE: BookUser,
  FEE_REMINDER: BellRing,
  ISSUE_NOTE: Wrench,
  ISSUE_CONFIRMED: Wrench,
  WITHDRAWAL_REQUESTED: Wrench,
  POLL_CLOSED: Vote,
  MEETING_SOON: CalendarDays,
  MEETING_STARTED: Video,
  EXPENSE_ADDED: Wallet,
  EXPENSE_DISPUTED: Wallet,
  EXPENSE_DECIDED: FileCheck,
  CASH_CHECK: Calculator,
  CONTROLLER_APPOINTED: ShieldCheck,
  FEE_RULES_CHANGED: Wallet,
  DOCUMENT_ADDED: FilePlus2,
  OFFER_TOPIC: Handshake,
  OFFER_ADDED: Handshake,
  OFFER_CHOSEN: Handshake,
  CHAT_GROUP_ADDED: Users,
  CHAT_MENTION: AtSign,
  CHAT_REACTION: SmilePlus,
};

function Row({ item, showBuilding }: { item: AppNotification; showBuilding: boolean }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const Icon = ICONS[item.kind] ?? Bell;
  const { title, detail } = describe(item);
  const meta = [when(item.createdAt), t.notifications.sections[item.kind]];
  if (showBuilding) meta.push(item.buildingName);
  const success = item.kind === 'PAYMENT';

  async function open() {
    if (!item.read) {
      await markRead(item.id).catch(() => undefined);
      queryClient.invalidateQueries({ queryKey: notificationsKey });
    }
    navigate(target(item));
  }

  return (
    <li>
      <button
        type="button"
        onClick={open}
        className="flex w-full items-start gap-3.5 py-3.5 text-left"
      >
        <span
          className={`flex size-10 shrink-0 items-center justify-center rounded-lg ${
            success ? 'bg-success-bg text-success' : 'bg-action-soft text-action'
          }`}
          aria-hidden="true"
        >
          <Icon size={20} strokeWidth={1.7} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="type-body-strong block text-text">{title}</span>
          {detail && <span className="type-caption block text-text">{detail}</span>}
          <span className="type-micro mt-0.5 block text-text-muted">{meta.join(' · ')}</span>
        </span>
        {!item.read && (
          <span className="mt-1.5 size-2.5 shrink-0 rounded-pill bg-action">
            <span className="sr-only">{t.notifications.unread}</span>
          </span>
        )}
      </button>
    </li>
  );
}

/** The sentence for each kind, from the data the server stored. */
function describe(item: AppNotification): { title: string; detail: string | null } {
  const p = item.params;
  const text = (key: string) => String(p[key] ?? '');
  const n = t.notifications;
  switch (item.kind) {
    case 'CHAT_MESSAGE':
      return { title: n.chatMessage(text('author')), detail: text('text') || n.chatAttachment };
    case 'CHAT_MENTION':
      return { title: n.chatMention(text('author')), detail: text('text') };
    case 'CHAT_REACTION':
      return {
        title: n.chatReaction(text('author'), text('emoji')),
        detail: text('text') || n.chatAttachment,
      };
    case 'ISSUE_NOTE':
      return { title: n.issueNote(text('title')), detail: text('note') };
    case 'ISSUE_CONFIRMED':
      return { title: n.issueConfirmed(text('by')), detail: text('title') };
    case 'WITHDRAWAL_REQUESTED':
      return { title: n.withdrawalRequested, detail: `${text('title')} · ${text('author')}` };
    case 'POLL_CLOSED':
      return { title: n.pollClosed(text('question')), detail: n.pollResults };
    case 'MEETING_SOON':
      return {
        title: n.meetingSoon(kindName(text('kind'))),
        detail: `${dateTimeOf(text('startsAt'))} · ${text('place') || (p.online ? n.online : '')}`,
      };
    case 'MEETING_STARTED':
      return { title: n.meetingStarted(kindName(text('kind'))), detail: n.meetingJoin };
    case 'EXPENSE_ADDED':
      return { title: n.expenseAdded(text('supplier')), detail: euro(Number(p.amountCents)) };
    case 'EXPENSE_DISPUTED':
      return {
        title: n.expenseDisputed(text('supplier')),
        detail: `${text('author')}: ${text('text')}`,
      };
    case 'EXPENSE_DECIDED':
      return {
        title: p.approved ? n.expenseApproved : n.expenseRejected,
        detail: `${text('supplier')} · ${euro(Number(p.amountCents))}`,
      };
    case 'CASH_CHECK':
      return {
        title: n.cashCheck,
        detail: (text('result') === 'OK' ? n.cashCheckOk : n.cashCheckViolation)(text('by')),
      };
    case 'CONTROLLER_APPOINTED':
      return { title: n.controllerAppointed, detail: n.by(text('by')) };
    case 'FEE_RULES_CHANGED':
      return { title: n.feeRulesChanged, detail: n.fromMonth(monthYear(text('starts'))) };
    case 'DOCUMENT_ADDED':
      return { title: n.documentAdded(text('title')), detail: null };
    case 'OFFER_TOPIC':
      return { title: n.offerTopic(text('title')), detail: null };
    case 'OFFER_ADDED':
    case 'OFFER_CHOSEN':
      return {
        title: (item.kind === 'OFFER_ADDED' ? n.offerAdded : n.offerChosen)(text('title')),
        detail: `${text('company')} · ${euro(Number(p.amountCents))}`,
      };
    case 'CHAT_GROUP_ADDED':
      return { title: n.groupAdded(text('author')), detail: text('name') };
    case 'ISSUE_CREATED':
      return { title: n.issueCreated(text('title')), detail: text('author') };
    case 'FEE_CHARGED':
      return {
        title: n.feeCharged,
        detail: `${euro(Number(p.amountCents))} · ${monthYear(text('period'))}`,
      };
    case 'POLL_DEADLINE':
      return {
        title: n.pollDeadlineTitle(text('question')),
        detail: n.pollDeadline(dateOf(text('closesAt'))),
      };
    case 'POLL':
      return { title: n.poll(text('question')), detail: n.pollDeadline(dateOf(text('closesAt'))) };
    case 'MEETING':
      return {
        title: n.meeting(kindName(text('kind'))),
        detail: `${dateTimeOf(text('startsAt'))} · ${text('place')}`,
      };
    case 'MEETING_CANCELLED':
      return {
        title: n.meetingCancelled(kindName(text('kind'))),
        detail: dateTimeOf(text('startsAt')),
      };
    case 'PROTOCOL':
      return {
        title: n.protocol,
        detail: n.protocolDetail(kindName(text('kind')), dateOf(text('startsAt'))),
      };
    case 'ISSUE_STATUS':
      return {
        title: text('status') === 'RESOLVED' ? n.issueResolved : n.issueInProgress,
        detail: text('title'),
      };
    case 'WITHDRAWAL_DECIDED':
      return {
        title: p.approved ? n.withdrawalApproved : n.withdrawalRejected,
        detail: text('title'),
      };
    case 'JOIN_REQUEST':
      return {
        title: n.joinRequest,
        detail: n.joinRequestDetail(
          text('name'),
          text('unit'),
          text('entrance'),
          text('role') === 'OWNER',
        ),
      };
    case 'JOIN_DECIDED':
      return {
        title: p.approved ? n.joinApproved : n.joinRejected,
        detail: n.joinDetail(text('unit'), text('entrance')),
      };
    case 'ANNOUNCEMENT':
      return { title: n.announcement, detail: text('text') };
    case 'CASH_RECEIPT':
      return {
        title: n.cashReceipt,
        detail: `${n.cashReceiptDetail(euro(Number(p.amountCents)), receiptNumber(Number(p.number)))} · ${n.cashReceiptBy(text('receivedBy'))}`,
      };
    case 'PAYMENT':
      return { title: n.payment, detail: euro(Number(p.amountCents)) };
    case 'BUILDING_DELETED':
      return {
        title: n.buildingDeleted(text('buildingName')),
        detail: n.buildingDeletedBy(text('by')),
      };
    case 'HOUSE_BOOK_DUE':
      return {
        title: n.houseBookDue,
        detail: n.houseBookDueDetail(
          text('unit'),
          text('entrance'),
          new Date(text('due')).toLocaleDateString(locale),
        ),
      };
    case 'FEE_REMINDER':
      return {
        title: n.feeReminder,
        detail: p.automatic
          ? n.feeReminderAuto(text('unitLabel'), euro(Number(p.dueCents)))
          : n.feeReminderDetail(text('unitLabel'), euro(Number(p.dueCents)), text('managerName')),
      };
    default:
      return { title: t.notifications.title, detail: null };
  }
}

/** Where tapping a notification leads. */
function target(item: AppNotification): string {
  const building = `/buildings/${item.buildingId}`;
  switch (item.kind) {
    case 'CHAT_MESSAGE':
    case 'CHAT_GROUP_ADDED':
    case 'CHAT_MENTION':
    case 'CHAT_REACTION':
      return `${building}/chat/${String(item.params.conversationId)}`;
    case 'ISSUE_NOTE':
    case 'ISSUE_CONFIRMED':
      return `${building}/community?tab=signals`;
    case 'WITHDRAWAL_REQUESTED':
      return `${building}/community/withdrawals`;
    case 'POLL_CLOSED':
      return `${building}/community?tab=polls`;
    case 'MEETING_SOON':
      return `${building}/community?tab=meetings`;
    case 'MEETING_STARTED':
      return `${building}/community/meetings/${String(item.params.meetingId)}/room`;
    case 'EXPENSE_ADDED':
    case 'EXPENSE_DISPUTED':
    case 'EXPENSE_DECIDED':
      return `${building}/finance/expenses/${String(item.params.expenseId)}`;
    case 'CASH_CHECK':
      return `${building}/finance/cash`;
    case 'CONTROLLER_APPOINTED':
    case 'FEE_RULES_CHANGED':
      return `${building}/finance`;
    case 'DOCUMENT_ADDED':
      return `${building}/documents`;
    case 'OFFER_TOPIC':
    case 'OFFER_ADDED':
    case 'OFFER_CHOSEN':
      return `${building}/documents/offers`;
    case 'POLL':
    case 'POLL_DEADLINE':
      return `${building}/community?tab=polls`;
    case 'MEETING':
    case 'MEETING_CANCELLED':
    case 'PROTOCOL':
      return `${building}/community?tab=meetings`;
    case 'ISSUE_CREATED':
    case 'ISSUE_STATUS':
    case 'WITHDRAWAL_DECIDED':
      return `${building}/community?tab=signals`;
    case 'JOIN_REQUEST':
      return `${building}/manage/requests`;
    case 'JOIN_DECIDED':
      return item.params.approved ? building : '/home';
    case 'ANNOUNCEMENT':
      return `${building}/community`;
    case 'CASH_RECEIPT':
      return `${building}/finance/cash/receipts/${String(item.params.receiptId)}`;
    case 'PAYMENT':
    case 'FEE_CHARGED':
      return `${building}/finance`;
    case 'BUILDING_DELETED':
      return '/home';
    case 'HOUSE_BOOK_DUE':
      return `${building}/building/units/${String(item.params.unitId)}/dossier`;
    case 'FEE_REMINDER':
      return `${building}/finance`;
    default:
      return building;
  }
}

function kindName(kind: string): string {
  return t.meetings.kinds[kind as keyof typeof t.meetings.kinds] ?? kind;
}

// The server stores UTC without a zone ("2026-11-19T09:12:00"); the app shows local time.
function parse(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
}

function isToday(iso: string): boolean {
  return parse(iso).toDateString() === new Date().toDateString();
}

function dateOf(iso: string): string {
  return parse(iso).toLocaleDateString(locale, { day: 'numeric', month: 'long' });
}

function dateTimeOf(iso: string): string {
  const date = parse(iso);
  return `${date.toLocaleDateString(locale, { day: 'numeric', month: 'long' })}, ${date.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })}`;
}

function when(iso: string): string {
  const date = parse(iso);
  if (isToday(iso)) return date.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return t.notifications.yesterday;
  return date.toLocaleDateString(locale, { day: 'numeric', month: 'long' });
}

/** The bell at the top of a building's screens, with a dot while something is unread. */
export function NotificationsButton() {
  const navigate = useNavigate();
  const list = useQuery({
    queryKey: notificationsKey,
    queryFn: fetchNotifications,
    staleTime: 30_000,
  });
  const unread = list.data?.unread ?? 0;
  return (
    <RoundButton
      label={unread ? t.notifications.openUnread(unread) : t.notifications.open}
      onClick={() => navigate('/notifications')}
      className="relative"
    >
      <Bell size={20} strokeWidth={1.8} />
      {unread > 0 && (
        <span
          className="absolute top-2 right-2.5 size-2.5 rounded-pill bg-danger ring-2 ring-surface"
          aria-hidden="true"
        />
      )}
    </RoundButton>
  );
}
