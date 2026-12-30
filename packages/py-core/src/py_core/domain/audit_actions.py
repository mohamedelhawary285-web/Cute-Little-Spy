"""The closed audit-action registry (spec 001 data-model §audit; D44).

`audit.write` validates the action *shape* (`^[a-z][a-z_]*\\.[a-z][a-z_]*$`) in
the database; membership of THIS registry is the second half of that contract
and is enforced at the API/worker layer, where every string reaching
`audit.write` is asserted to be a member (spec 001 T031's pytest).

The set is closed: adding an action is a deliberate edit to this file, reviewed
like any contract change — never a call site inventing its own string.

Membership:
- `invitation.accepted`          — written inline by `app.accept_invitation`
                                   (supabase/migrations/0010).
- `platform_admin.bootstrapped`  — written by the platform bootstrap path
                                   (supabase/scripts/bootstrap_platform_admin.sql
                                   / audit.write_platform).
- `tenant.suspended`, `membership.role_changed`, `invitation.created`,
  `assignment.revoked`          — the members the design names for the API
                                   write paths (docs/design/p0-core-schema.md §8).
- `review.*` (eleven members) — added by spec 005 (contract §8).
  `app.transition_record` writes `review.submitted`, `review.claimed`,
  `review.approved`, `review.rejected`, `review.correction_requested` and
  `review.resubmitted`; `app.edit_approved_record` and the deletion,
  auto-approval and bulk paths write the other five.
- `person.erased`               — written by `app.erase_person` through
                                   `audit.write_platform` (0006, 0050; FR-045a).
- `tenant.auto_approval_changed` — written by `app.set_auto_approval` (0051;
                                   spec 005 FR-011: the enabling is audited as
                                   its own action).
- spec 001 Wave 1 API write paths (FR-039, every change audited in the same
  transaction as the change): `tenant.settings_changed` (PATCH /tenant),
  `membership.removed` and `membership.ownership_transferred` (members),
  `region.created|updated|deleted` (regions), `assignment.granted`
  (assignments; `assignment.revoked` above), and the platform-level
  `session.started` / `session.refused` written by the sign-in route through
  `audit.write_platform` (FR-019).
- `market_data.created|updated|deleted` — added by spec 004 T002 (FR-007); the
  per-table audit trigger writes one row per INSERT/UPDATE/DELETE and the CRUD
  service relies on it, so these three are the registry members its rows carry.
- `invitation.resent|revoked|account_requested|account_created` and
  `invitation.addresses_erased` — added by spec 002 (data-model.md). The first
  four are in the tenant's log; `invitation.addresses_erased` is in the platform
  log only, with a count. No invitation entry ever holds an address or a link
  secret: ids, the role and counts only.
- `audit_log.exported` -- added by spec 002 T111: a download of the audit log,
  with its filter and the number of entries.
"""

from __future__ import annotations

import re

ACTION_PATTERN = re.compile(r"^[a-z][a-z_]*\.[a-z][a-z_]*$")

AUDIT_ACTIONS: frozenset[str] = frozenset(
    {
        "platform_admin.bootstrapped",
        "tenant.suspended",
        "membership.role_changed",
        "invitation.created",
        "invitation.accepted",
        "assignment.revoked",
        # spec 002 -- the life of an invitation
        "invitation.resent",
        "invitation.revoked",
        "invitation.account_requested",
        "invitation.account_created",
        "invitation.addresses_erased",  # platform log only
        "audit_log.exported",
        # spec 001 Wave 1 -- the API write paths (FR-039, FR-019)
        "tenant.settings_changed",
        "membership.removed",
        "membership.ownership_transferred",
        "region.created",
        "region.updated",
        "region.deleted",
        "assignment.granted",
        "session.started",
        "session.refused",
        "person.erased",
        "tenant.auto_approval_changed",
        # spec 004 — the market-data dimensions (FR-007)
        "market_data.created",
        "market_data.updated",
        "market_data.deleted",
        # spec 005 — the review lifecycle (contract §8). app.transition_record
        # writes one of the first six per accepted transition; the remaining
        # five belong to the approved-edit, deletion and auto-approval paths.
        # `review.auto_approved` is the system-attributed variant of
        # `review.approved` and is kept distinct on purpose: a reader of the
        # trail must be able to tell a machine decision from a human one
        # without inspecting actor_type.
        "review.submitted",
        "review.claimed",
        "review.approved",
        "review.rejected",
        "review.correction_requested",
        "review.resubmitted",
        "review.reopened",
        "review.approved_edited",
        "review.deleted_approved",
        "review.auto_approved",
        "review.bulk_approved",
    }
)


def is_audit_action(action: str) -> bool:
    """True when `action` may reach `audit.write`: right shape, and a member."""
    return bool(ACTION_PATTERN.fullmatch(action)) and action in AUDIT_ACTIONS
