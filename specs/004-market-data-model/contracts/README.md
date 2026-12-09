# Contracts — Market Data Model (spec 004)

Two interface contracts bound this feature. They are the stable surface the implementation and its
tests are written against.

| Contract | Covers |
|---|---|
| [`sql-interface.md`](./sql-interface.md) | The database interface: the `app.review_state` enum type, the per-dimension table contract, composite-FK and CHECK invariants, the `review_state`/write-role grant rules, and the audit-on-change obligation. Authored by Claude Code (Principle IX); never delegated. |
| [`http-api.md`](./http-api.md) | The HTTP surface: companies and dimension CRUD plus FX rates, each with its minimum role and OpenAPI stability marker. Router bodies may be delegated to Qwen Code behind this contract and the schema. |

**Stability rule (constitution Development Workflow):** a new endpoint is tagged `draft` until its
tables and RLS exist. Every endpoint below becomes eligible for `stable` only after this spec's
migrations land and their pgTAP passes. The OpenAPI document frozen in spec `001` is **extended**,
not re-frozen, by this spec; the foundation surface is unchanged.

**Downstream ownership:** the `v_approved_*` views and the review transition path (spec `005`),
`uploads` and the `source_upload_id` FK (spec `006`), and the `observed` write path (spec `008`) are
out of scope here and are referenced, not defined.
