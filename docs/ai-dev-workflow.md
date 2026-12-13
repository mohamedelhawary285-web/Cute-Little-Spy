# AI Development Workflow

**Version:** 2.0 · **Date:** 2026-12-02 · Governed by constitution Principle IX.
**Decisions:** D23 (extended), **D44**, **D45** · ADR 0011
**Supersedes** v1.0, which described a single local implementer.

Four assistants build this project: one engineer and three implementers. This document fixes who
writes what, because the project's central risk — one tenant seeing another tenant's data — lives
exactly in the code a smaller model is least reliable at writing.

## 1. Roles

| | **Claude Code** | **Three local implementers** |
|---|---|---|
| Runs | Anthropic API, this session | On your machine (D44: all three local) |
| Does | Project management, specs, architecture, database, security, the review gate, CI | Writes code whose shape is already decided and whose correctness a test can prove |
| Writes code | Only where Principle IX forbids delegation (§3) | Everything else |
| **Accountable for merged code** | **Yes, always** | No |

Accountability does not transfer. Claude Code writes the spec and the tests, decides the file
layout, implements everything security-relevant, reviews every delegated change, and owns CI. The
three implementers fill in code against a task file.

## 2. The three implementers and their layers

Ownership is split **by stack layer** (D44), one owner per layer, because the constitution's
concurrency rules require that no two writers share a worktree and that every writing agent has an
explicit, non-overlapping file scope.

| Implementer | Layer | Owns these paths | Typical work |
|---|---|---|---|
| **Qwen Code** | Python / API | `apps/api/src/api/routers/**`, `packages/py-core/domain/**`, `packages/py-core/repositories/**`, non-security parts of `packages/py-core/services/**` | Endpoint bodies behind an existing router and schema, Pydantic ↔ SQLAlchemy mapping, repository methods, parser branches, docstrings and type annotations |
| **GLM-5.3** | Frontend / TypeScript | `apps/web/app/**`, `apps/web/src/components/**`, `apps/web/src/lib/**` except `lib/api/auth*`, `apps/web/messages/**` | Components from an approved Claude Design spec, Tailwind markup against the generated preset, form wiring with generated zod schemas, tables and lists, the four shared states, EN/AR translation files |
| **Nemotron 3.5 Super VL** | Tests, fixtures and documentation | `apps/api/tests/**`, `apps/worker/tests/**`, `apps/web/src/**/*.test.tsx`, `packages/py-core/tests/**`, `supabase/seed.sql`, `docs/**` except `docs/architecture/**` and `docs/decisions/**` | Test bodies against a committed test plan, factories and fixtures, seed data, Vitest component tests, visual-regression cases, changelog and runbook prose. Its vision capability is used to check rendered Arabic and RTL screenshots against the design |

Three rules make this split safe:

1. **A layer's owner is the only writer in that layer.** Cross-layer work is split into one task
   per layer, each with its own task file and its own worktree.
2. **`supabase/**`, `.github/**`, every lockfile and manifest, and all of `docs/architecture/**`
   have no implementer owner.** Claude Code is the integration owner for shared files and is the
   only writer there (constitution §Concurrency and authority).
3. **pgTAP is not a delegated test layer.** `supabase/tests/**` is security-relevant by
   construction — it is the proof of tenant isolation — so it stays with Claude Code even though
   every other test layer is Nemotron's.

**On the model names.** The three names are recorded as the product owner supplied them. "Qwen
Code" maps to the `qwen3-coder` series (see §7); exact tags for GLM-5.3 and Nemotron 3.5 Super VL
are **not yet verified in this repository** and are confirmed by action **A15** before any
delegation. Nothing in this workflow depends on which of the three sits in which layer — only on
each layer having exactly one owner.

## 3. What may never be delegated

Unchanged from constitution Principle IX, and binding on all three implementers:

- Supabase migrations and any schema change
- RLS policies, security-definer functions, and the helpers in `app.*`
- Authentication, authorization and scope: `current_user`, `active_tenant`, `require_role`,
  `require_scope`, session handling, **`proxy.ts`** (and `middleware.ts`, should one ever exist —
  Next.js 16 renames the file, and **D54** carries the prohibition over unchanged). The file is
  never an authorization boundary and is never delegated, whichever name it has: the rename must
  not turn a never-delegate item into a delegable one by omission
- `app.transition_record` and the review-state machine
- The LLM adapter, prompts and extraction schemas
- Secret handling, storage policies, audit logging
- CI/CD workflows, Dockerfiles, deployment configuration
- **pgTAP tests** (see §2, rule 3)

**Good to delegate:** CRUD endpoint bodies once the router, schema and tests exist · mapping
boilerplate · components from an approved design · translation files and locale helpers · test
bodies and fixtures · mechanical refactors ("replace X with Y across these files") · docstrings
and changelog entries.

**Rule of thumb, unchanged:** if a reviewer could only catch the mistake by reasoning about the
whole system, Claude Code writes it. If a failing test would catch the mistake, it can be
delegated.

## 4. The delegation loop

```
Claude Code                     implementer (one layer)        review gate
───────────────────────────────────────────────────────────────────────────
1. task file  ──────────────►  2. implement in its
   goal, file scope,              own worktree, only
   interface, the test               the listed files
   that must pass
                                3. local checks pass
                                   ruff · mypy --strict · pytest
                                   tsc · eslint · vitest
                                        │
                                        ▼
                                                        4. /sparc:reviewer
                                                           (first pass, D45)
                                                        5. Claude Code review
                                                           against the spec
                                        ┌───────────────────────┘
                                        ▼
6. pull request, green CI, merge — authored by Claude Code
```

**Step 1, the task file** (`specs/NNN-feature/tasks/<id>.md`) states: the goal in one sentence;
the exact files that may change; the interface — function or component signature — already decided;
the test that must pass; and anything the implementer must **not** do. For security-relevant paths
the test is committed first and must fail before the task is handed over.

**Step 4, `/sparc:reviewer`** is the mandatory first review pass on every delegated diff (D45). It
is cheap and catches the mechanical failures — a dropped `tenant_id` filter, a widened type, a
skipped test, a bypassed service layer. It does not replace step 5: Claude Code still reviews the
diff against the spec, because only that review is accountable.

**Step 6:** the pull request is authored by Claude Code, links its spec, and carries an updated
`tasks.md` with completed items checked. No change reaches `main` without green CI.

**Two-strike rule:** if a delegated change fails review twice, Claude Code writes it. Chasing a
weaker model through a third attempt costs more than doing it directly.

## 5. Concurrency: worktrees and the one-writer rule

| Rule | How it is applied here |
|---|---|
| Never two writers in one worktree | Each implementer gets its own git worktree (`EnterWorktree`), named for its layer |
| Explicit file ownership | The task file lists the files; anything outside the layer's paths in §2 is a review failure, not a merge conflict to resolve |
| Read-only research may run concurrently | Any implementer may read the whole repository; only its own layer is writable |
| Only the integration owner edits shared manifests | `pnpm-lock.yaml`, `uv.lock`, `pyproject.toml`, `package.json`, `supabase/**`, `.github/**` — Claude Code only |
| …and the framework configuration | **`next.config.*`**, `eslint.config.*`, `tailwind.config.*` / the `@theme` token build, `tsconfig.json`, `Dockerfile` — Claude Code only, even though they sit inside the frontend layer. **`next.config.*` is the reason this row exists**: it is where `cacheComponents` / `"use cache"`, the React Compiler and every `experimental.*` flag are switched on, and **D54** reserves all three for their own decision. A frontend implementer that may edit it can adopt a tenant-isolation-relevant caching mode, or an Active-LTS flag that a minor will remove (**R20**), without any decision record. Owning the layer does not include owning the layer's configuration |
| A lease coordinates ownership, it does not authorise a side effect | Holding a layer does not permit a migration, a secret read, or a deploy |

