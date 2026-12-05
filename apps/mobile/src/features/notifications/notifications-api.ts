import { api } from '../../lib/api-client';

/** Shapes from apps/api/app/notifications. The app writes the text from `kind` and `params`. */

export type NotificationKind =
  | 'CHAT_MESSAGE'
  | 'POLL'
  | 'POLL_DEADLINE'
  | 'ISSUE_CREATED'
  | 'FEE_CHARGED'
  | 'MEETING'
  | 'MEETING_CANCELLED'
  | 'PROTOCOL'
  | 'ISSUE_STATUS'
  | 'WITHDRAWAL_DECIDED'
  | 'JOIN_REQUEST'
  | 'JOIN_DECIDED'
  | 'ANNOUNCEMENT'
  | 'CASH_RECEIPT'
  | 'PAYMENT'
  | 'BUILDING_DELETED'
  | 'HOUSE_BOOK_DUE'
  | 'FEE_REMINDER';

export interface AppNotification {
  id: string;
  buildingId: string;
  buildingName: string;
  kind: NotificationKind;
  params: Record<string, string | number | boolean>;
  createdAt: string;
  read: boolean;
}

export const notificationsKey = ['notifications'] as const;

export const fetchNotifications = () =>
  api<{ items: AppNotification[]; unread: number }>('GET', '/notifications');
export const markRead = (id: string) => api<void>('POST', `/notifications/${id}/read`);
export const markAllRead = () => api<void>('POST', '/notifications/read-all');
