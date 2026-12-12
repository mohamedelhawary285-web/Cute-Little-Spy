# Decisions, Conflicts and Actions — Authoritative Tracker

**Version:** 1.8 · **Date:** 2026-12-11 · This file is the single registry for decision IDs,
conflicts and open actions. Where any other document disagrees with it, this file wins.
Decisions **D1–D56** · conflicts **C1–C16** · actions **A1–A25**.
**§6.1** is the normative approval-tier table · **§6.2** the verified Git baseline ·
**§7.1** the product owner's approvals of record.

**v1.1 added** D35–D45 (the P0 implementation design and the three-implementer delegation model),
conflict C10, and actions A13–A19. Decisions marked *Accepted (forced)* are consequences of rules
the constitution already makes non-negotiable; they are recorded for traceability, not as new
choices. Decisions marked **Proposed** need a product-owner answer before Gate 0 sign-off.

**v1.2 (consistency pass, 2 Dec)** records the product owner's selections of 2 December on research
projects, AI providers and the hosting region (§1, evidence column); corrects conflict **C7** to
name constitution **1.4.0**, the only version that exists on disk; restates **A6** against plan
**v2.3**; downgrades **D35, D44 and D45** from *Accepted* to *Proposed*,
because their ADRs (0010, 0011) are still `Proposed` and they ride on A6 and C7; adds **D46**
(R1 AI-provider implementation scope) and **D47** (dark-mode default); adds actions **A20** and
**A21**; and adds §6, the Phase-0 blocking classification for every open action.

> ## ✅ PHASE 0 AUTHORISED — P0 Day 1 is Thu 3 Dec 2026
>
> The product owner approved **all five Phase 0 entry criteria** on **Wed 2 Dec 2026**, and all four
> **Gate 0 decision criteria** with them. Evidence of record: **§7.1**.
>
> **Approved:** A6 (plan v2.3) · C7 (constitution 1.4.0 ratified) · C1, C2 (baseline; D13/D16
> Reserved permanently) · C6 (two-tier split) · C11 (Gate 0 **Thu 17 Dec 2026**, R1 **Thu 4 Feb
> 2027**, R2 **Thu 18 Mar 2027**) · A18 (D41, D42, D43) · A19 (D40) · A20 (D46) · A21 (D47).
>
> **Still open and explicitly outside that approval:** **C9 / A4** (PDPL and data residency — gates
> **customer data**) · **A17** (branch protection, needs its own authorisation and P0.2) ·
> **A2, A5, A8** (the product owner's external actions, Gate 0 criteria) · **A1**, **A3**, **A10**,
> **A14**, **A15**, **A16**, **A22**.
>
> **C3, C4, C5 and C8 are adopted with the baseline but NOT closed**, at the product owner's
> explicit confirmation. Each keeps its row in §3 and may be amended.

### What approving plan v2.3 did and did not do

Approving plan v2.3 (action **A6**) adopted the planning baseline and the recorded resolutions of
**C1–C8 and C11**. It does **not** approve every open decision in §1, and two conflicts are
explicitly **outside its scope**: **C9** (residency — the customer-data gate, **A4**) and
**C10 / D40** (a Gate 0 item, **A19**).

Of the conflicts A6 does adopt, only **C1, C2, C6 and C11** gate the start of Phase 0. **C3, C4,
C5 and C8** are recommendations adopted with the baseline: they are calendar and identifier
restatements that no P0 work package depends on, so they do not block entry — and they are **not
closed silently**, each keeping its own row and status in §3.

Decisions whose closing action was **A18** (D41, D42, D43), **A19** (D40), **A20** (D46) or **A21**
(D47) did **not** close with A6, and would have remained open had A6 been given alone. The product
owner gave all four as separate approvals on the same day, which is why they read **Accepted** in §1
with **A18–A21** rather than **A6** as their source. **§6.1** states all four tiers; §6 classifies
every open action.

## 1. Decision registry

Status: **Accepted** (product owner has decided) · **Proposed** (needs approval) ·
**Reserved** (ID in use elsewhere, content unknown).

The **Source** column names the evidence for an *Accepted* status. "PO 2 Dec (readiness
instruction §3C)" refers to the product owner's written selections in the Phase-0 readiness
instruction of 2 December 2026, which is the evidence of record for D25, D26, D30 and D47.

