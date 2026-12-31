# Ruflo — Claude Code Configuration

## This Project

Multi-tenant competitor/market-research platform. Database-first: Postgres via
Supabase is the source of truth; Python services consume it.

- `supabase/migrations/NNNN_*.sql` — **forward-only.** Never edit, rename, or
  delete a migration already on `origin/main`; a correction is a NEW file.
  `scripts/check_migrations.py` enforces this (exit 2 = could not check, not a pass).
- `supabase/tests/NNN_*.sql` — pgTAP suite (grants, RLS coverage, isolation).
- `apps/api`, `apps/worker`, `packages/py-core` — uv workspace members
  (`[tool.uv.workspace] members`, not `[tool.uv] workspace-members`).
  Python 3.15 target, 3.14 floor.
- `specs/NNN-<slug>/` — spec.md, plan.md, tasks.md drive the work (spec-kit).
- `docs/decisions/NNNN-*.md` — binding ADRs; read before changing the data model.
- RLS is on every tenant table; `020_rls_coverage.sql` fails if a new table lacks it.

## Rules

- Do what has been asked; nothing more, nothing less
- NEVER create files unless absolutely necessary — prefer editing existing files
- NEVER create documentation files unless explicitly requested
- NEVER save working files or tests to root — use `/src`, `/tests`, `/docs`, `/config`, `/scripts`
- ALWAYS read a file before editing it
- NEVER commit secrets, credentials, or .env files
- NEVER add a `Co-Authored-By` trailer to user commits unless this project's `.claude/settings.json` has `attribution.commit` set (#2078). The Claude Code Bash tool may suggest one in its default commit-message template — ignore it. `Co-Authored-By` is semantic authorship attribution under git/GitHub convention; the tool is the facilitator, not a co-author.
- Keep files under 500 lines
- Validate input at system boundaries

## Ruflo Capability Brain & Implementation Loop

Ruflo is the coordination ledger and policy decision point. Claude Code is the
executor: after a Ruflo coordination call, continue implementing the task.

When it is registered, call
`guidance_brain({ mode: "recommend", task: "..." })` before complex Ruflo
work. Use its live registry instead of guessing tool names. Treat
`registered`, `configured`, `reachable`, `healthy`, and `authorized`
as separate facts. If the brain is unavailable, continue with the compatible
`guidance_recommend` tool, CLI discovery, and repository instructions.

Follow the returned loop:

1. Recall memory and ADR constraints.
2. Inspect source, runtime, dependencies, policy, and health.
3. Route to the smallest capable topology, agents, skills, and tools.
4. Plan acceptance criteria, safety envelope, ownership, and validation.
5. Execute in isolated scopes; the coding agent performs the work.
6. Test focused, regression, and failure paths.
7. Validate types, security, policy, compatibility, and artifacts.
8. Benchmark a source-bound candidate against a source-bound baseline.
9. Optimize measured bottlenecks without weakening safety.
10. Bind claims and evidence to exact source/build receipts.
11. Reconcile concurrent handoffs and disclose limitations.
12. Publish only through a separately authorized release gate.

### Concurrency and authority

- Never allow two writers in one worktree; give each writing agent an isolated
  worktree and explicit file ownership.
- Read-only research may run concurrently and report findings to the owner.
- Only the integration owner edits shared manifests and lockfiles or reconciles
  overlapping changes.
- A child may drop capabilities but cannot add tools, network, secrets, spend,
  concurrency, namespaces, or delegation depth.
- A lease or claim coordinates ownership; it does not authorize a side effect.
- Darwin, Flywheel, MetaHarness, memory, and neural systems may propose or
  evaluate candidates but cannot self-promote or expand their SafetyEnvelope.
- Bind tests, benchmarks, policy decisions, and release evidence to an exact
  commit or immutable dirty-worktree snapshot.

## Agent Comms (SendMessage-First Coordination)

Named agents coordinate via `SendMessage`, not polling or shared state.

```
Lead (you) ←→ architect ←→ developer ←→ tester ←→ reviewer
              (named agents message each other directly)
```

### Spawning a Coordinated Team

```javascript
// ALL agents in ONE message, each knows WHO to message next
Agent({ prompt: "Research the codebase. SendMessage findings to 'architect'.",
  subagent_type: "researcher", name: "researcher", run_in_background: true })
Agent({ prompt: "Wait for 'researcher'. Design solution. SendMessage to 'coder'.",
  subagent_type: "system-architect", name: "architect", run_in_background: true })
Agent({ prompt: "Wait for 'architect'. Implement it. SendMessage to 'tester'.",
  subagent_type: "coder", name: "coder", run_in_background: true })
Agent({ prompt: "Wait for 'coder'. Write tests. SendMessage results to 'reviewer'.",
  subagent_type: "tester", name: "tester", run_in_background: true })
Agent({ prompt: "Wait for 'tester'. Review code quality and security.",
  subagent_type: "reviewer", name: "reviewer", run_in_background: true })

// Kick off the pipeline
SendMessage({ to: "researcher", summary: "Start", message: "[task context]" })
```

