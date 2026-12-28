# Database Architecture

**Version:** 1.1 · **Date:** 2026-12-02 · Supabase Postgres 17, `eu-central-1`.
Extensions: `postgis`, `pgmq`, `pg_cron`, `pg_trgm`, `pgtap`, Vault. `pgtap` is created by
migration 1 and therefore present in **every** environment including production (**D43**, approved
2026-12-02 under action A18, in the plain form — **no production-only drop migration**);
`design/p0-foundation-tables.md` §8 explains why.
Entities marked **NEW** were added in plan v2.2.

**v1.1 (2 Dec)** applies the findings of the P0 design set: the five-value role enum (D36), the
`platform_audit_log` split (D37), the privilege baseline that revokes `anon` (**D41**), and the
`idempotency_keys` table that `backend.md` §4 requires but no earlier revision listed.

Rules that apply to every tenant-owned table, without exception:
`tenant_id uuid NOT NULL`; RLS enabled with explicit SELECT/INSERT/UPDATE/DELETE policies;
`UNIQUE (tenant_id, id)` so children can use composite foreign keys (see
`multi-tenancy.md` §5); `tenant_id` immutable by trigger; index on `(tenant_id, …)` leading.

## 1. Identity, tenancy and access

| Table | Key columns |
|---|---|
| `tenants` | name, slug, country, default_locale, base_currency, status (`active`/`suspended`), `auto_approve_enabled` default **false**, `approved_edit_policy` (`reopen_review` default / `allow_with_audit`), `ai_external_allowed` default true, `ai_confidence_threshold` |
| `profiles` | user_id → auth.users, full_name, locale, **theme** (`dark` default / `light`, **D47**), last_tenant_id (default only, **never an authorization input**) |
| `memberships` | tenant_id, user_id, role (**5-value enum**: owner, admin, analyst, field_supervisor, viewer — Platform Super Admin is a `platform_admins` row and is never a membership, **D36**), created_by, created_at — source of truth for authorization |
| `invitations` | tenant_id, email, role, token_hash, pending_assignments jsonb, invited_by, expires_at, accepted_at, revoked_at, superseded_by |
| `platform_admins` | user_id |
| `regions` **NEW** | name_en, name_ar, parent_region_id, country, geom |
| `user_assignments` **NEW** | user_id, scope_type, region_id, location_id, can_submit, assigned_by, revoked_at |
| `audit_log` | **tenant_id NOT NULL**, actor_id, actor_type, action, entity_type, entity_id, metadata, ip, created_at — append-only, inserts via `audit.write()` |
| `platform_audit_log` | the same columns **without `tenant_id`**, for platform-wide actions that have no tenant (disabling a user, changing AI provider configuration). Append-only, inserts via `audit.write_platform()`. Two tables rather than one nullable `tenant_id`, because Principle I forbids a nullable `tenant_id` on a tenant-owned table (**D37**) |

## 2. Companies and market data

`companies` (kind `own`/`competitor`, one `own` per tenant) is the parent for all market data.

| Table | Notes |
|---|---|
| `products` | name_en/ar, category, sku, status |
| `features` | **per-product** feature records: one row per feature of one product, carrying its own `review_state`, `method`, `confidence` and provenance. `product_id` is `NOT NULL` with a composite FK to `products`, so a feature is **company-scoped by construction** (through its product), and a feature's identity *across* companies is its `name` — which is how the comparison matrix builds its rows (`0036_analysis_aggregates.sql:133-142`). **Corrected 2026-12-12:** this row previously read "`features`, `product_features` | tenant feature dictionary + per-product values". **`product_features` does not exist** — there is one table, not two — and `features` is the per-product one, not a tenant dictionary. A tenant-wide feature dictionary is **anticipated but unbuilt**: the `app.analysis_dimension` enum reserves a `feature` value for it (see `A26`) |
| `prices` | amount, currency, channel, region_id, observed_on, is_promotion |
| `market_share` | segment/period/share% |
| `revenue` | **Parked, unused until after R2** (D68, A35). amount/period/method; RLS on; no API route or screen |
| `sales_estimates` | **Removed by D68 (ADR 0018).** Do not create it |
| `campaigns` | Built in `0066`. company_id, name, channel, objective, starts_on, ends_on (null = not known), spend_estimate with its currency, description. Not readable by a Field Supervisor (D66) |
| `promotions` | Built in `0066`. company_id, campaign_id, product_id, and a region or a location (each nullable, each of the same company), title, mechanic (`discount`/`bundle`/`gift`/`other`), value as a percent or an amount with its currency, starts_on, ends_on. A Field Supervisor reads those of their regions (D78) |
| `messaging` | channel, message, theme, seen_on |
| `reviews`, `headcount` | source, rating, body, language; headcount, as_of |
| `locations` | name, address, city, country, `region_id` **NEW**, geog `geography(Point,4326)`, opened_on, status |
| `store_images` | One picture of one product **or** one branch (`location_id`, `0064`). Either a `url` or a stored file (`storage_path` in the private bucket `market-images`, `0065`), with alt_text and taken_on. Only `app.add_stored_picture` creates a stored one. No position is kept (D70) |
| `fx_rates` | currency, rate_to_base, valid_from |