| ID | Decision | Status | Source |
|---|---|---|---|
| D1 | Environments: dev, staging, prod, all `eu-central-1`. Dev and prod exist; **staging is blocked on the Pro plan** | Accepted, revised v2.2 | PO 30 Nov + D29 |
| D2 | ~~Next.js **14.2.35** pinned, React 18, Node 22. Upgrade on the constitution's trigger, as its own spec~~ · **SUPERSEDED by D54 on 2026-12-11.** The trigger D2 carried fired (unpatched 2026 advisories against 14.x, no backports) and the move was taken while `apps/web` still did not exist, so no migration and no separate upgrade spec were needed. Node 22 survives D2 unchanged. The ID stays reserved and is never reassigned | **Superseded** | PO 30 Nov → superseded by PO 11 Dec, ADR 0012 |
| D3 | AI: Anthropic Claude is the **default** provider; architecture is provider-independent. Default ≠ only implemented provider — see D26 and D46 | Accepted, revised by D26 | PO 30 Nov |
| D4 | Resend for all outbound email; sender `no-reply@littlecutespy.app` | Accepted, extended by D33 | PO 30 Nov |
| D5 | Store original currency; convert to tenant base currency via tenant-maintained rates | Accepted | PO 30 Nov |
| D6 | One user may belong to many tenants, one active at a time, different role per tenant | Accepted | PO 30 Nov |
| D7 | GPS from spreadsheet lat/lng, JPEG/WebP photo metadata, manual pin. KML/GeoJSON deferred | Accepted | PO 30 Nov |
| D8 | Product owner supplies 2–3 realistic files per data type | Accepted — **open, due Thu 3 Dec**, see A1 (the previous "now overdue" wording was wrong; the due date has not passed) | PO 30 Nov |
| D9 | Repo root is the nested `Cute-Little-Spy/` folder | Accepted | PO 30 Nov |
| D10 | Browser never queries Postgres. All data flows web → api → Postgres; Supabase JS for auth only | Accepted | v2.1 |
| D11 | Domain `littlecutespy.app`; prod on the apex, `dev.` and `staging.` subdomains; HTTPS only | Accepted | PO 30 Nov |
| D12 | **Hybrid delivery**: foundation first, then end-to-end feature slices | Accepted | ADR 0001 |
| D13 | **Reserved** — ID used by the lost plan v3; content unknown | Reserved | see C2 |
| D14 | Every AI-extracted record starts `pending_review`; auto-approve is per-tenant opt-in | Accepted, superseded in part by D27 | ADR 0001 |
| D15 | Scope trim: positioning map, gap list, monthly usage page, history viewer, ownership transfer deferred | Accepted, folded into R2 | ADR 0001 |
| D16 | **Reserved** — ID used by the lost plan v3; content unknown | Reserved | see C2 |
| D17 | Production readiness and platform admin before the pilot | Accepted, dates restated by C5 | ADR 0001 |
| D18 | The API connects as least-privilege `api_user`, which may only assume `authenticated` | Accepted | ADR 0001 |
| D19 | Membership and role are read from the database on every request; the JWT membership hook is dropped | Accepted | ADR 0001 |
| D20 | The API owns invitation tokens and sends them through the Resend API | Accepted | ADR 0001 |
| D21 | The service role is used only to create the invited auth user on acceptance | Accepted | ADR 0001 |
| D22 | Gmail is for account ownership and test inboxes only; a gmail.com sender is impossible | Accepted (was v2.1 "D12") | PO 30 Nov |
| D23 | Claude Code is engineer and reviewer; local `qwen3-coder:30b` implements within Principle IX | Accepted (was v2.1 "D13") | PO 30 Nov |
| D24 | **Six roles**: Platform Super Admin, Company Owner, Company Admin, Analyst, Field Supervisor, Viewer, with region/store assignment scope | **Accepted** | PO 2 Dec (A6) · v2.2 · ADR 0002 |
| D25 | Research projects are **shared across the whole tenant** and are optional organisational containers, **never** a security or tenant boundary. The project filter may only **narrow** what a caller already sees; it can never widen tenant access. No RLS policy consults `project_members`, and **no project-level membership restriction on access exists** unless separately approved | **Accepted** | PO 2 Dec (readiness instruction §3C) · ADR 0003 |
| D26 | Provider-independent AI. The product owner selected **all three intended providers — OpenAI, Anthropic and Google Gemini** — not an Anthropic-only implementation; AWS Bedrock remains a configuration switch for EU residency. Purpose-based routing and fallback through one adapter; **AI Chat is in the MVP**. Anthropic remains the **default**. The implementation and testing depth per release is **D46** | **Accepted** | PO 2 Dec (readiness instruction §3C) · ADR 0004 |
| D27 | One review lifecycle for **all** sources. Spreadsheet imports and manual entries also require review; auto-approve is off by default and never applies to field submissions | **Accepted** | PO 2 Dec (A6) · v2.2 · ADR 0005 |
| D28 | One authoritative invitation workflow; Supabase `inviteUserByEmail` is not used | **Accepted** | PO 2 Dec (A6) · v2.2 · ADR 0006 |
| D29 | Three environments with promotion dev → staging → prod; production data is never used for unfinished development testing | **Accepted** | PO 2 Dec (A6) · v2.2 · ADR 0007 |
| D30 | **Hosting region selected: EU / Frankfurt** (Supabase `eu-central-1`, Bunny Magic Containers Frankfurt). This records the **region selection only**. It is **not** a confirmation of Saudi PDPL compliance and **not** an approval of international personal-data transfers. The legal and data-residency approval remains a **gate before any customer data is loaded** (conflict C9, action A4) | **Accepted for the region; residency/legal basis still Proposed** | PO 2 Dec (readiness instruction §3C) · v2.2 |
| D31 | Saudi Sunday–Thursday working calendar; all milestones fall on a Thursday | **Accepted** | PO 2 Dec (A6) · v2.2 |
| D32 | Two release tiers: **R1 Pilot Core** and **R2 MVP Complete**. The *structure* is what D32 decides; the *dates* are rebaselined by **C11** to **R1 Thu 4 Feb 2027** and **R2 Thu 18 Mar 2027**, because the original Thu 28 Jan / Thu 11 Mar assumed a Wed 2 Dec Phase 0 start that did not happen | **Accepted** | PO 2 Dec (A6 + C6); dates per C11 |
| D33 | Resend is configured in three places (Supabase SMTP, FastAPI runtime, GitHub Actions environment secrets) with separate dev and prod keys | **Accepted** | PO 2 Dec (A6) · v2.2 |
| D34 | This file is the authoritative decision registry; plan v2.2 supersedes v2.1 and the lost v3 | **Accepted** | PO 2 Dec (A6) · v2.2 · ADR 0009 |
| D35 | The P0 implementation design in `docs/design/p0-*.md` is the design of record for P0, including its contract-stability positions and its CI guards (migration manifest, OpenAPI freeze, generated schema docs) | **Accepted** | PO 2 Dec (A6) · v2.3 · ADR 0010 |
| D36 | `memberships.role` is a **five**-value enum; Platform Super Admin is a `platform_admins` row and never a membership | Accepted (forced) | v2.3 · ADR 0010 |
| D37 | Audit is **two** tables: `audit_log` with `tenant_id NOT NULL`, and `platform_audit_log` for actions that have no tenant | Accepted (forced) | v2.3 · ADR 0010 |
| D38 | `app.has_membership(tenant)` is added beside `app.is_member(tenant)`, so the API can distinguish 403 (not a member) from 423 (tenant suspended) | Accepted (forced) | v2.3 · ADR 0010 |
| D39 | Invitation acceptance by a person with no account is **two calls**; the service-role exception of D21 is not widened | Accepted (forced) | v2.3 · ADR 0010 |
| D40 | Store-level (`location`) assignments ship in **P2**, not P1. P1 delivers region assignments only, because `locations` does not exist until P2.1 | **Accepted** | PO 2 Dec (A19 / C10) · v2.3 |
| D41 | The Supabase **Data API is disabled** (exposed schemas: none) in all three projects, and `anon` holds no privileges in `public` | **Accepted** | PO 2 Dec (A18) · v2.3 · ADR 0010 |
| D42 | Supabase-sent auth emails (magic link, reset, confirmation) use **one bilingual template**; API-owned emails are localised per recipient | **Accepted** | PO 2 Dec (A18) · v2.3 · ADR 0010 |
| D43 | `pgtap` is installed by migration in **all** environments, production included | **Accepted** | PO 2 Dec (A18) · v2.3 · ADR 0010 |
| D44 | **Three local implementer models** — Qwen Code, GLM-5.3, Nemotron 3.5 Super VL — with ownership split by stack layer. Claude Code remains engineer, reviewer and the only accountable author. Extends D23 | **Accepted** | PO 2 Dec (A6 + C7) · v2.3 · ADR 0011 |
| D45 | Every delegated change passes **`/sparc:reviewer`** and then Claude Code's own review before a pull request is opened | **Accepted** | PO 2 Dec (A6 + C7) · v2.3 · ADR 0011 |
| **D46** | **R1 AI-provider implementation scope.** All three selected providers — **Anthropic, OpenAI and Google Gemini** — are implemented as adapters, registered in `ai_provider_config`, covered by adapter contract tests and available for routing and fallback **in R1**. **Anthropic stays the default** for every purpose. Bedrock (Frankfurt) stays a configuration switch. R2 adds no new providers; it adds per-purpose tuning and the usage-detail UI. Reconciles D26 with the former roadmap text that deferred OpenAI and Gemini to R2 | **Accepted** | PO 2 Dec (A20) · v2.3.1 |
| **D47** | **Theme: dark mode is the default; light mode is supported.** Both themes ship in R1, driven by design tokens with a per-user preference persisted on `profiles`, and both are covered by the visual-regression and accessibility suites in EN and AR. Surfaced as an undocumented requirement during the Phase-0 readiness audit | **Accepted** — requirement and design deliverable both confirmed | PO 2 Dec (A21) |
| **D48** | **Sign-in is proxied through the API.** Password and magic-link sign-in go through `/auth/sign-in`, `/auth/magic-link` and `/auth/password-reset` rather than the browser calling Supabase Auth directly, so the per-address and per-origin failed-attempt limits of FR-021/021a/021b/021c can be enforced in code. The Supabase Password Verification Attempt hook that would do this in-database is **Teams/Enterprise only**; this project runs Free and Pro. The browser keeps Supabase JS for refresh, `getSession` and `signOut`, and an ESLint rule bans `signInWithPassword` in browser code | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `p0-auth-and-contract.md` §2 |
| **D49** | **Refused access is recorded separately, and never to the tenant that was probed.** `security_events` is a third, operator-side table — never a tenant's audit row. It records the four refusals the **application** decides (not a member, role refused, out of assigned scope, identifier belongs to another tenant); nothing it records appears in the targeted tenant's `audit_log` (FR-048); `target_tenant_id` carries no foreign key so a probe at an identifier that was never issued still records (FR-047); and refusals the data store produces by filtering rows are **not** recorded, because counting them needs an existence check FR-003 forbids (FR-046a) | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `architecture/security.md` §6 |
| **D50** | **`actor_id` becomes `ON DELETE RESTRICT`** on both `audit_log` and `platform_audit_log`, replacing `ON DELETE SET NULL`. Erasure can then never collapse two erased people into one anonymous `NULL` actor, so FR-045 holds without exception and an erased person stays a distinguishable actor. Erasure pseudonymises the profile and disables the account; the `auth.users` row is retained, never deleted (FR-045a) | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `p0-core-schema.md` §8 |
| **D51** | **Six integrity triggers the design of record does not carry**: `app.tg_membership_change_guard` (counts owners `FOR UPDATE`), `app.tg_withdraw_assignments_on_role_change` (withdraws live scope on re-role away from Field Supervisor, auditing each withdrawal), `app.tg_membership_no_platform_admin` and `app.tg_platform_admin_no_membership` (mutual exclusion, enforced on both sides so `app.accept_invitation` cannot bypass it), `app.tg_region_no_cycle` (cycle and 8-level depth guard) and `app.tg_assignment_role_guard` (an assignment only for a Field Supervisor). `app.tg_columns_immutable` is generic and already in `p0-core-schema.md`, so it is **not** part of D51 | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `p0-foundation-tables.md` §3, §4, §6, §7 |
| **D52** | **No cache on the authorization path in P0 or P1.** `active_tenant()` reads membership and role from the database on **every** request. This narrows — does not contradict — the “optional 30-second cache” that `multi-tenancy.md` §3 permits, and removes the only window in which FR-008's “next action” could mean “up to 30 seconds later”. `profiles.last_tenant_id` is never consulted as an authorization input; it is a UI convenience only, and carries a `comment on column` saying so | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `architecture/multi-tenancy.md` §3 |
| **D53** | **Six problem slugs added** to the frozen foundation contract before Gate 0, none of them in the design of record: `region_hierarchy_invalid` (422, with a `reason` of `cycle`, `depth` or `cross_tenant`), `region_in_use` (409), `assignment_target_not_yet_supported` (422, store-level scope until P2 — D40), `assignment_role_invalid` (422), `platform_admin_conflict` (409) and `redirect_not_allowed` (400). The fourteen active slugs already in `p0-auth-and-contract.md` §4 are unchanged and the two P2 slugs stay reserved, giving twenty-two named types of which **twenty** are active in P0. Freezing all of them before Gate 0 means the client's error handling does not change shape when regions, assignments and the proxy land | **Proposed** | Raised by `/speckit-plan` 3 Dec · spec `001` · **awaiting PO answer** · amendment **applied** to `p0-auth-and-contract.md` §4 |
| **D54** | **Next.js 16.5.x (Active LTS) is the frontend baseline, scaffolded directly — superseding D2.** With it: React **19.3**, next-intl **v4.17.x**, Tailwind **v4**, TypeScript ≥ 5.1 `strict`, Node 22 (unchanged). `cacheComponents` / `"use cache"`, the React Compiler and every `experimental.*` flag are **off**, each needing its own decision. `proxy.ts` replaces `middleware.ts` and inherits its prohibition verbatim: session refresh and locale routing only, never authorization. Taken because D2's trigger had fired (14.x unsupported, 2026 advisories unpatched — including an SSRF reported against self-hosted `next start`, which is this project's production path) **and** because `apps/web` did not yet exist, making the change free and preventing spec 010's two screens from being written twice | **Accepted** | **PO 11 Dec** · ADR **0012** · constitution **1.5.0** |
| **D55** | **Exact pins are retained and paired with automated patch-only uptake.** Pins stay exact and the `overrides` setting in `pnpm-workspace.yaml`-asserted so nothing drifts; a Renovate/Dependabot job opens a patch-release PR and auto-merges on a green gate. This **replaces** D2's "weekly advisory review", which was a workaround for being unpatchable — reviewing advisories you cannot act on is not a control. Minor and major bumps stay manual and reviewed | **Accepted** | **PO 11 Dec** · ADR **0012** |
| **D56** | **API authentication requires `api_user` (P0.9); the worker must connect as `service_role` (not `api_user`) because it runs without a client identity.** `api_user` is `login noinherit` and may assume `authenticated` alone, so a request's identity is established per transaction — a client session that assumes the role with **no claims** is a client with **no membership**, and the `security definer` functions' caller guards refuse it rather than exempting it (migration `0040`). The worker holds no client identity and computes for any tenant, so it connects as `service_role`: the role that holds `BYPASSRLS`, and therefore the trusted execution those guards exempt. **Raised by the product owner as "D48"; recorded as D56 because D48 is already in use for the sign-in proxying decision, and a decision ID is never reused or reassigned** | **Accepted** | **PO 11 Dec** · migration **0040** |

