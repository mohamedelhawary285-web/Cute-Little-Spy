# Phase 0 — Product Owner Approval Register

**Version:** 1.2 · **Date:** 2026-12-02 · **For:** the product owner
**v1.2 records your approvals of 2026-12-02.** Every entry that needed an answer has one. The
recommendations and consequences are kept unchanged, as the record of what each approval was made
on; each entry now also carries what you decided.
**Companion documents:** `phase-0-readiness-report.md` (what was audited and found) ·
`phase-0-execution-checklist.md` (what happens now that these are given) ·
`open-items.md` (the authoritative registry these entries draw from; **§7.1 is the evidence of
record for every approval below**)

Every decision that needed your answer, in one place. Nothing here was approved on your behalf.

---

## 0. What you approved — Wed 2 Dec 2026

| Item | Your decision | Effect |
|---|---|---|
| **A6** — plan v2.3 | **Approved**, naming v2.3 (v2.3.2) | Planning baseline adopted, with the C1–C8 and C11 resolutions. You explicitly confirmed C9, C10, A18–A21 outside it, and C3/C4/C5/C8 **adopted but not closed** |
| **C7** — constitution | **Ratified 1.4.0 as published**; 1.3.0 skipped | In force from 2 Dec. D44 and D45 come into force with it |
| **C1 / C2** — baseline | **Adopted** the §2 crosswalk, plan v2.3 and ADRs 0001–0011 | **D13 and D16 Reserved permanently** |
| **C6** — release split | **Approved** the two tiers | R1 Pilot Core, then R2 MVP Complete |
| **C11** — rebaseline | **Approved** | **Gate 0 Thu 17 Dec 2026 · R1 Thu 4 Feb 2027 · R2 Thu 18 Mar 2027** |
| **A18 / D41** | **Approved** | Supabase Data API disabled in all three projects |
| **A18 / D42** | **Approved** | One bilingual template for Supabase-sent auth email |
| **A18 / D43** | **Approved** | `pgtap` installed by migration in all environments, production included — no drop migration |
| **A19 / D40** | **Approved** | P1 ships region scope; store scope in P2; Gate 1 reworded |
| **A20 / D46** | **Approved** | All three AI providers in R1, Anthropic default. **A10 now needs three accounts** |
| **A21 / D47** | **Confirmed** | Dark (default) + light token sets in A8. **A8's deliverable is two complete themes** |

**Phase 0 is authorised. P0 Day 1 is Thu 3 Dec 2026**, per your direction to start on the next
Saudi working day. Gate 0 stays at Thu 17 Dec with **4 working days of float**.

**Still yours, and still open:** **A1**, **A2**, **A5**, **A8** (you are working these) ·
**A4 / C9** the PDPL and residency confirmation, which gates **customer data** · **A17** branch
protection · **A22** the Saudi holiday calendar, due Thu 14 Jan 2027 · **C3, C4, C5, C8** adopted
but amendable, with **C8's timetable** the one still worth an answer · **A3, A10, A14, A15, A16**.

---

## 1. What blocks what

### 1.0 What approving A6 does — and does not — cover

A6 previously read "approve plan v2.3, including conflicts **C1–C10**", while the plan listed C3,
C4, C5, C8 and C9 as non-blocking. That read as a contradiction and could have been taken to mean
that signing A6 silently closed the residency question or the Gate 1 scope change. **It does not.**
Four tiers, now identical in every document:

| Tier | Items | Blocks the start? | Closed by your A6 approval? | **Position after 2 Dec** |
|---|---|---|---|---|
| **1 — You must approve these before Phase 0 starts** | **A6** · **C1** · **C2** · **C6 / D32** · **C11** · **C7** | **YES** | **Yes** — name each one | **All approved 2 Dec. Phase 0 authorised** |
| **2 — Recommendations adopted with the baseline** | **C3** Gate 3 date · **C4** the O5 identifier collision · **C5** pilot dates · **C8** design-deliverable split | No | **Adopted, but not closed.** Each keeps its own row in `open-items.md` §3 and you may amend any of them later | **Adopted, not closed**, at your explicit confirmation. **C8's timetable is still worth an answer** — see §5 |
| **3 — Required before Gate 0 exit** | **C10 / D40** (A19) · **D41, D42, D43** (A18) · **D46** (A20) · **D47** design consequence (A21) | No, but Gate 0 cannot close | **No — outside A6's scope** | **All four given separately on 2 Dec.** Gate 0 criteria X-j to X-m cleared |
| **4 — Required before customer data is loaded** | **C9 / D30 residency** (A4) | No, but no customer data may be loaded | **No — outside A6's scope** | **Open, unchanged.** No customer data until it closes |

