"""No ordinal comparison of a membership role, anywhere (spec 001 T035, FR-025).

Postgres orders enum values by declaration, so `role >= 'analyst'` compiles,
reads sensibly, and changes meaning the day a value is inserted into the middle
of `app.member_role` -- silently widening or narrowing every gate that used
it. Every decision names its roles explicitly (`app.has_role(t, array[...])`,
`require_role("owner", "admin")`).

T035 first named a Ruff rule for this. Ruff has no rule for it and cannot see
SQL, which is where most role checks live, so the guard is this scanner instead
(decision recorded in the spec 001 tasks.md note on T035). It reads:

- SQL: every migration, `supabase/scripts/*.sql`, the seed, and the SQL text
  inside Python string constants;
- Python: every source file under `apps/` and `packages/` (AST, not regex);
- TypeScript: `apps/web` source.

and fails on `<`, `>`, `<=`, `>=` or `BETWEEN` with a role on either side, a
cast to `app.member_role` compared ordinally, and `min`/`max`/`greatest`/
`least` applied to a role. Equality and membership (`=`, `<>`, `in`, `= any`)
are explicit and allowed.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
ROLE_VALUES = ("owner", "admin", "analyst", "field_supervisor", "viewer")
_RL = "|".join(ROLE_VALUES)

# An ordering operator that is not part of `<>`, `!=`, `->`, `->>`, `=>`, `<@`/`@>`.
_ORD = r"(?<![<>!=\-@])(?:<=|>=|<(?![>=@])|>(?![=>]))"
_ROLE_REF = (
    r"(?:\b[\w.]*role\b|'(?:%s)'(?:::app\.member_role)?|::app\.member_role\b)" % _RL
)

SQL_PATTERNS = [
    re.compile(_ROLE_REF + r"\s*" + _ORD + r"\s*[\w'.:]+", re.IGNORECASE),
    re.compile(r"[\w'.:]+\s*" + _ORD + r"\s*" + _ROLE_REF, re.IGNORECASE),
    re.compile(r"\b[\w.]*role\b\s+(?:not\s+)?between\b", re.IGNORECASE),
    re.compile(r"\b(?:min|max|greatest|least)\s*\(\s*[^)]*\brole\b", re.IGNORECASE),
]
TS_PATTERN = re.compile(
    r"\b\w*[rR]ole\w*\s*(?:<=|>=|<(?![>=])|>(?!=))\s*['\"](?:%s)['\"]|['\"](?:%s)['\"]\s*(?:<=|>=|<|>)\s*\w*[rR]ole"
    % (_RL, _RL)
)


def _strip_sql(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return "\n".join(line.split("--", 1)[0] for line in sql.splitlines())


def sql_offences(sql: str) -> list[str]:
    body = _strip_sql(sql)
    hits = []
    for pattern in SQL_PATTERNS:
        hits += [m.group(0).strip() for m in pattern.finditer(body)]
    return hits


def _is_role_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and node.value in ROLE_VALUES:
        return True
    name = (
        node.id
        if isinstance(node, ast.Name)
        else node.attr
        if isinstance(node, ast.Attribute)
        else ""
    )
    return "role" in name.lower() and not name.isupper()


def python_offences(source: str) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for op, left, right in zip(node.ops, operands, operands[1:]):
                if isinstance(op, (ast.Lt, ast.Gt, ast.LtE, ast.GtE)) and (
                    _is_role_expr(left) or _is_role_expr(right)
                ):
                    hits.append(f"line {node.lineno}: {ast.unparse(node)}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("min", "max", "sorted")
            and any(_is_role_expr(a) for a in node.args)
        ):
            hits.append(f"line {node.lineno}: {ast.unparse(node)}")
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and re.search(r"\bselect\b|\bwhere\b", node.value, re.IGNORECASE)
        ):
            hits += [f"line {node.lineno} (SQL): {h}" for h in sql_offences(node.value)]
    return hits


def _sql_files() -> list[Path]:
    sb = ROOT / "supabase"
    return (
        sorted((sb / "migrations").glob("*.sql"))
        + sorted((sb / "scripts").glob("*.sql"))
        + [sb / "seed.sql"]
    )


def _py_files() -> list[Path]:
    return [
        p
        for base in ("apps", "packages")
        for p in sorted((ROOT / base).glob("*/src/**/*.py"))
    ]


def _ts_files() -> list[Path]:
    web = ROOT / "apps" / "web"
    return [
        p
        for p in sorted(web.rglob("*.ts*"))
        if p.suffix in (".ts", ".tsx")
        and not {"node_modules", ".next", "__tests__", "e2e"}
        & set(p.relative_to(web).parts)
    ]


# ---------------------------------------------------------------------------
# The scanner catches what it must, and nothing it must not
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "where m.role >= 'analyst'",
        "where role < 'viewer'",
        "where 'admin' <= m.role",
        "where m.role between 'owner' and 'analyst'",
        "select max(m.role) from public.memberships m",
        "select greatest(a.role, b.role)",
        "where v_role::app.member_role > 'admin'::app.member_role",
    ],
)
def test_the_scanner_catches_an_ordinal_role_comparison_in_sql(sql: str) -> None:
    assert sql_offences(sql), sql


@pytest.mark.parametrize(
    "sql",
    [
        "where m.role = 'owner'",
        "where m.role <> 'owner'",
        "where m.role in ('owner','admin')",
        "where m.role = any (array['owner','admin']::app.member_role[])",
        "and app.has_role(t, array['owner']::app.member_role[])",
        "-- never write role >= 'analyst'",
        "select claims->>'role' from x",
        "where m.created_at > now() and m.role = 'viewer'",
    ],
)
def test_the_scanner_allows_explicit_role_checks_in_sql(sql: str) -> None:
    assert not sql_offences(sql), sql


@pytest.mark.parametrize(
    "src",
    [
        "ok = tenant.role >= 'analyst'",
        "ok = 'admin' < role",
        "top = max(member_roles)",
        "q = 'select 1 from m where m.role >= \\'admin\\''",
    ],
)
def test_the_scanner_catches_an_ordinal_role_comparison_in_python(src: str) -> None:
    assert python_offences(src), src


@pytest.mark.parametrize(
    "src",
    [
        "ok = tenant.role in ('owner', 'admin')",
        "ok = role == 'owner'",
        "n = len(ROLES) > 3",
        "ok = count > 0",
    ],
)
def test_the_scanner_allows_explicit_role_checks_in_python(src: str) -> None:
    assert not python_offences(src), src


def test_the_scanner_catches_typescript() -> None:
    assert TS_PATTERN.search("if (membership.role >= 'analyst') {")
    assert not TS_PATTERN.search("if (membership.role === 'analyst') {")


# ---------------------------------------------------------------------------
# The repository
# ---------------------------------------------------------------------------


def test_the_scan_reads_the_repository() -> None:
    """A wrong ROOT would scan nothing and pass."""
    assert len(_sql_files()) > 40
    assert any(p.name == "require_role.py" for p in _py_files())
    assert len(_ts_files()) > 10


def test_no_sql_compares_roles_ordinally() -> None:
    offences = {
        p.name: h
        for p in _sql_files()
        if (h := sql_offences(p.read_text(encoding="utf-8")))
    }
    assert not offences, f"ordinal role comparison (FR-025): {offences}"


def test_no_python_compares_roles_ordinally() -> None:
    offences = {
        str(p.relative_to(ROOT)): h
        for p in _py_files()
        if (h := python_offences(p.read_text(encoding="utf-8")))
    }
    assert not offences, f"ordinal role comparison (FR-025): {offences}"


def test_no_typescript_compares_roles_ordinally() -> None:
    offences = {
        str(p.relative_to(ROOT)): [
            m.group(0) for m in TS_PATTERN.finditer(p.read_text(encoding="utf-8"))
        ]
        for p in _ts_files()
    }
    offences = {k: v for k, v in offences.items() if v}
    assert not offences, f"ordinal role comparison (FR-025): {offences}"
