# Roadmap

**Version:** 1.4 · **Date:** 2026-12-02 (Wed) · Calendar: **Saudi working week, Sunday–Thursday**
(D31). Friday and Saturday are non-working. 1 January is not a public holiday in Saudi Arabia.

> ## ✅ APPROVED — this calendar is the baseline
>
> The product owner approved the **two-tier release structure (C6)** and the **rebaselined calendar
> (C11)** on **Wed 2 Dec 2026**, separately and explicitly, together with plan v2.3 (**A6**),
> constitution 1.4.0 (**C7**) and the decision baseline (**C1, C2**). Evidence of record:
> `open-items.md` §7.1.
>
> **P0 Day 1 = Thu 3 Dec 2026.** Gate 0 **Thu 17 Dec 2026** · Gate 1 **Thu 31 Dec 2026** ·
> Gate 2 **Thu 21 Jan 2027** · Gate 3 / **R1 Thu 4 Feb 2027** · Gate 4 / **R2 Thu 18 Mar 2027**.
> The early approval bought **4 working days of float** inside the P0 window; it did not move any
> gate. The four Gate 0 decisions (**A18, A19, A20, A21**) were given the same day.

> **Public-holiday claim withdrawn — action A22, risk R19.** Earlier revisions of this file stated
> that *"no Saudi public holiday falls between Dec 2 2026 and Mar 11 2027"*. **That is not correct,
> and it was not correct for the original plan either.** **Saudi Founding Day is 22 February**, an
> annual public holiday, and **Mon 22 Feb 2027 is a working day** in the Sun–Thu week. Separately,
> **Ramadan 1448 is expected to begin in February 2027** — bringing statutory reduced working hours
> — with **Eid al-Fitr expected around mid-March 2027**, which may land on or beside the rebaselined
> R2 date. Exact Eid dates are set by official announcement and are not assertable in advance here.
>
> **What this does and does not affect.** Every date up to and including **R1 (Thu 4 Feb 2027)** is
> clear: Founding Day, Ramadan and Eid all fall *after* R1, so **P0–P3, Gates 0–3 and the capacity
> arithmetic in §1 are unaffected**. The exposure is confined to **P4 and R2**. Action **A22** asks
> the product owner to confirm the official holiday calendar and the Ramadan working-hours policy so
> that P4's 30 working days can be recounted before Gate 3.

**Every previously circulated deadline fell on a weekend.** Dec 4 is a Friday, Dec 11 is a Friday,
Jan 9 is a Saturday and Jan 29 is a Friday. All dates below are restated to the preceding Thursday
and flagged in `open-items.md` §3 for confirmation.

## 1. Capacity

| Window | Working days (Sun–Thu) |
|---|---|
| ~~Dec 2 → Thu Jan 28~~ *(original, lapsed)* | 42 |
| Wed Dec 9 → Thu Feb 4 2027 — the C11 costing basis | 42 |
| **Thu Dec 3 2026 → Thu Feb 4 2027 — actual, from P0 Day 1 to R1** | **46** |
| Thu Dec 3 2026 → Thu Mar 18 2027 — actual, to R2 | 76 |

**The rebaseline preserves capacity exactly.** The original plan counted 42 working days from
Wed 2 Dec to R1; the C11 window counts the same **42** from Wed 9 Dec to Thu 4 Feb 2027. The
one-week shift moves *when* the work happens, not *how much* fits.

**The early approval added float, not scope.** Because the entry criteria were recorded on
Wed 2 Dec rather than Tue 8 Dec, P0 starts on **Thu 3 Dec** and the real window to R1 is **46
working days** — the costed 42 plus **4 working days of float** that sit inside the P0 window,
against A2, A5 and A8. Those four days are a buffer on external dependencies, **not** budget for
more scope: risk R2 is unchanged and §6's realism assessment stands as written.

## 2. Releases

| | **R1 — Pilot Core** | **R2 — MVP Complete** | **R3 — Post-MVP** |
|---|---|---|---|
| Date | **Thu 4 Feb 2027** | **Thu 18 Mar 2027** | not scheduled |
| *(was, before C11)* | *Thu 28 Jan 2027* | *Thu 11 Mar 2027* | — |
| Audience | one invited pilot tenant | pilot tenants + first customers | — |
| Gate | Gate 3 | Gate 4 | — |