**Nothing has been closed silently.** All eleven conflicts still carry their own status.

### 1.1 Blocks the start of Phase 0 — five items · **ALL GIVEN 2 DEC**

| # | Item | Your decision |
|---|---|---|
| ~~**A6**~~ | Approve plan **v2.3** | **APPROVED 2 Dec**, naming v2.3 (v2.3.2) |
| ~~**C7**~~ | Publish constitution **1.4.0** | **RATIFIED 2 Dec** as published; 1.3.0 skipped |
| ~~**C1 + C2**~~ | Adopt the decision-ID crosswalk and the lost-v3 baseline | **ADOPTED 2 Dec**; D13 and D16 Reserved permanently |
| ~~**C6**~~ | Accept the R1/R2 release **split** | **APPROVED 2 Dec** — two tiers |
| ~~**C11**~~ | Accept the **rebaselined calendar** — Gate 0 Thu 17 Dec, R1 Thu 4 Feb, R2 Thu 18 Mar 2027 | **APPROVED 2 Dec** on those dates |
| ~~**A13**~~ | ~~Instruct the initial commit and push~~ | **DONE and verified 2 Dec** — `08bb76c` is in `origin/main`. No decision needed |

**The Tue 8 Dec deadline was met with six days to spare.** Gate 0 holds at Thu 17 Dec, and the
early approval bought **4 working days of float** against A2, A5 and A8, whose external lead times
are what Gate 0 actually waits on.

### 1.2 Required before Gate 0 exit (**Thu 17 Dec 2026**) — did **not** block the start

~~**A18** (D41, D42, D43)~~ · ~~**A19** (D40/C10)~~ · ~~**A20** (D46)~~ · ~~**A21** (D47)~~ —
**all four given on 2 Dec**, two weeks early.

**Still open:** the non-decision actions **A2**, **A5**, **A8** and **A17**. None of them is a
decision; each is an external or configuration action, and together they are now the only open
items that can move Gate 0.

### 1.3 Required before customer data is loaded — the hardest gate

**A4 / C9** — the PDPL and data-residency confirmation. Selecting EU/Frankfurt did **not** close
this, and no amount of engineering can.

---

## 2. The decisions, in full

### A6 — Approve plan v2.3

| | |
|---|---|
| **Current documented position** | `implementation-plan.md` is at **v2.3.2** and its status line now reads **approved planning baseline**, dated 2026-12-02. Several documents previously asked you to approve "v2.2"; all say v2.3. |
| **Recommended** | **Approve v2.3**, naming the version explicitly in your approval. |
| **Alternatives** | Amend specific work packages, phases or dates before approving. |
| **Consequences** | Approving unblocks P0 and the first Spec Kit command. It adopts the recorded resolutions of **C1–C8 and C11**. **It does not approve C9, C10, A18, A19, A20 or A21** — those stay open and are tracked separately (§1.0). Of the conflicts it does adopt, C3, C4, C5 and C8 are **adopted, not closed**: each keeps its own status row and you may amend any of them. |
| **Exact approval required** | *"I approve implementation plan v2.3, adopting the recorded resolutions of conflicts C1–C8 and C11. C9, C10, A18, A19, A20 and A21 remain open."* |
| **YOUR DECISION — 2 Dec 2026** | **GIVEN.** *"I approve implementation plan v2.3 (v2.3.2). This adopts the resolutions of C1–C8 and C11."* You explicitly confirmed that **C9, C10, A18, A19, A20 and A21 remain open and outside this approval**, and that **C3, C4, C5 and C8 are adopted but not closed**. Action **A6 closed**; the plan's status line now reads *approved planning baseline* |

### C7 — Publish constitution 1.4.0

