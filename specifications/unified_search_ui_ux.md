# HomEvolve — Unified Search & Inline Contact Filters

## 1. Task Overview

Redesign and implement the search functionality in the existing **HomEvolve → Общност → Чат → Разговори** screen.

The goal is to support a unified search experience that allows residents to:

1. Search existing conversations.
2. Discover other residents in their currently selected building.
3. Find residents by name.
4. Filter residents by entrance, floor, and apartment number.
5. Start a direct conversation with a discovered resident.

**IMPORTANT: This is an update to the existing search functionality, NOT a redesign of the entire Chat section.**

Preserve the existing layout, colors, typography, chat rows, contact rows, navigation, and overall visual design.

Use the latest user-modified version of the HomEvolve Conversations screen as the primary reference.

Do not recreate the interface based on previous generated mockups.

---

# 2. Core UX Concept

Implement a combination of:

- Unified Search
- Filter Chips
- Inline Expandable Filters
- Progressive Disclosure
- Live Search Results

The experience should feel familiar to users of modern messaging and productivity applications while maintaining HomEvolve's visual identity.

The main principle is:

**The interface should remain simple until the user needs more advanced search functionality.**

Do not show unnecessary controls when the user is not searching.

Do not use modal dialogs or Bottom Sheets for filtering.

Do not navigate to a separate search page.

All search and filtering interactions should happen within the current screen.

---

# 3. Preserve the Existing Conversations Screen

The normal Conversations screen already contains:

- Existing HomEvolve header.
- Existing building selector.
- Community navigation tabs.
- „Разговори“ heading.
- „Контакти“ button.
- Conversation filters: „Всички“, „Групи“, „Лични“.
- Search field.
- Conversations list.
- Existing bottom navigation.

**Do not modify their current appearance or layout unnecessarily.**

In particular:

- Preserve the existing white rounded content container.
- Preserve the current blue gradient outside the container.
- Preserve the existing conversation rows.
- Preserve the current avatar design.
- Preserve the existing unread badges.
- Preserve the navigation styling.
- Do not introduce new decorative elements.
- Do not redesign the contact cards.
- Do not change the opened conversation screen.

We are changing the **behavior and contextual controls of search**, not rebuilding the entire page.

---

# 4. Search Field

Update the existing search placeholder.

Previous:

„Търси разговор...“

New:

**„Търси разговор или съсед...“**

The search field should now search both existing conversations and discoverable residents.

Keep its existing visual style:

- Light blue-gray or softly translucent background.
- Rounded corners.
- Existing search icon.
- Existing typography.
- Existing sizing and spacing.

Do not make the search bar significantly taller.

Do not introduce a separate large search button.

When text is entered, show a small clear button on the right.

The input must support Cyrillic names and case-insensitive matching.

Whitespace should be normalized appropriately.

---

# 5. Search Activation

The Conversations screen has two main interface states.

## 5.1. Normal Mode

When search is inactive and there are no active advanced filters, preserve the existing screen.

Display:

- „Разговори“.
- „Контакти“.
- „Всички / Групи / Лични“.
- Search field.
- Existing conversations list.

Do not display the entrance/floor/apartment filters in this state.

The screen should look practically identical to the current implementation.

## 5.2. Search Mode

When the user activates the search field, enter Search Mode.

In Search Mode:

1. Keep the main HomEvolve navigation unchanged.
2. Keep the „Разговори“ heading.
3. Keep the „Контакти“ button.
4. Hide the standard conversation filters:
   - Всички
   - Групи
   - Лични
5. Display the contextual contact filters beneath the search field.
6. Display unified search results.

The contextual filters are:

**Вход | Етаж | Апартамент**

When the search is cleared and loses focus, and no advanced filters are active, return to Normal Mode.

If any advanced filter remains active, Search Mode must remain visible even when the search field loses focus.

When leaving Search Mode, restore the previously selected conversation filter instead of resetting it.

Avoid unnecessary layout jumps or flashing when switching modes.

---

# 6. Contextual Filter Chips

Directly beneath the search field, display a horizontal row containing three compact controls:

