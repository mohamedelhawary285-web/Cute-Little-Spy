# Validation of spec 002 (T106)

30 December 2026, by Claude Code, on the local stack. Everything in `quickstart.md`, except the hosted steps (T107).

## Automatic

| Check | Result |
|---|---|
| `pnpm run db:verify` | 83 files, 1,833 tests passed |
| `uv run pytest apps/api` | 2,342 passed, 4 skipped (they wait for a table of spec 009) |
| `uv run pytest apps/worker` | 24 passed |
| `pnpm lint`, `pnpm typecheck`, `pnpm test` | clean, clean, 656 passed |
| `pnpm gen:client` | no change |
| `pnpm e2e` | 458 passed, 16 skipped on purpose |
| `pnpm e2e:prod` | 98 passed, 1 skipped (Lighthouse, which has its own command) |
| `pnpm e2e:prod:agent` | 6 passed |

## By hand

Steps 3 to 7, 9 and 10 were done by an AI agent that uses the pages as a person does, on the production build with the real API (`apps/web/tests-prod`). It passed from its recordings, and once more with every step live (2 min 20 s, about $0.41). Steps 1, 2 and 8 are exact browser tests on the same build, in English and Arabic.

| # | Step | Result | Where |
|---|---|---|---|
| 1 | Wrong password, unknown address | The same message | `account.spec.ts`, sc.2 |
| 2 | A sign-in link twice | Works once, then a new link is offered | `account.spec.ts`, sc.4 |
| 3 | Invite in Arabic | Arabic email from right to left; the list shows it as pending | `invitations.e2e.ts` |
| 4 | Send again, open the first link | "This invitation cannot be used" | `invitations.e2e.ts` |
| 5 | Join with the new link | Name and password, then the tenant | `invitations.e2e.ts` |
| 6 | Field Supervisor with one region | "My area" shows that region and no other | `invitations.e2e.ts` |
| 7 | Change a role while the person is signed in | Applies on their next click | `members.e2e.ts` |
| 8 | Save a form after switching tenant in another tab | Refused | `switch.spec.ts` |
| 9 | Hand over ownership | Roles swapped, one email to each person | `members.e2e.ts` |
| 10 | Download the filtered log, open it in Excel | One entry as filtered, 10 columns, the Arabic name readable in Excel | `members.e2e.ts`, then opened in Excel |

Emails were read from the stand-in for Resend: none left this computer. How they arrive is T108.

## Success criteria measured here

| Criterion | Limit | Measured |
|---|---|---|
| SC-005, Analyst, button to dashboard | 3 s | median 1.7 s, slowest of five 2.0 s, on a "Fast 4G" connection |
| SC-005, Field Supervisor, button to "My area" | 3 s | median 1.6 s, slowest of five 1.7 s |
| SC-007, link secrets in logs, answers and audit rows | 0 | 0 across the API suite |
| SC-009, roles and pages | all | all five roles on every page, on screen and asked for directly |
| SC-011, serious accessibility faults | 0 | 0 in both themes, languages and widths |

## Found on the way

- Three tests still described an older state and were corrected: the dashboard of spec 016 in two production tests, and the two new columns of the downloaded log in `test_audit_coverage.py`.
- `test_inline_compute_timeout.py` (spec 010) can fail on a busy computer: its limit of 1 ms then also stops the step that undoes the work. The real limit is 5 seconds.

- A page can lose its title for 0.3 s after a change: seen in 2 of 80 actions on the development server, in 0 of 130 on the production build. The accessibility check allows for it.

## Not covered

- Accessibility was not checked for loading states, an empty or failed member list, "sign-in is not working", or a failed connection on the invitation page.
- Reading order and what a screen reader says need a person.
- For SC-005 only the browser's connection was slowed. The API and Supabase ran on this computer, so hosted times will be longer.

## Still open

| Task | Needs |
|---|---|
| T098 | The product owner reads the Arabic texts |
| T100 | Five people who do not know the product (SC-001, SC-003, SC-004) |
| T107 | The product owner's approval, and A2, A5, A23 |
| T108 | T107, then ten real invitations (SC-002) |