| | |
|---|---|
| **Current documented position** | One constitution exists on disk, at **1.4.0**, complete and internally consistent. **1.3.0 was never published as a file** — it appears only as the "from" version inside 1.4.0's own change report. The copy staged in git is the blank Spec Kit template. The registry previously recommended publishing *1.3.0*; that recommendation was stale and is corrected. |
| **What 1.4.0 adds over 1.2.0** | Principle I: `anon` holds no privilege and the Data API is off; the five-value membership enum; the two-table audit split. Principle VI: the `audit_log`/`platform_audit_log` names and the bilingual auth-email rule. Principle IX: one implementer extended to three, with per-layer file ownership and a named review gate. |
| **Why it cannot wait** | Every P0 work package cites a rule that **only 1.4.0 states**: `api_user` (D18), the five-value enum (D36), the audit split (D37), the `anon` baseline. P0.3 and P0.4 cannot be written against an unpublished constitution. |
| **Recommended** | **Publish 1.4.0.** The audit made exactly **one** edit to its normative text: the Technology Constraints AI row read "OpenAI and Gemini interface-ready", which contradicted your own selection of all three providers (D26). It now names all three with Anthropic as the default. No principle and no governance rule changed. The version stays 1.4.0 rather than becoming 1.4.1, because 1.4.0 has never been ratified — and minting a 1.4.1 to supersede a never-published 1.4.0 would recreate exactly the phantom-version problem C7 exists to clean up. |
| **Consequences** | 1.3.0 is recorded as **skipped, never published**. D44 and D45 come into force with it. |
| **Exact approval required** | *"I ratify constitution 1.4.0 as published. Version 1.3.0 is recorded as skipped."* |
| **YOUR DECISION — 2 Dec 2026** | **GIVEN, verbatim.** Constitution **1.4.0 is in force from 2026-12-02**; its footer records the ratification and 1.3.0 is recorded as skipped. Conflict **C7 closed**. D44 and D45 are in force with it, and ADR 0011 is **Accepted** |

### C1 and C2 — The decision baseline after the loss of plan v3

| | |
|---|---|
| **Current documented position** | Two sessions on 30 November issued decision numbers without a shared registry; D12 and D13 were each used twice. A forced write then overwrote plan v3, which is **unrecoverable**: at the time, and right up to the initial commit on 2 December, the repository had **no commits at all**, so there was no history, no reflog and no dangling object holding it, and the claude-flow memory store is empty. ADR 0001 is the only surviving artefact. The commit made on 2 December preserves everything from that point forward but cannot reach back. |
| **Recommended** | Adopt the crosswalk: **D12 = hybrid delivery** (an accepted ADR outranks a plan table), email identities → **D22**, coding assistants → **D23**. Adopt **plan v2.3 plus ADRs 0001–0011** as the authoritative baseline. **Keep D13 and D16 Reserved permanently.** |
| **Alternatives** | If you recall what D13 and D16 were, they are restored to those numbers (action **A12**). |
| **Consequences** | Reserved IDs are never reassigned, so older references stay readable. Nothing is invented to fill them. |
| **Exact approval required** | *"I adopt the §2 crosswalk and plan v2.3 plus ADRs 0001–0011 as the baseline. D13 and D16 stay Reserved."* |
| **YOUR DECISION — 2 Dec 2026** | **GIVEN**, with *"D13 and D16 stay Reserved **permanently**"*. Conflicts **C1 and C2 closed**; ADR 0009 **Accepted**. Action **A12** (restoring D13/D16 from memory) is therefore moot and will not be pursued |

### C6 — The R1/R2 release split

| | |
|---|---|
| **Current documented position** | 42 working days remain to Thu 28 Jan. The scope confirmed on 30 November was already tight; this revision added the six-role model with scoping, field operations, research projects, AI chat, a reports module and a third environment. |
| **Recommended** | **Two tiers: R1 Pilot Core, then R2 MVP Complete.** Nothing is dropped; items move between releases. **The dates come from C11, not from here** — now **R1 Thu 4 Feb 2027** and **R2 Thu 18 Mar 2027**. |
| **Alternative** | One release around **Thu 18 Mar 2027** with no pilot in between — costs roughly six weeks of customer feedback. |
| **Not recommended** | Keeping both the full scope and the original January date. The first things to suffer would be the cross-tenant tests and the approval-integrity rules, which are the two places where a defect is unrecoverable. |
| **Exact approval required** | *"I approve the two-tier release structure: R1 Pilot Core, then R2 MVP Complete, on the C11 dates."* |
| **YOUR DECISION — 2 Dec 2026** | **GIVEN.** The two-tier structure is approved, **and C11's dates with it, separately and explicitly**. Conflict **C6 closed**; **D31 and D32 Accepted**; ADR 0008 **Accepted** |

### C11 — The rebaselined calendar *(new)*

