# HomEvolve — Chat Information Side Panel

## 1. Objective

Implement the Chat Information interface in HomEvolve.

The design should be inspired by the user's provided contact profile reference, adapted into a modern **right-side sliding panel**.

IMPORTANT: This is NOT a Bottom Sheet.

The information panel must slide in horizontally from the RIGHT side of the screen.

The existing conversation must remain partially visible on the LEFT side.

The panel must work for:

1. Direct conversations.
2. User-created group conversations.
3. The protected general building conversation.

Preserve the existing HomEvolve design system.

---

# 2. Panel Layout — CRITICAL

The panel must occupy approximately **75–87.5% of the screen width**, depending on screen size.

Suggested behavior:

- Narrow phones: approximately 85% width.
- Larger phones: approximately 75–80% width.
- Maximum width on tablets or desktop: use a reasonable fixed limit.

The remaining screen width must show part of the existing conversation on the LEFT.

Example:

```text
┌───────┬────────────────────────────┐
│       │                            │
│       │        CONTACT INFO        │
│       │                            │
│       │          ( МИ )            │
│ CHAT  │                            │
│       │       Мария Иванова        │
│       │                            │
│       │   Message   Call   Email   │
│       │                            │
│       │   Notifications            │
│       │   Photos and Files         │
│       │   Properties               │
│       │                            │
│       │   Remove Conversation      │
│       │                            │
└───────┴────────────────────────────┘
```

The panel must:

- Slide in smoothly from right to left.
- Occupy the usable screen height.
- Respect safe areas.
- Have softly rounded LEFT corners.
- Use a white or subtly blue-white background.
- Have a delicate shadow along its left edge.
- Keep the conversation visible behind it.
- Allow vertical scrolling inside the panel.

The conversation behind the panel should be subtly dimmed.

Do not shrink or permanently resize the existing chat layout.

The panel should overlay it.

## Closing Behavior

Allow closing by:

- Swiping the panel to the right.
- Tapping outside the panel on the visible chat area.
- Pressing the system Back button.
- Using a visible back/close action.

Do not close the underlying conversation.

Closing the panel must return the user to exactly the same chat and scroll position.

---

# 3. Opening the Information Panel

The panel should open when the user:

- Taps the chat name or avatar in the conversation header.
- Selects **Информация за чата** from the three-dot menu.
- Opens an existing contact's details from the Contacts directory, where applicable.

Reuse one consistent information interface.

Do not create multiple unrelated profile designs.

---

# 4. Direct Conversation — Profile Header

Use the user's original contact screenshot as the primary design reference.

At the top of the panel, display:

- Large circular avatar.
- Full name.
- Compact quick actions.

## Avatar

- Approximately 72–88 px.
- Profile photo if available.
- Otherwise initials.
- Light blue background.
- Dark blue text.
- Optional thin white outline.

## Name

Display the person's full name beneath the avatar.

Use approximately 18–20 px SemiBold text.

Avoid oversized typography.

## Quick Actions

Show horizontally arranged actions:

**Съобщение | Обаждане | Имейл**

Use compact rounded-square icon backgrounds.

### Message

Icon: `MessageCircle`

Closes the panel and returns to the current conversation.

If opened from Contacts, opens the existing direct conversation or a new conversation draft.

### Call

Icon: `Phone`

Opens the system phone dialer.

Only display when an authorized, shared phone number is available.

### Email

Icon: `Mail`

Opens the default email application.

Only display when an authorized, shared email address is available.

Do not show disabled actions for unavailable contact information.

---

# 5. Contact Information

Display a compact card containing authorized contact information.

Possible fields:

- Phone number.
- Email address.

Each row contains:

**Icon | Value | Copy**

Examples:

`Phone` — +359 88 923 1719 — `Copy`

`Mail` — maria@example.com — `Copy`

Tapping Copy copies the corresponding value.

Show a small toast:

**„Копирано“**

Do not show unshared personal data.

If no contact information is available, hide this section entirely.

---

# 6. Photos and Files — ALL Conversation Types

IMPORTANT: This section must exist for BOTH direct and group conversations.

Do not restrict shared media to group chats.

Add a section titled:

**„Снимки и файлове“**

Display a small horizontal preview of the most recent shared attachments, when available.

Support:
- Images.
- Videos.
- Documents.

Use compact previews or file icons.

Provide an action:

**„Виж всички“**

When selected, display a dedicated attachment browser containing:

**Медия | Документи**

The browser must show only attachments from the currently selected conversation.

Do not include files from other conversations.

Do not fabricate previews when no attachments exist.

When the conversation has no attachments, show a short, discreet empty state or a compact zero-count section.

The attachment browser should preserve the current conversation context.

---

# 7. Properties in the Building — Direct Contacts

For direct conversations, include the HomEvolve-specific section:

**„Обекти в сградата“**

Use the original contact screenshot as the visual reference.

Example:

```text
Обекти в сградата
2 етажа · 5 апартамента

Етаж 6       Ап. 32, 33, 37
Етаж 5       Ап. 25, 26
```

Use a white rounded card.

Avoid excessive icons and separators.

The information must come from the actual building relationships.

Support:
- Multiple entrances.
- Multiple floors.
- Multiple apartments.
- Different permitted relationships to the properties.

Only display information the current user is authorized to see.

If the contact's property information is not available or is private, hide the section.

Do not display this section for group conversations.

---

# 8. Notification Settings — ALL Conversation Types

Add a settings row:

`Bell` — **Известия** — Current status — `ChevronRight`

Possible statuses:

- Включени
- Заглушени

When tapped, expand the notification options INLINE inside the side panel.

Options:

