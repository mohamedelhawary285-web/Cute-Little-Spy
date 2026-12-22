# AI Development Workflow

**Version:** 3.0 (with constitution 2.0.0) · **Date:** 2026-12-22 · Governed by constitution Principle IX.
**Decisions:** D45, **D60**, **D61** · ADR 0017
**Supersedes** v2.0, which named three local models, one per code layer.

One implementer model writes the code. Claude Code plans, tests the database, reviews and fixes. The project's main risk is one tenant seeing another tenant's data, so database and authorization code has extra steps.

## 1. Roles

| | **Claude Code** | **Implementer model** |
|---|---|---|
| Chosen by | Fixed | The product owner, for each task |
| Runs | Anthropic API | In OpenCode, in the cloud or locally (§7) |
| Does | Specs, architecture, task files, pgTAP, review, fixes, CI | Writes the code and the other tests |
| **Accountable for merged code** | **Yes, always** | No |

## 2. Who writes which files

| Files | Writer |
|---|---|
| `supabase/migrations/**` | Implementer, after the pgTAP test exists |
| `apps/api/src/**`, `apps/worker/src/**`, `packages/py-core/**` | Implementer, except the items in §3 |
| `apps/web/**` | Implementer, except `proxy.ts`, sign-in code and framework configuration |
| `contracts/**`, `packages/api-client/**` | Implementer, by running the generator |
| pytest, Vitest and Playwright tests, fixtures, seeds | Implementer. Claude Code checks them before the code starts |
| `supabase/tests/**` (pgTAP) | **Claude Code only** |
| `.github/**`, lockfiles, package manifests, `docs/architecture/**`, `docs/decisions/**` | **Claude Code only** |

The implementer uses the role files in `.opencode/agents/` for its job rules.

## 3. What may never be delegated

- The pgTAP suite: it proves tenant isolation, so it needs a different author from the code
- Sign-in and session handling: `current_user`, token checks, and `proxy.ts` (or `middleware.ts`, if one ever exists, **D54**). That file is never an authorization boundary
- `app.transition_record` and the review-state machine
- The LLM adapter, prompts and extraction schemas
- Secret handling and storage policies
- Payment and billing logic
- CI/CD workflows, Dockerfiles and deployment configuration

**May be drafted by the implementer since D60, with the extra steps in §4:** migrations, row-level security, security-definer functions, and role and tenant checks.

## 4. The delegation loop

1. **Task file.** Claude Code writes `specs/NNN-feature/tasks/<id>.md`: the goal, the files that may change, the agreed interface, the test that must pass, and what not to do.
2. **Failing test.** For database and authorization code, Claude Code writes it. For other code, the implementer may write it, and Claude Code checks it.
3. **Code.** The implementer changes only the listed files and runs the local checks.
4. **First review.** `/sparc:reviewer` (D45).
5. **Second review and fixes.** Claude Code checks the change against the spec, fixes what it finds, and runs the tests again.
6. **Pull request.** Opened by Claude Code when the product owner asks, with updated `tasks.md` and green CI.

**For database and authorization changes, step 5 is line by line:**

- Row-level security is on, with four policies and composite keys
- Grants are by column, and `anon` has nothing
- Every `security definer` function checks identity, role and tenant, and refuses a null identity
- A replaced function keeps every guard from its newest version
- No test was weakened
- The pull request lists each fix Claude Code made

## 5. Concurrency: worktrees and the one-writer rule

| Rule | How it is applied |
|---|---|
| Never two writers in one worktree | One task at a time. Claude Code starts fixing only after the implementer has stopped |
| Explicit file scope | The task file lists the files. A change outside them is a review failure |
| Migrations have one order | Only one migration is in progress at a time |
| Shared files | `pnpm-lock.yaml`, `uv.lock`, `pyproject.toml`, `package.json` and `.github/**`: Claude Code only |
| Framework configuration | **`next.config.*`**, `eslint.config.*`, the Tailwind token build, `tsconfig.json` and `Dockerfile`: Claude Code only. `next.config.*` can switch on caching and experimental flags that **D54** reserves for their own decisions |
| Ownership is not permission | Writing a layer does not permit a push, a hosted migration, a secret read or a deployment |

## 6. Capacity

Work is limited by review, not by hardware (risk R14). Keep tasks small: one task file and a few files. Do not start a new task while two are waiting for review.

## 7. Models, setup and privacy

The product owner selects the model in OpenCode. No model is named here or pinned in an agent file. Record the model used in the task file, so problems can be traced. Try a new model on one small task before giving it database work.

**A cloud model may receive** project code, specs, documents and generated test data.

**It must never receive:**

- Customer or personal data
- The product owner's sample files (A1)
- Database exports or query results from a hosted project
- `.env` files, keys, tokens or passwords

The tool can send any file it can read. Keep these files outside every folder it opens, or block them in its settings. If something is sent by mistake, tell the product owner at once and replace any exposed secret.

## 8. Where each assistant works, by phase

| Work | Claude Code | Implementer model |
|---|---|---|
| Specs and plans | Writes | — |
| Database | pgTAP first, then review and fixes | Migrations, policies, functions |
| API and worker | Items in §3, then review and fixes | Everything else |
| Frontend | `proxy.ts`, sign-in and configuration, then review and fixes | Screens from the approved design, both languages |
| Tests | pgTAP; checks the rest | pytest, Vitest, Playwright |
| Release | CI, deployment, hardening | — |

Claude Design remains the source of frontend design. No coding assistant invents visual design.