| | |
|---|---|
| **Current documented position** | P0 was planned as **Wed 2 Dec → Thu 10 Dec** (7 working days). On Wed 2 Dec the entry criteria were not met, and four of the five are **still open**, so **no P0 work package started and Dec 2 was not a P0 working day.** The window lapsed un-started. Every downstream milestone inherits the slip, and D32's dates (R1 Thu 28 Jan, R2 Thu 11 Mar) assumed the Wed 2 Dec start. |
| **What was *not* done** | **Nothing was compressed.** P0 keeps all seven working days and every later phase keeps its full duration. No test layer was removed and no gate criterion was weakened to protect a date. |
| **The rule** | P0 day 1 = the **first Saudi working day after all five entry criteria are recorded** (Sun–Thu; Fri and Sat non-working, per D31). |
| **Recommended** | **Gate 0 on Thu 17 Dec 2026**, with this cascade: Gate 1 **Thu 31 Dec 2026** · Gate 2 **Thu 21 Jan 2027** · Gate 3 / **R1 Thu 4 Feb 2027** · Gate 4 / **R2 Thu 18 Mar 2027** · internal pilot on staging **Sun 24 Jan 2027** · customer pilot **Sun 7 Feb 2027**. |
| **Why Thu 17 Dec specifically** | It is the **only** candidate date that keeps every gate on a Thursday and every phase start on a Sunday, as **D31** requires. It also preserves the costing: Wed 9 Dec → R1 is **42 working days**, exactly the figure the original Dec 2 → Jan 28 plan was built on. |
| **Approving earlier does not gain you a day** | Gate 0's email criterion waits on **A2** (registrar access, SPF/DKIM/DMARC published, *then* Resend domain verification) and **A5**; its token criterion waits on **A8**, now two complete themes under D47. These are external lead times. An approval on Thu 3 Dec gives a Sun 6 Dec start and **10 working days of window for 7 days of work** — the 3 days of float land exactly on those dependencies (risk **R16**). |
| **The deadline that matters** | **Tue 8 Dec** — **met on Wed 2 Dec.** Gate 0 holds at Thu 17 Dec, and the six days saved became 4 working days of float inside the P0 window. |
| **Consequences** | **R1 and R2 each move by exactly seven calendar days.** This buys **no scope relief** — risk R2 (scope versus 42 working days) is unchanged, because capacity is identical. It supersedes the dates inside **D32**, whose two-tier structure is unchanged and still approved under C6. The two are listed separately so that approving the split is not mistaken for approving a Thu 28 Jan R1 that is no longer reachable. |
| **Exact approval required** | *"I accept the rebaselined calendar: Gate 0 Thu 17 Dec 2026, R1 Thu 4 Feb 2027, R2 Thu 18 Mar 2027."* |
| **YOUR DECISION — 2 Dec 2026** | **GIVEN on exactly those dates.** Conflict **C11 closed**. Because the approval landed on **Wed 2 Dec**, P0 Day 1 is **Thu 3 Dec 2026** and the window holds **11 working days for 7 days of work — 4 working days of float** |

### A13 — The initial commit

| | |
|---|---|
| **What was found (historical)** | On 2 December, before the commit: the repository had **zero commits** — `git log` reported *"your current branch 'main' does not have any commits yet"* — and 333 files were uncommitted, including this plan, the whole architecture set and the four P0 design documents. Remote `origin` was configured. CI had never run, no pull request was possible, and no backup of any of that work existed. This was risk **R15**, and it is the reason plan v3's loss was unrecoverable. |
| **State when this entry was written** | **Two commits, both pushed.** `08bb76c` (initial) and `7551fc1` (A13 status record). `08bb76c` is **contained in `origin/main`**; **338 files tracked**; working tree **clean**; the constitution read back out of `origin/main` is **1.4.0**. Two further commits followed on 2 Dec — the final consistency correction and this approval record. **Live Git state: `open-items.md` §6.2**, the only place that states it. |
| **Safety checked before committing** | A secret scan over all candidate files found **no key material** — no API keys, tokens, private keys or JWTs. No `.env` file is present. `.gitignore` is comprehensive (11 KB, secrets sections first) and deliberately separates tracked shared config from ignored runtime state. `.claude/settings.json` holds hook commands only. |
| **Status** | **DONE — no approval needed.** Your readiness instruction authorised the commit if the repository was safe and a remote was configured. Both held, so it was executed: commit **`08bb76c`**, 338 files, 60,321 insertions, pushed to `origin/main`. Verified: local `HEAD` equals `origin/main`, the pushed constitution reads 1.4.0, and the working tree is clean. Nothing was force-pushed and no history was overwritten — there was none to overwrite. |
| **One trap avoided, worth knowing about** | Git's **index** held the unfilled Spec Kit constitution template (`[CONSTITUTION_VERSION]` placeholders) while the working tree held the real 1.4.0. A plain `git commit` of the index would have committed a **blank constitution** as your project's founding document. The working tree was committed deliberately instead. |
| **Consequences** | Work is now recoverable and has a remote copy. Risk **R15** is retired. CI has a basis to run on. Branch protection (**A17**) is unblocked, though it still needs the P0.2 CI workflow to exist before its required checks can be named. |
| **What you may want to do** | Open the repository on GitHub and confirm it looks as you expect. If anything in the commit should not be public to your collaborators, say so now — amending the first commit is cheap today and expensive later. |