The R1/R2 scope split is **approved** (conflict **C6**, closed 2 Dec 2026), and its **dates are
those of conflict C11**, approved the same day and separately. Nothing is removed from the product;
items move between releases. See `traceability.md` for the tier of every requirement.

**v1.2 changes (consistency pass, 2 Dec):** P0 entry restated against plan **v2.3** and split from
the Gate 0 exit list · AI providers moved from R2 back into R1 to match the product owner's
selection (**D26**, **D46**) · dark/light themes recorded in R1 (**D47**) · the R1 assignment line
reconciled with **D40** (region scope at Gate 1, store scope at Gate 2) · the Gate 0 exit list now
names the A18–A21 decisions.

**v1.4 (2 Dec):** records the approvals. C6 and C11 **approved**; the P0 window fixed at **Thu 3 →
Sun 13 Dec 2026**; the entry list marked all-PASS; the four Gate 0 decisions **A18–A21 closed**, so
**D40, D41, D42, D43, D46 and D47 are all Accepted** and the §3 exit criteria that cite them carry
no open decision. No scope moved between tiers and no date changed.

**R1 contains:** tenancy and the six-role model with region assignments from Gate 1 and store
assignments from Gate 2 (**D40**) · invitations ·
bilingual shell · our company · competitors with products, features, pricing and promotions ·
store locations and photos · field operations (visits, observations, submissions, corrections) ·
uploads for CSV, XLSX, PDF and images with column mapping · AI extraction and summaries · the full
review lifecycle · unified market comparison · executive dashboard · AI Assistant chat with
citations · **all three AI providers behind one adapter, Anthropic default (D46)** · CSV and XLSX
export everywhere plus one PDF report · team management · platform super-admin (tenants, users,
usage, jobs, AI configuration) · research projects (schema, API, minimal UI) · **dark and light
themes, dark by default (D47)** · three environments with backups, restore test and monitoring.

> **Changed 24 Dec 2026 (D68, ADR 0018).** R2 now contains: competitors' products and prices ·
> branches with locations and pictures · marketing campaigns and promotions · a dashboard of these.
> There is no sales or revenue page. The other items in the list below are parked.

**R2 contained, before 24 Dec:** sales and estimated revenue UI · marketing campaigns and promotions module UI ·
AI insights (SWOT, recommendations) · analytical dashboards (price positioning detail, share and
trend charts, locations map) · research projects workspace · positioning map and gap list
(deferred earlier by D15) · report builder · monthly usage detail, record history viewer,
ownership transfer (deferred by D15) · **per-purpose AI provider tuning and the monthly
usage-detail UI** · **scheduled reports** — explicitly deferred, not silently dropped: the
`report_schedules` table ships in R1 with no worker and no UI.

**No AI provider is deferred to R2 (D26, D46).** The product owner selected all three providers —
Anthropic, OpenAI and Google Gemini — so all three ship in **R1**: adapter implemented, registered
in `ai_provider_config`, covered by contract tests, and available for routing and fallback.
Anthropic remains the **default** for every purpose, and Bedrock (Frankfurt) remains a
configuration switch. R2 adds tuning and reporting depth, not provider coverage. The earlier R2
line "additional AI providers (OpenAI, Gemini)" contradicted the selection and is removed.

**R3:** billing and plans · automated collection (scraping, news, review sites) · SSO ·
KML/GeoJSON import · mobile app · public API.

## 3. Phases, with entry and exit criteria

Delivery is **hybrid** (D12): the database leads, then each phase ships a thin end-to-end slice.
Within a phase, the tracks in §4 run in parallel.

### P0 — Foundations and contracts · **Thu Dec 3 → Sun Dec 13 2026** · 7 working days · **Gate 0 Thu Dec 17 2026**

