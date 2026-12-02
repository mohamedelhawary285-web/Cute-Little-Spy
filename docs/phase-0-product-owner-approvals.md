# Phase 0 — Product Owner Approval Register

**Version:** 1.0 · **Date:** 2026-12-02 · **For:** the product owner
**Companion documents:** `phase-0-readiness-report.md` (what was audited and found) ·
`phase-0-execution-checklist.md` (what happens once these are given) ·
`open-items.md` (the authoritative registry these entries draw from)

Every decision that needs your answer, in one place, so none of them is buried in a technical
document. Nothing here has been approved on your behalf.

**Read the two tables in §1 first.** They are the difference between "Phase 0 can start" and
"Gate 0 can be signed off", and they were previously mixed together in the plan.

---

## 1. What blocks what

### 1.1 Blocks the start of Phase 0 — five items

| # | Item | Your decision |
|---|---|---|
| **A6** | Approve plan **v2.3** | Approve / amend |
| **C7** | Publish constitution **1.4.0** | Approve / amend |
| **C1 + C2** | Adopt the decision-ID crosswalk and the lost-v3 baseline | Approve / amend |
| **C6** | Accept the R1/R2 release split and dates | Approve / amend / choose the alternative |
| ~~**A13**~~ | ~~Instruct the initial commit and push~~ | **DONE 2 Dec** — `08bb76c` pushed. No decision needed |

### 1.2 Required before Gate 0 exit (Thu 10 Dec) — does **not** block the start

**A18** (D41, D42, D43) · **A19** (D40/C10) · **A20** (D46) · **A21** (D47) · plus the
non-decision actions **A2**, **A5**, **A8**, **A17**.

### 1.3 Required before customer data is loaded — the hardest gate

**A4 / C9** — the PDPL and data-residency confirmation. Selecting EU/Frankfurt did **not** close
this, and no amount of engineering can.

---

## 2. The decisions, in full

### A6 — Approve plan v2.3

| | |
|---|---|
| **Current documented position** | `implementation-plan.md` is at **v2.3.1** (v2.3 plus a consistency pass that changed no scope), status *proposed planning baseline*. Several documents previously asked you to approve "v2.2"; all now say v2.3. |
| **Recommended** | **Approve v2.3**, naming the version explicitly in your approval. |
| **Alternatives** | Amend specific work packages, phases or dates before approving. |
| **Consequences** | Approving unblocks P0 and the first Spec Kit command. **It does not approve A18, A19, A20 or A21** — those stay open and are tracked separately. It does adopt the conflict resolutions C1–C10 that the plan carries. |
| **Exact approval required** | *"I approve implementation plan v2.3, including the resolutions of conflicts C1–C10. A18, A19, A20 and A21 remain open."* |

### C7 — Publish constitution 1.4.0

| | |
|---|---|
| **Current documented position** | One constitution exists on disk, at **1.4.0**, complete and internally consistent. **1.3.0 was never published as a file** — it appears only as the "from" version inside 1.4.0's own change report. The copy staged in git is the blank Spec Kit template. The registry previously recommended publishing *1.3.0*; that recommendation was stale and is corrected. |
| **What 1.4.0 adds over 1.2.0** | Principle I: `anon` holds no privilege and the Data API is off; the five-value membership enum; the two-table audit split. Principle VI: the `audit_log`/`platform_audit_log` names and the bilingual auth-email rule. Principle IX: one implementer extended to three, with per-layer file ownership and a named review gate. |
| **Why it cannot wait** | Every P0 work package cites a rule that **only 1.4.0 states**: `api_user` (D18), the five-value enum (D36), the audit split (D37), the `anon` baseline. P0.3 and P0.4 cannot be written against an unpublished constitution. |
| **Recommended** | **Publish 1.4.0.** The audit made exactly **one** edit to its normative text: the Technology Constraints AI row read "OpenAI and Gemini interface-ready", which contradicted your own selection of all three providers (D26). It now names all three with Anthropic as the default. No principle and no governance rule changed. The version stays 1.4.0 rather than becoming 1.4.1, because 1.4.0 has never been ratified — and minting a 1.4.1 to supersede a never-published 1.4.0 would recreate exactly the phantom-version problem C7 exists to clean up. |
| **Consequences** | 1.3.0 is recorded as **skipped, never published**. D44 and D45 come into force with it. |
| **Exact approval required** | *"I ratify constitution 1.4.0 as published. Version 1.3.0 is recorded as skipped."* |

