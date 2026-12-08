/**
 * Tagging a neighbour with „@“ in the chat.
 *
 * The text keeps the plain „@Мария Иванова“; the server works out who is tagged from it
 * (apps/api/app/chat/service.py, `_mentions`) and sends the names back with the message.
 * These helpers only help to write the tag and to mark it in the bubble.
 */

/** A letter or a digit in any alphabet: a name must not run on into a longer word. */
const WORD = '[\\p{L}\\p{N}_]';

/** „@всички“: the management tags everyone in the building chat (the server checks who may). */
export const EVERYONE = 'всички';

export interface Mentionable {
  userId: string;
  fullName: string;
}

/**
 * The tag being written at the cursor: „@“ at the start or after a space, then up to 40 characters
 * on the same line (a full name has a space in it). Null when the cursor is not in such a tag.
 */
export function mentionQuery(text: string, caret: number): { start: number; query: string } | null {
  const before = text.slice(0, caret);
  const at = before.lastIndexOf('@');
  if (at < 0) return null;
  if (at > 0 && !/\s/.test(before[at - 1]!)) return null;
  const query = before.slice(at + 1);
  if (query.length > 40 || /[\n@]/.test(query) || /^\s/.test(query)) return null;
  return { start: at, query };
}

/**
 * Members whose name, or a word of it, starts with what was typed; at most `limit`. A space after
 * a whole name ends the tag (that is how a chosen name is left), so the list closes then.
 */
export function matchMembers<T extends Mentionable>(members: T[], query: string, limit = 6): T[] {
  const needle = query.toLocaleLowerCase('bg');
  const found = members.filter((member) => {
    const name = member.fullName.toLocaleLowerCase('bg');
    return (
      !needle || name.startsWith(needle) || name.split(/\s+/).some((w) => w.startsWith(needle))
    );
  });
  return found.sort((a, b) => a.fullName.localeCompare(b.fullName, 'bg')).slice(0, limit);
}

/** Puts „@<name> “ in place of the tag being written; returns the new text and where the cursor goes. */
export function insertMention(
  text: string,
  start: number,
  caret: number,
  name: string,
): { text: string; caret: number } {
  // The rest of a half-typed word goes too; a space follows unless a space or a comma already does.
  const after = text.slice(caret).replace(new RegExp(`^${WORD}*`, 'u'), '');
  const tag = `@${name}${after === '' || new RegExp(`^${WORD}`, 'u').test(after) ? ' ' : ''}`;
  return { text: text.slice(0, start) + tag + after, caret: start + tag.length };
}

export type Piece = { text: string; mention?: string };

/** Splits a message's text into plain pieces and the tags of the given names, longest name first. */
export function splitMentions(text: string, names: string[]): Piece[] {
  const unique = [...new Set(names.filter((n) => n.trim()))].sort((a, b) => b.length - a.length);
  if (!unique.length || !text.includes('@')) return [{ text }];
  const escaped = unique.map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const pattern = new RegExp(`(?<!${WORD})@(${escaped.join('|')})(?!${WORD})`, 'giu');
  const pieces: Piece[] = [];
  let from = 0;
  for (const match of text.matchAll(pattern)) {
    const index = match.index;
    if (index > from) pieces.push({ text: text.slice(from, index) });
    const said = match[1]!.toLocaleLowerCase('bg');
    pieces.push({
      text: match[0],
      mention: unique.find((n) => n.toLocaleLowerCase('bg') === said),
    });
    from = index + match[0].length;
  }
  if (from < text.length) pieces.push({ text: text.slice(from) });
  return pieces;
}
