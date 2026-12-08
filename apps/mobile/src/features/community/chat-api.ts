import { api, apiFile } from '../../lib/api-client';

/** Shapes and calls of the chat (apps/api/app/chat). */

export type ConversationKind = 'BUILDING' | 'DIRECT' | 'GROUP';
export type AttachmentKind = 'IMAGE' | 'VIDEO' | 'DOCUMENT';

export interface Attachment {
  id: string;
  kind: AttachmentKind;
  filename: string;
  contentType: string;
  size: number;
  createdAt: string;
}

export interface Message {
  id: string;
  conversationId: string;
  clientId: string;
  senderId: string | null;
  senderName: string;
  mine: boolean;
  kind: 'TEXT' | 'ANNOUNCEMENT';
  text: string;
  attachment: Attachment | null;
  createdAt: string;
  /** Hidden by the management, or deleted by its author: no text and no file. */
  hidden: boolean;
  /** Deleted by its own author („Съобщението е изтрито“). */
  deleted: boolean;
  /** The author changed the text („редактирано“). */
  edited: boolean;
  /** The message this one answers, as a small quote above it. */
  replyTo: Quote | null;
  // The three below may be missing from a server older than the app (or a test's stand-in).
  /** Neighbours tagged in the text („@Мария Иванова“); the bubble marks them. */
  mentions?: Mention[];
  /** „@всички“ from the management of the building chat. */
  mentionsAll?: boolean;
  /** I am one of them (or everyone was tagged). */
  mentionsMe?: boolean;
  /** One entry per emoji, in the order each was first chosen. */
  reactions?: Reaction[];
}

export interface Mention {
  userId: string;
  name: string;
}

export interface Reaction {
  emoji: string;
  count: number;
  mine: boolean;
  /** Who chose it, first first. */
  names: string[];
}

/** The reactions one can choose (the server accepts only these). */
export const REACTIONS = ['👍', '❤️', '😂', '😮', '😢', '🙏'] as const;

export interface Quote {
  id: string;
  senderName: string;
  /** Empty when the answered message was hidden or deleted. */
  text: string;
  attachmentKind: AttachmentKind | null;
  hidden: boolean;
}

export interface Conversation {
  id: string;
  kind: ConversationKind;
  title: string;
  photoId: string | null;
  otherUserId: string | null;
  memberCount: number;
  lastMessage: {
    senderName: string;
    mine: boolean;
    text: string;
    attachmentKind: AttachmentKind | null;
    createdAt: string;
  } | null;
  lastActivity: string;
  unreadCount: number;
  manualUnread: boolean;
  pinned: boolean;
  muted: boolean;
  mutedUntil: string | null;
  hidden: boolean;
}

export interface Contact {
  userId: string;
  fullName: string;
  entrances: string[];
  units: string[];
  phone: string | null;
  email: string | null;
  photoUrl: string | null;
  directConversationId: string | null;
  blockedByMe: boolean;
}

export interface ConversationDetail {
  conversation: Conversation;
  buildingId: string;
  members: { userId: string; fullName: string; me: boolean }[];
  contact: Contact | null;
  blocked: boolean;
  canLeave: boolean;
  canHide: boolean;
  canClear: boolean;
  canModerate: boolean;
  /** The building chat: its management; a group or a direct chat: every member. */
  canPin: boolean;
  pinnedMessage: Message | null;
}

export interface ContactFilters {
  entrances: string[];
  floors: number[];
  units: string[];
}

export interface Sharing {
  shareEntrance: boolean;
  shareUnit: boolean;
  sharePhone: boolean;
  shareEmail: boolean;
  phone: string | null;
}

export type Mute = '8h' | '1w' | 'forever' | 'off';

export const chatKey = (buildingId: string) => ['chat', buildingId] as const;
export const conversationKey = (id: string) => ['chat', 'conversation', id] as const;

export const fetchConversations = (buildingId: string) =>
  api<Conversation[]>('GET', `/buildings/${buildingId}/chat`);

export const fetchConversation = (id: string) =>
  api<ConversationDetail>('GET', `/chat/conversations/${id}`);

export const fetchMessages = (id: string, before?: string, limit = 50) =>
  api<Message[]>(
    'GET',
    `/chat/conversations/${id}/messages?limit=${limit}${before ? `&before=${encodeURIComponent(before)}` : ''}`,
  );

export const sendMessage = (
  id: string,
  body: { clientId: string; text: string; attachmentId?: string | null; replyToId?: string | null },
) => api<Message>('POST', `/chat/conversations/${id}/messages`, body);

export const sendDirect = (
  buildingId: string,
  userId: string,
  body: { clientId: string; text: string; attachmentId?: string | null },
) =>
  api<{ conversationId: string; message: Message }>(
    'POST',
    `/buildings/${buildingId}/chat/direct/${userId}/messages`,
    body,
  );