### C1 and C2 — The decision baseline after the loss of plan v3

| | |
|---|---|
| **Current documented position** | Two sessions on 30 November issued decision numbers without a shared registry; D12 and D13 were each used twice. A forced write then overwrote plan v3, which is **unrecoverable**: the repository has **zero commits**, so there is no history, no reflog and no dangling object holding it, and the claude-flow memory store is empty. ADR 0001 is the only surviving artefact. |
| **Recommended** | Adopt the crosswalk: **D12 = hybrid delivery** (an accepted ADR outranks a plan table), email identities → **D22**, coding assistants → **D23**. Adopt **plan v2.3 plus ADRs 0001–0011** as the authoritative baseline. **Keep D13 and D16 Reserved permanently.** |
| **Alternatives** | If you recall what D13 and D16 were, they are restored to those numbers (action **A12**). |
| **Consequences** | Reserved IDs are never reassigned, so older references stay readable. Nothing is invented to fill them. |
| **Exact approval required** | *"I adopt the §2 crosswalk and plan v2.3 plus ADRs 0001–0011 as the baseline. D13 and D16 stay Reserved."* |

### C6 — The R1/R2 release split

| | |
|---|---|
| **Current documented position** | 42 working days remain to Thu 28 Jan. The scope confirmed on 30 November was already tight; this revision added the six-role model with scoping, field operations, research projects, AI chat, a reports module and a third environment. |
| **Recommended** | **Two tiers: R1 Pilot Core Thu 28 Jan 2027, R2 MVP Complete Thu 11 Mar 2027.** Nothing is dropped; items move between releases. |
| **Alternative** | One release around **Thu 11 Mar** with no January pilot — costs roughly six weeks of customer feedback. |
| **Not recommended** | Keeping both the full scope and the January date. The first things to suffer would be the cross-tenant tests and the approval-integrity rules, which are the two places where a defect is unrecoverable. |
| **Exact approval required** | *"I approve the two-tier release: R1 on Thu 28 Jan 2027 and R2 on Thu 11 Mar 2027."* |

### A13 — The initial commit

| | |
|---|---|
| **Current documented position** | **Verified 2 December: the repository has zero commits.** `git log` reports *"your current branch 'main' does not have any commits yet"*. 333 files are uncommitted, including this plan, the whole architecture set and the four P0 design documents. Remote `origin` is configured. CI has never run; no pull request is possible; no backup of any of this work exists. This is risk **R15**, and it is the reason plan v3's loss was unrecoverable. |
| **Safety checked** | A secret scan over all 333 candidate files found **no key material** — no API keys, tokens, private keys or JWTs. No `.env` file is present. `.gitignore` is comprehensive (11 KB, secrets sections first) and deliberately separates tracked shared config from ignored runtime state. `.claude/settings.json` holds hook commands only. |
| **Status** | **DONE — no approval needed.** Your readiness instruction authorised the commit if the repository was safe and a remote was configured. Both held, so it was executed: commit **`08bb76c`**, 338 files, 60,321 insertions, pushed to `origin/main`. Verified: local `HEAD` equals `origin/main`, the pushed constitution reads 1.4.0, and the working tree is clean. Nothing was force-pushed and no history was overwritten — there was none to overwrite. |
| **One trap avoided, worth knowing about** | Git's **index** held the unfilled Spec Kit constitution template (`[CONSTITUTION_VERSION]` placeholders) while the working tree held the real 1.4.0. A plain `git commit` of the index would have committed a **blank constitution** as your project's founding document. The working tree was committed deliberately instead. |
| **Consequences** | Work is now recoverable and has a remote copy. Risk **R15** is retired. CI has a basis to run on. Branch protection (**A17**) is unblocked, though it still needs the P0.2 CI workflow to exist before its required checks can be named. |
| **What you may want to do** | Open the repository on GitHub and confirm it looks as you expect. If anything in the commit should not be public to your collaborators, say so now — amending the first commit is cheap today and expensive later. |