**Вход ▾   Етаж ▾   Апартамент ▾**

Use Filter Chips rather than large buttons.

## Visual Style

Match the existing HomEvolve filter design.

Suggested characteristics:

- Height: approximately 34–36 px.
- Compact horizontal padding.
- Border radius: approximately 12 px.
- Font size: 12–13 px.
- Medium font weight.
- Small downward chevron.
- Light or white background.
- Primary blue text: `#0A4E81`.

Selected filters should use a slightly stronger light-blue background.

Suggested active color:

`#D8ECFC`

Do not use dark-blue filled buttons for these filters.

Do not make them compete visually with the main Community navigation tabs.

The chips must look lightweight and integrated into the existing white content container.

## Responsive Behavior

The three chips should fit in a single horizontal row whenever possible.

At smaller screen widths:

- Use concise labels if necessary.
- „Апартамент“ may display as „Ап.“.
- Allow horizontal scrolling if the controls cannot fit comfortably.
- Do not allow overlapping or clipped text.
- Do not reduce the font to an unreadable size.

Preserve accessible touch targets even if the visible chips are compact.

---

# 7. Inline Expandable Filter Panels

**This is the most important interaction requirement.**

When the user taps one of the filter chips, expand its options directly underneath the chip row.

The expanded options must participate in the normal document layout.

### DO NOT:

- Open a modal.
- Open a Bottom Sheet.
- Navigate to another page.
- Display a floating dropdown over search results.
- Use absolute positioning to overlap the contacts list.

### DO:

**Expand the filter panel inline and push all search results downward.**

The surrounding content should reflow naturally.

Example:

```text
┌──────────────────────────────────┐
│ 🔍 Търси разговор или съсед...   │
└──────────────────────────────────┘

 [ Вход ▾ ] [ Етаж ▾ ] [ Ап. ▾ ]

 ╭──────────────────────────────╮
 │  Всички входове              │
 │                              │
 │  ✓ Вход А                    │
 │    Вход Б                    │
 │    Вход В                    │
 ╰──────────────────────────────╯

 КОНТАКТИ

 [АИ] Александър Иванов
 [МИ] Мария Иванова
```

The panel should:

- Have rounded corners.
- Use a very light background.
- Have subtle separation from surrounding content.
- Display compact selectable rows.
- Clearly indicate the current selection.
- Maintain comfortable vertical spacing.

Do not use oversized controls.

Do not add unnecessary illustrations.

### Expansion Behavior

Only one filter panel may be expanded at a time.

For example:

- Tapping „Вход“ opens the entrance panel.
- Tapping „Етаж“ closes the entrance panel and opens the floor panel.
- Tapping the currently expanded chip again closes its panel.

After selecting a filter value:

1. Update the chip label.
2. Collapse the panel.
3. Refresh the results immediately.
4. Preserve the other compatible filter selections.

Do not require an additional „Приложи“ button.

Use a subtle expand/collapse animation consistent with the application, respecting reduced-motion preferences.

Avoid layout flickering.

---

# 8. Entrance Filter

Label:

**„Вход“**

When expanded, show the entrances belonging to the currently selected building.

Example:

```text
Всички входове
Вход А
Вход Б
Вход В
```

Options must come from the real building data when available.

Do not hardcode specific entrances into the production implementation.

The first option should remove the entrance restriction.

When a specific entrance is selected:

- Update the chip label to „Вход А“, „Вход Б“, etc.
- Highlight the chip.
- Filter the resident results immediately.

If the selected building has only one entrance, the interface should still behave correctly without displaying meaningless choices.

---

# 9. Floor Filter

Label:

**„Етаж“**

When expanded, show the available floors.

Example:

```text
Всички етажи
Етаж 1
Етаж 2
Етаж 3
Етаж 4
```

If an entrance is selected, show only floors belonging to that entrance.

If no entrance is selected, show the valid floors across the currently selected building.

Do not assume every building starts at floor 1.

Support the actual building structure, including ground floors, basements, or other floor labels when they exist in the data.

After selection:

- Update the chip label.
- Collapse the panel.
- Refresh the results immediately.

Example:

**Етаж 3 ▾**

---

# 10. Apartment Filter

Label:

**„Апартамент“**

Use „Ап.“ if necessary on narrow screens.

When expanded, display available apartment numbers from the currently selected building, subject to the current entrance and floor filters.

Example:

```text
Всички апартаменти
Апартамент 11
Апартамент 12
Апартамент 13
Апартамент 14
```

If an entrance is selected, restrict apartments to that entrance.

If a floor is also selected, restrict apartments to that floor.

Apartment numbers are not necessarily unique across different entrances.

Use the actual apartment identifier and its relationship to the entrance/floor, rather than assuming apartment number alone uniquely identifies an apartment.

## Apartment Search

If the number of available apartments is large, provide a compact search input inside the expanded apartment panel.

Placeholder:

**„Номер на апартамент...“**

Allow users to type an apartment number rather than manually scrolling through a long list.

Keep this input inside the inline panel.

Do not open a separate modal.

---

# 11. Dependent Filters

The filters must work together.

Example:

**Вход А → Етаж 3 → Апартамент 12**

The available values must be based on the actual building structure.

### Dependency Rules

Selecting an entrance constrains the available floors and apartments.

Selecting a floor constrains the available apartments.

Changing a previously selected filter must not leave impossible combinations active.

For example:

If the user has selected:

- Вход А
- Етаж 4
- Апартамент 18

and then switches to:

- Вход Б

check whether the selected floor and apartment are valid for entrance B.

Clear only the incompatible dependent selections.

Do not reset unrelated valid filters.

If a floor or apartment is selected before choosing an entrance, preserve that selection when compatible with later choices.

### Filtering Logic

Multiple selected criteria use logical AND.

For example:

Entrance A AND Floor 3 AND Apartment 12.

Text search is combined with these criteria.

Do not implement the filters as unrelated searches.

---

# 12. Active Filter States

Selected filters must be visible directly in their corresponding chips.

Example:

```text
[ Вход А ▾ ] [ Етаж 3 ▾ ] [ Ап. 12 ▾ ]
```

Use the existing light-blue active-state styling.

Do not add another row that repeats these values.

When at least one advanced filter is active, show a small text action:

**„Изчисти“**

This action should reset only the advanced filters.

It should not automatically clear the user's text query.

If the screen width is too narrow, keep the filter chips horizontally scrollable and ensure the clear action remains accessible without overlapping controls.

The user must be able to remove individual filters by selecting the corresponding „Всички...“ option.

---

# 13. Unified Search Results

Search results must be organized into two sections:

**РАЗГОВОРИ**

**КОНТАКТИ**

Do not combine all results into one undifferentiated list.

Do not introduce large cards around each result.

Reuse the existing conversation and contact row components.

## 13.1. Conversations

Show existing conversations matching the text query.

Include:

- Existing direct chats.
- Existing group chats.
- The building's general chat, when it matches.

Reuse the current conversation row layout:

- Avatar.
- Conversation name.
- Last message.
- Timestamp.
- Unread badge when applicable.

Do not redesign these rows.

Tapping a conversation opens the existing conversation screen.

## 13.2. Contacts

Show discoverable residents matching the text query and active structured filters.

Use the existing contact row component.

Show:

- Profile photo or initials.
- Full name.
- Permitted secondary information.
- Small chevron.

Tapping a contact opens the existing Contact Details Bottom Sheet.

From there, the user can start a direct conversation.

If a direct conversation already exists, open the existing conversation instead of creating a duplicate.

## 13.3. Avoid Duplicate Results

If a resident already appears in the „Разговори“ results because an existing direct chat matches the search query, do not show that resident again under „Контакти“ in the same result set.

This deduplication must use stable user and conversation identifiers, not display names.

Multiple residents can have identical names.

## 13.4. Section Visibility

When there are no matches in a section, hide that section rather than displaying a large empty container.

When there are no matches anywhere, display:

**„Няма намерени резултати.“**

Avoid decorative illustrations.

---

# 14. Search Behavior With Structured Filters

