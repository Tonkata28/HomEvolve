# HomEvolve — Create Group Flow

## Objective

Implement the complete **„Създай група“** flow in HomEvolve.

Users must be able to create a private group conversation with verified residents from the currently selected building.

The experience should be modern, compact, intuitive, and consistent with the existing HomEvolve design.

The flow consists of two screens:

1. **Избор на участници**
2. **Информация за групата**

Use the attached visual reference for the intended composition and interaction states.

**IMPORTANT:** Do not redesign the existing Conversations, Contacts, Chat Information, or Conversation screens.

Reuse existing components, typography, colors, and building-related search/filtering logic.

Primary color: `#0A4E81`.

---

## 1. Navigation

The existing **„Създай група“** action in the Contacts section should open the first step of the flow.

Use a full-screen interface rather than a narrow side panel or modal.

On the first screen, display:

- Back arrow.
- Title: **„Нова група“**.
- Search field.
- Toggle for structured filters.
- Selected participants.
- Resident selection list.
- Fixed bottom **„Напред“** button.

Do not show the main bottom navigation during group creation.

The second screen allows the user to enter the group name and optionally add a picture.

---

# 2. Step One — Select Participants

## Header

Use a compact header:

**← Нова група**

Preserve HomEvolve's existing typography and spacing.

Avoid large titles and decorative graphics.

## Search Field

Placeholder:

**„Търси съсед...“**

At the right side of the search field, include a compact `SlidersHorizontal` icon.

The search field searches by first and last name.

The filter icon reveals or hides the structured filtering controls.

Do not use a plus icon for opening filters because plus already means adding a participant.

## Contact Filters

Reuse the existing HomEvolve inline filtering component.

Supported criteria:

- Вход
- Етаж
- Апартамент

When filtering is enabled, display three compact chips directly below the search field.

Example:

**Вход А ▾ | Етаж 3 ▾ | Ап. ▾**

Tapping a chip expands its options **inline**.

The expanded options must push the content below downward.

Do not open:
- Bottom Sheets.
- Modals.
- Full-screen filter pages.
- Floating dropdowns overlapping residents.

Only one filter panel may be expanded at a time.

Update the filtered list immediately when a value is selected.

Entrance, floor, and apartment options must reflect the actual structure of the selected building.

The selected filters must remain active until explicitly changed or cleared.

---

# 3. Selected Participants

Below the search/filter controls, display a compact section only when at least one resident is selected.

Header:

**Избрани участници (N)**

On the right:

**Изчисти**

Below it, display a horizontally scrollable row of selected residents.

Each selected person should have:

- Small circular avatar or initials.
- A discreet remove `X`.
- Optional abbreviated name when space allows.

Example:

**[МИ ×] [ИП ×] [ЕГ ×] →**

Do not create large contact cards in this horizontal section.

### Removing Participants

Tapping `X` removes that person from the current selection.

The corresponding resident row must immediately change from selected to unselected.

The same state must be reflected everywhere in the interface.

Selected users must remain selected when:
- The search query changes.
- The filters change.
- A filter panel opens or closes.
- The user scrolls the list.

### Clear All

The **„Изчисти“** action removes all selected residents across all searches and filters.

If many residents are selected, use an appropriate lightweight confirmation to avoid accidental loss of the entire selection.

Do not confuse **„Изчисти“** with clearing the search filters.

---

# 4. Resident List

Display discoverable residents from the currently selected building.

Use the existing HomEvolve contact row design.

Each row should contain:

- Avatar or initials.
- Full name.
- Permitted entrance/floor information.
- A small selection control on the right.

Do not create individual large cards for every person.

Use comfortable spacing without wasting vertical space.

### Unselected State

Show a small `Plus` icon inside a subtly rounded, light-blue control.

### Selected State

Replace the plus with a `Check` icon using the primary blue palette.

### Interaction

Tapping anywhere on the resident row toggles selection.

Tapping an already selected resident removes them.

The right-side control and selected-participants row must use the same shared selection state.

Do not require users to tap only the small plus icon.

Use stable resident IDs, not names, to track selected people.

Exclude the current user from selectable residents because the creator is automatically included.

Only verified, authorized, discoverable residents of the selected building should be selectable.

---

# 5. Bulk Selection — Critical Feature

Above the resident list, display a compact header:

**Жители (N)**

On the right, place:

**☐ Избери всички**

This is a tri-state bulk-selection control.

It operates on **all residents matching the current search query and structured filters**, not just the rows currently visible on screen.

### State A — None Selected

Show an unchecked checkbox.

Label:

**Избери всички**

Tapping it selects all matching residents.

### State B — Partially Selected

Show an indeterminate checkbox.

Label:

**Избери всички**

Tapping it adds all remaining matching residents.

Do not deselect existing matches in this state.

### State C — All Selected

Show a checked checkbox.

Label:

**Отмени избора**

Tapping it removes all residents matching the current search/filter results from the selection.

### Important Example

The user:

1. Filters by **Вход А → Етаж 3**.
2. Selects all ten matching residents.
3. Changes the filter to **Вход Б → Етаж 2**.
4. Selects three additional residents.
5. Changes the filter back to **Вход А → Етаж 3**.
6. Taps **„Отмени избора“**.