---

## 3. Gate 0 decisions — needed by Thu 10 Dec, not before Phase 0 starts

### A18 — Three operational decisions

#### D41 — Disable the Supabase Data API

| | |
|---|---|
| **Current position** | Proposed. Not previously recorded in any architecture document; the P0 design found the gap. |
| **Recommended** | **Disable it** — exposed schemas set to **none** — in all three projects, paired with revoking `anon`'s default privileges and `usage on schema public` in migration 1. |
| **Why** | Decision **D10** already says the browser never queries Postgres and Supabase JS is used for authentication only. With that true, PostgREST serves no purpose in this product, and leaving it on makes every table's RLS load-bearing against an anonymous, internet-facing endpoint. Setting exposed schemas to none removes the surface rather than defending it. |
| **Security implication of *not* doing it** | Every table in `public` stays reachable by an anonymous HTTP request, with RLS as the only control. A single missing policy becomes a public data leak rather than an internal bug. |
| **Operational implication** | None for this product. It would matter only if a future client queried Postgres directly, which D10 forbids. Re-enabling it later would silently re-expose every table, so it must stay a decision, never a setting someone flips. |
| **Exact approval required** | *"Approve D41: the Supabase Data API is disabled in all three projects."* |

#### D42 — One bilingual template for Supabase-sent auth email

| | |
|---|---|
| **Current position** | Proposed. |
| **Recommended** | **One bilingual template** per Supabase-sent auth email (magic link, password reset, confirmation, email change): an English block, then an Arabic block in an RTL container, both carrying the same action link. API-owned email (invitations, correction-request and report-ready notices) stays **fully localised** per recipient. |
| **Why it is forced, not chosen** | Supabase Auth allows one template per email type with no per-recipient locale, and at the moment it sends a password reset the recipient is **by definition not signed in**, so their locale is unknown. |
| **Implication** | Gate 0's "a test invite received in the recipient's language, and magic-link and password-reset emails received as the bilingual template" must be read exactly that way — it is not a weaker criterion, it is the accurate one. |
| **Alternative** | Stop using Supabase's mailer for auth email: generate links through the admin API and send them ourselves through Resend. That buys true per-locale auth email at the cost of four more templates and a link-generation path. A reasonable **P1 or P2** refinement; not a P0 one. |
| **Exact approval required** | *"Approve D42: Supabase-sent auth emails ship as one bilingual template; API-owned email stays localised."* |

#### D43 — `pgtap` present in production

| | |
|---|---|
| **Current position** | Proposed. |
| **Recommended** | **Install `pgtap` by migration in all environments, production included.** |
| **Why** | The extension is created by migration 1, so it exists wherever the migration chain runs. It adds no grants to `anon` or `authenticated` and exposes no data. The alternative — creating it outside the migration chain — means production's schema is **no longer the schema CI proved**, which is a worse risk than the extension's presence. |
| **Security implication** | Minimal: no data exposure, no privilege grant. The surface is a test-assertion function library. |
| **If you prefer it absent from production** | The one supportable variation is a final **production-only migration that drops it**, recorded as a decision. Say so and it will be written that way. |
| **Exact approval required** | *"Approve D43: `pgtap` is installed by migration in all environments."* (or *"…except production, by a final drop migration."*) |

### A19 — D40 / C10: region-only assignment scope in P1

