# HomEvolve — Conversation Overflow Menu

## Objective

Implement the three-dot menu (`MoreVertical`) inside an opened conversation in HomEvolve.

The menu must provide:

1. Mute notifications.
2. Search within messages.
3. Chat information.

The design should be compact, modern, and consistent with the existing HomEvolve visual system.

IMPORTANT: Do not redesign the chat header, message bubbles, message composer, background, or navigation.

Use the supplied visual reference only as inspiration for the menu styling.

The mute interaction described below is the FINAL version and replaces the previous Bottom Sheet proposal.

---

## 1. Main Overflow Menu

When the user taps the three vertical dots in the chat header, open a compact menu anchored near the button.

Display:

**Заглуши известията →**

**Търси в съобщенията**

**Информация за чата**

Use Lucide icons:

- `BellOff`
- `Search`
- `Info`

The first action should also contain a small right-facing chevron indicating that it opens additional options.

### Design

- Background: white or subtly translucent white.
- Border radius: approximately 14 px.
- Soft shadow.
- Text size: 13–14 px.
- Icon size: approximately 18 px.
- Comfortable vertical padding.
- Compact overall dimensions.

Do not use oversized buttons.

Do not place these actions inside a large Bottom Sheet.

The menu should resemble a native contextual menu.

---

# 2. Mute Notifications — Compact Submenu

This interaction is particularly important.

When the user selects **Заглуши известията**, replace the contents of the existing contextual menu with a compact duration submenu.

Do not open a second menu beside the first one.

Do not open a Bottom Sheet.

Do not open a modal dialog.

The submenu should appear in approximately the same position as the original menu.

### Submenu content

Header:

**← Заглуши за**

Options:

- **8 часа**
- **1 седмица**
- **Докато не ги включа**

### Interaction

When the user taps any duration:

1. Apply the selected mute duration immediately.
2. Close the submenu automatically.
3. Show a small toast:
   **„Известията са заглушени.“**
4. Update the conversation's muted state.
5. Display a subtle `BellOff` icon where appropriate.

**Do not show a Confirm button.**

**Do not show an Apply button.**

**Do not show a separate Mute button.**

The selected option itself performs the action.

### Navigation inside the submenu

The back arrow in the submenu header must return to the main overflow menu.

Tapping outside closes the menu entirely.

Escape or system Back should behave predictably.

Only one contextual menu should be visible at a time.

### Animation

Use a subtle and fast transition between the menu and submenu.

A small fade or content transition is sufficient.

Do not use complex animations.

Respect reduced-motion preferences.

---

# 3. Unmuting

When the conversation is already muted, the main menu should no longer display:

**Заглуши известията**

Instead display:

**Включи известията**

Use an appropriate `Bell` icon.

Selecting this action:

1. Enables notifications immediately.
2. Closes the menu.
3. Removes the muted indicator.
4. Shows a short toast:
   **„Известията са включени.“**

Do not ask for confirmation.

Do not open the duration submenu when enabling notifications.

If a timed mute expires, the state should automatically return to unmuted.

Mute preferences apply only to the current user.

Muting must not prevent messages from being delivered or stored.

---

# 4. Search Within Messages

When the user selects:

**Търси в съобщенията**

Close the contextual menu and activate in-chat search.

The search must be limited to the currently opened conversation.

### UI behavior

Temporarily replace the conversation header content with a compact search field.

Include:
- Back/Close action.
- Search input.
- Clear button when text is entered.

Placeholder:

**„Търси в съобщенията...“**

Do not open another full-screen page.

Do not use the global Conversations search.

### Search results

When the user enters text:

- Search messages belonging to this conversation.
- Highlight matching text.
- Navigate to matching messages.
- Provide next/previous controls when multiple results exist.
- Keep the search experience visually lightweight.

The user should be able to move between matches without losing the chat context.

When closing search:
- Restore the original header.
- Preserve the user's previous scroll position when practical.

If there are no results, show a compact message:

**„Няма намерени съобщения.“**

Do not create a separate large empty-state illustration.

Use the actual message history accessible to the current user.

---

# 5. Chat Information

When the user selects:

**Информация за чата**

Open the existing chat information interface, if available.

If no such interface exists, implement a compact details view consistent with the current HomEvolve design.

### Group conversation

Display:
- Group avatar.
- Group name.
- Participant count.
- Participant list.

Use actual group data.

### Direct conversation

Display:
- Contact avatar.
- Full name.
- Permitted contact information.

Reuse the Contact Details component when appropriate.

Do not reveal private phone numbers or email addresses without explicit permission.

### System building chat

Display:
- Chat name.
- Participant count.
- Authorized participant information.

Do not expose deletion or leave-group actions.

---

# 6. Visual Consistency

The opened chat must retain its existing structure:

**Chat Header → Messages → Message Composer**

Do not reintroduce:
- The HomEvolve app logo.
- Building selector.
- Community navigation tabs.
- Main bottom navigation.

The menu is the only major visual addition.

Preserve:
- Existing gradient background.
- Current message bubble design.
- Message timestamps.
- Current chat header proportions.
- Current composer layout.

Use `#0A4E81` as the primary interaction color where appropriate.

Avoid introducing new accent colors.

---

# 7. Technical Requirements

Use existing components and libraries wherever possible.

Implement the menu as a reusable contextual component.

The menu should support:

- Open state.
- Submenu state.
- Dismiss behavior.
- Muted/unmuted state.
- Selected conversation ID.
- Accessibility labels.
- Keyboard and system Back navigation.

Store mute preferences in the existing data layer.

For timed muting, store an expiration timestamp rather than relying on a client-side timer alone.

Ensure notification delivery logic respects the stored mute state.

Avoid overlapping menus.

If a user navigates away from the conversation, close the menu automatically.

Do not introduce additional dependencies unless necessary.

---

# 8. Acceptance Criteria

The implementation is complete when:

1. The three-dot menu opens correctly.
2. It contains the three specified primary actions.
3. The mute option opens a compact submenu.
4. The submenu replaces the original menu content.
5. No Bottom Sheet is used for mute duration selection.
6. Selecting a duration immediately activates muting.
7. No additional confirmation is required.
8. The menu closes automatically after selecting a duration.
9. Muted conversations display an appropriate subtle indicator.
10. Muted conversations show **Включи известията** instead of **Заглуши известията**.
11. Enabling notifications requires only one tap.
12. In-chat search works within the current conversation.
13. Chat information displays the correct content.
14. The existing conversation design remains unchanged.

Implement only these features.