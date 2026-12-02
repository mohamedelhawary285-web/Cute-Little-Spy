# P0 Design — Monorepo, Toolchain and CI

**Version:** 1.0.1 · **Date:** 2026-12-02 · **Covers:** WP P0.1, P0.2, P0.7 (handoff), P0.8
**Status:** design only. P0 does not begin until action **A6** (**plan v2.3** approval) is given,
together with the other Phase 0 entry criteria in `../implementation-plan.md` §10.1.
**Normative sources:** constitution §Technology Constraints, §VII, §VIII, §IX ·
`../implementation-plan.md` §5 · `../roadmap.md` §3 · `../architecture/backend.md` §1 ·
`../architecture/frontend.md` §1 · `../architecture/infrastructure.md` §3

Companion documents: `p0-core-schema.md` (P0.4 and the schema's foundations) ·
`p0-foundation-tables.md` (P0.3) · `p0-auth-and-contract.md` (P0.5, P0.6).
Findings that need a product-owner or registry decision are collected in
`p0-foundation-tables.md` §9 and `p0-auth-and-contract.md` §9.

## 1. Repository layout

The constitution fixes the top level. This is the full P0 scaffold, with every file that exists at
Gate 0. Nothing here anticipates P2 work.

```
.
├─ apps/
│  ├─ web/                  Next.js 14.2.35, App Router, /[locale]
│  │  ├─ app/[locale]/      layout.tsx, page.tsx, healthz/route.ts
│  │  ├─ design/tokens.json W3C DTCG tokens from Claude Design (§9)
│  │  ├─ src/styles/        generated tokens.css, globals.css
│  │  ├─ src/lib/api/       thin wrapper over packages/api-client
│  │  ├─ messages/          en.json, ar.json
│  │  ├─ next.config.mjs    middleware for session + locale only
│  │  ├─ tailwind.config.ts consumes the generated preset
│  │  └─ Dockerfile
│  ├─ api/
│  │  ├─ src/api/main.py    app factory, middleware, router registration
│  │  ├─ src/api/routers/   me, tenant, members, invitations, regions,
│  │  │                     assignments, audit, health
│  │  ├─ src/api/deps/      current_user, active_tenant, require_role, require_scope
│  │  ├─ tests/
│  │  └─ Dockerfile
│  └─ worker/
│     ├─ src/worker/main.py consumer loop skeleton; no queues wired in P0
│     ├─ tests/
│     └─ Dockerfile
├─ packages/
│  ├─ py-core/              domain/, services/, repositories/, llm/ (empty in P0)
│  └─ api-client/           GENERATED from OpenAPI; never hand-edited
├─ supabase/
│  ├─ config.toml           local stack config, mirrors hosted auth settings
│  ├─ migrations/           forward-only; see p0-core-schema.md §2
│  ├─ tests/                pgTAP; see p0-foundation-tables.md §8
│  ├─ seed.sql              dev seed: 2 tenants + 1 suspended, one user per role
│  └─ scripts/              create_api_user.sql, bootstrap_platform_admin.sql
├─ contracts/
│  └─ openapi.foundation.json   frozen snapshot, the Gate 0 artifact
├─ docs/
│  ├─ design/               this document set
│  └─ database/             GENERATED erd.md, rls-matrix.md, grants.md (§10)
├─ scripts/
│  ├─ gen_schema_docs.py    writes docs/database/*
│  ├─ gen_api_client.mjs    writes packages/api-client
│  └─ check_migrations.py   forward-only manifest guard
├─ specs/                   Spec Kit feature folders (empty until A6)
├─ .github/workflows/       ci.yml, deploy.yml
├─ pnpm-workspace.yaml  package.json  pyproject.toml  uv.lock  pnpm-lock.yaml
├─ .python-version  .nvmrc  .editorconfig  .gitignore  .pre-commit-config.yaml
└─ CLAUDE.md  README.md
```

Two deliberate departures from a literal reading of the constitution's layout block, both chosen
over adding a workspace package (Principle VII):

- **Design tokens live in `apps/web/design/`,** not in a `packages/design-tokens`. `web` is the
  only consumer, including the print route the worker renders to PDF. No new workspace member.
- **`contracts/` is a new top-level folder** holding the frozen OpenAPI snapshot. It is the
  artifact of a gate rather than source code, and keeping it outside `apps/api` makes the CI diff
  obvious in review.

## 2. Toolchain and pinning

| Area | Rule at scaffold time |
|---|---|
| Node | 22 LTS, recorded in `.nvmrc` and `engines`; the `packageManager` field pins pnpm exactly |
| Next.js | **`14.2.35` exact** in `dependencies` (no `^`, no `~`), re-asserted through `pnpm.overrides` so no transitive bump can move it |
| React | 18 exact, pinned the same way; **no React Compiler** |
| TypeScript | `strict: true`, `noUncheckedIndexedAccess: true`; the highest 5.x the 14.2.x types accept |
| Frontend libraries | Every dependency pinned exactly, never by range (risk R8). A new library is added only after confirming Next 14 support |
| Python | `.python-version` = `3.15`; `requires-python = ">=3.14,<3.16"` in every `pyproject.toml` |
| Python tooling | uv workspaces, Ruff (lint + format), mypy `--strict`, pytest + pytest-asyncio + coverage |
| Supabase CLI | Pinned by exact version in devDependencies and invoked through `pnpm supabase`, so laptops and CI run the same binary |
| Postgres | 17, hosted and local (`config.toml` major version 17) |

**Why the Python range is `>=3.14,<3.16`:** the constitution permits falling back to 3.14 if a
dependency lacks 3.15 wheels (risk R12). With that range the fallback is a one-line change to
`.python-version` and one CI matrix value — no package metadata edits and no lockfile surprises
at the worst possible moment.

## 3. Workspaces

Two workspace managers, with no overlap:

- **pnpm** owns `apps/web` and `packages/api-client`. `pnpm-workspace.yaml` lists exactly those
  two; `pnpm install --frozen-lockfile` everywhere, CI included.
- **uv** owns `apps/api`, `apps/worker` and `packages/py-core`. The root `pyproject.toml` declares
  the uv workspace members and there is a single `uv.lock`. `py-core` is consumed as a workspace
  source, not through a path-dependency workaround.

The root `package.json` holds orchestration scripts only (`dev`, `lint`, `test`, `db:reset`,
`db:test`, `gen:client`, `gen:docs`, `gen:tokens`). They shell out to `pnpm` and `uv` and contain
no logic, so the same command works in PowerShell, Git Bash and CI. **No Makefile:** the primary
development machine runs Windows, and a Makefile would be the one tool in the stack that does not
work there.

## 4. Python 3.15 wheel check — day one of P0

Risk R12 is resolved or triggered on 2 December, before any schema work, by running `uv sync` on a
clean 3.15 interpreter and confirming a binary wheel — not an sdist build — for:

`pydantic-core` · `asyncpg` · `psycopg[binary]` (test tooling) · `cryptography` · `PyJWT` ·
`orjson` · `greenlet` (SQLAlchemy async) · `Pillow` · `PyMuPDF` · `pandas` + `numpy` ·
`openpyxl` · `playwright`

The realistic failures are `PyMuPDF`, `Pillow` and `playwright`, and all three are P2/P3
dependencies rather than P0 ones. The decision rule, written down so it is not re-argued in
January:

- Every member of the **P0 set** (`pydantic-core`, `asyncpg`, `cryptography`, `PyJWT`, `orjson`,
  `greenlet`) has a 3.15 wheel → stay on 3.15 and re-run the full check on day one of P2.
- Anything in the P0 set lacks one → fall back to 3.14 immediately, for the whole repository, and
  record it as a decision in `docs/decisions/`. Mixing interpreters across deployables is not an
  option, because `py-core` is shared by `api` and `worker`.

## 5. Local developer loop

```
pnpm install --frozen-lockfile      # web + api-client
uv sync                             # api + worker + py-core
pnpm supabase start                 # local Postgres 17, Auth, Storage
pnpm db:reset                       # drop, apply every migration in order, run seed.sql
pnpm db:test                        # pgTAP
pnpm dev                            # web :3000, api :8000, worker in watch mode
```

`pnpm db:reset` from scratch is the same command CI runs, which is what keeps "migrations apply
clean on dev from scratch" (Gate 0) from quietly ceasing to be true.

Pre-commit (`.pre-commit-config.yaml`): Ruff lint and format, trailing whitespace, end-of-file
fixer, large-file guard, **gitleaks** secret scan, and a check that no `.env*` file is ever staged.

## 6. Containers

One Dockerfile per deployable, multi-stage, non-root, slim final layer:

| Image | Build | Runtime | Health |
|---|---|---|---|
| `web` | `pnpm build` with standalone output | Node 22 slim | `GET /healthz` (static) |
| `api` | `uv sync --frozen --no-dev` into `/app/.venv` | Python slim, uvicorn | `/healthz`, `/readyz` |
| `worker` | same base as `api` | Python slim, no port exposed | heartbeat on `jobs` (P2); a log line in P0 |

Images are built once per commit and promoted by tag (`infrastructure.md` §3). The build takes no
secrets: every value arrives as a runtime environment variable, so the identical image runs in all
three environments. `.dockerignore` excludes `docs/`, `specs/`, `supabase/`, tests and caches.

## 7. CI pipeline

One workflow, `ci.yml`, on pull request and on push to `main`. Jobs run in parallel except where a
dependency is listed; `concurrency` cancels superseded runs on the same ref.

| Job | Does | Needs |
|---|---|---|
| `py-lint` | `ruff check` + `ruff format --check` across the uv workspace | — |
| `py-types` | `mypy --strict` over `py-core`, `api`, `worker` | — |
| `py-test` | `pytest --cov` on `py-core/domain` and `py-core/services`, **fail under 80 %** | — |
| `web-lint` | `eslint`, `prettier --check`, **physical-property ban** (§9) | — |
| `web-types` | `tsc --noEmit` | — |
| `web-test` | `vitest run` | — |
| `db` | `supabase start`, `supabase db reset` from scratch, `supabase db lint`, `supabase test db` (pgTAP) | — |
| `db-forward-only` | `scripts/check_migrations.py` (§8) | — |
| `contract` | regenerate OpenAPI from the FastAPI app, diff against `contracts/openapi.foundation.json` (§8) | — |
| `client-drift` | regenerate `packages/api-client`, fail if `git diff` is non-empty | `contract` |
| `schema-docs-drift` | run `scripts/gen_schema_docs.py` against the local stack, fail if `docs/database/` changes | `db` |
| `secrets` | gitleaks over the diff; over full history on `main` | — |
| `e2e` | Playwright, EN and AR. Wired in P0, first real specs in P1 | `db` |

**Required status checks on `main`** (branch protection, configured at Gate 0): every job above
except `e2e`, plus linear history and no force push. `e2e` becomes required at Gate 1.

CI secrets are **environment-scoped** GitHub secrets (`development`, `staging`, `production`), per
`infrastructure.md` §4. Every job listed above runs without access to any environment, so a pull
request cannot read a key. Values are entered by the product owner (action **A5**); the P0
deliverable is the named, empty environments plus the workflow wiring, which can be finished
before any value exists.

## 8. Guards that keep the foundation honest

Three small scripts, each replacing a convention that nobody can enforce by reading.

**`scripts/check_migrations.py` — forward-only.** Maintains `supabase/migrations/.manifest.json`
of `{filename: sha256}`. The job fails when a file already in the manifest on `main` has changed or
disappeared, and when a new file sorts before an existing one. This turns `database.md` §10's
"forward-only" and the constitution's "never a down-migration against customer data" into
something mechanical.

**`contract` — the frozen contract.** FastAPI generates the document; the job diffs it against
`contracts/openapi.foundation.json`. Any change to an operation tagged
`x-contract-status: stable` fails unless the snapshot is updated in the same pull request together
with a line in `contracts/CHANGELOG.md`. Changes to `draft` operations pass freely. This is the
machinery behind "an endpoint becomes `stable` only once its tables and RLS exist" (constitution
§Development Workflow) and behind `implementation-plan.md` §4's rule that makes the parallel
tracks safe.

**`schema-docs-drift` — documentation that cannot rot.** `docs/database/` is generated from
`pg_catalog` and never written by hand, so a dropped RLS policy appears as a documentation diff in
the very pull request that drops it.

## 9. Design-token handoff (P0.7)

Claude Design owns the visual decisions. This is only the shape of the handoff, so Track C can
start on day two.

- **Input:** `apps/web/design/tokens.json` in W3C DTCG format — colour, spacing, radius, shadow,
  and the **EN/AR type scale** as two font stacks (Latin, IBM Plex Sans Arabic) with per-locale
  line-height and letter-spacing, because Arabic needs more leading at the same optical size.
  **Two colour sets: dark (the default) and light (D47, action A21, confirmed 2026-12-02).** Both
  arrive in A8 — a second
  theme added after components exist is a repaint of every screen.
- **Build:** `pnpm gen:tokens` emits `src/styles/tokens.css` (CSS custom properties: a `:root`
  block carrying the **dark** defaults, a `[data-theme="light"]` block, and a `[dir="rtl"]` block
  for directional overrides) and `tailwind.preset.ts`. The generated output is committed and
  drift-checked exactly like the API client.
- **Consumption:** components use Tailwind utilities bound to the preset. A raw hex value or a
  bare pixel value inside a component is a lint failure.
- **The RTL guard:** `web-lint` fails on physical direction in any form — CSS `left`, `right`,
  `margin-left`, `padding-right`, `text-align: left|right`, and the Tailwind classes `ml-*`,
  `mr-*`, `pl-*`, `pr-*`, `left-*`, `right-*`, `text-left`, `text-right`, `border-l*`, `border-r*`,
  `rounded-l*`, `rounded-r*`. `frontend.md` §3 calls a physical property "a review failure"; a
  regex check means review never has to be the thing that catches it.

Gate 0 needs tokens and the type scale only (conflict **C8**); the full screen set is due Thu 10
December. Track C builds against fixtures and the OpenAPI mock until then.

## 10. Generated schema documentation (P0.8)

`scripts/gen_schema_docs.py` connects to the local stack after `db:reset` and writes:

| File | Content |
|---|---|
| `docs/database/erd.md` | Mermaid `erDiagram` built from `pg_constraint`; composite foreign keys rendered as composite, so a key missing `tenant_id` is visible at a glance |
| `docs/database/rls-matrix.md` | One row per table × command: policy name, roles, `USING`, `WITH CHECK`. A table with fewer than four policies, or with RLS disabled, is flagged in the output |
| `docs/database/grants.md` | Table and **column** privileges per role, with an explicit `anon` section that must be empty |

The "`anon` is empty" and "four policies" rules are asserted twice: softly here as readable
documentation, and hard in pgTAP (`p0-foundation-tables.md` §8). The generator exists so a reviewer can
see the shape; the tests exist so CI can refuse the merge.

## 11. Gate 0 evidence map

Gate 0 (**Thu 17 Dec 2026** after the C11 rebaseline — was Thu 10 Dec; `roadmap.md` §3) has six
engineering exit criteria. This is where each one's evidence comes
from, and what it depends on.

| Gate 0 criterion | Evidence | From | External dependency |
|---|---|---|---|
| Migrations apply clean on dev from scratch | green `db` job plus a recorded `supabase db reset` against the dev project | P0.3, P0.4 | — |
| pgTAP green, including cross-tenant and composite-FK tests | green `db` job; suite in `p0-foundation-tables.md` §8 | P0.3, P0.4 | — |
| Supabase advisors zero errors | advisor run on the dev project, output filed with the gate record | P0.3–P0.5 | — |
| Test invite, magic link and password reset through Resend, in both languages | three received emails, captured; `p0-auth-and-contract.md` §3 defines what "both languages" means per email type | P0.5 | **A2** (DNS, SPF, DKIM, DMARC) and **A5** (keys), both due Thu 3 Dec |
| Foundation OpenAPI frozen | `contracts/openapi.foundation.json` committed, `contract` job green | P0.6 | — |
| Design tokens approved | `tokens.json` merged, generated CSS committed, **both themes present** (D47) | P0.7 | **A8** (Claude Design), due Thu 3 Dec — still open; **A21 confirmed the two-theme scope on 2026-12-02** |

Two Gate 0 prerequisites are **not** in the plan's P0 work-package list, and are added here:

1. **`api_user` exists in the dev project**, with the right shape. Its password cannot live in a
   migration, so it is created by `supabase/scripts/create_api_user.sql`, run once per project by
   the product owner, and then asserted by pgTAP (`p0-core-schema.md` §9,
   `p0-foundation-tables.md` §8).
2. **The first platform admin exists in the dev project.** Also environment-specific, also a script
   (`bootstrap_platform_admin.sql`), also a runbook entry. Without it, no `/platform/*` endpoint
   can be exercised and no tenant can be created in P1.

Both belong in the gate checklist as explicit rows. **Both are now in the plan** as work packages
**P0.9** and **P0.10**, and `roadmap.md` §3 carries them as Gate 0 exit rows — finding §11.2 below
is therefore closed.

Four further Gate 0 sign-off rows are decisions rather than engineering, and none of them gates the
**start** of Phase 0: **A18** (D41, D42, D43), **A19** (D40), **A20** (D46) and **A21** (D47) —
**all four of which the product owner gave on 2026-12-02**, so these criteria are cleared. The
split between Phase 0 entry and Gate 0 exit is in `../implementation-plan.md` §10.

## 12. Schedule reality

P0 is 7 working days for eleven work packages (P0.9–P0.11 were added in plan v2.3), and the
critical path runs P0.1 → P0.3/P0.4 → P0.6, because the OpenAPI freeze depends on the tables
existing — that is the rule, not a side effect. P0.2 and P0.7 run alongside it.

**The window was rebaselined on 2 December (conflict C11), and then fixed the same day.** The
original Wed 2 Dec → Thu 10 Dec window **lapsed un-started**: the Phase 0 entry criteria were not
met at the start of Wed 2 Dec. They were **all recorded that day**, so P0 keeps all seven working
days and **P0 Day 1 is Thu 3 Dec 2026** — Thu 3, Sun 6, Mon 7, Tue 8, Wed 9, Thu 10, Sun 13 Dec —
with **Gate 0 Thu 17 Dec 2026** and **4 working days of float**. Arithmetic in
`../implementation-plan.md` §10.3.

The things that can stop the gate are all external, and none can be recovered by doing the
engineering faster:

- ~~**A6** gates the start~~ — **closed 2 Dec.** The start is authorised and the gate date is
  fixed.
- **A2 + A5** gate the email criterion — A2 includes DNS propagation and Resend domain
  verification, which are lead times rather than tasks.
- **A8** gates the token criterion, now covering **two complete themes** (D47); **A21 confirmed
  that scope on 2026-12-02**, so only A8's delivery remains.
- **A17** gates branch protection, and it cannot run until **P0.2** exists, because the required
  status checks *are* the CI job names. **A13 is done**, so P0.2 is A17's only remaining dependency.

The early approval did not move Gate 0 forward; it converted into **4 working days of float**
against A2, A5 and A8, which is where the residual risk actually sits.
