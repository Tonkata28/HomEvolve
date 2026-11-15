# HomEvolve — Спокоен старт

30 October 2026. Independent proposal, not an approved replacement.

Figma: https://www.figma.com/design/5m1FfR3jGAiR8qgpm9bJjo/SmartHomeManager?node-id=80-21

Choice screen: https://www.figma.com/design/5m1FfR3jGAiR8qgpm9bJjo/SmartHomeManager?node-id=80-33

## Direction

Preserve the architectural subject, but place photography above tasks rather than behind text. One compact original logo; Manrope; restrained neutral actions; clear resident/manager choice. New local paint styles are namespaced `HomEvolve proposal/`; original shared variables are unchanged.

Source references: live shared Figma screens; original residential photograph `70:198` and logo `52:5`; earlier project comparison of borderless fields and social-button treatments; BuildingLink resident guide and Condo Control invitation-based onboarding reviewed in this chat. No claim of new visual inspection of the reference from the other Figma file. Original image licensing is inherited from the supplied file, not independently verified.

## Deliverables

13 editable mobile frames, 412 × 917, inside section 80:21 at y=2800. Two rows for the main flow and a third for supporting forms. Main navigation reactions and two prototype starting points are linked. `design.json` preserves the final editable node tree; `before.json` is the original snapshot; `screens` contains final 2x PNG exports. `HomEvolve-design.pdf` is a one-page canvas export for overview, not a paginated presentation.

## Checks and limits

All 13 final screenshots inspected. A temporary auto-layout shrink issue was corrected by restoring all 19 buttons to 364 × 54; final sizes re-read. Recursive visible-child bounds found zero overflow. Six original frame trees matched the snapshot; the original Options text changed concurrently in position and size, outside the agent's writes. That edit was retained.

This is a static navigation prototype, not working authentication or building management. Text fields, dropdowns, password visibility, email sending, social providers, data persistence and server permissions remain implementation work. No Playwright app tests claimed. Demonstration values are fictional: Lipa 12, Sofia, entrance A, four floors, eight apartments, HOME–2481. Add-object navigation returns to the illustrative list; it does not mutate data. Full validation/error/loading variants remain follow-up design work.

Visual assessment: hierarchy and readability substantially improved; photography is isolated; input/button styling consistent. Remaining limitations: compact raster logo detail, no keyboard-open variants, small text-link hit areas require expansion during implementation, full interactive states not covered.