### Patterns

| Pattern | Flow | Use When |
|---------|------|----------|
| **Pipeline** | A → B → C → D | Sequential dependencies (feature dev) |
| **Fan-out** | Lead → A, B, C → Lead | Independent parallel work (research) |
| **Supervisor** | Lead ↔ workers | Ongoing coordination (complex refactor) |

### Rules

- ALWAYS name agents — `name: "role"` makes them addressable
- ALWAYS include comms instructions in prompts — who to message, what to send
- Spawn ALL agents in ONE message with `run_in_background: true`
- After spawning, continue independent local work; wait only when a dependency
  genuinely blocks progress
- Do not poll repeatedly — agents message back or complete automatically
- Give every writing agent an isolated worktree and a non-overlapping file scope

## Swarm & Routing

**When to use a team:** 3+ files, a new feature, cross-module refactoring, an API change,
security or performance work. **When not to:** single-file edits, 1-2 line fixes, docs, config,
questions.

| Task | Agents |
|------|--------|
| Bug fix | researcher, coder, tester |
| Feature | architect, coder, tester, reviewer |
| Refactor | architect, coder, reviewer |
| Performance | perf-engineer, coder |
| Security | security-architect, auditor |

Topology is hierarchical; see **Agent Comms** above for the patterns and the one-writer rule,
which is the part that actually matters here. A documentation-consistency pass is a **pipeline**,
not a fan-out: the artifact that fixes the version numbers must land before anything cites them.

## Memory & Learning

### Before Any Task
```bash
npx @claude-flow/cli@3.81.0 memory search --query "[task keywords]" --namespace patterns
npx @claude-flow/cli@3.81.0 hooks route --task "[task description]"
```

### After Success
```bash
npx @claude-flow/cli@3.81.0 memory store --namespace patterns --key "[name]" --value "[what worked]"
npx @claude-flow/cli@3.81.0 hooks post-task --task-id "[id]" --success true --store-results true
```

### MCP Tools (use `ToolSearch("keyword")` to discover)

| Category | Key Tools |
|----------|-----------|
| **Memory** | `memory_store`, `memory_search`, `memory_search_unified` |
| **Bridge** | `memory_import_claude`, `memory_bridge_status` |
| **Swarm** | `swarm_init`, `swarm_status`, `swarm_health` |
| **Agents** | `agent_spawn`, `agent_list`, `agent_status` |
| **Hooks** | `hooks_route`, `hooks_post-task`, `hooks_worker-dispatch` |
| **Security** | `aidefence_scan`, `aidefence_is_safe`, `aidefence_has_pii` |
| **Hive-Mind** | `hive-mind_init`, `hive-mind_consensus`, `hive-mind_spawn` |

### Background Workers

| Worker | When |
|--------|------|
| `audit` | After security changes |
| `optimize` | After performance work |
| `testgaps` | After adding features |
| `map` | Every 5+ file changes |
| `document` | After API changes |

```bash
npx @claude-flow/cli@3.81.0 hooks worker dispatch --trigger audit
```

## Agents

**Core**: `coder`, `reviewer`, `tester`, `planner`, `researcher`
**Architecture**: `system-architect`, `backend-dev`, `mobile-dev`
**Security**: `security-architect`, `security-auditor`
**Performance**: `performance-engineer`, `perf-analyzer`
**Coordination**: `hierarchical-coordinator`, `mesh-coordinator`, `adaptive-coordinator`
**GitHub**: `pr-manager`, `code-review-swarm`, `issue-tracker`, `release-manager`

Any string works as a custom agent type.

## Build & Test

- ALWAYS run tests after code changes; verify before committing

```bash
pnpm run db:verify      # database gate: check_migrations + db reset + provision api_user + pgTAP (needs Docker)
uv run pytest apps/worker # worker gate — also scoped
uv run pytest apps/api  # API gate — MUST be scoped. Bare `uv run pytest` gives 71 collection
                        # errors: the root pyproject has no [tool.pytest], and
                        # asyncio_mode="auto" lives in apps/api/pyproject.toml
pnpm run db:test        # pgTAP only (supabase/tests/NNN_*.sql) — 77 files, 1,673 tests
pnpm run db:check       # forward-only migration guard, no DB needed (exit 2 = could not check)
pnpm run db:start       # local Supabase stack (required for reset/test)
pnpm run db:provision   # re-create the api_user connection role (db reset drops it)
pnpm e2e:prod           # production build, real API and sign-in, local Supabase (ports 3200 and 8000)
pnpm e2e:prod:agent     # the same with an AI agent (apps/web/tests-prod); needs a Claude Code login, not in CI
```

