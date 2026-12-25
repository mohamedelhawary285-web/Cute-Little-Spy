# SQL Interface Contract: R2 Scope

All functions set `search_path = ''`, have `PUBLIC` execute revoked, and use schema-qualified names. Drafted by the implementer model; reviewed and fixed by Claude Code, which also writes the pgTAP tests.

## 1. Functions

| Function | Security | Purpose |
|---|---|---|
| `app.category_key`, `app.tg_product_category_sync`, `app.resolve_product_category`, `app.period_label_range`, `app.tg_period_label_valid` | — | Built in Phase 2 |
| `app.tg_draft_edit_history` | definer trigger | Writes a `record_history` version when a user edits a record that is not approved (`0062`) |
| `app.tenant_today(uuid) → date` | invoker, stable | Today in the tenant's timezone |
| `app.branch_distances(uuid, uuid) → table` | invoker, stable | For one company: each approved branch, its coordinates, our nearest branch and the metres to it |
| `app.add_stored_picture(tenant, location, product, extension, alt text, taken on) → (id, storage_path)` | definer | The only way to create a picture with a stored file. Editors only; it makes the path itself (`0064`) |
| `app.tg_store_images_rules`, `app.tg_branch_pictures_lock` | triggers | A picture never moves to another subject or file; a reviewed picture is not destroyed by deleting a company or region above it (`0064`) |
| `app.market_summary(uuid, date) → jsonb` | definer, stable | The figures of `http-api.md` §5 for one month, with `work` for an editor. It checks the role once, not once per row, and reads approved records only (`0067`) |
| `app.market_work(uuid) → jsonb` | definer, stable | `work`. It checks the role once and refuses anyone but an editor with `42501` (`0067`) |
| `app.price_change_counts(uuid, date) → (up, down)` | definer, stable | Two counts, for speed: it checks membership once, not once per price, and refuses a non-member with `42501` (`0067`) |

`app.branch_distances` and `app.market_summary` refuse a tenant that is not active with `P0021`. The summary also refuses anyone who may not open the dashboard, with the same code. They read live data and save no snapshot (research R6). `app.market_summary` refuses a day that is not the first of a month with `P0022`.

The view `public.v_competitor_price_changes` (invoker) is the one definition of a price change: both the figure and its list read it.

## 2. Error codes

| SQLSTATE | Constraint | HTTP slug |
|---|---|---|
| `23514` | `*_period_label_chk` | `period_label_invalid` |
| `23514` | `*_dates_chk` | `date_range_invalid` |
| `23503` / `23514` | `*_same_company_*` | `company_mismatch` |
| `23514` | `market_share_category_subject_chk` | `category_requires_company` |
| `23514` | `store_images_subject_chk` | `picture_subject_required` |

## 3. Registration of a new reviewable table

All of these are required, and a pgTAP test checks each: the `app.reviewable_dimension` value, the five guards of `data-model.md` §1, the `0032` select policy (which on `campaigns` and `promotions` also refuses Field Supervisors), an approved view, a `v_review_queue` branch and column grants that omit `review_state`.

## 4. Picture storage

Bucket `market-images`, private, `file_size_limit` 10 MB, `allowed_mime_types` JPEG, PNG and WebP. Paths are `<tenant_id>/<picture_id>.<ext>`. It holds product and branch pictures only; `field-photos` is separate and unchanged. Policies on `storage.objects` for this bucket:

| Action | Allowed |
|---|---|
| Read | A member of the tenant who can read the picture's row, so a Viewer gets approved pictures only |
| Write, delete | Nobody directly. The API does it after its own checks |