---

## 3. Gate 0 decisions — **ALL FOUR GIVEN 2 DEC 2026**, two weeks before the gate

These were due by **Thu 17 Dec 2026** and did not block the start of Phase 0. You gave all four
with the entry approvals instead, so Gate 0's decision criteria **X-j, X-k, X-l and X-m are
cleared** and nothing in P0.3, P0.5 or P0.7 waits on a decision. Each entry keeps its
recommendation and reasoning, as the record of what the approval was made on.

### A18 — Three operational decisions · **all three approved**

#### D41 — Disable the Supabase Data API

| | |
|---|---|
| **Current position** | **Approved 2 Dec 2026.** It was not previously recorded in any architecture document; the P0 design found the gap. |
| **Recommended** | **Disable it** — exposed schemas set to **none** — in all three projects, paired with revoking `anon`'s default privileges and `usage on schema public` in migration 1. |
| **Why** | Decision **D10** already says the browser never queries Postgres and Supabase JS is used for authentication only. With that true, PostgREST serves no purpose in this product, and leaving it on makes every table's RLS load-bearing against an anonymous, internet-facing endpoint. Setting exposed schemas to none removes the surface rather than defending it. |
| **Security implication of *not* doing it** | Every table in `public` stays reachable by an anonymous HTTP request, with RLS as the only control. A single missing policy becomes a public data leak rather than an internal bug. |
| **Operational implication** | None for this product. It would matter only if a future client queried Postgres directly, which D10 forbids. Re-enabling it later would silently re-expose every table, so it must stay a decision, never a setting someone flips. |
| **Exact approval required** | *"Approve D41: the Supabase Data API is disabled in all three projects."* |
| **YOUR DECISION — 2 Dec 2026** | **APPROVED, verbatim.** D41 **Accepted**. Migration 1 (P0.3a) pairs it with the `anon` privilege revoke, and P0.5a sets exposed schemas to none in dev |

#### D42 — One bilingual template for Supabase-sent auth email

| | |
|---|---|
| **Current position** | **Approved 2 Dec 2026.** |
| **Recommended** | **One bilingual template** per Supabase-sent auth email (magic link, password reset, confirmation, email change): an English block, then an Arabic block in an RTL container, both carrying the same action link. API-owned email (invitations, correction-request and report-ready notices) stays **fully localised** per recipient. |
| **Why it is forced, not chosen** | Supabase Auth allows one template per email type with no per-recipient locale, and at the moment it sends a password reset the recipient is **by definition not signed in**, so their locale is unknown. |
| **Implication** | Gate 0's "a test invite received in the recipient's language, and magic-link and password-reset emails received as the bilingual template" must be read exactly that way — it is not a weaker criterion, it is the accurate one. |
| **Alternative** | Stop using Supabase's mailer for auth email: generate links through the admin API and send them ourselves through Resend. That buys true per-locale auth email at the cost of four more templates and a link-generation path. A reasonable **P1 or P2** refinement; not a P0 one. |
| **Exact approval required** | *"Approve D42: Supabase-sent auth emails ship as one bilingual template; API-owned email stays localised."* |
| **YOUR DECISION — 2 Dec 2026** | **APPROVED.** D42 **Accepted**. P0.5c builds one bilingual template per Supabase-sent auth email; invitation and notice email stays per-recipient localised. The Resend-API alternative stays a P1/P2 candidate, not a P0 commitment |

