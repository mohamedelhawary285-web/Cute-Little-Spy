# 0009 — A single decision registry, and the loss of plan v3

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decision:** D34
**Approved by the product owner on 2026-12-02** (conflicts **C1** and **C2**, with action A6). The
crosswalk in §2 of the registry is adopted and **D13 and D16 stay Reserved permanently.**

## Context

On 30 November two sessions worked on the plan without a shared registry. One produced **plan v3**
with decisions D12–D21 and recorded ADR 0001. The other, later the same evening, wrote plan v2.1
over `docs/implementation-plan.md`, using D11–D13 for different decisions. The write was forced,
bypassing the file-modification guard that exists to prevent exactly this, so v3's text was lost.
ADR 0001 survived on disk; the claude-flow memory store is empty, so nothing else is recoverable.

Consequences of the loss: D12 and D13 each denote two different decisions depending on the document,
and D13 and D16 are gone entirely. External updates also referred to an "O5" and an "O8" that do
not match plan v2.1's numbering, and to a Gate 3 on 9 January that appears in no surviving document.

## Decision

`docs/open-items.md` is the single authoritative registry for decision IDs, conflicts and actions.
Where any document disagrees with it, the registry wins.

ID resolution: **D12 = hybrid delivery** and the rest of ADR 0001's numbers stand, because an
accepted ADR outranks a plan table. The v2.1 decisions that collided move to **D22** (email
identities) and **D23** (coding assistants). **D13 and D16 are reserved, never reassigned**, so
older references stay readable; they are restored only if the product owner recalls their content.
The legacy O-series is retired in favour of an A-series for actions, which cannot collide with
decision IDs.

Process change: shared documents are written with the modification-time guard, never forced. A
forced write is acceptable only for a file this session created in the same session.

## Consequences

- Plan **v2.3** (now v2.3.1) is the proposed authoritative baseline. It reinstates every decision
  ADR 0001 names and supersedes v2.2, v2.1 and the lost v3.
- Two gaps remain for the product owner to close (action A12): the content of D13 and D16, and
  whether anything else from v3 is missing.
- The January 9 date and the O5 collision are presented as conflicts C3 and C4 rather than
  resolved by guesswork.

## Recovery limitation — confirmed 2 December 2026

The loss is **permanent and unrecoverable by any technical means**, not merely difficult to
reverse. Verified during the Phase-0 readiness audit:

- The repository has **zero commits**: `git log` reports *"your current branch 'main' does not have
  any commits yet"*. There is therefore no history, no reflog entry and no dangling object that
  could hold plan v3 — `implementation-plan.md` has only ever existed as a working-tree file.
- The claude-flow memory store is empty.
- ADR 0001 is the only surviving artefact of v3, and it names D12–D21 but not the contents of D13
  or D16.

**D13 and D16 therefore stay Reserved permanently unless the product owner recalls them.** Their
contents will not be reconstructed, inferred or replaced: a reserved ID that stays readable is
better than a plausible invention. Action **A12** can only capture recollection; it cannot recover
anything.

**The condition that made the loss unrecoverable is now closed.** Action **A13** was executed on
2 December: commit `08bb76c`, 338 files, pushed to `origin/main`. The current plan, the architecture
set and the P0 design now have history and a remote copy, so they are no longer as exposed as plan
v3 was. Risk **R15** is retired.

Both halves of the lesson are therefore in place: the modification-time guard this ADR mandates
prevents a *repeat of the cause*, and the commit history makes the *consequence* survivable. Neither
alone would have been enough — v3 was lost because both were missing at once.

This does not recover v3. Nothing can. The commit preserves what exists from this point forward.
