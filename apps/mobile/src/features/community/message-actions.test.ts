import { describe, expect, it } from 'vitest';
import type { Message } from './chat-api';
import { messageActions, type MessageRights } from './message-actions';

const base: Message = {
  id: 'm1',
  conversationId: 'c1',
  clientId: 'x',
  senderId: 'u1',
  senderName: 'Георги Петров',
  mine: false,
  kind: 'TEXT',
  text: 'Здравейте',
  attachment: null,
  createdAt: '2026-12-03T10:00:00Z',
  hidden: false,
  deleted: false,
  edited: false,
  replyTo: null,
  mentions: [],
  mentionsMe: false,
  reactions: [],
};

/** A neighbour in the building chat: no moderation, no pinning. */
const neighbour: MessageRights = {
  canModerate: false,
  canPin: false,
  blocked: false,
  pinnedId: null,
};
/** The management of the building chat. */
const manager: MessageRights = { canModerate: true, canPin: true, blocked: false, pinnedId: null };
/** Any member of a group or a direct chat. */
const member: MessageRights = { canModerate: false, canPin: true, blocked: false, pinnedId: null };

describe('message menu', () => {
  it('a neighbour in the building chat: own message', () => {
    expect(messageActions({ ...base, mine: true }, neighbour)).toEqual([
      'reply',
      'copy',
      'edit',
      'delete',
    ]);
  });

  it("a neighbour in the building chat: someone else's message", () => {
    expect(messageActions(base, neighbour)).toEqual(['reply', 'copy']);
  });

  it('the management pins and hides, but never edits or deletes a neighbour message', () => {
    expect(messageActions(base, manager)).toEqual(['reply', 'copy', 'pin', 'hide']);
    expect(messageActions({ ...base, mine: true }, manager)).toEqual([
      'reply',
      'copy',
      'edit',
      'pin',
      'delete',
    ]);
  });

  it('in a group or a direct chat every member pins, and unpins the pinned one', () => {
    expect(messageActions(base, member)).toEqual(['reply', 'copy', 'pin']);
    expect(messageActions(base, { ...member, pinnedId: 'm1' })).toEqual(['reply', 'copy', 'unpin']);
  });

  it('a file without text has nothing to copy or edit', () => {
    expect(messageActions({ ...base, text: '', mine: true }, neighbour)).toEqual([
      'reply',
      'delete',
    ]);
  });

  it('a blocked direct chat: no reply and no edit, deleting still works', () => {
    expect(messageActions({ ...base, mine: true }, { ...member, blocked: true })).toEqual([
      'copy',
      'pin',
      'delete',
    ]);
  });

  it('has no menu on a hidden or deleted message', () => {
    const gone = { ...base, hidden: true, deleted: true, text: '', mine: true };
    expect(messageActions(gone, manager)).toEqual([]);
  });
});