#### D43 — `pgtap` present in production

| | |
|---|---|
| **Current position** | **Approved 2 Dec 2026**, in the plain form — no production-only drop migration. |
| **Recommended** | **Install `pgtap` by migration in all environments, production included.** |
| **Why** | The extension is created by migration 1, so it exists wherever the migration chain runs. It adds no grants to `anon` or `authenticated` and exposes no data. The alternative — creating it outside the migration chain — means production's schema is **no longer the schema CI proved**, which is a worse risk than the extension's presence. |
| **Security implication** | Minimal: no data exposure, no privilege grant. The surface is a test-assertion function library. |
| **If you prefer it absent from production** | The one supportable variation is a final **production-only migration that drops it**, recorded as a decision. Say so and it will be written that way. |
| **Exact approval required** | *"Approve D43: `pgtap` is installed by migration in all environments."* (or *"…except production, by a final drop migration."*) |
| **YOUR DECISION — 2 Dec 2026** | **APPROVED in the plain form** — *"pgtap installed by migration in all environments"*, production included. **No production-only drop migration.** D43 **Accepted** |

### A19 — D40 / C10: region-only assignment scope in P1 · **APPROVED**

| | |
|---|---|
| **Current position** | **Approved 2 Dec 2026.** It was a genuine sequencing conflict rather than a preference: `roadmap.md` had P1 exit on "assignment scope enforced at API and SQL", and FB-001 describes region **and** store assignments — but `user_assignments.location_id` needs a composite foreign key to `locations`, which migration order puts in **P2.1 (27 Dec)**, while assignment administration is **P1.3 and P1.6 (13–24 Dec)**. |
| **Recommended** | **P1 ships region assignments only**, enforced at API and SQL. `POST /assignments` returns **422** for `scope_type: "location"` until P2.3. P0 ships the `location_id` column with a `CHECK (location_id is null)` that the P2 migration drops in the same file that adds the foreign key. The **Gate 1** exit criterion is reworded to "**region** assignment scope enforced at API and SQL"; store scope becomes a **Gate 2** criterion. |
| **Why not just ship the column without the key** | A `location_id` with no composite foreign key is precisely how a dangling cross-tenant reference gets created — the thing Principle I's composite-FK rule exists to prevent. |
| **Consequence** | **Nothing is dropped.** Store scope moves to P2 with the table it depends on. Only the Gate 1 wording changes. |
| **Exact approval required** | *"Approve D40: P1 delivers region assignment scope; store scope arrives in P2 with the `locations` table, and the Gate 1 exit criterion is reworded accordingly."* |
| **YOUR DECISION — 2 Dec 2026** | **APPROVED.** D40 **Accepted** and conflict **C10 closed**. P0 ships `user_assignments.location_id` with `CHECK (location_id is null)`; `POST /assignments` returns 422 for `scope_type: "location"` until P2.3; **Gate 1 reworded to "region assignment scope enforced at API and SQL"**, with store scope a Gate 2 criterion |

### A20 — D46: R1 AI-provider implementation scope · **APPROVED, full scope**

**This was the one entry where your stated selection and the written plan were in direct conflict,
and it needed your answer on depth rather than on principle. You approved the full scope: all three
providers in R1.**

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
| **YOUR DECISION — 2 Dec 2026** | **APPROVED at the full scope**, not the smaller one: **all three providers — Anthropic, OpenAI and Gemini — in R1, Anthropic default.** D46 **Accepted**; ADR 0004 is now Accepted in full. **Consequence you should act on: A10 needs three provider accounts and keys, not one** |

### A21 — D47: dark mode default, light mode supported · **CONFIRMED**

