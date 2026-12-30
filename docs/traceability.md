# Requirements Traceability Matrix

**Version:** 1.4 · **Date:** 2026-12-02 · Tier: **R1** = Pilot Core (**Thu 4 Feb 2027**) ·
**R2** = MVP Complete (**Thu 18 Mar 2027**) · **R3** = post-MVP. **The tier assignment is approved**
(D31, D32, conflict **C6**) and **its dates with it** (conflict **C11**) — both by the product owner
on **2026-12-02**; they were Thu 28 Jan and Thu 11 Mar, which assumed a Wed 2 Dec Phase 0 start that
did not happen. Every tier in the right-hand column below is therefore a committed tier, not a
proposal. Evidence of record: `open-items.md` §7.1.
FB = `docs/feature-briefs/`. Architecture references are files in `docs/architecture/`.

**v1.2 (2 Dec)** adds rows **29** (AI provider coverage — previously traceable nowhere, which is
part of why the R1/R2 provider scope drifted) and **30** (theme), and reconciles row 4's tier note
and row 12's wording with **D40** and **D25**.

| # | Product requirement | Database | API | Frontend | Tests | Acceptance | Tier |
|---|---|---|---|---|---|---|---|
| 1 | Multi-tenant isolation; one user in many tenants, one active | `tenants`, `memberships`, `profiles`; RLS everywhere; composite FKs | `X-Tenant-Id` resolution, `GET /me` | tenant switch, `/enter`, `/choose-tenant`, `/no-tenant`, `/suspended` (spec 002) | pgTAP cross-tenant per table; API cross-tenant suite; `e2e-prod/switch.spec.ts` | A tenant-A user can reach no tenant-B row by any route | R1 |
| 2 | Sign-in by email; invitation-only membership | `invitations` (token_hash, expiry, pending assignments; the address erased after 90 days, D76) | `/auth/*`, `/invitations*`, `/invitations/accept` | sign-in, forgot/reset, email link, invite accept (spec 002) | token lifecycle suite; concurrent accept; `test_no_invitation_secret.py`; `e2e-prod/account`, `join` | Invite → accept → signed in, valid 7 days, works for an existing user | R1 |
| 3 | Six roles with distinct permissions | **five-value** `role` enum on `memberships` + `platform_admins` row (D36) | `require_role()` on every route | role-driven navigation | 6 roles × 11 areas matrix tests | Every cell of the matrix behaves as documented | R1 |
| 4 | Field Supervisors restricted to assigned regions and stores | `regions`, `user_assignments` (**region targets in P0/P1**), `locations.region_id` and the composite FK for store targets (**P2**, D40) | `require_scope()`, `/assignments` (422 for `location` until P2.3), `/field/scope` | `/app/my-area`, `/app/admin/regions`, `/assignments` (spec 002); field shell | scope tests at API and SQL; region-tree resolution | Out-of-scope store is invisible and unwritable, enforced server-side | R1 — region scope by Gate 1 (market data included, ADR 0020), store scope by Gate 2 |
| 5 | Our Company profile | `companies.kind='own'` + market tables | `/companies/own` | `/app/company` with completeness | form and RLS tests | Profile saved partially, visible to the tenant only | R1 |
| 6 | Competitors module | `companies.kind='competitor'`, archive | `/companies*` | `/app/competitors` with a page for each company's products, branches and campaigns | CRUD, archive, RLS | Competitor added, all its data within three steps | R1 · company pages **R2** (spec 015) |
| 7 | Competitor products and pricing | `products`, `features`, `prices`, `product_categories` | `/products|prices|features` (filter `?company_id=`), `/product-prices`, `/products/{id}/price-history`, `/price-changes` | products page, product page, price changes | parser golden files; currency conversion; price steps | Price list imported, reviewed, visible in base currency; each change with the price before it | R1 · product pages **R2** (spec 015) |
| 8 | Sales and estimated revenue — **removed from the product, D68** | `revenue` parked until after R2 (A35); no `sales_estimates` table | none; `/revenue` removed | none | — | No sales page or figure exists | **Removed 24 Dec 2026** |
| 9 | Marketing campaigns and promotions | `campaigns`, `promotions`, `messaging` | `/campaigns|promotions|messaging` (filter `?company_id=`) | campaigns page; offers also on the product page | date-overlap and scope tests | Promotion linked to product and period | **R2** (spec 015) |
| 10 | Store locations and pictures | `locations` (PostGIS), `store_images`, bucket `market-images` | `/locations|store-images`, `/branches`, `POST /store-images/upload` | branches page: list, street map, pictures; pictures on the product page | position removed from pictures; nearest-store match | Branch mapped from spreadsheet lat/lng, with its pictures and the distance to our nearest branch | R1 · branches page **R2** (spec 015) |
| 11 | Field operations and store visits | `field_visits`, `observations`, `field-photos` bucket | `/field/*` | `/app/field*` | submit/scope/no-edit-after-submit | Supervisor submits a visit with photos from an assigned store | R1 |
| 12 | Research projects as optional containers, **shared across the tenant** | `research_projects`, `project_companies`, `project_members`; nullable `project_id` on 7 tables; **no RLS policy consults `project_members`** | `/projects*` | `/app/projects*` | project filter never widens access; adding a user to a project grants nothing; **no role's access is gated on project membership** (D25) | Data with and without a project both valid; project is not a security boundary | schema+API R1 · workspace UI **R2** |
| 13 | Upload CSV, XLSX, PDF, images with mapping | `uploads`, `mapping_templates`, `jobs` | `/uploads*`, `/mapping-templates` | upload centre, column mapper | magic bytes, dedupe, encoding, 50 MB | Mapped import creates records **in review**, never approved | R1 |
| 14 | AI extraction and document summaries | provenance columns, `ai_usage` | worker jobs; `/review` surfaces results | review queue source viewer | eval harness ≥ 85 % on price records | PDF price sheet extracted with page citations and confidence | R1 |
| 15 | Review and approval lifecycle for all sources | `review_state`, `record_reviews`, `record_history` | `/review/*` transitions | review queue, partial-data states | transition matrix; self-approval blocked | No source writes `approved`; nobody approves own work | R1 |
| 16 | Correction requests | `correction_requests` | `/corrections*` | corrections screens | request → resubmit → approve loop | Supervisor requests a correction; submitter resubmits | R1 |
| 17 | Unified market comparison | `v_approved_*`, `analysis_snapshots` | `/analysis/comparison` | `/app/comparison` | aggregation correctness; approved-only | Our company vs chosen competitors on features, price, presence | R1 |
| 18 | Dashboard | live approved records; `analysis_snapshots` for the price index | `/market-summary`, `/analysis/comparison` | `/app` | performance ≤ 2 s at scale; each figure equals its list | Readable in 2 s for a tenant with 20 competitors, 50k records | R1 · market figures **R2** (spec 015) |
| 19 | Analytical dashboards (positioning, share, trends, map) | same | `/analysis/*` | `/app/analysis/[view]` | RTL axis rendering | Charts correct in EN and AR | **R2** (positioning map and gap list were deferred by D15) |
| 20 | AI Assistant chat with history and citations | `ai_conversations`, `ai_messages` | `/ai/conversations*` | `/app/assistant*` | retrieval-scope tests; injection test | Answers cite records the caller may open; nothing out of scope leaks | R1 |
| 21 | AI insights (SWOT, recommendations) | `analysis_insights` | `/insights/*` | `/app/insights` | citation resolution; edit tracking | Insight generated from approved facts, editable, cited | **R2** |
| 22 | Reports | `reports` | `/reports*` | `/app/reports*` | render tests EN/AR | A saved report regenerates with current approved data | R1 (one report) · builder **R2** |
| 23 | CSV, XLSX and PDF export | `exports` | `?format=csv\|xlsx`, `/exports*` | export buttons, exports list | Excel opens Arabic correctly (UTF-8 BOM); PDF RTL | Any table exports; PDF report in both languages | R1 |
| 24 | Scheduled reports | `report_schedules` (empty) | — | — | — | **Explicitly deferred**, not dropped; decision due A11 | **R2/R3** |
| 25 | Team management | `memberships`, `invitations`, `user_assignments` | `/members*` with `transfer-ownership`, `/invitations*`, `/regions*`, `/assignments*` | `/app/admin/members`, `/invitations`, `/regions`, `/assignments` (spec 002) | last-Owner protection; role change effect; `test_role_matrix.py`, `e2e-prod/roles.spec.ts` | Admin invites, re-roles, assigns regions; changes take effect at once | R1 |
| 26 | Platform Super Admin controls | `platform_admins`, `usage_monthly`, `ai_provider_config` | `/platform/*` | `/platform/*` shell | platform-only access; audit on every call | Operator creates a tenant, suspends it, sees usage and AI cost, retries a job | R1 |
| 27 | Audit and compliance trail | `audit_log` (append-only), `record_reviews`, `record_history` | `/audit-log`, `?format=csv` | `/app/admin/audit` and its download (spec 002) | append-only enforcement; `test_audit_log*.py`, `e2e/audit.spec.ts` | Every security and approval event recorded and exportable | R1 |
| 28 | Environments, backups, monitoring | migrations, seeds | `/healthz`, `/readyz` | — | restore test, rollback rehearsal | dev → staging → prod promotion with a verified restore | R1 |
| **29** | **AI provider coverage: Anthropic, OpenAI and Gemini, all selected (D26)** | `ai_provider_config` (provider enum covers all four incl. `bedrock`), `tenant_ai_settings.byo_key_ref` → Vault, `ai_usage` per provider | one adapter in `py-core/llm/`; `/platform/ai-config` (Platform Super Admin only) · `/ai/config` (tenant preference among enabled providers only) | `/platform/ai-config`; tenant AI settings screen | adapter contract tests **per implemented provider**; cross-provider fallback on timeout/429/5xx; schema failure does **not** fall through; no endpoint returns a credential; eval harness per provider | All three providers answer through the adapter with Anthropic as default; a provider outage falls through instead of disabling AI; a tenant cannot enable a platform-disabled provider | **R1** (D46, **approved 2 Dec, A20**) · per-purpose tuning and usage-detail UI **R2** |
| **30** | **Theme: dark by default, light supported (D47)** | `profiles` theme preference | — (preference travels on `PATCH /me`) | every screen, from design tokens; server-rendered so there is no flash | visual regression **dark × light × LTR × RTL**; axe-core contrast on **both** themes; print route and email stay light | Both themes render from tokens with no hard-coded colour, in EN and AR | **R1** (design deliverable **confirmed 2 Dec, A21** — both token sets in A8) |