*Rebaselined by conflict **C11**, then fixed by the approvals of Wed 2 Dec. The original Wed Dec 2 →
Thu Dec 10 window **lapsed un-started**: the entry criteria were not met at the start of Wed Dec 2,
so Dec 2 was not a P0 working day — it was the day the approvals were obtained. P0 day 1 is the
first Saudi working day after all five entry criteria are recorded, which makes it **Thu 3 Dec**.
The seven working days are Thu 3, Sun 6, Mon 7, Tue 8, Wed 9, Thu 10 and **Sun 13 Dec**, and Gate 0
stays at **Thu 17 Dec** with **4 working days of float**. Arithmetic in `implementation-plan.md`
§10.3.*
**Entry (all five, `implementation-plan.md` §10.1): ALL PASS, recorded Wed 2 Dec 2026.** Plan
**v2.3** approved, naming v2.3 (**A6**) · constitution **1.4.0** ratified (**C7**) · the decision
baseline settled, D13 and D16 Reserved permanently (**C1, C2**) · the release split and the
rebaselined dates accepted (**C6, C11**) · an initial commit pushed (**A13 — done 2 Dec**,
`08bb76c`).
**A18, A19, A20 and A21 were Gate 0 exit items and never gated the start — and all four were given
on Wed 2 Dec**, so no P0 work package waits on a decision. **C9** (residency — the customer-data
gate, **A4**) was explicitly outside A6's scope and **remains open**; **C10 / D40** was also outside
it and was **closed separately by A19** (`implementation-plan.md` §10.1.1).
**Work:** monorepo scaffold, CI (lint, types, pytest, pgTAP, Vitest); core schema — tenants,
profiles, memberships, invitations, platform_admins, regions, user_assignments, audit_log — with
RLS and tests; helper functions; auth configuration and Resend SMTP; OpenAPI skeleton with the
foundation endpoints marked `stable`; design tokens and the EN/AR type scale from Claude Design.
**Exit (Gate 0, Thu Dec 17 2026):** migrations apply clean on dev from scratch · pgTAP green including
cross-tenant, composite-FK, `anon`-has-no-grants and `api_user`-shape tests · Supabase advisors zero
errors · a test invite received in the recipient's language, and magic-link and password-reset
emails received through Resend as the bilingual template (D42) · foundation OpenAPI frozen into
`contracts/` · design tokens approved · **`api_user` created in dev (P0.9)** · **first platform
admin created in dev (P0.10)** · **initial commit pushed and branch protection active with the
required status checks (P0.11, actions A13 and A17)** · ~~**the Gate 0 decisions closed: A18 (D41,
D42, D43), A19 (D40), A20 (D46) and A21 (D47)**~~ — **all four CLEARED on Wed 2 Dec 2026**.

**Of the thirteen Gate 0 criteria, the four decision criteria are already met.** What remains is
engineering evidence, the product owner's external actions (**A2**, **A5** for the email criterion;
**A8** for tokens), the two scripts the product owner runs (P0.9, P0.10) and branch protection
(**A17**, after P0.2).

The design-token criterion covers **both themes** (D47, confirmed under A21 on 2 Dec): dark as the
default and light as the supported alternative, per A8 as extended by A21.

Evidence for each criterion, and what it depends on, is in `design/p0-monorepo-and-ci.md` §11.

### P1 — Foundation vertical · **Sun Dec 20 2026 → Thu Dec 31 2026** · 10 working days

*Rebaselined by C11; was Sun Dec 13 → Thu Dec 24.*
**Entry:** Gate 0 passed; design tokens approved; foundation contract frozen.
**Work:** invitation workflow end to end (create, email, accept, resend, revoke, expire);
membership activation; members, roles, regions and assignments administration; bilingual app shell
with tenant switcher and role-driven navigation; sign-in, forgot/reset password, invite acceptance
screens; audit log; staging environment stood up.
**Exit (Gate 1, Thu Dec 31 2026):** a person can be invited, accept, sign in, switch tenant and see a
role-appropriate shell in EN and AR, on **staging** · role matrix tests green for the six roles ·
**region** assignment scope enforced at API and SQL, with `scope_type: "location"` refused with 422
(D40, conflict C10 — store scope arrives in P2 with the `locations` table) · a Field Supervisor reads
and sends in market data **only for their assigned regions**, and another region is refused at API and
SQL (D78, D79, ADR 0020) · rollback exercised once on staging.

