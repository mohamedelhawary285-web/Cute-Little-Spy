# Feature Briefs

> **Status (2026-12-02, plan v2.2):** these briefs are the **functional requirements** (user
> stories and acceptance criteria), referenced as FB-001 … FB-014. Delivery is **hybrid** — the
> database leads each slice, then the slice is finished end to end — in phases P0–P4 with parallel
> tracks; see `docs/roadmap.md`. The specs to write are listed in `docs/implementation-plan.md` §7,
> and every requirement's release tier is in `docs/traceability.md`.
>
> FB-011 … FB-014 were added in v2.2. Parts of FB-001, FB-004 and FB-005 are superseded by ADRs
> 0002, 0005 and 0006, as noted at the top of each of those briefs. No requirement has been
> removed.

Original per-feature workflow (for reference):

```
/speckit-specify <paste the brief's "Specify input" section>
/speckit-clarify
/speckit-plan <paste the brief's "Plan notes" section>
/speckit-tasks
/speckit-analyze      # gate: zero CRITICAL issues
/speckit-implement
/speckit-converge     # gate: no unbuilt work left
/speckit-checklist
```

| # | Feature | Week | Depends on | Design needed from Claude Design |
|---|---|---|---|---|
| 001 | Foundation: tenancy, auth, roles, app shell | 1–2 | — | Design system, sign-in, invite accept, app shell (EN/AR) |
| 002 | Market data model and provenance | 3 | 001 | — |
| 003 | Company profile and competitor registry | 3 | 002 | Profile form, competitor list/detail |
| 004 | Data ingestion (uploads, mapping, jobs) | 4 | 002, 003 | Upload flow, column mapper, job status |
| 005 | AI extraction and review queue | 5 | 004 | Review queue, side-by-side source viewer |
| 006 | Analysis dashboard | 5–7 | 002–005 | All dashboard views, map, empty states |
| 007 | Exports (PDF and CSV) | 7 | 006 | PDF report layout (EN/AR) |
| 008 | Tenant admin | 4 | 001 | Members, invites, audit log |
| 009 | Platform admin | 6 | 001, 008 | Tenants, users, usage |
| 010 | Hardening and launch | P3 | all | — |
| **011** | **Field operations and store visits** | P2 | 002, 003 | Field shell, visit form, observation capture, review viewer |
| **012** | **Research projects** | P2 (UI R2) | 002, 003 | Project list, attach control, workspace (R2) |
| **013** | **AI Assistant** | P3 | 002–005 | Chat with citations, conversation history |
| **014** | **Reports, exports and scheduled reports** | P3 | 006 | PDF report layout (EN/AR), exports list |