## 3. Field operations **NEW**

| Table | Key columns |
|---|---|
| `field_visits` | tenant_id, location_id (composite FK), company_id, visited_at, supervisor_id, purpose, notes, project_id (nullable), review_state |
| `observations` | visit_id (composite FK), dimension (`price`/`promotion`/`product`/`shelf`/`staff`/`other`), payload jsonb validated per dimension, product_id (nullable), photo paths, geog, review_state |
| `correction_requests` | tenant_id, entity_type, entity_id, requested_by, assigned_to, reason, status (`open`/`resolved`/`withdrawn`), resolved_by, resolved_at |

Observations that carry prices or promotions are promoted into `prices` / `promotions` **only on
approval**, with `method = 'observed'` and provenance pointing at the observation.

## 4. Review lifecycle columns

Every table whose rows can enter review (`prices`, `promotions`, `products`, `features`,
`market_share`, `revenue`, `campaigns`, `messaging`, `reviews`, `headcount`,
`locations`, `store_images`, `field_visits`, `observations`) carries:
> **Table names corrected 2026-12-12.** The lists above previously named `product_features`, `market_shares`, `revenues` and `headcounts`. The tables on disk are **`features`** (per-product), **`market_share`**, **`revenue`** and **`headcount`** — singular, and `product_features` never existed. Names still listed here that have **no table yet** are genuine future scope, not errors: `field_visits`, `observations`, `uploads`, `project_companies`, `project_members`, `ai_conversations`, `reports`.


```
review_state     enum: draft | submitted | under_review | correction_requested
                       | resubmitted | approved | rejected        default 'draft'
submitted_by, submitted_at, reviewed_by, reviewed_at, rejection_reason, correction_note
source_upload_id, source_locator jsonb, method (manual|mapped|ai|observed), confidence
created_by, created_at, updated_at
```

| Table | Purpose |
|---|---|
| `record_reviews` **NEW** | one row per state transition: entity_type, entity_id, from_state, to_state, actor_id, reason, created_at — the approval audit trail |
| `record_history` | full row before and after for each edit a user makes to a reviewable record: a trigger writes draft edits (`0062`), and `app.edit_approved_record` writes approved ones |

State changes go through `app.transition_record()`, which validates the transition, the actor's
role and scope, and the no-self-approval rule. See `data-lifecycle.md`.

## 5. Research projects **NEW**

| Table | Key columns |
|---|---|
| `research_projects` | tenant_id, name, description, objective, status (`active`/`archived`), starts_on, ends_on, created_by |
| `project_companies` | tenant_id, project_id, company_id (both composite FKs), added_by |
| `project_members` | tenant_id, project_id, user_id, project_role (`lead`/`contributor`/`reader`) |

`project_id` is a **nullable** column on `uploads`, `field_visits`, `observations`,
`ai_conversations`, `analysis_snapshots`, `analysis_insights` and `reports`. Data without a
project is fully valid. A project is an organizational container inside one tenant and is **not a
security boundary**: project membership may narrow what the UI shows and may filter queries, but
RLS is evaluated on `tenant_id` and role, and project membership can never widen access.

## 6. AI

| Table | Key columns |
|---|---|
| `ai_provider_config` **NEW** | platform-level: provider (`anthropic`/`openai`/`gemini`/`bedrock`), purpose (`extract`/`summarize`/`chat`/`insight`), model, enabled, priority, max_tokens, temperature, timeout_ms |
| `tenant_ai_settings` **NEW** | tenant overrides: external processing allowed, purpose→provider preference, monthly token cap, byo_key_ref (Vault secret name, never the key) |
| `ai_conversations` **NEW** | tenant_id, user_id, project_id (nullable), title, created_at, archived_at |
| `ai_messages` **NEW** | conversation_id (composite FK), role (`user`/`assistant`/`system`), content, citations jsonb (entity_type + entity_id list), model, prompt_version, usage ids |
| `ai_usage` | tenant_id, job_id or conversation_id, provider, model, purpose, input/output tokens, cost_usd, prompt_version, created_at |
| `analysis_snapshots`, `analysis_insights` | precomputed aggregates; AI insights with record-id citations, prompt_version, editable |