### P2 — Data core vertical · **Sun Jan 3 2027 → Thu Jan 21 2027** · 15 working days

*Rebaselined by C11; was Sun Dec 27 → Thu Jan 14.*
**Entry:** Gate 1 passed; data-module contracts frozen.
**Work:** our company and competitors; products, features, pricing, promotions; locations and
photos; regions wired to stores, which is where **store-level assignment scope** lands (D40);
uploads with mapping templates and preview; PDF and image
ingestion; AI extraction and summaries; the complete review lifecycle including corrections; field
operations (visits, observations, photo capture, submit, correction loop); research projects schema
and API.
**Exit (Gate 2, Thu Jan 21 2027):** a Field Supervisor submits a visit with observations and photos from
an assigned store; an Analyst reviews, requests a correction, then approves; an approved
observation appears as a price record — all on staging, in both languages · everything a Field
Supervisor sends in, field operations and market data alike, enters review as `submitted` and only
for a region or store assigned to them (D79) · no code path writes
`approved` on insert · self-approval blocked for every role · Pro plan active and staging at
production scale · load test within targets.

### P3 — Intelligence and release · **Sun Jan 24 2027 → Thu Feb 4 2027** · 10 working days

*Rebaselined by C11; was Sun Jan 17 → Thu Jan 28.*
**Entry:** Gate 2 passed; approved data present in staging.
**Work:** unified market comparison; executive dashboard; AI Assistant chat with citations and
history; CSV/XLSX export across lists; one PDF report; platform super-admin screens including AI
configuration; hardening (security scan, Arabic QA, accessibility, performance); production
promotion; restore test; pilot onboarding rehearsal.
**Exit (Gate 3 / R1, Thu Feb 4 2027):** full test suite green in EN and AR · ZAP baseline with no high
findings · restore from backup verified and timed · production running the same image as staging ·
**production on the Supabase Pro plan, with leaked-password protection enabled and breached
passwords verified as refused on all three password-setting paths — invitation first sign-in,
password reset and password change (spec `001` FR-017, FR-017a, SC-015; action A23)** ·
runbook complete · pilot tenant created and rehearsed on staging · product-owner release sign-off.

> **Blocking, not advisory.** This gate cannot be signed off while production is on the Free plan.
> The same condition gates the **customer pilot** in §5: production must be on Pro before the pilot
> begins or before production holds any real customer credential or data, whichever comes first. No
> real customer credential or data may be loaded into production until it is met.

### P4 — MVP completion · **Sun Feb 7 2027 → Thu Mar 18 2027** · 30 working days

*Rebaselined by C11; was Sun Jan 31 → Thu Mar 11.*
**Entry:** R1 live; pilot feedback flowing.
**Work:** the R2 list above, pilot feedback fixes first.
**Exit (Gate 4 / R2, Thu Mar 18 2027):** R2 scope complete and tested · pilot must-fix list closed ·
scheduled reports decision recorded.

## 4. Parallel tracks

| Track | Owner (accountable) | Implementer | Starts | Depends on | Rule |
|---|---|---|---|---|---|
| **A — Database and contracts** | Claude Code | **Implementer model**; pgTAP by Claude Code | **P0 day 1** | nothing | Leads every phase. A table is not "done" until RLS and its tests exist |
| **B — Backend** | Claude Code | **Implementer model** | **P0 day 2** | A's tables for the slice | Claude Code writes sign-in, the transition function and the LLM adapter; the implementer writes the rest. An endpoint is marked `stable` only when its contract will not change |
| **C — Frontend design system and shell** | Claude Design → Claude Code | **Implementer model** | **P0 day 2** | design tokens only | **No API dependency.** Components are built against fixtures and the OpenAPI mock, so this track never waits on B |
| **D — Integration** | Claude Code | **Implementer model** | **P1 day 1 (Sun 20 Dec)** | endpoints marked `stable` | May integrate **only** against `stable` endpoints. Integrating against a `draft` contract is the thing this rule exists to prevent |
| **E — CI and test automation** | Claude Code | **Implementer model** (test bodies, fixtures, seeds); CI config and pgTAP never delegated | **P0 day 1** | nothing | Continuous; every gate's evidence is produced by CI, not by hand |

