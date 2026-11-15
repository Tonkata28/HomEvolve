# Contacts refinement · 5 November 2026

Two existing Figma views updated: Contacts `421:892` and open-contact visual `432:1480`. The existing transparent modal target `432:2965` supports the representative Maria flow; it is not a new application page. Five temporary contact variants were removed following the user's explicit 1–2-view limit.

The user's modified Conversations `421:590` was read before editing and compares byte-for-byte with its final serialized tree. Its live shell, Sofia Sans, gradient and 40 px white surface corners were reused. Contacts has six alphabetical mock residents, 72 px borderless rows, 38 px avatars, 15 px names, 13 px authorized entrance examples and 16 px chevrons. Search is 42 px. The contact sheet is 248 px high with a 56 px avatar and 46 px primary action; unshared contact information and apartments are absent.

Final screenshots were inspected. The same frame was temporarily checked at 360, 375 and 393 px, then restored to 412 × 917. Text/row bounds and representative prototype reactions were checked. Navigation needed explicit responsive positioning during these layout checks; this is not a production responsive implementation. No additional QA frames were retained.

Prototype: Conversations Contacts button → directory; Maria row → overlay; X/outside closes; write → existing personal conversation. The separate open-sheet visual has return navigation on X/outside. Search, other residents, conditional shared phone/email, dynamic sheet height, native drag/keyboard/list scrolling, messaging and server permissions remain application work. The user narrowed the visual deliverable; those functional rules remain in specifications/contacts_ui_ux.md and main_spec.md. No browser/backend tests were run.