## 2. Decision-ID crosswalk

Two sessions issued decision numbers on 30 November without a shared registry, so D12 and D13 were
each used twice.

| ID | Plan v2.1 used it for | ADR 0001 (plan v3) used it for | Resolution in v2.2 |
|---|---|---|---|
| D12 | email identities | hybrid delivery | **D12 = hybrid delivery** (an accepted ADR outranks a plan table); email identities → **D22** |
| D13 | coding assistants | unknown (lost) | **D13 reserved**; coding assistants → **D23** |
| D16 | — | unknown (lost) | **D16 reserved** |

Reserved IDs are never reassigned. If the product owner can recall what D13 and D16 were, they are
restored to those numbers; otherwise they stay reserved so that older references remain readable.

## 3. Conflicts requiring product-owner decision

| # | Conflict | Recommendation | Status |
|---|---|---|---|
| **C16** | **SC-004 is ill-posed: it compares a per-company row count against a set-wide total, so no implementation can satisfy it as worded.** `spec.md:297` requires "**100%** of figures on both screens resolve by drill-through to a list of approved records whose count equals the count the figure reports", and `contracts/ui-contract.md:100` repeats it as "**must equal** — a mismatch is a defect, not a rounding artefact". But `supabase/migrations/0036_analysis_aggregates.sql:264-269` builds every `record_counts` value as a **comparison-set-wide scalar** — `prices` is `sum(records)` across all companies, `presence` is `sum(locations)`, and `companies`, `features` and `market_share` are set-wide `count(*)` cardinalities — while the drill-through is **per-company by construction** (`drill_through_target` takes one `company_id`). **Measured on the committed seed:** `record_counts.prices` = **8** against per-company `records` of `{2,1,2,2,1}`; `record_counts.presence` = **5**. A per-company drill-through returning 2 rows cannot equal 8, so the identity fails for every multi-company comparison — i.e. every real one — **with or without** spec `004`'s endpoint, and independently of **C15**. Worse, three of the five keys have no per-figure quantity to compare at all: `FeatureRow` carries `cells` + `own_position` and `MarketShareFigure` carries `approved` + `share_pct` (`apps/api/src/api/schemas/analysis.py:76-83`, `:102-105`), neither holding a count, and `companies` is not a drill-through dimension in any contract. Found 12 Dec while correcting spec 010 **T029**, whose own recorded blocker was a different and also-false claim | **Restate SC-004 at two levels, which is what the shipped data actually supports.** (1) **Per-company leaf identity:** a figure's per-company drill-through row count equals that figure's own per-company count — `figures.prices[cid].records` (`schemas/analysis.py:95`) and `figures.presence[cid].locations` (`:179`), which already exist and are already asserted present for every price entry by `test_comparison_figures.py:677-679`. (2) **Roll-up identity:** `record_counts[dimension]` equals the sum of those per-company counts across the set. **Level (2) is verifiable today with no endpoint and no C15 ruling, and it currently HOLDS** — measured 12 Dec: `record_counts.prices` 8 == `sum(figures.prices[*].records)` 8, and `record_counts.presence` 5 == `sum(figures.presence[*].locations)` 5 — so asserting it is a green regression guard against a roll-up drifting from its own parts, not a bug report. For `features`, `market_share` and `companies`, either add a per-company count to the figure or **scope SC-004 explicitly to the figures that have one**; claiming "100% of figures" while three carry no comparable quantity is the defect. **Recommended:** restate SC-004 as the two-level identity, scoped to `prices` and `presence` until a per-company count exists for the others | **APPROVED — PO 12 Dec 2026: restate at two levels, as recommended. CLOSED and applied the same day.** SC-004 now reads as the two-level identity — **roll-up** (`record_counts[dimension]` equals the sum of the per-company counts the same response reports) and **drill-through** (each company's own count equals the rows its drill-through returns, fetched as the caller) — scoped to the dimensions carrying a per-company count, `prices` (`records`) and `presence` (`locations`). `features`, `market_share` and `companies` are explicitly outside the identity until a per-company count exists for them; that remains open as a future scope item, not a defect. **Propagated to six sites:** `specs/010-comparison-and-dashboard/spec.md` (SC-004 itself), `contracts/ui-contract.md` §6, `quickstart.md` V4, `research.md` R4's rationale, `packages/py-core/src/py_core/domain/analysis.py`'s `drill_through_target` docstring (which had stated the unsatisfiable identity as its own contract), and the comment at `supabase/migrations/0036_analysis_aggregates.sql:261` — permitted because 0036 is **not yet on `origin/main`**, so the forward-only rule does not bind it; the change is comment-only and the DB gate was re-run. **Level (1) is now asserted in CI** by `apps/api/tests/integration/test_drillthrough_counts.py` and passes (measured: prices 8 == 8, presence 5 == 5). **Level (2) stays unasserted**, gated on **C15** delivering a drill-through endpoint — recorded against spec 010 **T029** item (4), whose gate is now that endpoint alone, no longer a criterion defect |
| **C15** | **Two binding documents define incompatible market-data read surfaces, and a spec cited one while naming the other.** `docs/architecture/api-contracts.md:47` defines `GET /companies/{id}/{dimension}` — a per-company dimension sub-resource — marked **`S` = contract frozen, safe for frontend integration** (v1.1, 2 Dec), with `:48` adding `/companies/{id}/{dimension}/{record_id}/history`, and `docs/traceability.md:23-26` (rows 7–10) using the same shape. But `specs/004-market-data-model/contracts/http-api.md:19-26` defines a **flat** `GET /{dimension}` and `GET /{dimension}/{id}` with **no** per-company sub-resource, and a different dimension vocabulary — `features`, `market-share`, `revenue`, `headcount` against the architecture's `product-features`, `market-shares`, `revenues`, `headcounts`. **How it propagated:** `specs/010-comparison-and-dashboard/research.md:384` (R15) cited the architecture surface and **attributed it to spec `004`**; spec 010's **T036a** inherited the attribution, and the code followed the architecture doc — `drill_through_target` (`packages/py-core/src/py_core/domain/analysis.py:165-190`) emits `/companies/{company_id}/{dimension}` with unhyphenated figure keys (`market_share`), matching neither artifact's vocabulary cleanly. It has **zero callers, zero tests and no export**, so both gates pass with the defect in place. Found 12 Dec while correcting spec 010's **T029**, whose recorded blocker turned out to be a different, also-false claim (that the frozen response envelope names no drill-through field; it returns `filters` verbatim precisely so a drill-through can be reconstructed — `apps/api/src/api/schemas/analysis.py:203-205`, `data-model.md:80`) | **The registry already settles the freeze question, so this is cheaper than it looks.** `contracts/stable.txt` contains **neither** shape — no market-data dimension route is in the stable set — and `contracts/openapi.foundation.json` holds 5 paths, none of them companies. So `api-contracts.md:47`'s `S` marker is an intention the registry does not confirm (the **A24** pattern exactly), and **correcting either document breaks no freeze and needs no deprecation window.** Decide one of two. (a) **The flat spec-004 shape wins** — `api-contracts.md:47-48` and `traceability.md:23-26` are rewritten to `GET /{dimension}?company_id=`, and the per-company sub-resource is withdrawn. Cheaper in code (one route family, filterable as 004 already specifies) and spec 004 is the artifact closest to the tables. (b) **The per-company shape wins** — spec 004's contract gains the sub-resource and its dimension slugs are reconciled to the architecture's plural forms. Preserves the frontend-facing document the `S` marker advertised. **Recommended: (a)**, because spec 004's contract is the one with implemented tables and RLS behind it, the flat shape is what its problem rules and role matrix are written against, and nothing frozen depends on the sub-resource. Under **either** option, `research.md` R15's attribution must be corrected and the dimension vocabulary unified in one place, or this drift regenerates | **RAISED 12 Dec 2026 — open, needs a product-owner ruling.** Blocks the row-count half of spec 010 **T029** (SC-004) and the re-tick of **T036a**, both of which now record this conflict as their gate. Does **not** block the rest of T029: the `record_counts`-coverage assertion needs no endpoint and is writable today. No code or contract was changed pending the ruling, because picking a shape silently is what produced the drift |
| **C1** | D12/D13 used for two different decisions | Adopt the crosswalk in §2 | **APPROVED — PO 2 Dec.** Crosswalk adopted |
| **C2** | **Plan v3 was lost.** A session on 30 Nov produced a plan v3 (decisions D12–D21, ADR 0001). A later write from a different session overwrote `implementation-plan.md` with v2.1, discarding it. ADR 0001 survived on disk; the claude-flow memory store is empty, so the full text is unrecoverable. D13 and D16 are gone. **Recovery limitation confirmed 2 Dec:** at the time v3 was lost, and right up to the initial commit on 2 December, the repository had **no commits at all** — so there was no git history, no reflog and no stashed object to recover v3 from, and `implementation-plan.md` had only ever existed as a working-tree file. Recovery is therefore impossible by any technical means, not merely difficult. The first commit (`08bb76c`) preserves everything from that point forward but cannot reach back | Adopt **plan v2.3 plus the surviving ADRs (0001–0011) as the authoritative baseline**; v2.3 reinstates every decision ADR 0001 names. **D13 and D16 stay Reserved** and are never reassigned, because their original contents are unknown and will not be reconstructed. Confirm nothing else from v3 is missing (**A12**). **Cause: a forced file write that bypassed the modification-time guard; future writes to shared docs use the guard (ADR 0009), and A13 has now ended the no-history condition that made the loss unrecoverable** | **APPROVED — PO 2 Dec.** Baseline = plan v2.3 + ADRs 0001–0011; **D13 and D16 Reserved permanently** |
| **C3** | Gate 3 is Jan 9 in one planning update and Jan 29 in plan v2.1. **Both are weekend days** (Sat and Fri) | Gate 3 is a single dated Thursday gate, **now Thu 4 Feb 2027** under **C11** (it was Thu 28 Jan before the rebaseline). Jan 9 does not fit a final gate at any scope and most likely referred to a different milestone; it is not treated as Gate 3 | **Adopted with the baseline (A6, PO 2 Dec) — not closed.** May be amended |
| **C4** | O5 means design deliverables (due Dec 4) in one document and pilot customers (due Dec 31) in another | **O5 = design deliverables** (**A8**); pilot customers become **A9**. Rationale: the design date was a later decision and design is on the critical path for Track C | **Adopted with the baseline (A6, PO 2 Dec) — not closed.** May be amended |
| **C5** | D17 puts the pilot on Jan 12, which the expanded scope cannot support | Internal pilot on **staging from Sun 24 Jan 2027**; customer pilot on production from **Sun 7 Feb 2027**, after Gate 3 (both rebaselined by **C11**; they were Sun 17 Jan and Sun 31 Jan) | **Adopted with the baseline (A6, PO 2 Dec) — not closed.** May be amended |
| **C6** | D15 trimmed scope to protect Jan 29; this revision adds field operations, research projects, AI chat, reports and a third environment | Two tiers, **nothing dropped**. Dates per **C11**: **R1 Thu 4 Feb 2027**, **R2 Thu 18 Mar 2027**. Alternative: one release at R2 with no pilot in between. **Approving C6 approves the two-tier structure; the dates come from C11** — the two are listed separately so that approving the split is not mistaken for approving a Thu 28 Jan R1, which is no longer reachable | **APPROVED — PO 2 Dec.** Two-tier structure accepted; dates from C11 |
| **C7** | Two different constitutions were both numbered 1.2.0, and the plan, project plan and ADR 0011 refer to **1.4.0** while this tracker previously recommended publishing **1.3.0**. **Investigated 2 Dec:** exactly one constitution exists on disk, `.specify/memory/constitution.md`, at **1.4.0**, complete and internally consistent — it carries Principle I's `anon`/Data-API baseline, the five-value membership enum and the two-table audit split, and Principle IX's three-implementer model with the `/sparc:reviewer` gate. **1.3.0 was never published as a file**: it exists only as the "from" version in 1.4.0's Sync Impact Report. The copy that had been staged in git's index was the **unfilled Spec Kit template** (`[CONSTITUTION_VERSION]` placeholders), not a 1.3.0 document, and with no commits there was no history holding one either; the initial commit deliberately recorded the working tree, so `origin/main` now carries the real 1.4.0. The architecture depends on 1.4.0: the P0 design set, `api_user` (D18), the five-value enum (D36), the audit split (D37) and the delegation model (D44, D45) all cite rules that only 1.4.0 states | Publish **1.4.0** as the one authoritative version. It supersedes both 1.2.0 documents and the unpublished 1.3.0 intermediate; **1.3.0 is recorded as skipped, never published**. Every document now references 1.4.0 and no document references 1.3.0. The file is the final candidate and is **unchanged in substance by this consistency pass** — publication is the product owner's ratification under the constitution's own amendment rule, and the first commit (**A13**, now done — `08bb76c`) is what makes the published version recoverable | **RATIFIED — PO 2 Dec.** Constitution **1.4.0** is published; 1.3.0 recorded as skipped |
| **C8** | Design tokens and the sign-in/app-shell screens were both due Thu 3 Dec. **D47** has since widened the token deliverable to **two complete themes**, and **A8** is the Gate 0 criterion with the longest external lead time | **Tokens and the EN/AR type scale, for both themes, first** (enough to unblock Track C); **full screen set by Gate 0, Thu 17 Dec 2026** (rebaselined by C11 from Thu 10 Dec). Needs an answer on its own timetable rather than at approval, because the deliverable is immediate | **Adopted with the baseline (A6, PO 2 Dec) — not closed.** Both-theme tokens are A8/A21; full screen set by Gate 0 |
| **C9** | Saudi PDPL residency versus EU hosting | Keep EU/Frankfurt for the pilot with the appropriate transfer basis; revisit before any customer requiring in-Kingdom residency. **The EU/Frankfurt region selection in D30 does not satisfy this**: selecting a region is not a compliance determination | **Needs approval before customer data is loaded — tier 4: explicitly OUTSIDE A6's scope** |
| **C11** | **The Phase 0 window lapsed before its entry criteria were met.** P0 was planned as Wed 2 Dec → Thu 10 Dec (7 working days), but E1–E4 (A6, C7, C1/C2, C6) were not recorded on Wed 2 Dec and are still open, so **no P0 work package started and Dec 2 was not a P0 working day.** Holding Thu 10 Dec would require either starting without approval or compressing seven working days into fewer, and the compression would fall on testing. Every downstream milestone inherits the slip, and the dates inside **D32** (R1 Thu 28 Jan, R2 Thu 11 Mar) assumed the Wed 2 Dec start | **Rebaseline by one working week, keeping every phase duration intact.** P0 day 1 = the first Saudi working day after all five entry criteria are recorded; **Gate 0 Thu 17 Dec 2026** (firm provided approval lands on or before **Tue 8 Dec** — later than that and everything moves another week). Cascade: Gate 1 **Thu 31 Dec 2026**, Gate 2 **Thu 21 Jan 2027**, Gate 3 / **R1 Thu 4 Feb 2027**, Gate 4 / **R2 Thu 18 Mar 2027**; internal pilot on staging **Sun 24 Jan 2027**, customer pilot **Sun 7 Feb 2027**. Every gate still falls on a Thursday and every phase still starts on a Sunday (**D31** holds), and the delivery capacity to R1 stays at **42 working days** — identical to the original. **This buys no scope relief** (risk R2 is unchanged); it only states when the clock actually started. Full arithmetic in `implementation-plan.md` §10.3 | **APPROVED — PO 2 Dec.** Gate 0 Thu 17 Dec 2026 · R1 Thu 4 Feb 2027 · R2 Thu 18 Mar 2027 |
| **C14** | **The plan mandates pnpm; the repository runs npm — and D55's enforcement mechanism does not exist.** The constitution's Technology Constraints say "**pnpm workspaces**", P0.1c requires "**pnpm pinned via `packageManager`**", `pnpm-workspace.yaml` is committed, and **D54/D55** state that exact pins are "re-asserted through **the `overrides` setting in `pnpm-workspace.yaml`**". But the repository has **`package-lock.json`** and **no `pnpm-lock.yaml`**; root `package.json` has **no `packageManager` field**; and **pnpm is not installed** on the development machine. So the mechanism D55 names as its anti-drift guarantee cannot currently run. Found 11 Dec while closing **A24**, immediately before T001a would have scaffolded `apps/web` — scaffolding under either manager without deciding would have committed the project to it by accident. The npm lockfile is most likely incidental, from installing the Supabase CLI during database work, and it is **live**: `db:start`, `db:reset`, `db:test` and `db:verify` all run through it | **Decide one of two.** (a) **Adopt pnpm as the plan already says** — install pnpm, add `packageManager`, generate `pnpm-lock.yaml`, remove `package-lock.json`, and re-verify the database gate, since the Supabase CLI moves from the incidental npm tree to the pnpm one. Keeps D54, D55 and P0.1c as written; costs one careful migration of tooling that currently works. (b) **Amend to npm** — the constitution, P0.1c, D54 and D55 change, the `overrides` setting in `pnpm-workspace.yaml` becomes `overrides`, and `pnpm-workspace.yaml` is replaced by npm workspaces. Cheaper today, but it rewrites a constitution clause and two decisions to match an artefact nobody chose. **Recommended: (a)**, because the plan, the committed workspace file and both decisions already assume pnpm, and only the lockfile dissents | **APPROVED — PO 11 Dec: option (a). DONE and verified the same day.** pnpm **12.29.0** installed and pinned via `packageManager`; `pnpm-lock.yaml` generated; **`package-lock.json` removed** (a copy was taken before deletion); root `package.json` pins `supabase` **3.6.0**, `@supabase/ssr` **0.12.7** and `@supabase/supabase-js` **2.120.0** with no carets; `db:verify` now calls `pnpm run` rather than `npm run` internally. **Database gate re-verified through pnpm and PASSES**: migration guard OK (39 migrations, forward-only), `supabase db reset` clean, pgTAP **35 files / 550 tests, Result: PASS**. The Supabase CLI binary resolves through pnpm as an optional dependency, so no build-script allowance was needed. **One correction this surfaced:** pnpm 12 **no longer reads the `pnpm` field in `package.json`**, so D54/D55's stated mechanism — `pnpm.overrides` — does not exist in this major; `overrides` now live in **`pnpm-workspace.yaml`**, and nine documents were corrected to say so. **Not done, deliberately:** `apps/web` is still unscaffolded at the product owner's instruction, so **T001a remains open** — but it is no longer blocked by this conflict |
| **C13** | **The charting library differs between the architecture and spec 010, and both are in force.** `architecture/frontend.md` §1 has named **Apache ECharts** as the architecture default since v1.0, and §3 and §3a build on it — RTL axis inversion in shared wrappers, and theme-aware palettes from the token build. `specs/010-comparison-and-dashboard/plan.md` specifies **Recharts** under its own **R11**, chosen partly because SVG text inherits `dir`, which matters for Arabic, and justified in its §VII as "the smallest adequate chart library, with the heavier decision deferred". **Pre-existing; not created by D54** — surfaced during the Next.js 16 propagation because spec 010 was retargeted at the same time. Two libraries in one frontend means two RTL wrappers, two theme palettes and two bundles | **Decide one of three.** (a) ECharts wins and spec 010's R11 is withdrawn; (b) Recharts wins and `frontend.md` §1, §3 and §3a are rewritten, which also revisits the ECharts-based RTL and theming plan; (c) **recommended as the cheapest correct option** — Recharts stands as an explicit, recorded spec-010-local exception under R11, ECharts remains the architecture default, and the heavier decision is taken in the first spec that needs what ECharts offers and Recharts does not. Under (c) `frontend.md` §1 must say so, because an architecture document that names one library while a live spec ships another is the phantom-version failure **C7** exists to prevent | **APPROVED — PO 11 Dec: option (c).** Recharts stands as an explicit, recorded spec-010-local exception under **R11**; **Apache ECharts remains the architecture default**; the heavier decision is deferred to the first spec needing what ECharts offers and Recharts does not. **T039 is unblocked.** `frontend.md` §1 and `specs/010/plan.md` both state the exception, and `recharts@3.11.3`'s React peer range was confirmed against `react@19.3.1` under **A24** |
| **C12** | **The Supabase project allocation cannot satisfy FR-017.** `implementation-plan.md` §8 put dev and prod on the two Free slots and Pro on staging. **Breached-password checking is a Pro feature**, so production on Free cannot refuse a password that appears in breach data — the requirement would be unmet in the one environment holding real credentials. The same project needs Pro before the pilot anyway for daily verified backups (**A3**). Found while planning spec `001`, 2026-12-03 | **Production moves to Pro** before the customer pilot or before it stores any real customer credential or data, whichever comes first. Dev stays Free with the 10-character minimum as its whole enforced policy. **No product-side breach checker.** Carried as a Gate 3 / R1 exit criterion and a hard precondition of the customer pilot, so the pilot cannot start on Free | **APPROVED — PO 3 Dec 2026**, together with **A23**. Recorded in spec `001` FR-017, FR-017a, SC-015 and in `roadmap.md` §3 and §5 |
| **C10** | **P1 cannot deliver store-level assignment scope.** `roadmap.md` §3 has P1 exit on "assignment scope enforced at API and SQL", and FB-001 describes region *and* store assignments, but `user_assignments.location_id` needs a composite foreign key to `locations`, which migration order puts in P2.1 (27 Dec). A column with no foreign key is how a cross-tenant reference gets created, so P0 blocks store targets with a CHECK until P2 adds the key | Adopt **D40**: P1 ships **region** assignments only, enforced at API and SQL; `POST /assignments` returns 422 for `scope_type: "location"` until P2.3; the Gate 1 exit criterion is reworded to "region assignment scope enforced at API and SQL". Nothing is dropped — store scope moves to P2 with the table it depends on | **APPROVED — PO 2 Dec (A19).** D40 accepted; Gate 1 exit reworded to region scope |