| | |
|---|---|
| **Current position** | **This requirement appeared in no project document before 2 December.** It was surfaced by your readiness instruction and is now recorded as **D47**, with the requirement itself Accepted on your statement and only the design deliverable pending. |
| **Recommended** | **Dark is the default theme; light is fully supported, not a degraded fallback.** Both themes come from design tokens — one token set per theme, emitted as CSS custom properties — delivered together in **A8**. The preference is stored per user on `profiles` and applied server-side so there is no flash of the wrong theme. The **print route and all email stay light** regardless of the user's theme. |
| **Why it affects A8 and the date** | A second theme added after components exist is a repaint of every screen. Claude Design must deliver both token sets on **Thu 3 Dec**, which is the deliverable that conflict **C8** already flags as one working day away. |
| **Test consequence** | Theme × direction is a four-way matrix: visual regression covers dark-LTR, dark-RTL, light-LTR and light-RTL, and axe-core contrast runs against **both** themes — a palette that passes WCAG AA on dark can fail it on light. |
| **Exact approval required** | *"Confirm D47: Claude Design delivers dark (default) and light token sets in A8, and both themes enter the visual-regression and accessibility suites."* |
| **YOUR DECISION — 2 Dec 2026** | **CONFIRMED.** D47 **Accepted** in full. **A8's deliverable is now two complete token sets**, P0.7a and P0.7b build both, `profiles.theme` defaults to `dark` (P0.3g), and the visual-regression matrix is four-way: dark-LTR, dark-RTL, light-LTR, light-RTL, with axe-core contrast run against both themes |

---

## 4. Already recorded from your readiness instruction — no further approval needed

These were selections you stated on 2 December. They are now recorded as **Accepted**, with the
instruction as the evidence of record. Listed so you can correct anything mis-recorded.

| Decision | What is now recorded |
|---|---|
| **D25** Research projects | **Shared across the whole tenant.** Organisational containers, **never** a security or tenant boundary. The project filter may only **narrow**; it can never widen tenant access. No RLS policy consults `project_members`, and **no role's access is gated on project membership**. One contradicting cell in the permission matrix — Field Supervisor "(if project member)" — has been removed. |
| **D26** AI providers | All three intended providers selected: **OpenAI, Anthropic, Google Gemini**. Provider-independent adapter. Anthropic is the **default**, which is not the same as being the only implementation. Depth per release is **D46 / A20**. |
| **D30** Hosting region | **EU / Frankfurt selected.** Recorded consistently in the architecture and the registry. **Explicitly not** a confirmation of PDPL compliance and **not** an approval of international data transfers — the legal approval stays a gate before customer data (**C9 / A4**). |
| **D47** Theme | Dark default, light supported. The requirement and the design consequence are **both confirmed** — **A21 closed 2 Dec**. A8 delivers two token sets. |

---

## 5. Conflicts adopted with the baseline, and the one that is still open

**Four of the five below are adopted but not closed**, at your explicit confirmation of 2 December:
C3, C4, C5 and C8 each keep their own row in `open-items.md` §3 and you may amend any of them.
**C9 is untouched by the approval** and still gates customer data. Of the four, only **C8** has a
question left that is worth answering soon — its timetable, since A8 is the Gate 0 criterion with
the longest lead time.

| # | Conflict | Recommendation | When you need to answer |
|---|---|---|---|
| **C3** | Gate 3 is Jan 9 in one update and Jan 29 in plan v2.1 — **both are weekend days** | Gate 3 is a single dated Thursday gate, **now Thu 4 Feb 2027** under C11. Jan 9 does not fit a final gate at any scope and most likely referred to a different milestone | **Adopted 2 Dec, not closed.** Amend if you disagree |
| **C4** | "O5" means design deliverables (Dec 4) in one document and pilot customers (Dec 31) in another | **O5 = design deliverables** (now **A8**); pilot customers become **A9** | **Adopted 2 Dec, not closed** |
| **C5** | D17 puts the pilot on Jan 12, which the expanded scope cannot support | Internal pilot on **staging from Sun 24 Jan 2027**; customer pilot on production from **Sun 7 Feb 2027**, after Gate 3 (rebaselined by C11) | **Adopted 2 Dec, not closed** |
| **C8** | Design tokens and the sign-in/app-shell screens were both due Thu 3 Dec, and D47 has widened the token scope to **two complete themes**. A8 is the Gate 0 criterion with the longest external lead time | **Tokens and the EN/AR type scale for both themes first** (enough to unblock Track C); **full screen set by Gate 0, Thu 17 Dec 2026**. | **Adopted 2 Dec, not closed — and the one still worth your answer.** A8 is immediate and D47 widened it to two themes |
| **C9** | Saudi PDPL residency versus EU hosting | Keep EU/Frankfurt with the appropriate transfer basis; revisit before any customer requiring in-Kingdom residency | **STILL OPEN — explicitly outside A6's scope**, as you confirmed. Before customer data (**A4**) |

### A22 — Confirm the Saudi public-holiday calendar *(new, and you should know about it)*

