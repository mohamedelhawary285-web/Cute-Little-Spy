# 002 — Market Data Model and Provenance

## Specify input

Define the market data that Cute Little Co Spy AI stores for each company a tenant tracks. A
"company" is either the tenant's **own company** or a **competitor**. Both use the same data
dimensions so they can be compared directly.

Data dimensions:
1. **Product catalogue**: products/services with name (EN/AR), category, description, SKU, status.
2. **Product features**: features per product, with value (yes/no, number, text) for comparison.
3. **Pricing**: price per product, currency, channel (online, in-store, wholesale), region, date
   observed; promotions flagged.
4. **Market share**: percentage per market segment, region and period.
5. **Revenue**: amount, currency, period, source (reported, estimated).
6. **Reviews**: source (e.g. Google, app store), rating, text, language, date.
7. **Marketing messaging**: channel, message text, theme/tagline, date seen.
8. **Headcount**: number of employees, date, source.
9. **Store and branch locations**: name, address, city, country, GPS coordinates, opening date,
   status (open/closed).
10. **Store images**: photos linked to a location, with date and optional GPS from the photo.

Every record must show where it came from: which uploaded file (and page or row), whether it was
typed manually, mapped from a spreadsheet, or extracted by AI, the AI's confidence, who approved
it and when. Users can see the history of changes to a record. Money is stored in its original
currency and also shown in the tenant's base currency using rates the tenant maintains.

User stories:
- P1: As an Analyst, every number on the dashboard can be traced to its source file.
- P1: As an Analyst, I can add, edit and delete records for any dimension manually.
- P2: As an Admin, I set the tenant's base currency and maintain exchange rates.
- P3: As an Analyst, I see the change history of a record.

## Plan notes

- Tables: `companies` (kind own|competitor), `products`, `product_features`, `prices`,
  `market_shares`, `revenues`, `reviews`, `messaging`, `headcounts`, `locations`
  (`geography(Point,4326)` via PostGIS), `store_images`, `fx_rates`, `record_history`.
- Shared provenance columns: `source_upload_id`, `source_locator` (page/row/cell),
  `method`, `confidence`, `status` (pending_review|approved|rejected), `approved_by`, `approved_at`.
- All tables carry `tenant_id` + RLS + pgTAP tests. Indexes on (`tenant_id`, `company_id`).
- Pydantic models in `packages/py-core` are the single source; generate TS types for `web`.
