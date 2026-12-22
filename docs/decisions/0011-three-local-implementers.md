# 0011 — Three local implementers, split by stack layer

**Status:** **Superseded by ADR 0017** (D45's review gate stays) · **Date:** 2026-12-02 · **Decisions:** D44, D45 · Extends D23
**In force from 2026-12-02**: plan v2.3 approved (**A6**) and constitution **1.4.0 ratified**
(**C7**), which is the document that states Principle IX's three-implementer model and the
`/sparc:reviewer` gate. Delegation still does not begin until **P1**, and **A15** must complete
first — two of the three model tags are unconfirmed (§7).

D44 and D45 close with **A6** (plan v2.3 approval) **and C7** (publishing constitution 1.4.0, whose
Principle IX and Technology Constraints row carry the three-implementer model and the
`/sparc:reviewer` gate). `../open-items.md` §1 previously recorded both as *Accepted* while this
ADR read *Proposed*; the registry has been corrected to **Proposed**, because neither decision is
in force until the constitution that states them is published. Delegation does not begin until P1
in any case (**A15** must also complete first).

## Context

D23 set the division of labour: Claude Code as engineer and reviewer, one local `qwen3-coder` model
as implementer, within the limits of Principle IX. The product owner has since made three local
coding models available — Qwen Code, GLM-5.3 and Nemotron 3.5 Super VL — and asked that code
writing and execution be assigned to them, with Claude Code managing the project and reviewing.

Three implementers raise two questions D23 never had to answer. How is work divided so that two
models never write the same file, given the constitution's rule that no worktree may have two
writers and that every writing agent needs an explicit file scope? And what reviews the extra
volume, given that accountability cannot be spread across four assistants?

A third question is physical rather than procedural: all three run locally, and a 30B-class coder at
Q4 holds 16–20 GB of VRAM before its KV cache. Three such models cannot be resident on one consumer
GPU; the runtime unloads one to serve another.

## Decision

**D44.** Three local implementers, with ownership split **by stack layer**, one owner per layer:

| Implementer | Layer | Scope |
|---|---|---|
| Qwen Code | Python and the API | Router bodies, domain and repository code, non-security services |
| GLM-5.3 | Next.js frontend | Components from approved designs, forms, tables, translations |
| Nemotron 3.5 Super VL | Tests, fixtures, documentation | Test bodies against a committed plan, factories, seeds, prose, and RTL screenshot checks using its vision capability |

`supabase/**`, `.github/**`, every lockfile and manifest, and `docs/architecture/**` have no
implementer owner: Claude Code is the integration owner and the only writer there. `supabase/tests`
(pgTAP) stays with Claude Code despite being tests, because it is the proof of tenant isolation.
Claude Code remains engineer, reviewer and **the only accountable author** of merged code.

**D45.** Every delegated diff passes `/sparc:reviewer` first, then Claude Code's review against the
spec, then CI. Three layers, in that order, none skipped because another ran. A change that fails
review twice is written by Claude Code.

**On capacity.** Delegation is sequential by default: one resident model, one task at a time, queued
per layer. Action **A16** establishes total VRAM; if two models can co-reside, the pair to run
concurrently is Python/API and Frontend, which share no files. Under about 16 GB, R10's existing
fallback applies — one small implementer for boilerplate, Claude Code writing the rest.

**On the model names.** They are recorded as the product owner supplied them. `qwen3-coder` tags are
known; the exact local tags for GLM-5.3 and Nemotron 3.5 Super VL are not verified in this
repository and are confirmed by action **A15** before any delegation. Nothing in the workflow depends
on which model occupies which layer, only on each layer having exactly one owner.

## Consequences

- `ai-dev-workflow.md` is rewritten at v2.0 with the layer scopes, the never-delegate list applied
  to all three, the delegation loop including the `/sparc:reviewer` gate, the worktree rules and the
  per-phase assignment table.
- Principle IX of the constitution is extended rather than redefined: the never-delegate list is
  unchanged, and the additions are the one-writer-per-layer rule, the named review gate and the
  statement that accountability stays with the engineer assistant regardless of how many
  implementers exist. Constitution version 1.4.0.
- Two new risks: **R13**, that "three implementers" is not three-way parallelism on one GPU, and
  **R14**, that three implementers multiply review load on the single accountable reviewer.
- Two new actions: **A15** (install the three, record exact tags, smoke-test) and **A16** (confirm
  total VRAM and whether two models can co-reside). A7 is superseded in scope by A16.
- P0 delegation is near-zero by design: every remaining P0 item is on the never-delegate list, no
  router exists to fill in, and design tokens do not arrive until Thu 3 Dec. Delegation starts in P1.
