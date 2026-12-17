# 005 — AI Extraction and Review Queue

> **Extended by plan v2.2.** The review queue now serves every data source, not only AI
> extraction, and auto-approval is disabled by default and never applies to field submissions,
> spreadsheet imports or manual entries — see ADR 0005. Nobody may approve their own submission.
> The AI provider architecture is described in `docs/architecture/ai.md`.

## Specify input

Use AI to read uploaded PDFs and images and turn them into structured market data, with a human
always in control.

For each PDF or image, the AI:
- writes a short summary of the document (in the user's language),
- extracts records into the data dimensions (prices, products and features, market share,
  revenue, reviews, messaging, headcount, locations) with a confidence score for each,
- points to where in the source it found each value (page and, where possible, the text snippet).

Extracted records land in a **Review queue**. A reviewer sees the source (PDF page or image) side
by side with the extracted values, and can approve, edit then approve, or reject each record, or
approve all high-confidence records in bulk. Only approved records feed the analysis dashboard.
The tenant can set the confidence threshold below which review is mandatory.

AI-generated content is always labelled. Tenant data is never used to train AI models. Each AI
call's usage is counted per tenant for the platform admin.

User stories:
- P1: As an Analyst, after uploading a PDF price sheet, I review extracted prices and approve them.
- P1: As an Analyst, I edit a wrongly extracted value before approving it.
- P2: As an Analyst, I bulk-approve all records above the threshold.
- P2: As an Analyst, I read the AI summary of each document.
- P3: As an Admin, I change the confidence threshold.

Success criteria: on the agreed sample set, ≥ 85% of extracted price records are correct before
human edits; review of a 10-record document takes under 2 minutes.

## Plan notes

- `services/llm/` adapter with provider interface; provider chosen in decision D3.
- Structured output via JSON schema matching 002 models; prompt templates versioned in repo.
- PDFs: send pages as text + page images for scanned/Arabic documents; chunk long documents.
- Table `ai_usage` (tenant_id, job_id, model, input/output tokens, cost estimate).
- Evaluation script runs the sample set in CI (nightly) and reports accuracy.

## Carried obligations from specs 004/005/010

Obligations this brief's spec (`007-ai-extraction`) inherits from earlier specs. Each is one item
with its source; none is a requirement to implement in this brief.

- **Provide the caller of `app.try_auto_approve` and the first real AI row** (spec 005 T035, `specs/005-review-lifecycle/tasks.md:389-394`; `supabase/tests/460_auto_approval.sql`).
- **Re-run spec 005 quickstart V6**, which closes part of spec 005 T028 (`specs/005-review-lifecycle/quickstart.md:43-48`; spec 005 T028, `specs/005-review-lifecycle/tasks.md`).