One writer at a time in a worktree; file scopes and the never-delegated list are in
`ai-dev-workflow.md` §2 and §3. A track running "in parallel" means its tasks are queued: review by
Claude Code sets the pace (risk R14).

The database stays the foundation: Track C can run ahead on appearance and interaction, but no
screen is wired to live data until its contract is frozen, and no contract is frozen before the
tables and RLS behind it exist.

## 5. Milestones

| Milestone | Date | Note |
|---|---|---|
| **Initial commit pushed** | **Wed 2 Dec 2026 — DONE** | Action **A13** closed one day early and **verified**: commit `08bb76c`, contained in `origin/main`; 338 files tracked; working tree clean. Risk R15 retired. `open-items.md` §6.2 is the baseline of record and carries the current `HEAD` |
| **P0 Day 1** | **Thu 3 Dec 2026** | the first Saudi working day after the entry criteria were recorded (Wed 2 Dec) |
| Gate 0 — foundations | **Thu 17 Dec 2026** | rebaselined by **C11** (was Thu 10 Dec, itself restated from Fri Dec 11). **Firm — approved 2 Dec, six days inside the Tue 8 Dec deadline**, with 4 working days of float |
| Design tokens (**both themes**, D47) + EN/AR type scale | Thu 3 Dec 2026 | restated from Fri Dec 4; **immediate, and now the longest-lead Gate 0 dependency** (action **A8**). Two themes confirmed under **A21**. Conflict **C8** is adopted but **not closed**, so its split — tokens and the type scale first, full screen set by Gate 0 — is still answerable |
| Full sign-in / app-shell screen set | **Thu 17 Dec 2026** | with Gate 0 under C11 (was Thu 10 Dec) |
| Gate 1 — foundation vertical | **Thu 31 Dec 2026** | rebaselined by C11 (was Thu 24 Dec) |
| Gate 2 — data core | **Thu 21 Jan 2027** | rebaselined by C11 (was Thu 14 Jan) |
| **Internal pilot on staging** | **Sun 24 Jan 2027** | replaces "pilot Jan 12" (C5); rebaselined by C11 (was Sun 17 Jan) |
| Gate 3 — **R1 Pilot Core live** | **Thu 4 Feb 2027** | rebaselined by C11 (was Thu 28 Jan, itself restated from Fri Jan 29) |
| **Customer pilot on production** | **Sun 7 Feb 2027** | controlled release, invite-only; rebaselined by C11 (was Sun 31 Jan). **Hard precondition: production on the Supabase Pro plan with leaked-password protection enabled and verified (action A23, spec `001` FR-017a). The pilot does not start, and no real customer credential or data enters production, until this is true** |
| Gate 4 — **R2 MVP Complete** | **Thu 18 Mar 2027** | rebaselined by C11 (was Thu 11 Mar) |

## 6. Realism

**46 working days of delivery remain to R1, now Thu 4 Feb 2027** — the 42 the original Jan 28 plan
was costed on, plus the **4 working days of float** the early approval bought inside the P0 window.
Conflict **C11** shifted the window without changing its length, and the early approval added a
buffer rather than capacity: those four days are reserved for the external dependencies **A2**,
**A5** and **A8**. The position therefore gives **no scope relief**; everything below stands
unchanged.

The scope confirmed on 30 November was already tight for that
window; this revision adds the six-role model with assignment scoping, field operations, research
projects, AI chat, a reports module and a third environment. Delivering all of it by R1 at the
quality the constitution requires — proven tenant isolation, an enforced approval lifecycle,
bilingual UI — is not credible.

The recommendation was therefore the two-tier release in §2 — and **the product owner approved it on
Wed 2 Dec 2026**: **R1 on Thu Feb 4 2027** with the core that a pilot customer actually exercises,
and **R2 on Thu Mar 18 2027** with the rest. The alternative that was declined, a single release
around **Thu Mar 18** with no pilot in January, would have cost six weeks of customer feedback.
Keeping both the full scope and the January date was the one option not recommended, and it was not
chosen: the first things to suffer would have been the cross-tenant tests and the approval-integrity
rules, which are the two places where a defect is unrecoverable.