The full gate is both: `pnpm run db:verify` **and** `uv run pytest apps/api` after any API change
(plus `uv run pytest apps/worker` after a worker change). `apps/web` exists, so `pnpm test` (vitest),
`pnpm lint`, `pnpm typecheck`, `pnpm e2e` (Playwright, mock API on 4010) and `pnpm e2e:prod` are real gates too, as is
`pnpm gen:client` with no diff in `packages/api-client` (CI's client-drift job).

`db:reset` recreates the cluster's roles, so it **drops `api_user`** — the role the API
connects as. `db:verify` therefore re-provisions it (`db:provision`) after the reset; if you
run `pnpm run db:reset` on its own, run `pnpm run db:provision` before the pytest gate or
every test fails with `password authentication failed for user "api_user"`.

As of 2026-12-31 the DB gate is **green** (77 files / 1,673 pgTAP tests). `apps/api` is **2161P/4S/0F**
(~40 min locally) and `apps/worker` is **24P/0F**; `pnpm test` 647P, `pnpm e2e` 460P/14S, `pnpm e2e:prod` 98P/1S — the 4 API skips are the spec-009 `research_project_companies` cases,
which skip until that table lands.

Settings that spec 002 added (`WEB_PROXY_SECRET`, `CLIENT_ADDRESS_HEADER`, `RESEND_API_KEY`, `MAIL_FROM`,
`WEB_BASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` for the API only) are listed in
`docs/architecture/infrastructure.md`. Tests need none of them: `pnpm e2e:prod` makes its own.

## Gotchas

- **pnpm only** (C14; `pnpm@12.29.0` via `packageManager`). The constitution says
  `package-lock.json` MUST NOT exist — but it is **not** gitignored, so a stray `npm install`
  recreates it. `npm run` still works, which makes the mistake silent.
- **pnpm 12 ignores the `pnpm` field in `package.json`.** Dependency `overrides` belong in
  `pnpm-workspace.yaml`.
- **Never append to a text file with PowerShell `>>`** — it writes UTF-16. This corrupted
  `.gitignore`: git could not parse the lines, and the NUL bytes made git treat the file as
  binary, so it skipped CRLF normalisation and would not diff. Use a heredoc, `python`, or
  `Out-File -Encoding utf8`.
- **`PYTHONIOENCODING=utf-8`** is required for any Python that prints non-ASCII; this console is
  cp1252 and will raise `UnicodeEncodeError` on the docs' em-dashes and box characters.
- **Risk IDs: `implementation-plan.md` §9 is NOT the full register.** It runs R1–R15 then jumps to
  R19, because R16–R18 were minted in `phase-0-readiness-report.md` §8 and never back-ported.
  Grep both before minting an ID. Risk IDs are never reassigned, exactly like decision IDs — an ID
  cited in a signed approval record must not change meaning.
- **`docs/open-items.md` records a conflict as *raised*, not as unfixed.** Read the target file's
  current text before reporting a contradiction; the registry preserves the original complaint by
  design.
- **Renaming a file across docs? Build the propagation list from a `grep` of the OLD name.**
  `architecture/multi-tenancy.md` was missed that way — it holds the authoritative Next.js
  authorization rule but reads as a tenancy document.
- **A version in a decision record is an intention until a registry confirms it.** Action A24
  exists for this: a `next-intl` figure taken from a secondary source reached thirteen documents
  before `npm view` showed the line was wrong.
- **CodeRabbit does not review PRs here by itself** (the repo has under 10 stars). Run
  `coderabbit review --agent --base-commit $(git merge-base origin/main HEAD)`. After a fix add `--fresh`:
  `"reused":true` with 0 findings means nothing was reviewed.
- **Compare with `origin/main`, not local `main`**, which is often far behind. The branch you need may be
  checked out in another worktree: run `git worktree list` first.
- **`packages/api-client/package.json` and `tsconfig.json` often show as modified with an empty
  `git diff`**: only line endings. Do not commit them.
- Environment here: Node **v26.13.1** (the plan pins 22 LTS; no `.nvmrc` or `engines` yet — both
  are P0.1c deliverables), Python **3.14.9**.
