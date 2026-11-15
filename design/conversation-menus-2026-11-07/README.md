# HomEvolve conversation menus

Delivered 2026-11-07 in Figma file 5m1FfR3jGAiR8qgpm9bJjo, section 361:3314 (Светла система - 02).

Start frames: direct context 536:2050, group context 536:2200, protected system context 536:2350, overflow 536:2500. All have named prototype flows. Sixteen native editable screens at 412 × 917; screenshots alongside this file.

The live source list 421:590 and opened chat 503:4251 were inspected before cloning. Their serialized visual trees remain identical; prototype source reactions were added. User's current photographic chat background, dark outgoing bubbles and composer are preserved.

38 added transitions were read back and every destination is in section 361:3314. Menu outside-click dismissal, duration/back, mute/unmute, confirmation/cancel, deletion, leaving, hiding/recovery and representative indicator routes are demonstrated. ON_PRESS approximates holding a row in Figma, while ON_CLICK opens the existing chat. Native long-press timing, desktop right-click, Escape/system-Back, screen reader semantics, all pin/unpin/read permutations, actual message search/next/previous, notification expiration and persistence are application work. Search and participant information are sample data, not connected account data.

All screenshots inspected; menu, confirmation, toast and information subtrees pass recursive bounds checks. No browser/backend tests were performed. Full readback: verification.json.