Provider credentials are never stored in these tables. Platform keys live in the runtime
environment; per-tenant keys live in Supabase Vault, referenced by name only.

## 7. Ingestion, jobs, reports and usage

| Table | Key columns |
|---|---|
| `uploads` | company_id, project_id (nullable), storage_path, filename, mime_type, size_bytes, sha256, kind, status, error, summary_en/ar, uploaded_by |
| `mapping_templates` | name, dimension, mapping jsonb |
| `jobs` | type, payload, status, attempts, last_error, timestamps — visible status over `pgmq` |
| `reports` **NEW** | tenant_id, project_id (nullable), kind (`executive`/`comparison`/`field`/`custom`), params jsonb, title, created_by, last_generated_at |
| `report_schedules` **NEW, deferred to R2** | report_id, cron, recipients, locale, enabled — table shipped empty in R1, no worker |
| `exports` | kind (`pdf`/`csv`/`xlsx`), params, status, storage_path, expires_at (30 days) |
| `usage_monthly` | tenant_id, month, uploads, storage_bytes, records, visits, ai tokens, ai cost, exports |
| `idempotency_keys` **NEW, P2** | tenant_id, key, route, request_hash, response_status, response_body, created_at, expires_at — the replay store behind `backend.md` §4's `Idempotency-Key`. **Absent in P0 by design:** invitation acceptance is already idempotent by construction (row lock + `accepted_at` + the unique `(tenant_id, user_id)` membership key), so P0 accepts the header and ignores it. The table arrives with `uploads/{id}/complete` in P2, where a replay genuinely duplicates work (`design/p0-auth-and-contract.md` §9.4) |

Queues (`pgmq`): `q_parse`, `q_ai`, `q_analysis`, `q_export`. Dead-letter after 3 attempts.
`pg_cron`: nightly usage rollup, invitation expiry, export cleanup, snapshot invalidation.

## 8. Views

`security_invoker = true` on all views, so RLS follows the caller.

- `v_approved_<dimension>` — `review_state = 'approved'` and company not archived. **Only these
  views feed dashboards, comparison, reports and AI retrieval.**
- `v_prices_base_currency` — prices converted via the latest applicable `fx_rates`.
- `v_approved_price_steps`, `v_competitor_price_changes` — each approved price with the one before
  it (`0063`), and the ones that changed at a tracked competitor (`0067`).
- `v_review_queue` — pending items with dimension, source, confidence, submitter, scope.
- `v_field_scope` — stores and regions visible to the calling user, used by field screens.

Three functions read live data for a page and save no snapshot: `app.branch_distances` (`0064`),
`app.market_summary` and `app.market_work` (`0067`). The last two are `security definer`: they check
the caller's role once, because the check on every row took over two seconds at 50,000 records.

## 9. Indexing

Leading `(tenant_id, …)` on every table; `(tenant_id, company_id)` on market data;
`(tenant_id, review_state)` for queues; `(tenant_id, user_id)` on `memberships` and
`user_assignments`; GiST on `locations.geog`, `store_images.geog`, `regions.geom`; trigram on
product and company names; `(tenant_id, observed_on)` on `prices`; `(conversation_id, created_at)`
on `ai_messages`; partial indexes on approved prices by product and by month, and on what waits for
review in each reviewable table (`0067`).

## 10. Migration discipline

Forward-only SQL migrations in `supabase/migrations/`, applied by CI in the order dev → staging →
prod. No schema change is made in the dashboard. Every migration adding a tenant-owned table must
include, in the same file: `tenant_id`, RLS enable, all four policies, the composite unique key,
the immutability trigger and its pgTAP test. Review rejects migrations that omit any of these.

**Migration 1 carries the privilege baseline.** A Supabase project grants every new table in
`public` to `anon` by default, so the first migration revokes those default privileges, revokes
`usage on schema public from anon`, and the `010_grants` pgTAP file asserts the absence over the
whole catalogue rather than table by table (`design/p0-core-schema.md` §4). Without this,
`multi-tenancy.md` §7's "`anon` has no grants" test passes only by accident. This is the control
behind threat **T1** in `security.md` §1 and pairs with the Data API being disabled (**D41**).

Forward-only has a mechanical guard: `scripts/check_migrations.py` keeps a
`supabase/migrations/.manifest.json` of `{filename: sha256}` and fails CI when a file already on
`main` changes or disappears, or when a new file sorts before an existing one
(`design/p0-monorepo-and-ci.md` §8).