Structured entrance/floor/apartment filters describe **residents**, not chat groups.

Therefore, apply these filters only to the contacts discovery results.

Do not filter group chats by the addresses of their participants.

### Scenario A: Search by name only

Query:

**„Мария“**

Show:

```text
РАЗГОВОРИ

Мария Иванова
Последно съобщение...

КОНТАКТИ

Мария Георгиева
Вход Б

Мария Петрова
Вход А
```

### Scenario B: Filter by entrance only

No text query.

Selected filter:

**Вход А**

Show matching discoverable residents under:

**КОНТАКТИ**

Do not show unrelated conversations.

### Scenario C: Filter by entrance and floor

Selected filters:

- Вход А
- Етаж 3

Show residents matching both criteria.

### Scenario D: Text and structured filters together

Query:

**„Иван“**

Selected filters:

- Вход Б
- Етаж 2

Show contacts named Ivan that match the selected entrance and floor.

Existing matching conversations may remain in the separate „Разговори“ section based on the text query alone.

The structured filters do not alter the conversation search.

Keep the two result types clearly separated so this behavior is understandable.

---

# 15. Interaction With Existing Conversation Filters

The existing filters:

**Всички | Групи | Лични**

are used only for browsing conversations in Normal Mode.

Do not remove them permanently.

When entering Search Mode:

- Hide these three filters.
- Replace them visually with the contextual filters.
- Keep their current selected state in memory.

When returning to Normal Mode:

- Restore the three conversation filters.
- Restore their previous selected state.

Do not apply „Групи“ or „Лични“ to the unified search results.

Avoid mixing two unrelated filtering systems.

---

# 16. Contacts Screen Integration

The existing „Контакти“ screen remains accessible through the button next to „Разговори“.

Do not remove it.

The Contacts screen must continue to allow users to browse the residents in the currently selected building.

Reuse the same advanced filtering component:

- Вход
- Етаж
- Апартамент

However, the Contacts screen displays only residents, not conversations.

Its search field remains focused on finding residents.

Do not duplicate the filtering implementation.

Create reusable components or hooks so that the same filter logic works in both places.

Preserve the current Contacts layout and the existing Contact Details Bottom Sheet.

Do not redesign contact cards as part of this task.

Keep the existing „Създай група“ action in the Contacts section if it has already been implemented.

---

# 17. Search Mode and Keyboard Behavior

Search and filtering must work correctly on mobile devices.

When the search field receives focus:

- Enter Search Mode.
- Show the contextual filters.
- Display the system keyboard normally.

When the user taps a filter chip:

- Allow the input to lose focus.
- Dismiss the keyboard if appropriate.
- Expand the filter inline.
- Push the results downward.

Do not allow the keyboard to cover filter options.

The user must be able to scroll through expanded options when the list is long.

Use a reasonable maximum height for long option lists and scroll inside that portion if necessary.

Do not render an excessively tall panel containing hundreds of apartments.

When selecting a filter:

- Collapse the expanded options.
- Update results.
- Keep Search Mode active.

If the user resumes typing, the selected filters must remain active.

When the query is cleared, do not discard selected filters.

The user should exit Search Mode only when the query is empty, no advanced filters are active, and search is no longer focused or has been explicitly closed.

---

# 18. Search Performance

Filtering should feel immediate.

For locally available data:

- Update results as the user types.
- Avoid unnecessary expensive recomputations.

For backend-backed search:

- Debounce text input appropriately.
- Cancel or disregard outdated requests.
- Avoid displaying stale results from earlier queries.

Provide subtle loading feedback if requests take time.

Do not show a full-screen loading overlay for every keystroke.

If the search fails, show a compact retry/error state rather than pretending that no residents exist.

Handle empty data and missing optional profile fields gracefully.

---

# 19. Privacy and Access Control

This functionality operates within the currently selected building.

Never search or reveal unrelated users across the entire HomEvolve platform.

Only discoverable, authorized members of the building may appear in results.

Phone numbers and email addresses must not become visible by default.

### Critical: Apartment, Floor and Entrance Privacy

