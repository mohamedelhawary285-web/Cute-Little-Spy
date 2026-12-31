"""Every action string that reaches `audit.write` is a registry member (spec
001 T031, D44), and the role model mirrors the database (T031).

`audit.write` checks only the action's SHAPE in the database; membership of the
closed registry (`py_core.domain.audit_actions`) is the other half of the
contract. This scan reads the source, so a new writer that invents its own
string fails here before it reaches a reviewer.

What the scan reads: every migration, `supabase/scripts/*.sql` and the seed —
the SQL that runs in production — and every Python source file under `apps/`
and `packages/` whose string constants embed a call to `audit.write`. It does
not read `supabase/tests/`, whose fixtures write arbitrary well-shaped actions
on purpose.

How a literal is recognised as an action: a quoted `domain.verb` string, with
three principled exclusions — SQL comments (prose quoting a forged example is
not a writer), a schema-qualified name (`public.x`, `app.y`, ...), and the GUC
names passed to `current_setting` / `set_config`. A file name (`x.sql`) is
excluded by its extension.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from py_core.domain.audit_actions import AUDIT_ACTIONS, is_audit_action
from py_core.domain.roles import MATRIX, MemberRole, roles_allowed

ROOT = Path(__file__).resolve().parents[4]
SQL_SOURCES = (
    sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
    + sorted((ROOT / "supabase" / "scripts").glob("*.sql"))
    + [ROOT / "supabase" / "seed.sql"]
)
PY_SOURCES = [
    p
    for base in ("apps", "packages")
    for p in sorted((ROOT / base).glob("*/src/**/*.py"))
]

SCHEMAS = {
    "public",
    "app",
    "audit",
    "auth",
    "tests",
    "extensions",
    "storage",
    "pg_catalog",
    "information_schema",
    "net",
    "vault",
    "graphql",
    "realtime",
    "cron",
    "pgsodium",
    "supabase_functions",
}
FILE_EXTENSIONS = {"sql", "py", "json", "md", "csv", "txt"}
LITERAL = re.compile(r"(?<![a-z_])'([a-z][a-z_]*\.[a-z][a-z_]*)'")
GUC_CALL = re.compile(r"(current_setting|set_config)\s*\(\s*$", re.IGNORECASE)


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    # `--` to end of line, but not inside a string literal on that line.
    out = []
    for line in sql.splitlines():
        in_str = False
        for i, ch in enumerate(line):
            if ch == "'":
                in_str = not in_str
            elif ch == "-" and not in_str and line[i : i + 2] == "--":
                line = line[:i]
                break
        out.append(line)
    return "\n".join(out)


def _actions_in_sql(sql: str) -> set[str]:
    sql = _strip_sql_comments(sql)
    found = set()
    for m in LITERAL.finditer(sql):
        head, _, tail = m.group(1).partition(".")
        if head in SCHEMAS or tail in FILE_EXTENSIONS:
            continue
        if GUC_CALL.search(sql[max(0, m.start() - 40) : m.start()]):
            continue
        found.add(m.group(1))
    return found


def _sql_actions() -> dict[str, set[str]]:
    by_action: dict[str, set[str]] = {}
    for path in SQL_SOURCES:
        for action in _actions_in_sql(path.read_text(encoding="utf-8")):
            by_action.setdefault(action, set()).add(path.name)
    return by_action


def _python_actions() -> dict[str, set[str]]:
    by_action: dict[str, set[str]] = {}
    for path in PY_SOURCES:
        if "audit_actions.py" in path.name:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "audit.write" in node.value:
                    for action in _actions_in_sql(node.value):
                        by_action.setdefault(action, set()).add(path.name)
    return by_action


def test_the_scan_is_not_vacuous() -> None:
    """A broken regex would find nothing and pass; these writers exist today."""
    found = _sql_actions()
    for known in (
        "invitation.accepted",
        "person.erased",
        "review.approved",
        "review.auto_approved",
        "assignment.revoked",
        "tenant.auto_approval_changed",
        "platform_admin.bootstrapped",
    ):
        assert known in found, f"the scan no longer sees {known!r}"


def test_the_exclusions_hold() -> None:
    sql = """
      -- audit.write(t, 'forged.action', ...) is prose, not a writer
      select current_setting('bootstrap.user_id', true);
      select set_config('bootstrap.api_user_password', '', false);
      select jsonb_build_object('path', 'bootstrap_platform_admin.sql');
      select 'public.tenants'::regclass;
      perform audit.write(t, 'tenant.renamed', 'tenant', id);
    """
    assert _actions_in_sql(sql) == {"tenant.renamed"}


def test_every_sql_action_is_a_registry_member() -> None:
    unregistered = {
        a: sorted(f) for a, f in _sql_actions().items() if not is_audit_action(a)
    }
    assert not unregistered, (
        "these actions reach audit.write but are not in "
        f"py_core.domain.audit_actions.AUDIT_ACTIONS: {unregistered}"
    )


def test_every_python_action_is_a_registry_member() -> None:
    unregistered = {
        a: sorted(f) for a, f in _python_actions().items() if not is_audit_action(a)
    }
    assert (
        not unregistered
    ), f"unregistered actions in Python SQL strings: {unregistered}"


def test_every_registry_member_is_well_shaped() -> None:
    assert all(is_audit_action(a) for a in AUDIT_ACTIONS)


def test_the_invitation_actions_are_exactly_the_specified_ones() -> None:
    """Spec 001 names the first two; spec 002 data-model adds the other five."""
    assert {a for a in AUDIT_ACTIONS if a.startswith("invitation.")} == {
        "invitation.created",
        "invitation.accepted",
        "invitation.resent",
        "invitation.revoked",
        "invitation.account_requested",
        "invitation.account_created",
        "invitation.addresses_erased",
    }


# ---------------------------------------------------------------------------
# roles.py mirrors the database and the contract
# ---------------------------------------------------------------------------


def _declared_member_roles() -> list[str]:
    for path in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
        m = re.search(
            r"create\s+type\s+app\.member_role\s+as\s+enum\s*\(([^)]*)\)",
            path.read_text(encoding="utf-8"),
            re.IGNORECASE,
        )
        if m:
            return re.findall(r"'([a-z_]+)'", m.group(1))
    raise AssertionError("app.member_role is declared in no migration")


def test_member_roles_mirror_the_database_enum() -> None:
    added = []
    for path in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
        added += re.findall(
            r"alter\s+type\s+app\.member_role\s+add\s+value\s+(?:if\s+not\s+exists\s+)?'([a-z_]+)'",
            path.read_text(encoding="utf-8"),
            re.IGNORECASE,
        )
    assert [r.value for r in MemberRole] == _declared_member_roles() + added


def test_the_matrix_covers_every_role_in_every_area() -> None:
    assert set(MATRIX) == {
        "me",
        "tenant_settings",
        "members",
        "regions",
        "assignments",
        "audit_log",
        "security_events",
    }
    for area, row in MATRIX.items():
        assert set(row) == set(MemberRole), f"{area} does not name every role"


def test_the_matrix_cells_of_contract_section_3() -> None:
    own, adm, ana, fs, vw = (
        MemberRole.OWNER,
        MemberRole.ADMIN,
        MemberRole.ANALYST,
        MemberRole.FIELD_SUPERVISOR,
        MemberRole.VIEWER,
    )
    assert roles_allowed("tenant_settings", "U") == {own, adm}
    assert roles_allowed("tenant_settings", "R") == {own, adm, ana, vw}
    assert roles_allowed("members", "transfer") == {own}
    assert roles_allowed("members", "C") == {own, adm}
    assert roles_allowed("regions", "R") == {own, adm, ana}
    assert roles_allowed("assignments", "own") == {fs}
    assert roles_allowed("audit_log", "R") == {own, adm}
    assert roles_allowed("security_events", "R") == frozenset()
    assert roles_allowed("me", "own") == set(MemberRole)
