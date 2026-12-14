# Contracts — 015 R2 Scope

| File | Covers |
|---|---|
| [http-api.md](./http-api.md) | every HTTP operation R2 adds or promotes, with roles, stability and errors |
| [sql-interface.md](./sql-interface.md) | the SQL functions the API and worker call, and the guarantees each one gives |
| [ui-contract.md](./ui-contract.md) | routes, roles, shared states and the locale and theme obligations of each screen |

**Stability.** Every operation here starts **`draft`** and is promoted to **`stable`** in the pull
request where its tables, RLS and pgTAP are green (research R20). Track D integrates only against
`stable`. The OpenAPI document in `contracts/` at the repository root is the machine-readable
source. These files are the reviewed intent it must match.

**Slice ownership.** Each row carries its slice (S1–S10, `plan.md`). At Gate 3 the rows move with
their slice into its child spec unchanged.

**Errors** use the problem+json shape from spec 001 (`type`, `title`, `status`, `detail`, `code`).
The codes listed per operation are additions. The standard set applies everywhere: `401`, `403`
`forbidden`, `404` (also returned for another tenant's id, so existence is not disclosed), `422`
`validation_error`, `423` `tenant_suspended`.