## 4. Open actions

Dates are Saudi working days (Sun–Thu).

| ID | Action | Owner | Due | Blocks |
|---|---|---|---|---|
| **A1** | Supply 2–3 realistic files per data type (pricing, catalogue, branch list with lat/lng, store photos, PDF report) | Product owner | Thu 3 Dec | parser and AI extraction work in P2 |
| **A2** | Register `littlecutespy.app`, confirm registrar/DNS access, publish Resend SPF, DKIM and DMARC records | Product owner | Thu 3 Dec | Gate 0 email test |
| **A3** | Upgrade the Supabase organisation to **Pro**; delete the paused Sydney project; then staging can be created | Product owner | Thu 17 Dec | staging, Gate 1 exit, backups |
| **A4** | Confirm whether Saudi PDPL in-Kingdom residency applies to pilot customers, and record the lawful transfer basis for EU hosting (C9). **The EU/Frankfurt region selection in D30 does not satisfy this action**: selecting a region is not a compliance determination | Product owner | Thu 17 Dec | **loading customer data** — a hard gate, not a Phase 0 or Gate 0 item |
| **A5** | Create Resend dev and prod API keys; enter them in the two Supabase projects and in GitHub Actions environment secrets (`development`, `production`) — **the product owner enters key values; Claude never handles them** | Product owner | **Thu 3 Dec** | invitation emails, Gate 0 |
| **A6** | **Approve or amend plan v2.3** (the proposed planning baseline, `implementation-plan.md` v2.3.2). The approval must **explicitly reference v2.3**. **Scope of the approval:** it adopts the recorded resolutions of **C1–C8 and C11**, and the decisions that ride on it (D35, D44, D45). It does **not** cover **C9** (residency — the customer-data gate, A4) or **C10 / D40** (a Gate 0 item, A19), nor **D41–D43** (A18), **D46** (A20) or **D47**'s design deliverable (A21). Of the conflicts it does adopt, only **C1, C2, C6 and C11** gate the start; **C3, C4, C5 and C8** are recommendations adopted with the baseline and keep their own rows below. Four tiers in `implementation-plan.md` §10.1.1 · **CLOSED — approved by the product owner on 2 Dec 2026**, naming v2.3 and adopting C1–C8 and C11, with C9, C10, A18, A19, A20 and A21 explicitly confirmed as remaining outside the approval | Product owner | **Tue 8 Dec** (was Thu 3 Dec — the hard deadline to hold Gate 0 on Thu 17 Dec, per C11) | **Closed.** Phase 0 is authorised; P0 Day 1 is **Thu 3 Dec 2026** |
| **A7** | Confirm the GPU VRAM available for `qwen3-coder:30b` (decides Q4, Q8, or no local model). **Superseded in scope by A16**, which covers all three implementers | Product owner | Thu 10 Dec | delegation plan in `ai-dev-workflow.md` |
| **A8** | Deliver design tokens and the EN/AR type scale (C8). **Extended by D47:** the token set must carry **both a dark theme (default) and a light theme** from the start, because retro-fitting a second theme after components exist is a repaint of every screen | Claude Design | Thu 3 Dec | Track C; Gate 0 "design tokens approved" |
| **A9** | Name the pilot customers and confirm the pilot window (was "O5"/"O8" pilot item) | Product owner | Thu 31 Dec | pilot onboarding |
| **A10** | Create the AI provider accounts and keys. **Widened by D26/D46:** this now covers **three** accounts — Anthropic, OpenAI and Google Gemini — not one, plus the Bedrock Frankfurt path if D30's residency position tightens. Keys are entered by the product owner into the environment-scoped GitHub secrets; Claude never handles key values | Product owner | Thu 17 Dec | AI extraction and chat in P2/P3; the P2.6 eval harness across all three providers |
| **A11** | Decide the scheduled-reports question: R2 or dropped | Product owner | Thu 14 Jan | R2 scope |
| **A12** | Confirm whether anything else from the lost plan v3 is missing, and the content of D13 and D16 if recalled (C2) | Product owner | Thu 10 Dec | decision registry completeness |
| **A13** | ~~The repository has zero commits. Make the initial commit and push `main` to `origin`~~ · **DONE 2026-12-02.** Commit `08bb76c` — 338 files, 60,321 insertions — pushed to `origin/main`, which now matches local HEAD exactly. Secret scan clean before committing; the **working tree** was committed deliberately, because git's index held the unfilled Spec Kit constitution template and committing the index alone would have recorded a blank constitution. Nothing was force-pushed and no history was overwritten | Claude Code, on the product owner's instruction | Thu 3 Dec | **Closed.** Risk **R15** is retired. **A17** (branch protection) is now unblocked, but still needs the CI workflow from P0.2 to exist before its checks can be made required |
| **A14** | Install the **GitHub CLI** (`gh`) and authenticate it | Product owner | Thu 10 Dec | issues, milestones, the project board, and every PR automation in `.claude/skills/github-*` |
| **A15** | Install the three local implementers and record their **exact model tags** (Qwen Code, GLM-5.3, Nemotron 3.5 Super VL), then smoke-test each on a trivial task | Product owner | Thu 10 Dec | all delegation; until then Claude Code writes everything |
| **A16** | Confirm **total GPU VRAM** and whether more than one of the three models can be resident at once (extends A7) | Product owner | Thu 10 Dec | whether delegation is parallel or sequential — see risk R13 |
| **A17** | Configure **branch protection** on `main` with the required status checks listed in `design/p0-monorepo-and-ci.md` §7 | Product owner | Thu 10 Dec | Gate 0; depends on A13 |
| **A18** | Decide **D41, D42 and D43**: Data API disabled, one bilingual template for auth emails, `pgtap` present in production · **CLOSED — all three approved by the product owner on 2 Dec 2026**: D41 Data API disabled, D42 one bilingual auth template, D43 `pgtap` in all environments | Product owner | Thu 10 Dec | **Closed.** Gate 0 sign-off item cleared ahead of time |
| **A19** | Approve or amend **D40 / C10**: region-only assignment scope in P1 · **CLOSED — approved by the product owner on 2 Dec 2026.** D40 accepted; the Gate 1 exit criterion reads region scope | Product owner | Thu 10 Dec | **Closed.** P1 scope and the Gate 1 exit wording settled |
| **A20** | Approve or amend **D46**: all three providers (Anthropic, OpenAI, Gemini) implemented, registered and adapter-tested in **R1**, with Anthropic as the default — rather than OpenAI and Gemini deferred to R2 as the roadmap previously said. Consequences in the approvals register · **CLOSED — approved by the product owner on 2 Dec 2026.** All three providers in R1, Anthropic default | Product owner | Thu 10 Dec | **Closed.** P2.6 and P3.2 scope settled; A10 now needs three accounts |
| **A21** | Confirm **D47**'s design consequence: Claude Design delivers **dark (default) and light** token sets in A8, and both themes enter the visual-regression and accessibility suites · **CLOSED — confirmed by the product owner on 2 Dec 2026.** Dark (default) and light token sets both delivered in A8 | Product owner + Claude Design | **Thu 17 Dec** (with Gate 0, per C11) | **Closed.** A8's scope is now two themes |
| **A22** | **Confirm the official Saudi public-holiday calendar for Dec 2026 – Mar 2027, and the Ramadan working-hours policy.** The roadmap previously asserted that no public holiday falls in the planning window; **that was wrong**. **Founding Day is 22 February** and **Mon 22 Feb 2027 is a working day** in the Sun–Thu week. **Ramadan 1448 is expected to begin in February 2027** (statutory reduced hours) with **Eid al-Fitr expected around mid-March 2027**, possibly on or beside the rebaselined R2 date. Exact Eid dates come from official announcement and cannot be fixed in advance. **Scope of the impact: none on P0–P3 or R1** — all three events fall after R1 (Thu 4 Feb 2027) — so only **P4's 30 working days and the R2 date** need recounting | Product owner | **Thu 14 Jan 2027** (before Gate 3, so P4 can be recounted while there is time to act) | **P4 capacity and the R2 date.** Not a Phase 0, Gate 0, Gate 1 or Gate 2 item |
| **A24** | **Pin every JavaScript dependency exactly, and confirm the real peer ranges, before the lockfile is written. Not frontend-only** — two of the packages in scope (`@supabase/supabase-js` and the Supabase CLI) sit on the **Python API test path**, which is why the pinning belongs in P0.1c behind a green gate rather than in a documentation pass. Frontend peers: `next-intl`, `@supabase/ssr`, TanStack Query and TanStack Table against `next@16.5` and `react@19.3`, read from each package's own metadata rather than from secondary sources. D54's table states the intent; the lockfile is the evidence. Also confirm the resolved `next` version in the CI assertion. **And pin the three live caret ranges in root `package.json`** — `@supabase/ssr` `^0.12.7`, `@supabase/supabase-js` `^2.120.0`, `supabase` (CLI) `^3.6.0-beta.19` — which contradict **D55** and P0.1c's "no frontend dependency carries a range" and the pinned-Supabase-CLI criterion. Pre-existing (P0.1c has not run) but live, and `@supabase/ssr` is on this action's list anyway · **VERIFICATION DONE 11 Dec** against each package's own registry metadata; see the resolved table in §4.1. It found **three corrections to D54's intent**, which is precisely why this action existed: **next-intl's current line is 4.17.x, not 4.14.x** (4.14 came from a secondary source and was propagated into thirteen documents before this check — all now corrected); `react`/`react-dom` resolve to **19.3.1**, so "19.3 exact" needed a patch digit; and the **Supabase CLI has a stable 3.6.0**, so the repository's `^3.6.0-beta.19` was pinning a pre-release. **Remaining to close:** write the exact pins into the manifests, which happens with the scaffold | Claude Code | **Before spec 010 T001a scaffolds `apps/web`** | **T001a and every frontend task after it.** Not a Gate 0 item |
| **A25** | **Investigate nonce-based Content Security Policy under Turbopack and record the result as a decision.** ADR **0012** deliberately left CSP open rather than assuming it: no reliable current guidance was found when D54 was taken, and none was invented. Without an ID it would not be tracked, which is why this row exists. It applies to the `web` deployable only. Must close **before P0 ships**, and the outcome is a decision record whichever way it goes — including "no CSP in P0, with reasons" | Claude Code | **Before P0 ships** | The `web` deployable's security posture. Not a Gate 0 item |
| **A23** | **Upgrade the production Supabase project to Pro, enable leaked-password protection, and verify that a breached password is refused on all three password-setting paths** — invitation first sign-in, password reset, password change. **Approved by the product owner on 3 Dec 2026** (conflict **C12**): production on Pro before the customer pilot or before it holds any real customer credential or data, whichever comes first; development stays on Free with minimum length only; staging's plan is unchanged and governed by **A3**; **no product-side breach checker is to be built**. Until it is done, spec `001` FR-017 is **not** recorded as satisfied | Product owner | **Before the customer pilot (Sun 7 Feb 2027), and before any real customer credential or data enters production** | **Gate 3 / R1 exit and the customer pilot — blocking.** Not a Phase 0, Gate 0, Gate 1 or Gate 2 item |

