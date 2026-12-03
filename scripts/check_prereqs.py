#!/usr/bin/env python3
"""Verify the scaffold prerequisites of spec 001 (task T002). Exit 1 if any fail.

This is a *check*. It reads the workspace manifests and confirms that what they
declare actually exists; it never creates anything. That distinction is the
whole point of the task: a guard that writes the file it was asked to look for
reports success and tells you nothing.

What it does NOT check: whether the scaffold's contents are correct or complete.
P0.1 and P0.2 own that, and `docs/phase-0-execution-checklist.md` tracks it.
This only answers "can spec 001's tasks be started?".

Usage:
    uv run python scripts/check_prereqs.py          # from the repository root
    uv run python scripts/check_prereqs.py --quiet  # only report failures
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Directories every task in spec 001 writes into. `plan.md` §Project Structure.
REQUIRED_DIRS = [
    "supabase/migrations",
    "supabase/tests",
    "supabase/scripts",
    "supabase/templates",
    "contracts",
    "scripts",
]

REQUIRED_FILES = [
    "pyproject.toml",
    "pnpm-workspace.yaml",
    "supabase/config.toml",
    "supabase/tests/000_setup.sql",
]


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passes: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        if ok:
            self.passes.append(label)
        else:
            self.failures.append(f"{label}{': ' + detail if detail else ''}")
        return ok


def check_dirs_and_files(r: Report) -> None:
    for d in REQUIRED_DIRS:
        r.check((ROOT / d).is_dir(), f"directory {d}/ exists")
    for f in REQUIRED_FILES:
        r.check((ROOT / f).is_file(), f"file {f} exists")


def check_uv_workspace(r: Report) -> None:
    """Every declared uv member must exist and carry its own pyproject.toml.

    uv errors on a member that is missing, so a manifest declaring one that is
    not there breaks `uv sync` for everyone who clones the repository.
    """
    path = ROOT / "pyproject.toml"
    if not path.is_file():
        r.check(False, "root pyproject.toml is readable", "file not found")
        return

    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        r.check(False, "root pyproject.toml parses", str(exc))
        return
    r.check(True, "root pyproject.toml parses")

    tool_uv = data.get("tool", {}).get("uv", {})

    # The exact mistake this guard exists to catch: the key is
    # [tool.uv.workspace] members, and uv silently ignores anything else in
    # [tool.uv] that it does not recognise after reporting a parse warning.
    # `workspace` itself is the legitimate nested table; anything else starting
    # with it (workspace-members, workspace_members) is the misspelling.
    stray = [k for k in tool_uv if k.startswith("workspace") and k != "workspace"]
    r.check(
        not stray,
        "no misspelled workspace key under [tool.uv]",
        f"found {stray} — the key is [tool.uv.workspace] members",
    )

    members = tool_uv.get("workspace", {}).get("members")
    if not r.check(
        bool(members),
        "[tool.uv.workspace] members is declared and non-empty",
    ):
        return

    for m in members:
        member_dir = ROOT / m
        if r.check(member_dir.is_dir(), f"uv member {m}/ exists"):
            r.check(
                (member_dir / "pyproject.toml").is_file(),
                f"uv member {m}/ has a pyproject.toml",
            )

    requires = data.get("project", {}).get("requires-python")
    r.check(
        bool(requires),
        "root declares requires-python",
        "uv would default to the interpreter it happens to find",
    )


def check_pnpm_workspace(r: Report) -> None:
    """pnpm globs its members, so a missing one is tolerated — but say so.

    Reported as a warning rather than a failure: declaring `apps/web` before
    the Next.js application exists is deliberate, and pnpm does not mind.
    """
    path = ROOT / "pnpm-workspace.yaml"
    if not path.is_file():
        r.check(False, "pnpm-workspace.yaml is readable", "file not found")
        return

    declared = [
        line.split("'")[1]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("- '")
    ]
    r.check(bool(declared), "pnpm-workspace.yaml declares at least one package")

    missing = [m for m in declared if not (ROOT / m).is_dir()]
    if missing:
        print(
            "  note: pnpm members declared but not yet created: "
            + ", ".join(missing)
            + "\n        (expected — they are P0.1 scaffold deliverables; "
            "pnpm tolerates them)"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quiet", action="store_true", help="only report failures")
    args = ap.parse_args()

    r = Report()
    check_dirs_and_files(r)
    check_uv_workspace(r)
    check_pnpm_workspace(r)

    if not args.quiet:
        for label in r.passes:
            print(f"  ok   {label}")

    if r.failures:
        print(
            f"\nFAILED: {len(r.failures)} of "
            f"{len(r.failures) + len(r.passes)} prerequisite checks\n",
            file=sys.stderr,
        )
        for f in r.failures:
            print(f"  FAIL {f}", file=sys.stderr)
        print(
            "\nSpec 001 cannot be started until these pass. The scaffold is "
            "P0.1/P0.2 work,\ntracked in docs/phase-0-execution-checklist.md "
            "— fix it there, not by creating\nthe files this script looks for.",
            file=sys.stderr,
        )
        return 1

    print(f"\nAll {len(r.passes)} prerequisite checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
