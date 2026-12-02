# FB-014 — Reports, Exports and Scheduled Reports

**Added:** plan v2.2 (2026-12-02) · Release tier: one report and all exports **R1**, report builder
**R2**, scheduled reports **deferred (R2/R3, decision due at Gate 2)**

## Specify input

Let users take their analysis out of the app, and save a report so it can be produced again later.

A **saved report** has a title, a kind (executive summary, market comparison, field activity, or
custom), the filters it was built with, and optionally a research project. Regenerating a saved
report uses the current approved data, so the same definition produces an up-to-date document.
Reports are generated in the background; the user is told when one is ready and downloads it from
an exports list that keeps items for 30 days.

**PDF** output is branded, available in English or Arabic with correct right-to-left layout, and
includes a cover, the filters used, the selected views, and an appendix listing the sources behind
the figures.

**CSV and XLSX** output is available for every table in the product — market data by dimension,
the comparison matrix, the review queue, field visits, and the audit log for administrators. Files
open correctly in Excel with Arabic text intact.

Every export is recorded in the audit log, including who produced it and with which filters.
Viewers can export.

**Scheduled reports** — a report emailed automatically on a recurring schedule to a list of
recipients — are **deferred**. The requirement is recorded and the table exists; no schedule can be
created in R1, and the interface does not offer it. The decision whether to build it in R2 or drop
it is due at Gate 2.

User stories:
- P1: As a Viewer, I download any table as CSV or XLSX and the Arabic text is intact.
- P1: As an Analyst, I generate a PDF report in Arabic or English and download it when it is ready.
- P1: As an Analyst, I save a report definition and regenerate it later against current data.
- P2: As a user, I find my exports from the last 30 days in one list.
- P2: As a Company Admin, I see in the audit log who exported what.
- P3 (**deferred**): As an Analyst, I schedule a report to be emailed every Sunday.

Success criteria: a PDF of the comparison view is legible and correctly mirrored in Arabic; a CSV
with Arabic competitor names opens in Excel without mangled characters.

## Plan notes

- Tables `reports`, `exports`; `report_schedules` ships **empty with no worker and no UI** in R1 so
  the deferral is visible in the schema rather than forgotten.
- CSV and XLSX streamed from the API, UTF-8 with BOM for Excel compatibility.
- PDF rendered by the worker with Playwright Chromium against the print route
  `/[locale]/print/report/[exportId]`; output to the private `exports` bucket, downloaded by signed
  URL, retained 30 days.
- Only approved data appears in any export, through the `v_approved_*` views.