### 4.1 A24 verification — the resolved JavaScript pin set, 2026-12-11

Read from each package's **own registry metadata**, not from secondary sources. This table is the
evidence **D54** deferred to it: D54 stated the intent, and where the two disagree **this table
wins** and D54's row is corrected to match (it has been). Versions are what resolved on 11 Dec;
D55's patch-only automation moves the patch digits from here, and the lockfile remains the record.

| Package | Exact pin | Peer declaration, as published | Verdict |
|---|---|---|---|
| `next` | **16.5.1** | `react`/`react-dom`: `^18.2.0 \|\| ^19.0.0` | OK with 19.3.1. `babel-plugin-react-compiler` is an **optional** peer, so React Compiler being off (**D54**) simply means not installing it — no placeholder needed |
| `react`, `react-dom` | **19.3.1** | `react-dom` → `react@^19.3.1` | OK. **Correction:** D54 said "19.3 exact", which is not an exact version |
| `next-intl` | **4.17.2** | `next`: `^12 \|\| ^13 \|\| ^14 \|\| ^15 \|\| ^16`; `react`: `… \|\| ^19.0.0` | OK. **Correction:** D54 said **4.14.x**, taken from a secondary source. 4.14 is not the current line |
| `tailwindcss` | **4.3.5** | — | OK, and v4 as D54 requires |
| `@supabase/ssr` | **0.12.7** | `@supabase/supabase-js`: `^2.114.0` | OK with 2.120.0. Declares **no** `next` or `react` peer, so Next.js 16 raises no conflict here |
| `@supabase/supabase-js` | **2.120.0** | — | OK. Caret dropped (**D55**) |
| `supabase` (CLI, dev) | **3.6.0** | — | **Correction:** the repository pinned `^3.6.0-beta.19`, a **pre-release**. 3.6.0 is stable |
| `@tanstack/react-query` | **5.108.7** | `react`: `^18 \|\| ^19` | OK |
| `@tanstack/react-table` | **9.3.1** | `react`: `>=18` | OK. Note the major is **9**, not the 5 the Query package is on |
| `recharts` (spec 010 only, **C13**) | **3.11.3** | `react`: `… \|\| ^19.0.0`; also `react-is` | OK. `react-is@19.3.1` must be installed alongside |
| `react-is` | **19.3.1** | — | Required by `recharts` |
| `@types/react` / `@types/react-dom` | **19.3.3** / **19.3.0** | — | OK |
| `eslint` | **10.16.0** | — | OK: `eslint-config-next@16.4+` supports ESLint 10 |
| `eslint-config-next` | **16.5.1** | ESLint 9+ | OK, and tracks `next` |