export const fetchDirect = (buildingId: string, userId: string) =>
  api<{ conversationId: string | null; contact: Contact }>(
    'GET',
    `/buildings/${buildingId}/chat/direct/${userId}`,
  );

export const markRead = (id: string) => api<void>('POST', `/chat/conversations/${id}/read`);

export const updateState = (
  id: string,
  change: { pinned?: boolean; manualUnread?: boolean; hidden?: boolean; mute?: Mute },
) => api<Conversation>('PATCH', `/chat/conversations/${id}/state`, change);

export const clearConversation = (id: string) =>
  api<void>('POST', `/chat/conversations/${id}/clear`);
export const leaveConversation = (id: string) =>
  api<void>('POST', `/chat/conversations/${id}/leave`);

export const searchMessages = (id: string, q: string) =>
  api<{ id: string; text: string; senderName: string; createdAt: string }[]>(
    'GET',
    `/chat/conversations/${id}/search?q=${encodeURIComponent(q)}`,
  );

export const fetchAttachments = (id: string) =>
  api<Attachment[]>('GET', `/chat/conversations/${id}/attachments`);

export const createGroup = (
  buildingId: string,
  body: { name: string; memberIds: string[]; photoId?: string | null },
) => api<Conversation>('POST', `/buildings/${buildingId}/chat/groups`, body);

export function fetchContacts(
  buildingId: string,
  filter: { q?: string; entrance?: string; floor?: number; unit?: string } = {},
): Promise<Contact[]> {
  const params = new URLSearchParams();
  Object.entries(filter).forEach(([key, value]) => {
    if (value !== undefined && value !== '') params.set(key, String(value));
  });
  const query = params.toString();
  return api<Contact[]>('GET', `/buildings/${buildingId}/contacts${query ? `?${query}` : ''}`);
}

export const fetchContactFilters = (buildingId: string) =>
  api<ContactFilters>('GET', `/buildings/${buildingId}/contacts/filters`);

export const setBlocked = (userId: string, on: boolean) =>
  api<void>(on ? 'PUT' : 'DELETE', `/chat/blocks/${userId}`);

export const fetchSharing = () => api<Sharing>('GET', '/profile/sharing');
export const saveSharing = (sharing: Omit<Sharing, 'phone'>) =>
  api<Sharing>('PUT', '/profile/sharing', sharing);

/** Uploads a picked file before sending (the + menu never sends by itself). */
export async function uploadAttachment(buildingId: string, file: File): Promise<Attachment> {
  const buffer = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let i = 0; i < buffer.length; i += 0x8000) {
    binary += String.fromCharCode(...buffer.subarray(i, i + 0x8000));
  }
  return api<Attachment>('POST', `/buildings/${buildingId}/chat/attachments`, {
    filename: file.name,
    contentType: file.type || 'application/octet-stream',
    data: btoa(binary),
  });
}

/** Attachments need the sign-in header, so they are loaded as blobs and shown from a local address. */
const blobUrls = new Map<string, Promise<string>>();
export function attachmentUrl(id: string): Promise<string> {
  if (!blobUrls.has(id)) {
    blobUrls.set(
      id,
      apiFile(`/chat/attachments/${id}`).then((blob) => URL.createObjectURL(blob)),
    );
  }
  return blobUrls.get(id)!;
}

/** "Мария Иванова" → "МИ". */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('');
}

export function newClientId(): string {
  return crypto.randomUUID();
}

/** Moderation of the building chat by the management. */
export const hideMessage = (id: string) => api<Message>('POST', `/chat/messages/${id}/hide`);

/** The author changes the text of their own message; everyone sees „редактирано“. */
export const editMessage = (id: string, text: string) =>
  api<Message>('PATCH', `/chat/messages/${id}`, { text });

/** My one reaction to a message: set, replace, or take back (null). */
export const reactToMessage = (id: string, emoji: string | null) =>
  api<Message>('PUT', `/chat/messages/${id}/reaction`, { emoji });

/** Pins one message under the header for everyone (null takes it down). */
export const pinMessage = (conversationId: string, messageId: string | null) =>
  api<ConversationDetail>('PUT', `/chat/conversations/${conversationId}/pin`, { messageId });

/** The author takes back their own message, for everyone in the conversation. */
export const deleteMessage = (id: string) => api<Message>('DELETE', `/chat/messages/${id}`);

/** Any member changes or removes the group's photo (a group has no roles). */
export const setGroupPhoto = (conversationId: string, photoId: string | null) =>
  api<Conversation>('PUT', `/chat/conversations/${conversationId}/photo`, { photoId });
