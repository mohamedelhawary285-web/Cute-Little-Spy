"""The shared authorization pipeline (spec 001 T029/T033/T035/T036).

Every tenant-scoped endpoint passes through these four, in this order:

    current_user   -> who is calling (identity only, from the token)
    active_tenant  -> which tenant, resolved from the DATABASE every request
    require_role   -> may this role perform this operation
    require_scope  -> is this record inside a Field Supervisor's scope

They are separate on purpose. Collapsing role and scope into one helper would
hide the rule that Owner, Admin and Analyst are not scope-limited inside a
function body, where it is invisible at the point of use (FR-037).
"""
