# 003 — Company Profile and Competitor Registry

## Specify input

Give each tenant a dedicated **Our Company** profile and a **Competitors** registry.

Our Company profile is a structured form (not an upload) with: company name (EN/AR), logo,
industry, markets/countries served, target segments, positioning statement, and sections for the
same data dimensions used for competitors — product catalogue and features, pricing, market
share, revenue, marketing messaging, headcount, and branch locations (picked on a map or entered as
coordinates). It can be saved partially and shows a completeness indicator.

The Competitors registry lists all competitors with name, logo, website, country, tags, number of
data records and last update. Users can create, edit, archive and restore competitors, and open a
competitor detail page showing all its data by dimension, its uploads, and its branches on a map.

User stories:
- P1: As an Analyst, I fill in and update our company profile, including branches on a map.
- P1: As an Analyst, I add a competitor and see all of its data on one page.
- P2: As an Analyst, I archive a competitor so it disappears from analysis but keeps its data.
- P2: As a Viewer, I browse competitors and our profile without editing.

## Plan notes

- Reuses 002 tables; `companies.kind = 'own'` is unique per tenant.
- Logos in Storage under `{tenant_id}/logos/`.
- MapLibre GL with a free tile source; RTL-aware controls.
- Completeness = filled dimensions / total dimensions.
