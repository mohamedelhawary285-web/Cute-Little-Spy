# 0004 — Provider-independent AI architecture; AI chat in the MVP

**Status:** **Accepted** in full — the provider selection (D26) and the **R1 implementation depth
(D46)** · **Date:** 2026-12-02 · **Decisions:** D3 (revised), D26, **D46**
**Evidence:** product owner, 2 December 2026 (Phase-0 readiness instruction §3C): the intended
providers are **OpenAI, Anthropic and Google Gemini** — all of them, not an Anthropic-only
implementation. **D46 approved by the product owner on 2026-12-02 (action A20, now closed):** all
three providers implemented, registered and adapter-tested in **R1**, with Anthropic the default.

## Context

Plan v2.1 named Claude with a Bedrock switch. The approved requirements are broader: the
architecture must accommodate Anthropic, OpenAI, Google Gemini and Bedrock, and AI Chat is part of
the MVP. Implementing all four providers now would be waste; hard-coding one would make the switch
expensive later. AI chat also introduces a retrieval path that can bypass authorization if it is
built as a service-role query.

## Decision

One `LLMProvider` interface in `packages/py-core/llm/`; no provider SDK is imported anywhere else.
Anthropic is implemented and is the **default** for every purpose. Bedrock is implemented as a
configuration switch for EU residency.

**Revised 2 December (D46).** This ADR originally said OpenAI and Gemini "exist as the interface
only until a tenant or an evaluation requires them", and the roadmap consequently listed
"additional AI providers (OpenAI, Gemini)" under R2. That contradicted the product owner's selection
of all three providers. The corrected position: **all three selected providers — Anthropic, OpenAI
and Gemini — are implemented, registered in `ai_provider_config`, covered by adapter contract tests,
and available for routing and fallback in R1.** Anthropic remains the default. R2 adds per-purpose
tuning and the usage-detail UI, not provider coverage.

"Default" names the first provider in a purpose's fallback chain. It never meant, and must not be
read as, the only provider implemented. The six distinct senses of "provider support" — architecture
support, actual integrations, testing, default, routing, fallback — are tabulated in
`architecture/ai.md` so they cannot drift back together.

The R1 depth is **D46**, **approved on 2 December under action A20**; the cost of the
three-provider scope is stated in `architecture/ai.md` §1, and the decision was taken on it.

Calls are made by **purpose** (`extract`, `summarize`, `chat`, `insight`, `classify`), routed
through `ai_provider_config` with an ordered fallback chain. Fallback triggers on timeout, 429,
5xx and open circuit — never on schema-validation failure, which indicates a prompt defect.

AI Chat ships in R1 with `ai_conversations` and `ai_messages`. **Retrieval runs as the caller
through RLS** and reads only `v_approved_*`, so chat cannot surface data the user could not open
directly, including for a scope-limited Field Supervisor. Every answer carries record citations.

Platform keys live in the runtime environment; per-tenant keys live in Supabase Vault, referenced
by name. Usage and cost are recorded per call, attributed per tenant, including failed attempts.

## Consequences

- New tables: `ai_provider_config`, `tenant_ai_settings`, `ai_conversations`, `ai_messages`.
- A Platform Super Admin screen configures provider, model and fallback per purpose without a
  deploy.
- `tenants.ai_external_allowed = false` disables AI for that tenant outright; there is no silent
  local fallback.
- Exact model identifiers are configuration, confirmed against the provider catalogue at
  implementation time rather than written from memory.
- **Three provider accounts and keys, not one.** Action **A10** is widened accordingly, and
  `infrastructure.md` §4 lists `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` and `GEMINI_API_KEY` as
  environment-scoped secrets.
- **Platform-wide provider credentials, configuration and model routing are Platform Super Admin
  only.** A tenant may turn AI off for itself, prefer a provider **among those the platform has
  enabled**, and set its own token cap — nothing more. No endpoint returns a provider credential or
  a Vault secret value.
- The eval harness (P2.6) runs the product owner's samples (**A1**) through **each** provider, so
  the ≥ 85 % extraction target is measured per provider rather than assumed to transfer.
