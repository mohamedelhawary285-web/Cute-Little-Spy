# 0017 — The implementer model drafts all code, and may run in the cloud

**Status:** **Accepted** by the product owner, in force when its pull request merges · **Date:** 2026-12-22 · **Decisions:** D60, D61
**Supersedes:** D23, D44 and ADR 0011's three-implementer model. **D45** (`/sparc:reviewer` first) stays, except its two-strike rule
**Constitution:** 2.0.0, Principle IX and the *Coding assistants* row

The product owner decided this on 2026-12-22, while planning spec `015-r2-scope`: Claude Code will not be the writer; it will review and fix the code. Ollama will not be used, and cloud models are allowed with limits on what they may receive.

## Context

Principle IX assigned three named local models to three code layers and kept database and authorization code for Claude Code. Two things did not work:

- **Hardware.** The development machine has a 4 GB GPU. The one model installed, at 17 GB, was too slow to use. The three-model setup was never completed (A15, A16).
- **Ownership of the work.** The product owner wants one implementer model, chosen for each task, to write the code. Claude Code reviews and fixes it.

The project's main risk has not changed: one tenant seeing another tenant's data. Migrations, policies and authorization checks are where that would happen.

## Decision

**D60 — who writes.**

1. The product owner chooses the implementer model for each task. No model is named in the constitution.
2. It may draft all application code, **including migrations, row-level security, security-definer functions, and role and tenant checks**.
3. Claude Code alone still writes: the pgTAP suite, sign-in and session handling, `app.transition_record`, the LLM adapter and prompts, secret handling, billing logic, and CI/CD.
4. For database and authorization code, Claude Code writes a failing test first. The implementer may not edit `supabase/tests/**`.
5. Every change passes `/sparc:reviewer`, then Claude Code's review. Claude Code reads database and authorization changes line by line, fixes what it finds, and runs the tests again. This replaces the two-strike rule.
6. Claude Code remains accountable for all merged code.

**D61 — where it runs.**

1. The model may run in the cloud. Project code, specs and generated test data may be sent to its provider.
2. These may **never** be sent: customer or personal data, the product owner's sample files (A1), database exports from any hosted project, `.env` files, keys, tokens and passwords.
3. The rule covers everything the tool can read, not only what is typed. Keep those files outside any folder the tool opens, or block them in its settings.

## Alternatives considered

| Option | Why not |
|---|---|
| Keep local models only | Too slow on this machine. Models small enough to be fast are weak at SQL and security code |
| Keep database code with Claude Code | Safest, but declined by the product owner |
| Let the implementer write pgTAP too | One model could make the same mistake in the code and in its test |
| Cloud with no limits | Conflicts with the customer-data rules (C9, A4) |

## Consequences

- **The risk goes up.** Security code now starts with a model that may not know the whole system. The defence is a separate author for the tests, a line-by-line review, and CI.
- **When Claude Code fixes code, no second person has reviewed the fix.** Tests and CI must cover it, and the pull request must list each fix to security code.
- Review becomes the slowest step (risk R14).
- Risk R13 (three models on one GPU) no longer applies. A7, A15 and A16 close without being done.
- The repository is public, so sending its code to a provider reveals little that is new. **If it becomes private, review D61 again.**
- `implementation-plan.md` is an approved baseline and is not edited. Where it names the three local models, this record wins. Finished specs and older records also keep their original wording.