| | |
|---|---|
| **What was found** | The roadmap asserted that *"no Saudi public holiday falls between Dec 2 2026 and Mar 11 2027"*. **That was wrong, and it was wrong for the original January plan too.** **Founding Day is 22 February**, an annual public holiday, and **Mon 22 Feb 2027 is a working day** in the Sun–Thu week. Separately, **Ramadan 1448 is expected to begin in February 2027**, which brings statutory reduced working hours, and **Eid al-Fitr is expected around mid-March 2027** — potentially on or beside the rebaselined R2 date. |
| **Why I am not simply fixing the dates** | Eid dates are set by official announcement and moon sighting; asserting them here would be inventing a number. Founding Day I am confident about; the Ramadan and Eid dates need your confirmation. |
| **How bad is it** | **Much less bad than it sounds, and it does not touch R1.** All three events fall **after R1 (Thu 4 Feb 2027)**. P0, P1, P2, P3, Gates 0–3 and the 42-working-day capacity are **unaffected**. The exposure is confined to **P4 (Sun 7 Feb → Thu 18 Mar 2027) and the R2 date**. |
| **Recommended** | Confirm the official holiday calendar and the Ramadan working-hours policy by **Thu 14 Jan 2027** — before Gate 3, so P4's 30 working days can be recounted while there is still time to act on the answer. If Ramadan hours and Eid consume more than a few days, **R2 moves again**; that is a decision for Gate 3, not now. |
| **Exact approval required** | *"Here is the confirmed holiday calendar and Ramadan working-hours policy for Dec 2026 – Mar 2027."* — then P4 is recounted and R2 restated if needed. |

---

## 6. One-page answer sheet — **as answered on Wed 2 Dec 2026**

```
PHASE 0 ENTRY  -- deadline was Tue 8 Dec; ANSWERED WED 2 DEC
  A6  — I approve implementation plan v2.3. It adopts C1-C8 and C11.
        C9, C10, A18, A19, A20 and A21 remain open ........................... [X]
  C7  — I ratify constitution 1.4.0; 1.3.0 is recorded as skipped ............ [X]
  C1+C2 — I adopt the ID crosswalk; D13 and D16 stay Reserved ................ [X]
  C6  — I approve the two-tier release structure: R1 then R2 ................. [X]
  C11 — I accept the rebaselined calendar:
        Gate 0 Thu 17 Dec 2026 · R1 Thu 4 Feb 2027 · R2 Thu 18 Mar 2027 ...... [X]
  A13 — initial commit and push .......................... [DONE, VERIFIED 08bb76c]
  => PHASE 0 AUTHORISED.  P0 Day 1 = Thu 3 Dec 2026.  Gate 0 Thu 17 Dec,
     4 working days of float.

GATE 0 (were due Thu 17 Dec 2026)  -- ALL FOUR ANSWERED WED 2 DEC
  A18 / D41 — Supabase Data API disabled in all three projects ............... [X]
  A18 / D42 — one bilingual template for Supabase-sent auth email ............ [X]
  A18 / D43 — pgtap installed by migration in all environments ............... [X]
  A19 / D40 — P1 ships region scope; store scope in P2; Gate 1 reworded ...... [X]
  A20 / D46 — all three AI providers in R1, Anthropic default ................ [X]
  A21 / D47 — dark (default) + light token sets in A8 ........................ [X]

STILL OPEN -- and now the only things that can move Gate 0
  C8  — tokens + EN/AR type scale for BOTH themes first;
        full screen set by Gate 0, Thu 17 Dec  (adopted, not closed) ......... [ ]
  A1  — sample files (2-3 per data type)                      [you are on it]
  A2  — domain, DNS access, Resend SPF/DKIM/DMARC             [you are on it]
        (external lead time -- the largest remaining Gate 0 risk)
  A5  — Resend dev and prod keys entered in Supabase and GitHub[you are on it]
  A8  — design tokens + EN/AR type scale, BOTH themes (C8, D47)[you are on it]
  A10 — THREE AI provider accounts and keys, not one (new, from D46) ......... [ ]
  A17 — branch protection on main, after P0.2 exists ........................ [ ]

BEFORE CUSTOMER DATA  -- outside A6's scope; picking Frankfurt did not close it
  A4 / C9 — PDPL and data-residency confirmation ............................ [ ]

BEFORE GATE 3 (Thu 4 Feb 2027) -- affects P4 and R2 only, not R1
  A22 — confirmed Saudi holiday calendar + Ramadan working-hours policy ...... [ ]
```