## 6. Capacity reality: three local models, one GPU

All three implementers run locally (D44), which is good for privacy and bad for parallelism. A
30B-class coder model at Q4 occupies roughly 16–20 GB of VRAM before the KV cache, and the cache
grows with context. Three such models cannot be resident simultaneously on a single consumer GPU,
and Ollama will unload one to serve another.

The practical consequence, pending action **A16**:

- Treat delegation as **sequential by default**: one model resident, one task at a time, with the
  layer queue ordered by what the next slice needs.
- Keep tasks small — one task file, a handful of files. That is also what makes review tractable.
- If A16 reports enough VRAM for two resident models, the two layers that never share files
  (Python/API and Frontend) are the pair to run concurrently; tests run after both.
- If A16 reports less than about 16 GB total, the honest fallback is one small implementer for
  boilerplate only, with Claude Code writing the rest — exactly the fallback risk R10 already
  names.

This is risk **R13** in the implementation plan. It changes throughput, not correctness: the review
gate and the one-writer rule are unaffected by how many models are loaded.

## 7. Models and setup

Setup is action **A15**; exact tags are confirmed there and recorded back into this table.

| Implementer | Status | Notes |
|---|---|---|
| Qwen Code | Tag known: `qwen3-coder:30b` (30B total, 3.3B active MoE, ~19 GB at Q4_K_M, 256K context). `qwen3-coder:30b-a3b-q8_0` is the higher-accuracy option at ~32 GB | The 480B variant needs ~250 GB and is not a local option |
| GLM-5.3 | **Tag unconfirmed.** Record the exact local tag and quantisation during A15 | Verify it is a coding-tuned build before giving it the frontend layer |
| Nemotron 3.5 Super VL | **Tag unconfirmed.** Record the exact local tag and quantisation during A15 | The vision capability is the reason it owns RTL screenshot checks; confirm the local build actually has it |

```bash
# Install Ollama (https://ollama.com/download), then per model:
ollama pull <tag>
ollama run <tag>        # smoke test: ask it to write one small function
ollama ps               # confirm what is resident and how much VRAM it holds
```

A 256K context does not mean 256K is free: the KV cache is added on top of the weights, so
long-context runs need materially more VRAM than the download size.

**Privacy.** All three run on your machine, so prompts containing project code or the product
owner's sample files never leave it. That is what makes them a good fit for parser and extraction
work against real sample data (action A1), and it is the reason the local option was chosen over
hosted implementers.

## 8. Where each assistant works, by phase

| Phase | Claude Code | Qwen Code (Python/API) | GLM-5.3 (Frontend) | Nemotron (Tests/Docs) |
|---|---|---|---|---|
| **P0** Foundations | Everything: migrations, RLS, helpers, `api_user`, CI, OpenAPI skeleton, the token build | Nothing — no router exists to fill in yet | Nothing — tokens arrive Thu 3 Dec; shell work starts in P1 | Seed data for the dev fixtures, `docs/` prose under its scope |
| **P1** Foundation vertical | Invitations, tenancy middleware, members and assignment services, app-shell architecture | Member, region and assignment endpoint bodies | App shell, auth screens, admin screens from the approved design | pytest bodies for the role matrix, Vitest component tests, EN/AR translation files, RTL screenshot checks |
| **P2** Data core | Market-data schema, review lifecycle, transition function, LLM adapter, field-photo policies | Records, uploads and mapping endpoint bodies; repetitive parser branches | Competitor screens, record tables, upload centre, column mapper, review queue, field screens | Parser golden-file tests, factories, the production-scale seed, transition-matrix test bodies |
| **P3** Intelligence and release | Analysis SQL, AI retrieval, export pipeline, platform endpoints, hardening | Export and report endpoint bodies | Dashboard, comparison, assistant, reports, platform shell | E2E specs in EN and AR, accessibility cases, runbook prose |

Claude Design remains the source of frontend design; no coding assistant invents visual design.