## Requirements discovered during this revision

These were implied by the new role model and workflow but were not named in any earlier document.
Each is now covered above.

| Discovered item | Why it is needed | Where |
|---|---|---|
| `regions` with a parent hierarchy | A Field Supervisor is assigned to an area, not a list of stores; `locations` had no region concept | row 4 |
| `correction_requests` as a first-class entity | "Request correction" was a workflow state with no record of who asked, for what, or whether it was resolved | row 16 |
| `record_reviews` transition log | The approval trail needs every transition, not just the final state; `record_history` captures data, not decisions | row 15 |
| `promotions` separate from `prices` | Campaigns and promotional mechanics do not fit a price row | row 9 |
| `sales_estimates` | **Removed by D68** | row 8 |
| A dedicated `field-photos` bucket with scope policies | Field photos may show people and carry GPS; they need stricter policies than catalogue images | row 11, `security.md` §5 |
| `ai_conversations` / `ai_messages` with citations | AI chat was named as MVP but had no storage, history or provenance model | row 20 |
| Retrieval as the AI security boundary | Chat could otherwise answer from rows the caller cannot open | `ai.md` §5 |
| `reports` as saved definitions | Exports existed; a re-runnable report did not | row 22 |
| Platform-admin break-glass policy | "No business data by default" needs a defined exception, or it becomes an undocumented one | `security.md` §1 T10 |
| `approved_edit_policy` per tenant | Editing an approved record was undefined, yet it changes published numbers | `data-lifecycle.md` §4 |
| Field-sourced approval must be in scope | Otherwise an approver with no knowledge of the store rubber-stamps observations | `roles-and-permissions.md` §2 |
