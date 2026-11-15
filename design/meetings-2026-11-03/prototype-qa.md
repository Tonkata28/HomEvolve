# Figma prototype QA — 2026-11-03

Tested in the live Figma desktop presentation, not an implemented application:

- Opened the `Събрания · Предстоящо и история` flow.
- Clicked the 18 October history card; true overlay appeared over the unchanged list.
- Scrolled the sheet body; header and protocol footer stayed fixed, and the final follow-up status became visible.
- Tapped the handle; the same meeting expanded from 688 to 860 px height.
- Opened protocol; a separate full-screen document viewer replaced the sheet.
- Used viewer Back; returned to the meetings list.
- Reopened the meeting and dragged the handle downward; overlay dismissed and the source list remained visible.
- Corrected viewer toolbar safe-area spacing after inspection in the device preview.

Structural checks: ten 412 × 917 screens, ten unchanged source shell subtrees, 39 controls with read-back reactions, vertical overflow on the published/expanded/long bodies, no text outside the new parent bounds. Screenshots of all ten design frames reviewed.

Limits: document content is marked as sample data; no real PDF backend, document access control or online-meeting destination is implemented. Figma drag dismissal is simulated through a transparent swap target and delayed Close; mobile direction/velocity handling belongs to application implementation.