- **Включени**
- **Заглуши за 8 часа**
- **Заглуши за 1 седмица**
- **Заглуши до включване**

Selecting an option must immediately apply the preference.

No confirmation button.

No Apply button.

Do not open another modal or Bottom Sheet.

Collapse the options after selection.

Use the existing conversation mute logic.

Notification settings are specific to the current user and conversation.

Muting must not stop message delivery.

---

# 9. Pin Conversation

Add a compact action:

`Pin` — **Закачи разговора**

When already pinned:

**Откачи разговора**

This setting is available for:

- Direct chats.
- User-created groups.
- General building chat.

Reuse the existing pinning logic.

The setting must remain synchronized with the conversation list.

---

# 10. Direct Conversation — Remove Chat

Direct conversations must also include an action for removing the chat.

Place it near the bottom of the information panel.

Use restrained destructive styling.

Icon: `Trash2`

Label:

**„Премахни разговора“**

When selected, show a confirmation.

Title:

**„Премахване на разговор“**

Description:

**„Разговорът ще бъде премахнат от вашия списък. Това няма да изтрие съобщенията при другия участник.“**

Actions:

- Отказ
- Премахни

After confirmation:

- Remove the conversation from the current user's visible chat list.
- Preserve the other participant's conversation and messages.
- Do not block the contact.
- Do not delete the contact's account.
- Do not delete the messages for everyone.

If the contact sends a new message later, the conversation may reappear according to the application's messaging rules.

Do not treat this as leaving a group.

---

# 11. User-Created Group Information

For user-created group conversations, replace the personal profile details with group-specific information.

## Header

Display:

- Group avatar.
- Group name.
- Number of participants.

Below it, include a primary action:

**„Към разговора“**

This closes the panel and returns to the existing conversation.

## Settings

Include:

- Notification settings.
- Pin/Unpin conversation.

## Photos and Files

Include the same shared media section as direct chats.

## Participants

Display:

**„Участници“**

Show approximately 3–5 participants as a preview.

Each participant row should include:

- Small avatar.
- Full name.

Provide:

**„Виж всички участници“**

Selecting a participant opens their permitted contact details.

## Leave Group

At the bottom of the panel, display:

`LogOut` — **Напусни групата**

Use muted red styling.

Require confirmation.

Leaving the group must:
- Remove the current user's group membership.
- Remove access to new group messages.
- Preserve messages for remaining authorized participants.
- Respect any existing ownership or administration rules.

Do not delete the entire group for other users.

---

# 12. Protected General Building Chat

The automatically generated **„Общ чат на сградата“** uses the group information layout.

Display:

- Group avatar.
- Chat name.
- Participant count.
- Subtle label: **„Официален чат на сградата“**

Include:
- Return-to-chat action.
- Notification settings.
- Pin/Unpin.
- Photos and Files.
- Authorized participants.

Do NOT display:
- Leave group.
- Remove conversation.
- Delete conversation.

The general building chat is protected and must remain available to authorized building members.

Enforce these rules in the backend.

---

# 13. Three-Dot Menu

Update the three-dot menu in the opened conversation.

It should contain ONLY:

1. `Search` — **Търси в съобщенията**
2. `Info` — **Информация за чата**

Remove notification settings from this menu.

Remove pinning and leave/remove actions from this menu.

These actions belong in the information panel.

The **Информация за чата** action must open the right-side panel described above.

---

# 14. Layout and Visual Design

Use the existing HomEvolve design system.

Primary blue:

`#0A4E81`

The information panel should feel elegant, clean, and modern.

Use:
- Soft light-blue background accents.
- White rounded cards for information groups.
- Compact Lucide icons.
- Moderate typography.
- Comfortable spacing.
- Minimal shadows.

Do not use:
- Large decorative illustrations.
- Heavy borders.
- Huge profile images.
- Excessive section dividers.
- Oversized buttons.
- Unnecessary nested cards.

The panel must remain readable at widths of approximately 75–87.5% of a mobile screen.

Adapt card layouts and text wrapping to the reduced width.

Do not horizontally overflow the viewport.

---

# 15. Technical Requirements

Inspect the existing project before implementing.

Reuse existing:
- Contact profile components.
- Conversation components.
- Notification settings.
- Pinning functionality.
- Attachment browser.
- Building property relationships.
- User authorization rules.

Use a reusable side-panel component.

Avoid duplicating profile implementations for Contacts and Chat.

Do not add unnecessary libraries.

The right-side panel must:
- Respect safe areas.
- Support touch swipe gestures.
- Support keyboard and system Back navigation.
- Preserve the underlying chat scroll position.
- Close cleanly before navigation to another conversation.
- Handle dynamic content and long participant lists.

Use real application data where available.

Do not invent user properties or contact details in production.

---

# 16. Acceptance Criteria

The implementation is complete when:

1. The information panel slides in from the RIGHT.
2. It occupies approximately 75–87.5% of screen WIDTH.
3. Part of the underlying chat remains visible on the LEFT.
4. It is NOT implemented as a Bottom Sheet.
5. The panel can be dismissed by swiping right.
6. Direct chats display contact details.
7. Direct chats include Photos and Files.
8. Direct chats include Remove Conversation.
9. Group chats display Photos and Files.
10. Group chats display participants.
11. User-created groups include Leave Group.
12. The protected building chat cannot be left or deleted.
13. Notification settings expand inline.
14. Notification choices apply immediately.
15. Pinning remains synchronized with the conversation list.
16. The three-dot menu contains only Search and Chat Information.
17. Tapping the chat name/avatar opens the same side panel.
18. The existing chat design remains unchanged when the panel is closed.

Implement this functionality without redesigning the rest of HomEvolve.