| | |
|---|---|
| **Current position** | Proposed, and it is a genuine sequencing conflict rather than a preference. `roadmap.md` had P1 exit on "assignment scope enforced at API and SQL", and FB-001 describes region **and** store assignments — but `user_assignments.location_id` needs a composite foreign key to `locations`, which migration order puts in **P2.1 (27 Dec)**, while assignment administration is **P1.3 and P1.6 (13–24 Dec)**. |
| **Recommended** | **P1 ships region assignments only**, enforced at API and SQL. `POST /assignments` returns **422** for `scope_type: "location"` until P2.3. P0 ships the `location_id` column with a `CHECK (location_id is null)` that the P2 migration drops in the same file that adds the foreign key. The **Gate 1** exit criterion is reworded to "**region** assignment scope enforced at API and SQL"; store scope becomes a **Gate 2** criterion. |
| **Why not just ship the column without the key** | A `location_id` with no composite foreign key is precisely how a dangling cross-tenant reference gets created — the thing Principle I's composite-FK rule exists to prevent. |
| **Consequence** | **Nothing is dropped.** Store scope moves to P2 with the table it depends on. Only the Gate 1 wording changes. |
| **Exact approval required** | *"Approve D40: P1 delivers region assignment scope; store scope arrives in P2 with the `locations` table, and the Gate 1 exit criterion is reworded accordingly."* |

### A20 — D46: R1 AI-provider implementation scope

**This is the one entry where your stated selection and the written plan were in direct conflict,
and it needs your answer on depth rather than on principle.**

| | |
|---|---|
| **What you selected** | All three intended providers: **OpenAI, Anthropic and Google Gemini** — not an Anthropic-only implementation. |
| **What the documents said** | `architecture/ai.md` marked OpenAI and Gemini "**interface only**", and `roadmap.md` listed "additional AI providers (OpenAI, Gemini)" under **R2**. That deferred a confirmed requirement. Both are now corrected to R1. |
| **Recommended (D46)** | **All three providers implemented, registered in `ai_provider_config`, covered by adapter contract tests, and available for routing and fallback in R1. Anthropic stays the default** for every purpose. Bedrock (Frankfurt) stays a configuration switch. **R2 adds per-purpose tuning and the usage-detail UI, not provider coverage.** |
| **What it costs** | Three adapter classes instead of one, each a thin HTTP client behind the same Protocol · three sets of recorded-response contract tests · **three provider accounts and keys instead of one** (action **A10** widens accordingly) · one eval-harness run per provider against your sample files (**A1**) · per-provider cost coefficients in `ai_usage`. Small, but not zero. |
| **What it buys** | Fallback is genuinely **cross-provider from day one**. That is the only configuration in which one provider's outage degrades latency instead of disabling AI features. Shipping one provider and calling the others "interface-ready" leaves the fallback chain untested — which is the same as not having it. |
| **Alternative, if you want the smaller R1** | Anthropic and **one** second provider implemented in R1 (OpenAI is the natural pick, as the eval comparison most people want), Gemini in early R2. Say so and the roadmap will record it as an explicit, dated deferral rather than a silent one. |
| **Six things kept apart** | `architecture/ai.md` now tabulates architecture support, actual integrations, testing, default provider, routing and fallback separately, so "provider support" cannot drift back into one ambiguous phrase. |
| **Exact approval required** | *"Approve D46: all three providers implemented and tested in R1, Anthropic default."* — or name the smaller scope. |

### A21 — D47: dark mode default, light mode supported

| | |
|---|---|
| **Current position** | **This requirement appeared in no project document before 2 December.** It was surfaced by your readiness instruction and is now recorded as **D47**, with the requirement itself Accepted on your statement and only the design deliverable pending. |
| **Recommended** | **Dark is the default theme; light is fully supported, not a degraded fallback.** Both themes come from design tokens — one token set per theme, emitted as CSS custom properties — delivered together in **A8**. The preference is stored per user on `profiles` and applied server-side so there is no flash of the wrong theme. The **print route and all email stay light** regardless of the user's theme. |
| **Why it affects A8 and the date** | A second theme added after components exist is a repaint of every screen. Claude Design must deliver both token sets on **Thu 3 Dec**, which is the deliverable that conflict **C8** already flags as one working day away. |
| **Test consequence** | Theme × direction is a four-way matrix: visual regression covers dark-LTR, dark-RTL, light-LTR and light-RTL, and axe-core contrast runs against **both** themes — a palette that passes WCAG AA on dark can fail it on light. |
| **Exact approval required** | *"Confirm D47: Claude Design delivers dark (default) and light token sets in A8, and both themes enter the visual-regression and accessibility suites."* |

---

## 4. Already recorded from your readiness instruction — no further approval needed