These filters must not expose hidden residential information.

Only use location attributes that the current user is authorized to use for resident discovery.

Do not make private apartment information searchable simply because it exists in the database.

Filtering results must respect the same authorization rules as displaying the corresponding location information.

A user must not be able to discover someone's private apartment through repeated filter queries when that information is not permitted to be disclosed.

Apply authorization on the backend, not only in the UI.

If the application's existing privacy rules do not permit apartment-based discovery, do not bypass them. Implement the UI and data flow so the feature can be enabled when an authorized discovery policy is defined.

---

# 20. Data and Building Context

All advanced filters must use the currently selected building.

When the selected building changes:

- Refresh available entrances.
- Refresh available floors.
- Refresh available apartments.
- Clear or reconcile filters that no longer belong to the selected building.
- Refresh contacts and conversation results.
- Prevent data from the previous building from appearing in the new building context.

Do not hardcode entrance, floor or apartment values in production logic.

Use existing building, apartment, membership and user data structures when available.

If backend integration is not ready, implement the UI with clearly identified mock data and reusable interfaces.

Do not claim that real search or authorization is working if the implementation only uses mock data.

---

# 21. Suggested Component Structure

Inspect the existing project and follow its component naming conventions.

Prefer reusable components such as:

- `UnifiedChatSearch`
- `SearchModeFilters`
- `InlineFilterChip`
- `InlineFilterOptions`
- `BuildingLocationFilters`
- `SearchResultsSection`
- `ConversationSearchResults`
- `ContactSearchResults`

Reuse the existing:

- `ChatListItem`
- `ContactListItem`
- `ContactDetailsSheet`

Avoid introducing an additional UI library solely to implement filter chips or expandable panels.

Use the existing framework, components and design system.

Keep search state and filtering logic separate from presentation components where practical.

---

# 22. Accessibility

All controls must be accessible.

Requirements:

- Comfortable touch targets.
- Proper button semantics.
- Accessible labels for filter controls.
- Expanded/collapsed state exposed to assistive technologies.
- Clear selected state beyond color alone.
- Sufficient contrast.
- Keyboard accessibility where applicable.
- Respect reduced-motion settings.

Avoid tiny text and low-contrast selections.

---

# 23. Acceptance Criteria

The implementation is complete when:

1. The normal Conversations screen looks the same as before.
2. The search field allows searching both conversations and residents.
3. Activating search displays contextual filters.
4. The standard conversation filters are hidden only during Search Mode.
5. The entrance filter expands inline.
6. The floor filter expands inline.
7. The apartment filter expands inline.
8. Expanded panels push results downward.
9. Expanded panels do not overlap results.
10. Only one filter panel is open at a time.
11. Selecting a value updates results immediately.
12. Selected values are visible in their chips.
13. Entrance, floor and apartment filters work together.
14. Invalid dependent filter selections are cleared correctly.
15. Text search and structured filtering can be combined.
16. Results are separated into „Разговори“ and „Контакти“.
17. Results do not unnecessarily duplicate the same person.
18. Existing conversations open normally.
19. Discovered contacts open the existing contact details component.
20. Advanced filtering works inside the Contacts screen as well.
21. Clearing the text query does not remove active advanced filters.
22. Exiting Search Mode restores the previous conversation filter.
23. Switching buildings refreshes filters and results correctly.
24. No existing chat layout or navigation is unintentionally changed.
25. The UI works well on typical mobile widths, including 360–393 px.

---

# 24. Final Design Instructions

The final result should feel like a natural extension of the existing HomEvolve Chat UI.

Do not turn the search interface into a separate complex screen.

Do not create a large advanced-search form.

Do not use Bottom Sheets, modals or floating overlays for location filtering.

The intended behavior is:

**Search → Contextual Filter Chips → Inline Expansion → Immediate Results**

The expanded filter panel must push the content below it downward.

Keep the design compact, readable, modern and visually consistent.

Prioritize the existing user-modified Figma design over generic UI templates.

**Implement only the requested search and filtering changes. Preserve the rest of HomEvolve.**