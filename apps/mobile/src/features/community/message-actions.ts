import type { Message } from './chat-api';

/** What the menu of one message offers, in the order it shows them. */
export type MessageAction = 'reply' | 'copy' | 'edit' | 'pin' | 'unpin' | 'delete' | 'hide';

export interface MessageRights {
  /** The building chat, for its management: hides a neighbour's message. */
  canModerate: boolean;
  /** The building chat: its management; a group or a direct chat: every member. */
  canPin: boolean;
  /** Nobody may write here now (a direct chat where one blocked the other). */
  blocked: boolean;
  /** The message pinned under the header now, if any. */
  pinnedId: string | null;
}

/**
 * The menu of a held (or right-clicked) message. The server checks every action again; this only
 * keeps the menu from offering what would be refused.
 *
 * - Reply: any message, while one may write here.
 * - Copy: any message that still has text.
 * - Edit: my own message with text, while one may write here.
 * - Pin / Unpin: whoever may pin in this chat (see MessageRights.canPin).
 * - Delete: only my own message, in any chat.
 * - Hide: only the management of the building chat, for someone else's message (moderation).
 *
 * A hidden or deleted message has no menu.
 */
export function messageActions(message: Message, rights: MessageRights): MessageAction[] {
  if (message.hidden) return [];
  const actions: MessageAction[] = [];
  const hasText = message.text.trim() !== '';
  if (!rights.blocked) actions.push('reply');
  if (hasText) actions.push('copy');
  if (message.mine && hasText && !rights.blocked) actions.push('edit');
  if (rights.canPin) actions.push(rights.pinnedId === message.id ? 'unpin' : 'pin');
  if (message.mine) actions.push('delete');
  else if (rights.canModerate) actions.push('hide');
  return actions;
}

/**
 * Whether the row of reactions shows on top of the menu: any message that is still there, while one
 * may write here (not in a direct chat where one blocked the other).
 */
export function canReact(message: Message, rights: MessageRights): boolean {
  return !message.hidden && !rights.blocked;
}

/** Copies text; falls back to a hidden field where the clipboard API is missing (plain http). */
export async function copyToClipboard(text: string): Promise<void> {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const field = document.createElement('textarea');
  field.value = text;
  field.setAttribute('readonly', '');
  field.style.position = 'fixed';
  field.style.opacity = '0';
  document.body.appendChild(field);
  field.select();
  const done = document.execCommand('copy');
  field.remove();
  if (!done) throw new Error('copy failed');
}