These were selections you stated on 2 December. They are now recorded as **Accepted**, with the
instruction as the evidence of record. Listed so you can correct anything mis-recorded.

| Decision | What is now recorded |
|---|---|
| **D25** Research projects | **Shared across the whole tenant.** Organisational containers, **never** a security or tenant boundary. The project filter may only **narrow**; it can never widen tenant access. No RLS policy consults `project_members`, and **no role's access is gated on project membership**. One contradicting cell in the permission matrix — Field Supervisor "(if project member)" — has been removed. |
| **D26** AI providers | All three intended providers selected: **OpenAI, Anthropic, Google Gemini**. Provider-independent adapter. Anthropic is the **default**, which is not the same as being the only implementation. Depth per release is **D46 / A20**. |
| **D30** Hosting region | **EU / Frankfurt selected.** Recorded consistently in the architecture and the registry. **Explicitly not** a confirmation of PDPL compliance and **not** an approval of international data transfers — the legal approval stays a gate before customer data (**C9 / A4**). |
| **D47** Theme | Dark default, light supported — recorded as a requirement; only the design deliverable is pending (**A21**). |

---

## 5. Open conflicts carrying recommendations but not blocking Phase 0

| # | Conflict | Recommendation | When you need to answer |
|---|---|---|---|
| **C3** | Gate 3 is Jan 9 in one update and Jan 29 in plan v2.1 — **both are weekend days** | Gate 3 = **Thu 28 Jan 2027**. Jan 9 does not fit a final gate at any scope and most likely referred to a different milestone | With C6 |
| **C4** | "O5" means design deliverables (Dec 4) in one document and pilot customers (Dec 31) in another | **O5 = design deliverables**, restated to Thu 3 Dec (now **A8**); pilot customers become **A9** | With A6 |
| **C5** | D17 puts the pilot on Jan 12, which the expanded scope cannot support | Internal pilot on **staging from Sun 17 Jan**; customer pilot on production from **Sun 31 Jan**, after Gate 3 | Before Gate 2 |
| **C8** | Design tokens and the sign-in/app-shell screens are both due Thu 3 Dec — **one working day away**, and D47 has just widened the token scope to two themes | Keep Thu 3 Dec for **tokens and the type scale only**, now covering both themes; full screen set by **Thu 10 Dec** | **Now** — it is tomorrow |
| **C9** | Saudi PDPL residency versus EU hosting | Keep EU/Frankfurt with the appropriate transfer basis; revisit before any customer requiring in-Kingdom residency | **Before customer data** (A4) |

---

## 6. One-page answer sheet

Copy, delete what you disagree with, and send back.

```
PHASE 0 ENTRY
  A6  — I approve implementation plan v2.3, including conflicts C1-C10 ......... [ ]
  C7  — I ratify constitution 1.4.0; 1.3.0 is recorded as skipped ............. [ ]
  C1+C2 — I adopt the ID crosswalk; D13 and D16 stay Reserved ................. [ ]
  C6  — I approve R1 Thu 28 Jan 2027 and R2 Thu 11 Mar 2027 ................... [ ]
  A13 — initial commit and push ................................... [DONE 08bb76c]

GATE 0 (by Thu 10 Dec)
  A18 / D41 — Supabase Data API disabled in all three projects ................ [ ]
  A18 / D42 — one bilingual template for Supabase-sent auth email ............. [ ]
  A18 / D43 — pgtap installed by migration in all environments ................ [ ]
  A19 / D40 — P1 ships region scope; store scope in P2; Gate 1 reworded ....... [ ]
  A20 / D46 — all three AI providers in R1, Anthropic default ................. [ ]
  A21 / D47 — dark (default) + light token sets in A8 ......................... [ ]

DUE TOMORROW, THU 3 DEC — not decisions, but actions only you can take
  A1  — sample files (2-3 per data type)
  A2  — domain, DNS access, Resend SPF/DKIM/DMARC
  A5  — Resend dev and prod keys entered in Supabase and GitHub
  A8  — design tokens + EN/AR type scale, both themes (C8, D47)

BEFORE CUSTOMER DATA
  A4 / C9 — PDPL and data-residency confirmation .............................. [ ]
```
