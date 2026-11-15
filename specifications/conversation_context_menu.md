# HomEvolve — Conversation Context Menu

## Objective

Implement a compact contextual menu that opens when the user long-presses a conversation in the existing HomEvolve chat list.

Use the previously provided visual reference for the menu's visual style.

IMPORTANT: Preserve the current user-modified HomEvolve design. Do not redesign the chat list, search, filters, header, background, navigation, or conversation cards.

## 1. Opening the menu

On mobile:
- Long press on a conversation row opens its contextual menu.
- A normal tap continues to open the conversation.

On desktop:
- Support right-click.
- Provide a keyboard-accessible alternative.

Menu behavior:
- Appear near the selected conversation.
- Use a small, rounded, white contextual container.
- Use a very subtle shadow.
- Adapt its position to remain fully visible.
- Close on outside tap, Escape, or system Back.
- Keep only one menu open at a time.
- Optionally apply a very subtle highlight to the selected conversation.

Do not use a Bottom Sheet or full-screen modal for the context menu.

### Visual style

- White or softly translucent white background.
- Border radius: approximately 14 px.
- Icons: Lucide, approximately 18 px.
- Text: 13–14 px, Medium.
- Comfortable touch targets.
- Primary text color: dark blue or dark neutral.
- Destructive actions: muted red.
- Subtle separation before destructive actions.

Do not introduce decorative elements.

## 2. Direct conversation actions

Display three actions:

1. `Pin` — **Закачи**
2. `MailOpen` or an equivalent icon — **Маркирай като непрочетен**
3. `Trash2` — **Изтрий**

When the conversation is already pinned, replace **Закачи** with **Откачи**.

When the conversation is already unread, replace **Маркирай като непрочетен** with **Маркирай като прочетен**.

### Pin / Unpin

When a conversation is pinned:
- Move it to the top of the conversation list.
- Display a small Pin indicator.
- Preserve the user's pin preference.
- Keep the existing compact row design.
- Do not add a separate large "Pinned Chats" section.

Allow up to three pinned conversations for the current version.

Pinned conversations should remain above unpinned conversations.

Within each group, order conversations consistently by the appropriate activity or pin ordering.

### Mark as unread

This action is intended to help users remember conversations they want to revisit.

When selected:
- Apply a manual unread marker.
- Display a small blue dot if there are no actually unread messages.
- Slightly increase the title's font weight.
- Preserve the actual unread message count.

IMPORTANT: Do not invent an unread message count of 1.

If the user opens the conversation, clear its manual unread marker and update the genuine unread status according to the existing read-tracking logic.

### Delete direct conversation

Selecting **Изтрий** must open a confirmation dialog.

Title:

**Изтриване на разговор**

Description:

**Разговорът ще бъде премахнат от вашата история. Това няма да изтрие съобщенията при другия участник.**

Buttons:
- Отказ
- Изтрий

Deleting must only affect the current user's conversation history or visibility.

It must never remove the other participant's messages.

If the backend does not currently support user-specific conversation deletion, implement the UI using the existing data architecture without pretending that permanent deletion is already supported.

## 3. User-created group actions

For regular user-created groups, show:

- **Закачи / Откачи**
- **Маркирай като непрочетен / Маркирай като прочетен**
- **Скрий разговора**
- **Напусни групата**

These are two distinct operations:

### Hide conversation

- Removes the conversation from the current user's visible conversation list.
- Does not remove the user from the group.
- Does not delete messages for other participants.
- Must have a defined way to restore the hidden conversation, such as reopening it from the group directory.
- If the data model does not support recoverable hidden conversations, do not expose this action as a working feature.

### Leave group

- Removes the current user's membership, subject to the group rules.
- Requires confirmation.
- Does not delete the group for other participants.

If the user is the sole group administrator or creator, enforce the appropriate ownership rules before allowing them to leave.

Do not use a generic "Delete" operation that ambiguously performs either hiding or leaving.

## 4. System building chat

The automatically created **Общ чат на сградата** is a protected system conversation.

It must always remain accessible to authorized members of the building.

Allowed actions:
- Закачи / Откачи
- Маркирай като непрочетен / Маркирай като прочетен

Forbidden actions:
- Изтрий
- Скрий разговора
- Напусни групата

Do not render disabled or grayed-out versions of the forbidden actions. Simply omit them.

Enforce these restrictions in the actual data layer, not only visually.

## 5. Visual states in the conversation list

Reuse the existing conversation list design.

Add only minimal indicators:

### Pinned
A small `Pin` icon associated with the conversation.

### Muted
A small `BellOff` icon.

### Manually unread
A small blue dot and slightly stronger title typography.

Avoid adding large colored backgrounds, extra action buttons, or unnecessary labels.

Do not modify existing avatar sizes or row proportions.

## 6. Technical behavior

- Reuse existing conversation identifiers.
- Keep preferences scoped to the current user.
- Use the existing state management and backend integration.
- Avoid duplicating conversations when pinning.
- Update the UI immediately when an action succeeds.
- Handle failures without leaving incorrect visual states.
- Preserve access restrictions for system conversations.

Do not introduce a new UI framework if existing components already support the menu.

## Acceptance Criteria

1. Long press opens a compact contextual menu.
2. Normal tap opens the conversation.
3. Pin and Unpin work correctly.
4. Mark as unread/read works correctly.
5. Manually unread conversations do not show fake unread counts.
6. Direct conversation deletion requires confirmation.
7. User-created group hiding and leaving are distinct.
8. The system building chat cannot be hidden, deleted, or left.
9. The menu remains visible and usable near screen boundaries.
10. The existing Conversations screen remains visually unchanged when the menu is closed.

Implement only the requested functionality.