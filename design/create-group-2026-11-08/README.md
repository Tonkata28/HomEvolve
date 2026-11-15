# Create Group — Figma delivery

Scope: two full-screen steps, native editable Figma elements and representative prototype transitions. Original screens stay visually unchanged. Section 361:3314 is now named Раздел Общност.

Sample residents are illustrative. Names and location metadata are never a substitute for authorized application data. The creator is excluded from step-one selection and included in the final count.

Representative prototype scenarios:
- Contacts → selection; Back → Contacts.
- Zero / one selected: Next disabled. Two selected: Next enabled.
- Row and selected-chip removal show consistent state.
- Filters expand inline and push the list down; existing selections remain.
- Current matches: unchecked / partial / all selected bulk control.
- Details → Change / Back preserves chosen residents.
- Blank name disables Create. Valid name leads to new group chat.
- Creation error retains entered data; retry available.

Figma limitations: representative links do not implement real text search, native image selection, backend authorization, pagination or durable group creation. The current plan previously rejected variable-setting prototype actions, so use linked states rather than claiming dynamic data logic.

Status: design and representative prototype delivered; awaiting user assessment. Evidence is saved in verification.json and actual Figma PNG exports in this directory.



Delivered design structure (2026-11-08):
- Entry: existing Contacts 526:1474 → selection 591:1634.
- Two main steps: selection 591:1503 and details 591:2289; final participants include creator.
- Empty / one / two / filtered / bulk selection, three inline filter panels, retained-selection variants, required-name, loading, error and confirmation states.
- New conversation 591:2821; generated conversation-list examples 591:4463 and 591:4638.
- Alternative participant totals: 12 selected → 13 members; all 58 selected → 59 members.
- Main prototype: choose Maria and Ivan → Next → tap name field to simulate entered name → Create → loading → new conversation → Back to updated list.
- Filter demo starts from two selected: open filters → floor → filtered results → bulk select → 12 selected. Deselect current matches returns to two selected.

Prototype boundaries: linked representative states, not arbitrary dynamic selection/input. Individual row toggles are demonstrated for Maria and Ivan; search is a named sample starting from two selected. Native file picking is shown as an integration boundary, not a working upload. No backend, actual resident membership, native scrolling/swiping, clipboard, data persistence or browser interaction tests are claimed. Full application acceptance remains in create_group_flow.md. The design intentionally excludes main bottom navigation during creation.

Verification: actual Figma screenshots inspected; visible immediate text bounds checked across 31 screens/dialogs; all those roots belong to section 361:3314. Full screens remain 412 × 917; dialogs 340 × 210. Critical prototype reactions read back, including disabled Next/Create with no reactions, loading transition and matched-result deselection. The original Contacts design was preserved; only its Create Group destination changed.

Retained selection filter panels: 591:5006 / 591:5148 / 591:5290. All preserve 12 chosen residents, continue to 13-member details, and deselect only the ten matching residents. Camera actions on details states open the image-picker integration dialog. Source Contacts is 526:1265; earlier deleted Contacts IDs were not restored.