**What this cost:** the wrong `next-intl` number reached thirteen documents before A24 ran, because
every writer in the propagation faithfully used the figure in its brief and the brief carried a
secondary source. The lesson is the one A24 encodes — *a version in a decision record is an
intention until a registry confirms it* — and it argues for running this check **before** a
propagation pass, not after.

## 5. Legacy open-item crosswalk

Plan v2.1 used O1–O7; external updates referred to O5 and O8. Those identifiers are retired in
favour of the A-series above, which cannot collide with decision IDs.

| Old | Was | Now |
|---|---|---|
| O1 | register domain, DNS access | A2 |
| O2 | sample files | A1 |
| O3 | delete paused Sydney project | folded into A3 |
| O4 | Gmail address for service accounts | closed — supplied 30 Nov (D22) |
| O5 | **collision**: design deliverables *or* pilot customers | design → A8; pilot customers → A9 (see C4) |
| O6 | Supabase Pro upgrade | A3 |
| O7 | GPU VRAM | A7 |
| O8 | Resend API key configuration, due **Thu 3 Dec** | A5 |

## 6. Phase-0 blocking classification

Every open action in §4, classified once. "Verified" says whether a completion or status claim was
checked against evidence during the 2 December readiness audit, rather than taken from a document
that asserts it.

Classes: **BLOCKS-P0** (Phase 0 cannot start) · **GATE-0** (required before Gate 0 exit) ·
**LATER-PHASE** (required before a later phase or gate) · **CUSTOMER-DATA** (required before
customer data is loaded) · **NON-BLOCKING** (preparation; no gate depends on it) · **DONE**
(complete, with evidence).

