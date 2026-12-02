# 007 — Exports (PDF and CSV)

## Specify input

Let users take analysis out of the app.

- **PDF report**: a branded report of the current dashboard selection (cover, filters used,
  chosen views, SWOT, recommendations, sources appendix), in English or Arabic with correct RTL
  layout. Generated in the background; the user is notified and downloads it from an Exports list.
- **CSV**: every table in the app (data records per dimension, feature matrix, price positioning,
  gap list, review queue, audit log for admins) can be downloaded as CSV with UTF-8 encoding that
  opens correctly in Excel, including Arabic text.

Every export is recorded in the audit log. Viewers can export.

User stories:
- P1: As an Analyst, I download a CSV of any table.
- P1: As an Analyst, I generate a PDF report of my dashboard in Arabic or English.
- P2: As a user, I find my previous exports in an Exports list for 30 days.

## Plan notes

- CSV with UTF-8 BOM for Excel compatibility; streamed from `api`.
- PDF: worker renders a print route of `web` with headless Chromium (Playwright), stores in
  `{tenant_id}/exports/`, signed URL download; retention 30 days.
