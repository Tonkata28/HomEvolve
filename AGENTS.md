# SmartHome project instructions

## Read first in every chat

Before planning or changing this project, read:
1. `specifications/design_spec.md` — the user's design constraints, feedback, current baseline, and unresolved work.
2. `specifications/main_spec.md` — product scope and functional requirements.

Briefly acknowledge the relevant constraints in the first progress update for design work. Do not recite the whole document. These instructions apply to this workspace; do not assume they are available in unrelated chats or projects.

## Preserve and refine

- User corrections normally request a targeted refinement, not a new design direction. Combine the strongest existing decisions with the requested improvement.
- Preserve dimensions, layout, typography, content, and behavior outside the requested change. Explicitly requested redesigns may change these; otherwise do not silently restyle the whole screen.
- Registration frames remain exactly **412 × 917** unless the user explicitly changes that requirement. Responsive implementation testing does not authorize resizing the Figma source frames.
- Inspect the live design before editing: the user may have changed it since the previous chat.
- Do not mistake an assistant-created version for user approval. Use the statuses in the design specification.

## Maintain the design specification

Whenever the user rejects, corrects, or refines a project design decision, update `specifications/design_spec.md` in the same turn. Update the relevant active rule and append a concise dated feedback entry: feedback, resulting rule, scope, and implementation status. Do not append contradictory instructions without resolving the active rule.

Record explicit preferences as confirmed, interpretations as proposed, and unfinished actions as pending. Supersede old rules when the user changes direction. Never infer blanket bans from one rejected example. This maintenance is already authorized; no extra confirmation is needed.

## Frontend design rules

- Use expressive, purposeful typography. No Inter, Roboto, Arial, or standard system stacks unless explicitly requested. The current SmartHome design uses Sofia Sans (live Figma font, see `specifications/design_spec.md`); verify Bulgarian Cyrillic. Before writing code read `specifications/code_kickoff.md`.
- Define semantic CSS variables before styling implemented UI. In Figma reuse appropriate variables/styles; do not alter shared tokens merely to restyle one screen.
- No purple-on-white defaults, generic blue accents, floating glass panels, pointless gradients, or excessive nested cards. Provider logos keep their authentic brand colors.
- Keep composition intentional, controls clear, and spacing consistent. Do not add promotional copy merely to fill space.
- For implemented UI, verify with Playwright at mobile and desktop widths, inspect screenshots, and exercise relevant interactions. For Figma-only changes, visually and structurally verify the actual edited frames; do not claim browser tests were run.
- Skills guide execution, but the user's explicit project preferences take precedence over generic skill aesthetics.

## Plan first

From 2026-11-14 every task follows `.claude/skills/skill-workflow/SKILL.md`: inspect, propose a plan, wait for the user's approval, then execute, verify and record. Only small, exactly described fixes may skip the plan.

From 2026-11-16 every plan and every "done" claim is also checked against `.claude/skills/reglament/SKILL.md` — the strict checklist for the „Джон Атанасов“ 2026/2027 regulation (admission conditions, scoring criteria, AI transparency, deliverables by 29.11.2026).

## Completion discipline

Finish authorized work when tools allow. Report exact changes and checks; disclose blockers and pending work. Never claim an external edit succeeded without evidence. Do not bypass tool limits or computer-use safety stops.
