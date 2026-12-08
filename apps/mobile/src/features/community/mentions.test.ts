import { describe, expect, it } from 'vitest';
import { insertMention, matchMembers, mentionQuery, splitMentions } from './mentions';

const members = [
  { userId: '1', fullName: 'Мария Иванова' },
  { userId: '2', fullName: 'Георги Петров' },
  { userId: '3', fullName: 'Петър Николов' },
];

describe('the tag being written', () => {
  it('starts with @ at the start or after a space', () => {
    expect(mentionQuery('@Ге', 3)).toEqual({ start: 0, query: 'Ге' });
    expect(mentionQuery('Здравей @', 9)).toEqual({ start: 8, query: '' });
    expect(mentionQuery('Здравей @Мария Ив', 17)).toEqual({ start: 8, query: 'Мария Ив' });
  });

  it('is not an e-mail address, another line or a space right after @', () => {
    expect(mentionQuery('mail@Ге', 7)).toBeNull();
    expect(mentionQuery('@Ге\nздравей', 11)).toBeNull();
    expect(mentionQuery('@ ', 2)).toBeNull();
    expect(mentionQuery('без таг', 7)).toBeNull();
  });
});

describe('choosing whom to tag', () => {
  it('matches the start of the name or of any word in it', () => {
    expect(matchMembers(members, 'пет').map((m) => m.userId)).toEqual(['2', '3']);
    expect(matchMembers(members, 'мария и').map((m) => m.userId)).toEqual(['1']);
    expect(matchMembers(members, '').map((m) => m.userId)).toEqual(['2', '1', '3']);
    expect(matchMembers(members, 'xyz')).toEqual([]);
    expect(matchMembers(members, 'Георги ').map((m) => m.userId)).toEqual(['2']);
    expect(matchMembers(members, 'Георги Петров ')).toEqual([]);
  });

  it('puts the full name in place of what was typed', () => {
    expect(insertMention('Здравей @Ге', 8, 11, 'Георги Петров')).toEqual({
      text: 'Здравей @Георги Петров ',
      caret: 23,
    });
    expect(insertMention('@Ге, ела', 0, 3, 'Георги Петров')).toEqual({
      text: '@Георги Петров, ела',
      caret: 14,
    });
  });
});

describe('marking tags in a bubble', () => {
  it('finds the names, whatever the capitals, but not inside a longer word', () => {
    expect(splitMentions('@георги петров, ела. @Георги Петровски', ['Георги Петров'])).toEqual([
      { text: '@георги петров', mention: 'Георги Петров' },
      { text: ', ела. @Георги Петровски' },
    ]);
  });

  it('leaves text without tags alone', () => {
    expect(splitMentions('Здравейте', ['Мария Иванова'])).toEqual([{ text: 'Здравейте' }]);
    expect(splitMentions('@Мария Иванова', [])).toEqual([{ text: '@Мария Иванова' }]);
  });
});
