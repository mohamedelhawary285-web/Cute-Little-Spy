# HTTP API Contract: R2 Scope

Every route needs `Authorization` and `X-Tenant-Id`. Errors are problem+json (spec `001` §4). New operations start as `draft` and become `stable` under the rule in `contracts/README.md`.

"Analysis readers" means Owner, Admin, Analyst and Viewer. "Editors" means Owner, Admin and Analyst.

## 1. Built in Phase 2

`GET /product-categories`, paging and `total` on `/prices` and `/locations`, and the `approved_only` lists. T089 removed the `sales_detail_required` slug.

## 2. Products and prices (US12)

| Operation | Roles | Notes |
|---|---|---|
| `GET /product-prices` | Every member | One row per product: `{product, current, previous, change, change_pct, awaiting_review}`. Filters: `company_id` (required), `category_id`, `q` (name or product code), `change` (`up`, `down`, `none`; `none` is every product whose price neither rose nor fell), `limit`, `cursor`. Returns `total` |
| `GET /products/{id}/price-history` | Every member | Approved prices, newest first, each with `change`, `change_pct`, `source_kind`, `source_locator`, `is_current` and `upcoming`. Of two prices with one start date, the one recorded last is current. `limit`, `cursor` |
| `POST`, `PATCH`, `DELETE` on `/products` and `/prices` | Editors | Exist. `/prices` gains `source_kind` |

`current` is `null` when there is no approved price. `change` is `null` for a first price and across currencies. `awaiting_review` is `true` when the product has a submitted or draft price, and is always `false` for a Viewer or Field Supervisor.

## 3. Branches and pictures (US13)

| Operation | Roles | Notes |
|---|---|---|
| `GET /branches?company_id=` | Every member | `{items: [{id, name, address, lat, lng, review_state, nearest: {branch_id, name, metres} \| null, pictures, latest_picture_on}], own: [{id, name, lat, lng}], unplaced}` |
| `POST`, `PATCH`, `DELETE` on `/locations` | Editors | Exist |
| `GET /store-images?location_id=` or `?product_id=` | Every member | Exists. Gains `location_id`, `taken_on` and `src`, an address that expires after 10 minutes |
| `POST /store-images/upload` | Editors | One file, multipart: `file`, `alt_text`, `taken_on`, and `location_id` or `product_id`. The server checks size and content, removes EXIF data including GPS, creates the draft row, then stores the file. A refused row never had a file; if the file cannot be stored, the row goes too |
| `DELETE /store-images/{id}` | Editors | Exists. Also removes the file |

## 4. Campaigns and promotions (US2)

| Operation | Roles |
|---|---|
| `GET /campaigns`, `/promotions` and `GET /{…}/{id}` | Analysis readers. A Field Supervisor gets `403 role_not_permitted` |
| `POST`, `PATCH`, `DELETE` on the same | Editors |

They follow the shared record routes in `routers/records.py`: created as `draft`, cursor paging, `reason` for approved rows.

| List | Filters |
|---|---|
| `/campaigns` | `company_id`, `channel`, `status` (`running`, `upcoming`, `ended`), `granularity` + `period_start` (overlap) |
| `/promotions` | `company_id`, `campaign_id`, `product_id`, `granularity` + `period_start` (overlap) |

With `approved_only=true` both lists return `total`.

## 5. Dashboard and competitor list (US14)

`GET /market-summary?month=2026-12-01`, for analysis readers.

```jsonc
{ "as_of": "…", "month": "2026-12-01",
  "price_changes": { "up": 1, "down": 1, "records": 2 },
  "competitor_branches": { "records": 17, "own": 3, "unplaced": 1 },
  "running_campaigns": { "records": 3, "upcoming": 1 },
  "companies": [ { "id": "…", "name": "…", "products": 5, "branches": 5, "running_campaigns": 2,
      "latest_price_change": { "product_id": "…", "product": "…", "change": 5, "change_pct": 12.8, "currency": "SAR", "on": "2026-10-01" } } ],
  "latest_changes": [ { "kind": "price|campaign|branch|picture", "company_id": "…", "id": "…", "text_data": {}, "on": "…" } ],
  "work": { "awaiting_review": 4, "branches_without_location": 1, "products_without_price": 1 } }
```

`work` is absent for a Viewer. `latest_changes` holds at most 10. The price index comes from the existing `GET /analysis/dashboard/executive`; its contract does not change.

## 6. Problem slugs

| Slug | Status | When |
|---|---|---|
| `period_label_invalid` | 422 | Built |
| `category_requires_company` | 422 | Built |
| `date_range_invalid` | 422 | `ends_on` is before `starts_on`; names both fields |
| `company_mismatch` | 422 | A product, branch or campaign belongs to another company |
| `picture_subject_required` | 422 | A picture names neither or both of a branch and a product |
| `picture_type_unsupported` | 415 | The content is not JPEG, PNG or WebP |
| `picture_too_large` | 413 | Over 10 MB |
