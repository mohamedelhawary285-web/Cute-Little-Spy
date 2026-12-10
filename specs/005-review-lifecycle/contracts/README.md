# Contracts — Review Lifecycle (spec 005)

| Spec | What it hands over | Status |
|---|---|---|
| Spec `001` | The problem catalogue (§4, with both review slugs reserved), the audit path, role helpers, tenant settings surface | `S` |
| Spec `004` | The `review_state` type, the draft-only guard this spec replaces, the dimension tables and their provenance block | `S` (its own) |
| Spec `005` | The lifecycle matrix, the transition function and its two slugs, the two per-dimension guards, the approved-edit function, the eleven approved views, the base-currency view, the queue view, the review routes | `draft` until migrations + pgTAP land |

Stability rule (constitution, Development Workflow): an endpoint may be `S` only once its tables
and RLS exist. Spec `010` consumes `v_approved_*` and `v_prices_base_currency`; its aggregates stay
draft until this spec's views are green.