| ID | Class | Due | Verified against evidence | Note |
|---|---|---|---|---|
| **A6** | ~~BLOCKS-P0~~ → **DONE** | Approved **Wed 2 Dec**, six days ahead of the Tue 8 Dec deadline | **Closed with evidence:** written approval of 2 Dec 2026 naming **v2.3**, adopting C1–C8 and C11, and explicitly confirming C9, C10, A18–A21 as outside its scope | C1, C2, C6, C7 and C11 all approved with it. **Phase 0 authorised; P0 Day 1 = Thu 3 Dec 2026** |
| **A13** | ~~BLOCKS-P0~~ → **DONE** | Thu 3 Dec | **Was confirmed open** (`git log`: *"your current branch 'main' does not have any commits yet"*, 333 files uncommitted), then **executed and verified**: commit `08bb76c`, 338 files, pushed; `git rev-parse HEAD` equals `git rev-parse origin/main`; the pushed constitution reads 1.4.0 | **Closed with evidence** — the only such action in this audit. Risk R15 retired. Unblocks A17 |
| **A2** | **GATE-0** | Thu 3 Dec | Open — not verifiable from the repository; DNS is external | Gate 0's email criterion needs SPF/DKIM/DMARC published **and** Resend domain verification. External propagation lead time is the reason C11 leaves float before Thu 17 Dec |
| **A5** | **GATE-0** | Thu 3 Dec | Open — and confirmed clean: a secret scan over all 333 candidate files found no key material, so no Resend key has leaked into the repository | Gate 0's email criterion cannot pass without the keys |
| **A8** | **GATE-0** | Thu 3 Dec for tokens and the type scale (**both themes**); full screen set by **Thu 17 Dec** under C11 | Open — `apps/web/design/tokens.json` does not exist; no `apps/` tree exists at all | Extended by **D47** to two themes. The Gate 0 criterion with the longest external lead time, which is why **C8** needs an answer separately from A6 |
| **A17** | **GATE-0** | **Thu 17 Dec** (rebaselined with Gate 0 by C11) | Open — no `.github/` directory exists, so none of the required status checks exist yet to be made required. **A13 is now done, so A17 is unblocked** and waits only on the P0.2 workflow | Check names are in `design/p0-monorepo-and-ci.md` §7 |
| **A18** | ~~GATE-0~~ → **DONE** | Approved **Wed 2 Dec**, 15 days early | **Closed:** D41, D42 and D43 all approved as recommended | Gate 0 criterion **X-j cleared**. The engineering that implements them is still P0.3a and P0.5 |
| **A19** | ~~GATE-0~~ → **DONE** | Approved **Wed 2 Dec** | **Closed:** D40 approved; the Gate 1 exit criterion reads *region* assignment scope | Gate 0 criterion **X-k cleared**. P0.3f may ship the `location_id` CHECK as designed |
| **A20** | ~~GATE-0~~ → **DONE** | Approved **Wed 2 Dec** | **Closed:** D46 approved — all three providers in R1, Anthropic default | Gate 0 criterion **X-l cleared**. **A10 now needs three provider accounts, not one** |
| **A21** | ~~GATE-0~~ → **DONE** | Confirmed **Wed 2 Dec** | **Closed:** D47 confirmed — dark (default) and light token sets both in A8 | Gate 0 criterion **X-m cleared**. **A8's deliverable is now two complete themes** |
| **A15** | **LATER-PHASE** (P1) | Thu 10 Dec | Open — two of three model tags are unconfirmed (`ai-dev-workflow.md` §7) | Implementer involvement in P0 is near-zero by design; delegation starts in P1 |
| **A16** | **LATER-PHASE** (P1) | Thu 10 Dec | Open — supersedes A7 in scope | Decides sequential vs parallel delegation (risk R13) |
| **A3** | **LATER-PHASE** (P1/P2) | Thu 17 Dec — unchanged, and now **tighter in sequence**: P1 starts Sun 20 Dec under C11, so staging must exist by the Gate 0 date | Open — the staging Supabase project does not exist (`infrastructure.md` §2) | Blocks P1.7, Gate 1 exit and Gate 2's "Pro plan active" |
| **A1** | **LATER-PHASE** (P2) | Thu 3 Dec | Open — **and D8's status line is wrong**: it calls A1 *"now overdue"*, but §4 gives it Thu 3 Dec, which has not yet passed on 2 Dec | Blocks P2.6 parsers and AI extraction, **not** P0 |
| **A10** | **LATER-PHASE** (P2) | Thu 17 Dec | Open — widened from one account to three by D26/D46 | Blocks P2.6 and P3.2 |
| **A9** | **LATER-PHASE** (P3) | **Thu 14 Jan 2027** (was Thu 31 Dec; moved off the Gate 1 date and kept ahead of P3's Sun 24 Jan start under C11) | Open | Blocks pilot onboarding (P3.8), not Gate 0 |
| **A11** | **LATER-PHASE** (Gate 2) | **Thu 21 Jan 2027** (rebaselined with Gate 2 by C11) | Open | Scheduled-reports decision; the table ships empty in R1 |
| **A14** | **NON-BLOCKING** | Thu 10 Dec | Open — `gh` availability is a workstation fact, not a repository fact | Nothing in P0 needs `gh`; it unblocks PR and board automation in P1 |
| **A7** | **NON-BLOCKING** | Thu 10 Dec | **Superseded in scope by A16.** Do not work it separately | ID retained so older references stay readable |
| **A12** | **NON-BLOCKING** | Thu 10 Dec | Open — and now **bounded** by C2: recovery is technically impossible, so A12 can only capture what the product owner recalls | D13 and D16 stay Reserved whatever the answer |
| **A4** | **CUSTOMER-DATA** | Thu 17 Dec | Open — **not** satisfied by D30's region selection | Precedes any real customer data; the one gate that no engineering work can clear |
| **A22** | **LATER-PHASE** (P4 / Gate 3) | Thu 14 Jan 2027 | **New in v1.3.** The previous "no public holiday in the window" claim was checked and found **wrong** — Founding Day Mon 22 Feb 2027 is a working day, and Ramadan/Eid fall in Feb–Mar 2027 | Affects **P4 and R2 only**; R1 and everything before it is clear |
| **A24** | **BLOCKS-SPEC-010 (T001a) — not a Phase 0 or Gate 0 item. Spans both stacks:** the frontend peer ranges block T001a, while the `@supabase/supabase-js` and Supabase-CLI pins touch the **Python API test path**, so that half runs inside P0.1c behind a green gate | Before `apps/web` is scaffolded | **New 11 Dec 2026**, from **D54** / ADR 0012. Not verified: it is a pre-lockfile check that has not been run, and D54's version table states the *intent* while the lockfile is the evidence | **T001a and every frontend task after it.** Also covers the live caret ranges in root `package.json` (`@supabase/ssr`, `@supabase/supabase-js`, the Supabase CLI), which contradict **D55** and P0.1c's "no frontend dependency carries a range" |
| **A25** | **NON-BLOCKING for Phase 0 / Gate 0 — BLOCKING before P0 ships** | Before P0 ships | **New 11 Dec 2026**, from ADR **0012**, which left nonce-based CSP under Turbopack open rather than assuming it. Not verified: no investigation has been run | The `web` deployable's security posture. Outcome is a decision record either way, including "no CSP in P0, with reasons" |
| **A23** | **LATER-PHASE (R1 / pilot) — BLOCKING THERE** | Before the customer pilot, Sun 7 Feb 2027 | **New 3 Dec 2026**, from planning spec `001`. Breached-password checking is a Pro feature and production was allocated to Free (conflict **C12**) | **Blocks Gate 3 / R1 sign-off and the customer pilot**, and blocks any real customer credential or data entering production. **Does not block P0, Gate 0, P1 or Gate 1** |

**Six actions are now closed with evidence: A13** (executed and verified against `git log` and
`origin/main`) and **A6, A18, A19, A20, A21** (the product owner's written approvals of 2 December
2026, recorded in §7.1). No other action could be closed: there are still no CI runs, no `apps/`
tree, no `.github/` directory and no approval records in the repository, so every other completion
claim would have to rest on a document asserting it rather than on evidence. One status claim was
checked and found wrong — D8's "now overdue" for A1 — and is corrected above.

**The Phase 0 entry gate is CLEARED.** All five criteria were met on **Wed 2 Dec 2026**: A6
approved, constitution **1.4.0 ratified** (C7), the decision baseline settled (C1, C2), the release
split and rebaselined calendar accepted (C6, C11), and the initial commit pushed (A13).
**Phase 0 is authorised. P0 Day 1 is Thu 3 Dec 2026.**

All four Gate 0 *decision* criteria were also closed early (**A18, A19, A20, A21**), so Gate 0 now
turns entirely on **engineering evidence** plus the three external actions **A2**, **A5** and **A8**.

### 6.1 Approval tiers — what A6 does and does not cover

Resolves the contradiction between A6's former "including conflicts C1–C10" and the plan's listing
of C3, C4, C5, C8 and C9 as non-blocking. Normative statement in
`implementation-plan.md` §10.1.1.

| Tier | Items | Blocks Phase 0 entry? | Closed by A6? |
|---|---|---|---|
| **1 — Explicitly approved before Phase 0 starts** | A6 · **C1** · **C2** · **C6 / D32** · **C11** · **C7** | **YES** | Yes — each named in the approval |
| **2 — Recommendations adopted with the baseline** | **C3** · **C4** · **C5** · **C8** | No | Adopted, **not closed**: each keeps its row in §3 and may be amended. C8 needs an answer on its own timetable |
| **3 — Required before Gate 0 exit** | **C10 / D40** (A19) · **D41–D43** (A18) · **D46** (A20) · **D47** design consequence (A21) | No, but Gate 0 cannot be signed off | **No — outside A6's scope** |
| **4 — Required before customer data is loaded** | **C9 / D30 residency** (A4) | No, but no customer data may be loaded | **No — outside A6's scope** |

### 6.2 Verified repository baseline — 2026-12-02

The single source of truth for Git status. Every document defers to this block.

**This block deliberately does not name `HEAD`.** It used to, and it was two commits stale within
hours, restated verbatim in eight other documents. A file inside a repository cannot record its own
repository's tip: the commit that updates the record changes the value being recorded. So this block
states only what survives a commit, and names the command that answers the rest.

| Fact | Verified value |
|---|---|
| Initial commit | **`08bb76c`** = `08bb76c0a3d4e5b8210f6001c1f204f753b72a51` |
| Contained in `origin/main`? | **Yes** (`git merge-base --is-ancestor 08bb76c origin/main` succeeds) |
| Remote | `https://github.com/mohamedelhawary285-web/Cute-Little-Spy.git` |
| Branch | `main`, tracking `origin/main` |
| Tracked files | **338** (no application code yet — `apps/` arrives with P0.1) |
| Working tree at the last check | **clean** |
| Live `HEAD`, `origin/main`, unpushed count | **Run `git status -sb` and `git log --oneline -5`.** Not restated here, and restated in no other document |

**The commit history, for the record.** Each entry is stable once written; the commit that added the
newest entry is, necessarily, not in its own list.

| Commit | What it recorded |
|---|---|
| `08bb76c` | Initial commit — plan, constitution, architecture, Phase 0 design. 338 files |
| `7551fc1` | A13 closed with evidence; risk R15 retired |
| `3665db9` | Final consistency correction: Git truth, A6 scope, schedule rebaseline |
| `c4ee2d2` | **The product owner's Phase 0 entry approvals and the four Gate 0 decisions** (§7.1) |
| `50c3df7` | This block's own repair — the stale-hash duplication removed from nine documents |

**Why it matters that these are pushed.** The approval record is the authorisation for every P0 work
package. Risk **R15** was retired because the work reached a remote; a commit that has not been
pushed has not retired anything. Check before trusting the record: `git log --oneline origin/main..HEAD`
should be empty.

**A13 is closed and risk R15 is retired.** Every statement that the repository has zero commits,
333 uncommitted files or no remote backup describes the state **before** this commit and is marked
as historical wherever it appears.

## 7. Approvals of record

### 7.1 Phase 0 entry and Gate 0 decisions — product owner, 2026-12-02

Recorded verbatim in substance from the product owner's written approval. **This is the evidence of
record for every status change made in v1.4 of this file.**

| Item | Approval given |
|---|---|
| **A6** — plan v2.3 | *Approved* (`implementation-plan.md` v2.3.2). Adopts the resolutions of **C1–C8 and C11**. The product owner **explicitly confirmed** that **C9, C10, A18, A19, A20 and A21 remain open and outside this approval**, and that **C3, C4, C5 and C8 are adopted but not closed** |
| **C7** — constitution | *Ratified*: **1.4.0 as published**. **1.3.0 recorded as skipped** |
| **C1 / C2** — decision baseline | *Adopted*: the §2 crosswalk, and **plan v2.3 plus ADRs 0001–0011** as the baseline. **D13 and D16 stay Reserved permanently** |
| **C6** — release split | *Approved*: the two-tier structure, **R1 and R2** |
| **C11** — rebaseline | *Approved*: the one-week shift. **Gate 0 Thu 17 Dec 2026 · R1 Thu 4 Feb 2027 · R2 Thu 18 Mar 2027** |
| **A18 / D41** | *Approved*: Supabase **Data API disabled** in all three projects |
| **A18 / D42** | *Approved*: **one bilingual template** for Supabase-sent auth email |
| **A18 / D43** | *Approved*: **`pgtap` installed by migration in all environments** |
| **A19 / D40** | *Approved*: P1 ships **region** scope; store scope in P2; **Gate 1 reworded** |
| **A20 / D46** | *Approved*: **all three AI providers** (Anthropic, OpenAI, Gemini) in **R1**, Anthropic default |
| **A21 / D47** | *Confirmed*: **dark (default) + light** token sets in A8 |

**Direction given with the approval:** *"Since I am providing this before Tue 8 Dec, please proceed
with P0 Day 1 starting on the next Saudi working day."*

### 7.2 What this authorises, and what it does not

**Authorised.** Phase 0 begins. **P0 Day 1 = Thu 3 Dec 2026** (the first Saudi working day after
the approvals were recorded on Wed 2 Dec). Spec Kit commands are permitted from now on, because
`implementation-plan.md` §4's bar — *"no Spec Kit command is run until the plan is approved"* — is
met.

**Schedule effect of approving early.** Gate 0 stays at the approved **Thu 17 Dec 2026**. P0 Day 1
on Thu 3 Dec gives an **11-working-day window for 7 working days of work — 4 working days of
float**, which sits against the external dependencies **A2**, **A5** and **A8** exactly as C11
intended. Delivery capacity to R1 is now **46 working days**, four more than the 42 the plan was
costed on.

**Still NOT authorised, and unchanged by this approval:**

| Item | Status |
|---|---|
| **C9 / A4** — PDPL and data residency | **Open.** Gates **customer data**. No customer data may be loaded until it is closed. Selecting EU/Frankfurt did not close it |
| **A17** — branch protection | **Open**, and needs GitHub-settings authorisation the product owner has not given. It also cannot be configured until **P0.2** exists, because the required status checks *are* the CI job names |
| **A2, A5** — domain, DNS, Resend keys | **Open.** The product owner is working them. Gate 0 criterion **X-d** depends on them, and Claude never handles a key value |
| **A8** — design tokens, **both themes** | **Open.** Gate 0 criterion **X-f** depends on it |
| **A1** — sample files | **Open.** Blocks **P2.6**, not P0 |
| **A22** — Saudi holiday calendar | **Open**, due Thu 14 Jan 2027. Affects **P4 and R2 only** |
| **P0.9, P0.10** — `api_user` and the first platform admin | Scripts are Claude Code's; **the product owner runs them**, because each needs a password or a real user id |
| **A3, A10, A14, A15, A16** | Open, none blocking P0 |

## 8. Change log

| Version | Date | Note |
|---|---|---|
| **1.8** | **11 Dec** | **The last instance of the null-identity exemption is closed** (migration `0041`, the sibling of `0040`). `app.transition_record` classified its caller with `v_system := v_actor is null` and used that to switch off the membership check, the whole role matrix **and** the no-self-approval ban (FR-005). "No identity" is not "the trusted worker", for the reason **D56** records: the API opens an `authenticated` session with no claims for every request without a verifiable token. Verified against the built schema, as `authenticated` with no claims, the caller REACHED THE MATRIX — an illegal transition answered "draft -> approved is not a legal transition", which read a record's review state out of the error message and told an absent record from one that exists — and a legal one ran the whole path, caught only by `audit.write`'s own guard, downstream, with an error that named the audit trail rather than the refusal. The discriminator is now the ROLE, exactly as `app.analysis_compute`, `app.analysis_touch_read` and `audit.write` were changed in `0040`: a role holding `BYPASSRLS` (the owner, the service role, the worker) is the system actor, and a client session with no identity is a client with **no membership**, refused before the matrix. The trusted path is untouched — the worker's enqueue path and the auto-approval path (FR-011) remain system transitions with a null `actor_id`, which is what spec 005's data-model already says a null `actor_id` means ("Null only for a system-attributed auto-approval"). **No decision ID**: this is D56's rule applied to the last function that had not been changed, and the spec already stated the intent the implementation had drifted from. `supabase/tests/207_transition_system_actor.sql` holds the regression |
| **1.7** | **11 Dec** | **D56 added and accepted** — API authentication requires `api_user` (P0.9); the worker connects as `service_role` (not `api_user`), because it runs without a client identity. **Raised by the product owner as "D48" and recorded as D56:** D48 is already in use for the sign-in proxying decision, and a decision ID is never reused or reassigned — the same rule that kept **R16**'s meaning when the risk register was renumbered, and the reason §2 exists. The decision records the security correction carried by migration **0040** (forward-only): three `security definer` functions keyed their caller guard on the *presence of an identity* rather than on the caller's *role*, and the API opens an `authenticated` session with no claims for every request without a verifiable token (`apps/api/src/api/main.py` calls `request_connection(user_id=… if user else None)`), so the guard was switched off on a path an end user could reach — verified against the built schema: `app.analysis_compute` wrote a snapshot for a tenant the caller did not belong to, and `audit.write` wrote a row into another tenant's audit trail attributing it to any user the caller named. The guard is now keyed on the role (`BYPASSRLS` ⇒ trusted execution), held by `supabase/tests/206_null_identity_guard.sql`; the spec 010 contract and `data-model.md` carry the corrected wording. **P0.9's script is still the product owner's to run** — each needs a password — and it has been run locally with a local-only password |
| **1.6** | **11 Dec** | **Next.js 16 adopted.** **D54** and **D55** added and accepted on the product owner's instruction of 11 Dec; **D2 superseded** (ID reserved, never reassigned). **A24 added** (confirm ecosystem peer ranges before the lockfile is written). Risks **R1** and **R8** close (both had the same premise — being stranded behind the ecosystem on 14.x — which D54 removes; R8's residue points at A24) and **R20** opens in `implementation-plan.md` §risks. **R20, not R16:** the new risk was first drafted as R16 on a miscount of the register as ending at R15, but **R16 is live** (the design-token risk, `phase-0-readiness-report.md` §8, cited in the product owner's signed approval record of 2 Dec), as are R17–R19. R16 keeps its meaning; renumbering an ID a signed record cites would recreate the phantom-version failure **C7** exists to prevent. Registry defect noted but **not** fixed: `implementation-plan.md` §9's table runs R1–R15 then jumps to R19, because R16–R18 were minted in the readiness audit and never back-ported. Constitution amended to **1.5.0**: Technology Constraints frontend row restated, Principle VI's authorization clause now names `proxy.ts`, and the one-shot "Next.js upgrade trigger" replaced by a standing "Next.js upgrade cadence". ADR **0012** recorded. Decided while `apps/web` was still unscaffolded (spec 010 T001a unchecked), so the change carried no migration |
| 1.0 | 2 Dec | Initial registry: D1–D34, C1–C9, A1–A12 |
| 1.1 | 2 Dec | D35–D45, conflict C10, actions A13–A19 |
| 1.2 | 2 Dec | Consistency pass. Product-owner selections recorded (D25, D26, D30 region, D47); C7 corrected to **1.4.0** with the investigation findings; C2 restated with the confirmed recovery limitation; A6 restated against **v2.3**; D35, D44 and D45 downgraded to **Proposed** to match their ADRs; **D46** and **D47** added; **A20** and **A21** added; A4, A8 and A10 widened; D8's A1 status line corrected; §6 blocking classification and this change log added |
| **1.3** | **2 Dec** | Final consistency correction. **Conflict C11 added** — the Phase 0 window lapsed un-started, so the calendar is rebaselined one working week: Gate 0 **Thu 17 Dec 2026**, Gate 1 **Thu 31 Dec**, Gate 2 **Thu 21 Jan 2027**, R1 **Thu 4 Feb**, R2 **Thu 18 Mar**, internal pilot **Sun 24 Jan**, customer pilot **Sun 7 Feb**. All phase durations and the 42 working days to R1 unchanged. **A6's scope resolved into four tiers** (§6.1): it adopts C1–C8 and C11, while **C9 and C10 are explicitly outside it**; C3, C4, C5 and C8 are adopted but **not closed**. A6's due date moved to **Tue 8 Dec**, the hard deadline for a Thu 17 Dec Gate 0. **D32's dates** superseded by C11 (its two-tier structure unchanged). C3, C5, C8, A9, A11, A17, A18–A21 dates rebaselined. **§6.2 added: the verified Git baseline**, now the single source of truth — every zero-commit statement is marked historical . **A22 added** after the roadmap's "no Saudi public holiday in the window" claim was checked and found wrong (Founding Day Mon 22 Feb 2027; Ramadan and Eid in Feb–Mar 2027) — it affects P4 and R2 only, not R1 |
| **1.4** | **2 Dec** | **Phase 0 authorised.** The product owner's approvals of 2 Dec recorded as **§7.1** (evidence of record) and **§7.2** (what is and is not authorised). **A6, A18, A19, A20, A21 closed.** **C1, C2, C6, C7, C10, C11 approved**; **C3, C4, C5, C8 marked adopted-but-not-closed** at the product owner's explicit confirmation; **C9 remains open**. Sixteen decisions moved to **Accepted** — D24, D27–D29, D31–D35, D40–D47 — each citing the approval as its source. **P0 Day 1 recorded as Thu 3 Dec 2026** with 4 working days of float to the approved Gate 0 |
