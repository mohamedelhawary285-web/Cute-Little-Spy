# 004 — Data Ingestion: Uploads, Mapping, Jobs

> **Partly superseded by plan v2.2.** Mapped spreadsheet imports no longer create approved
> records. Every imported row enters the review lifecycle like any other source — see ADR 0005 and
> `docs/architecture/data-lifecycle.md`. Everything else in this brief stands.

## Specify input

Let Analysts upload competitor data files and turn them into market data records.

Supported files (up to 50 MB each, several at once, drag and drop):
- **CSV and XLSX**: tabular data such as price lists, catalogues, branch lists with latitude and
  longitude, review exports, headcount history.
- **PDF**: reports, brochures, price sheets, annual reports.
- **PNG, JPEG, WebP images**: store photos, screenshots of prices or ads. If a photo contains GPS
  metadata, the location is read automatically; otherwise the user can pin it on a map.

When uploading, the user picks the competitor (or our company) the file belongs to. For CSV/XLSX,
the user maps columns to a data dimension and its fields (e.g. column "Price SAR" → Pricing.price,
currency SAR). Mappings can be saved as templates and reused. A preview shows the first rows and
any validation errors before import. PDFs and images go to AI extraction (feature 005).

Every upload has a visible status: queued, processing, needs review, done, failed (with reason and
retry). The original file is kept and can be downloaded by permitted users. Deleting an upload asks
whether to also delete the records created from it.

User stories:
- P1: As an Analyst, I upload a CSV/XLSX, map its columns, preview, and import records.
- P1: As an Analyst, I upload PDFs and images and see them queued for AI extraction.
- P1: As an Analyst, I see the status of every upload and retry failed ones.
- P2: As an Analyst, I save and reuse column-mapping templates.
- P2: As an Analyst, store photos with GPS are attached to the nearest known branch or create a
  new location suggestion.

## Plan notes

- Direct-to-Storage uploads with signed upload URLs; bucket `uploads` private; path
  `{tenant_id}/{company_id}/{upload_id}/{filename}`; magic-byte validation in `api`.
- Tables: `uploads`, `mapping_templates`, `jobs` view over `pgmq` queues.
- Worker parsers: polars or pandas + openpyxl (spreadsheets), PyMuPDF (PDF text/images), Pillow +
  EXIF (GPS). Arabic text encoding handled (UTF-8, Windows-1256 detection for CSV).
- Nearest-branch match via PostGIS `ST_DWithin` (default 150 m).
