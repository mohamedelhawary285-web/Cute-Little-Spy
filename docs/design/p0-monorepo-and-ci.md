# P0 Design — Monorepo, Toolchain and CI

**Version:** 1.0.2 · **Date:** 2026-12-11 · **Covers:** WP P0.1, P0.2, P0.7 (handoff), P0.8
**Status:** design only. P0 does not begin until action **A6** (**plan v2.3** approval) is given,
together with the other Phase 0 entry criteria in `../implementation-plan.md` §10.1.
**Normative sources:** constitution §Technology Constraints, §VII, §VIII, §IX ·
`../implementation-plan.md` §5 · `../roadmap.md` §3 · `../architecture/backend.md` §1 ·
`../architecture/frontend.md` §1 · `../architecture/infrastructure.md` §3

Companion documents: `p0-core-schema.md` (P0.4 and the schema's foundations) ·
`p0-foundation-tables.md` (P0.3) · `p0-auth-and-contract.md` (P0.5, P0.6).
Findings that need a product-owner or registry decision are collected in
`p0-foundation-tables.md` §9 and `p0-auth-and-contract.md` §9.

**v1.0.2 (11 Dec)** moves the frontend baseline from Next.js 14.2.35 to **16.5.x** (**D54**,
**D55**, ADR `../decisions/0012-nextjs-16-active-lts.md`, constitution **1.5.0**; **D2
superseded**). Three places change and nothing else does: §1's `web` line, §2's pinning table, and
§7, which **gains an explicit `eslint` step** because `next lint` is removed in 16 and `next build`
no longer lints, **plus a second assertion that `next.config.*` does not enable `cacheComponents`,
`reactCompiler` or any `experimental.*` key** (**D54**). §6's `web` row records the standalone
trace's two exclusions. No job is added or
removed from the 13-job pipeline, no work package moves and the Gate 0 date is untouched — this is
a baseline change, not a scope change. `apps/web` was still unscaffolded on that date, so none of it
describes a migration.

## 1. Repository layout

The constitution fixes the top level. This is the full P0 scaffold, with every file that exists at
Gate 0. Nothing here anticipates P2 work.

```
.
├─ apps/
│  ├─ web/                  Next.js 16.5.x, App Router, /[locale]
│  │  ├─ app/[locale]/      layout.tsx, page.tsx, healthz/route.ts
│  │  ├─ design/tokens.json W3C DTCG tokens from Claude Design (§9)
│  │  ├─ src/styles/        generated tokens.css, globals.css (@theme, v4)
│  │  ├─ src/lib/api/       thin wrapper over packages/api-client
│  │  ├─ messages/          en.json, ar.json
│  │  ├─ proxy.ts           session refresh + locale routing ONLY (§2a)
│  │  ├─ next.config.mjs    no experimental.*, no cacheComponents
│  │  ├─ eslint.config.mjs  flat config, eslint-config-next@16 (ESLint 9+)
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
| Next.js | **`16.5.x` exact** in `dependencies` (no `^`, no `~`), re-asserted through the `overrides` setting in `pnpm-workspace.yaml` so no transitive bump can move it — the **Active LTS** line (**D54**) |
| React | **`react` and `react-dom` 19.3 exact**, pinned the same way. **React Compiler off by decision (D54), reversible** on the INP budget in `../architecture/frontend.md` §7 — it is no longer a framework constraint |
| next-intl | **`4.17.x`** — v3 does not support Next.js 16. The `[locale]` segment, `dir` on `<html>` and the EN/AR scope are unchanged |
| Tailwind CSS | **v4**, CSS-first `@theme`, which is where the D47 dark/light token sets land (§9) |
| Off at scaffold time | `cacheComponents` / `"use cache"`, the React Compiler, and **every `experimental.*` flag** — each needs its own decision (**D54**, **R20**) |
| TypeScript | `strict: true`, `noUncheckedIndexedAccess: true`; **≥ 5.1**, which is Next.js 16's floor |
| Frontend libraries | Every dependency pinned exactly, never by range, re-asserted through the `overrides` setting in `pnpm-workspace.yaml`, and paired with an **automated patch-only** Renovate/Dependabot bump that auto-merges on a green gate (**D55**). Minor and major bumps stay manual. **R8 is closed**; its forward-looking residue is action **A24** — confirm the real peer ranges of `next-intl`, `@supabase/ssr`, TanStack Query and TanStack Table against `next@16.5` and `react@19.3`, from each package's own metadata, **before the lockfile is written** |
| Python | `.python-version` = `3.15`; `requires-python = ">=3.14,<3.16"` in every `pyproject.toml` |
| Python tooling | uv workspaces, Ruff (lint + format), mypy `--strict`, pytest + pytest-asyncio + coverage |
| Supabase CLI | Pinned by exact version in devDependencies and invoked through `pnpm supabase`, so laptops and CI run the same binary |
| Postgres | 17, hosted and local (`config.toml` major version 17) |

**Minimum platform, for the `engines` field and the browser targets:** Next.js 16 requires Node
**≥ 20.9** (22 LTS satisfies it, unchanged from D2), TypeScript **≥ 5.1**, and Chrome/Edge/Firefox
**111+** and Safari **16.4+**. The browser floor is the one of these that is a product statement
rather than a toolchain one, so it is recorded here and tested in `../architecture/frontend.md` §7.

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
| `web` | `pnpm build` (**Turbopack is the default bundler** in 16, for `dev` and `build`) with `output: 'standalone'` | Node 22 slim | `GET /healthz` (static) |
| `api` | `uv sync --frozen --no-dev` into `/app/.venv` | Python slim, uvicorn | `/healthz`, `/readyz` |
| `worker` | same base as `api` | Python slim, no port exposed | heartbeat on `jobs` (P2); a log line in P0 |

**The `web` image has one step that is easy to omit and silently breaks the page.** The standalone
trace does **not** include `public/` or `.next/static`; both are copied in explicitly at image
build and served from Bunny CDN (`../architecture/frontend.md` §1). `output: 'standalone'` with
Docker supports every feature this project uses with **no deployment adapter** — the Build
Adapters API introduced in 16.2 targets serverless platforms and is not used.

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
| `web-lint` | **`eslint` invoked directly as its own step** (see below), `prettier --check`, **physical-property ban** (§9), the **resolved-`next`-version** assertion and the **D54 off-flags** assertion | — |
| `web-types` | `tsc --noEmit` | — |
| `web-test` | `vitest run` | — |
| `db` | `supabase start`, `supabase db reset` from scratch, `supabase db lint`, `supabase test db` (pgTAP) | — |
| `db-forward-only` | `scripts/check_migrations.py` (§8) | — |
| `contract` | regenerate OpenAPI from the FastAPI app, diff against `contracts/openapi.foundation.json` (§8) | — |
| `client-drift` | regenerate `packages/api-client`, fail if `git diff` is non-empty | `contract` |
| `schema-docs-drift` | run `scripts/gen_schema_docs.py` against the local stack, fail if `docs/database/` changes | `db` |
| `secrets` | gitleaks over the diff; over full history on `main` | — |
| `e2e` | Playwright, EN and AR. Wired in P0, first real specs in P1 | `db` |

**`web-lint` must run ESLint itself, and this is not a formality.** In Next.js 16 `next lint` is
**removed** and **`next build` no longer lints**, so a pipeline that relies on the build to catch a
lint failure catches nothing — including the physical-property ban of §9, which is the guard
standing in for human review on RTL correctness (**D54**). `web-lint` therefore calls the **ESLint
CLI** against a flat `eslint.config.mjs`; `eslint-config-next@16` requires **ESLint 9+** (16.4 and
later also accept ESLint 10). The codemod that performs this conversion is
`next-lint-to-eslint-cli`. The **job count stays at 13** and no required check is renamed, so
branch protection and action **A17** are unaffected — the change is inside `web-lint`, not a new
job.

**The CI assertion on the resolved `next` version is retained, with the new number**: `pnpm why
next` must resolve to **16.5.x and nothing else**, which is what makes the the `overrides` setting in `pnpm-workspace.yaml`
re-assertion of D54's pins verifiable rather than aspirational.

**A second assertion of the same kind: the three capabilities D54 holds off are machine-checked, not
merely written down.** `web-lint` fails if the **resolved** Next.js config enables any of
`cacheComponents` (including the enablement of the `"use cache"` directive), `reactCompiler`, or
**any `experimental.*` key**. It reads the resolved configuration rather than grepping the file, so
a value arriving through a spread, an import or a conditional is caught too. Three reasons this is a
gate and not a review item:

- **`cacheComponents` is a tenant-isolation question before it is a performance one.** Every surface
  in this product is tenant-scoped and RLS-governed, so caching a server render is exactly the kind
  of change whose consequence is invisible in the diff that makes it. Turning it on requires its own
  decision, preceded by isolation tests.
- **`next.config.*` sits inside the frontend layer**, which ADR 0011 assigns to GLM-5.3.
  `../ai-dev-workflow.md` §5 puts the file under integration-owner-only ownership, but an ownership
  rule is enforced by review, and a one-line config change is the single thing review is most likely
  to wave through.
- **An `experimental.*` flag imports the churn R20 is about.** Active LTS minors remove them —
  `experimental.viewTransition` in 16.3.0, `appNewScrollHandler` in 16.4.0, `lockDistDir` in
  16.5.0 — so a build that depends on one breaks on a patch-only bump, which is precisely what D55's
  auto-merge-on-green is allowed to apply unattended.

Both assertions are the same move: a machine-verified statement that the baseline is what the
decision record says it is. Each of the three flags stays off until its own decision reverses it,
and reversing one is then a visible change to this gate rather than a quiet change to a config file.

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
  for directional overrides) and, under **Tailwind v4**, the CSS-first **`@theme`** block that
  exposes them as utilities — v4's replacement for a JS preset, so there is no `tailwind.config.ts`
  (**D54**). The generated output is committed and drift-checked exactly like the API client.
- **Consumption:** components use Tailwind utilities bound to the theme. A raw hex value or a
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