Only the ten residents from the current result set should be removed.

The three residents selected from entrance B must remain selected.

### Additional Rules

- Never create duplicate selections.
- Do not automatically add residents who join the building after a bulk-selection action.
- Bulk selection is a one-time action over the matching residents at that moment.
- When no residents match, disable the bulk-selection control.
- If a large number of residents match, indicate the number clearly before applying the action.
- Do not unexpectedly clear existing selections when filters change.
- Selection logic must work with paginated or virtualized results, not only loaded visible rows.

The purpose is to make adding many residents quick while preserving precise individual control.

---

# 6. Step One — Continue Button

At the bottom, above the device safe area, display a fixed primary button:

**Напред →**

Use the existing HomEvolve primary button style.

The button must remain visible while the contact list scrolls.

The resident list must have sufficient bottom padding so its last rows are not hidden behind the button.

Require at least **two selected residents in addition to the creator**, resulting in a group of at least three people.

If fewer than two residents are selected, disable the Continue action.

When Continue is pressed, open Step Two.

Preserve the selected participants when navigating backward from Step Two.

---

# 7. Step Two — Group Information

Display a separate full-screen step using the existing HomEvolve visual language.

Header:

**← Нова група**

At the top, display a circular default group avatar.

Use a small `Camera` or `ImagePlus` action to allow the user to choose a group picture.

The picture is optional.

Below it, display:

**Име на групата**

Use a compact input consistent with existing HomEvolve forms.

The group name is required.

Do not create a group with an empty or whitespace-only name.

### Participant Preview

Display:

**Участници (N)**

Show selected residents in a compact horizontal avatar list.

Include the creator in the final participant count.

Add a discreet action:

**Промени →**

This returns to Step One with all selections preserved.

Do not make users restart the process to change a participant.

### Create Button

At the bottom:

**Създай група**

Use the primary blue button style.

The action is enabled only when:

- The group has a valid name.
- The minimum participant requirement is satisfied.

On successful creation:

1. Create the group using the existing backend/data layer.
2. Include the creator automatically.
3. Store the selected member IDs.
4. Use the chosen picture or default group avatar.
5. Open the newly created group conversation.
6. Make it available under the existing **„Групи“** and **„Всички“** conversation filters.

Prevent duplicate submissions while creation is in progress.

Show appropriate error feedback if group creation fails.

---

# 8. Design Direction

Follow the latest user-approved HomEvolve design.

Use:

- The existing soft blue gradient.
- Primary blue `#0A4E81`.
- Clean white or softly translucent content surfaces.
- Compact rounded controls.
- Small, consistent circular avatars.
- Lucide icons.
- Moderate typography.
- Comfortable whitespace.
- Clear selected and unselected states.

The first step should visually resemble the existing Contacts directory, adapted for multiselection.

Do not make the screen feel crowded.

Avoid:
- Oversized avatars.
- Large bold headings.
- Excessive pill buttons.
- Decorative building illustrations.
- Heavy shadows.
- Unnecessary dividers.
- Individual contact cards.
- Huge checkboxes.
- Excessive nested containers.

Use the attached reference for overall hierarchy, not as a pixel-perfect replacement for existing HomEvolve styles.

---

# 9. Privacy and Security

Only users authorized for discovery in the currently selected building should appear.

Entrance, floor, and apartment filtering must respect the application's location-data permissions.

Do not expose private apartment information through search results or filtering.

Do not allow unauthorized users to be added through modified client-side requests.

Validate selected member IDs and the current user's permissions on the backend when creating the group.

If the selected building changes during the flow, do not silently reuse participants from another building.

---

# 10. Reusable Components

Inspect the existing project before making changes.

Reuse the current search and filtering components where possible.

Suggested component structure:

- `CreateGroupScreen`
- `MemberSearch`
- `BuildingLocationFilters`
- `SelectedMembers`
- `SelectableContactRow`
- `BulkSelectControl`
- `GroupDetailsStep`
- `GroupAvatarPicker`

Use a single source of truth for selected member IDs.

Keep filter state separate from member-selection state.

Avoid new UI dependencies unless genuinely necessary.

---

# 11. Acceptance Criteria

The implementation is complete when:

1. „Създай група“ opens the member-selection screen.
2. Search works within the selected building.
3. The filter button reveals the existing inline filters.
4. Filter panels push content down rather than overlapping it.
5. Users can be selected by tapping the contact row or plus control.
6. Selected residents show a checkmark.
7. Selected residents appear in the horizontal selected-members section.
8. The `X` removes a selected resident.
9. „Избери всички“ selects all current matching residents.
10. Partial selection displays an indeterminate state.
11. „Отмени избора“ deselects only current matching residents.
12. Selections from other filters are preserved.
13. Changing filters never automatically selects or deselects residents.
14. „Изчисти“ removes all selections.
15. „Напред“ requires at least two selected residents.
16. The second step allows a group name and optional picture.
17. The selected participants can be edited without losing progress.
18. Group creation uses actual selected member IDs.
19. The newly created group opens as a conversation.
20. All existing HomEvolve screens remain visually unchanged.

**Implement only the Create Group flow and its required reusable components. Do not redesign the rest of HomEvolve.**