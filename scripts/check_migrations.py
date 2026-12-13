#!/usr/bin/env python3
"""Forward-only migration guard.

`tasks.md` builds the whole shape of Phase 2 on this rule: migrations are
forward-only, so a story phase cannot insert a file between two that already
exist. That is why all fourteen foundation migrations are authored at once, in
the fixed logical order of `data-model.md` section 2.

The rule was being relied on without being enforced -- this script did not
exist, and the first version of the migration set shipped with two ordering
faults that a guard would have caught on the day they were written:
`0005_foundation_audit.sql` referenced `public.tenants`, created in `0006`, and
`0021_market_data_enums_2.sql` defined types used by `0018`-`0020`.

Checks, in order of how much they matter:

  1. No NEW migration sorts before the last migration already on the base
     branch. Renaming or reordering history breaks every database that has
     already applied it, because Supabase records what it ran by filename.
  2. No migration already on the base branch has been modified or deleted. An
     applied migration is immutable; a correction is a new file.
  3. Filenames are well formed and sequence numbers are unique.

Exit status is 0 when clean, 1 when a rule is broken, and 2 when the check
could not be performed (which is not a pass).

    python scripts/check_migrations.py [--base origin/main] [--dir supabase/migrations]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

NAME_RE = re.compile(r"^(\d{4,})_[a-z0-9]+(?:_[a-z0-9]+)*\.sql$")


def run(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, capture_output=True, text=True)
    return proc.returncode, proc.stdout


def ref_exists(base: str) -> bool:
    """True if `base` names a commit this repository can resolve."""
    code, _ = run(["git", "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"])
    return code == 0


def base_files(base: str, mig_dir: str) -> dict[str, str] | None:
    """Migration filename -> blob hash on the base branch, or None if unknown."""
    code, out = run(["git", "ls-tree", "-r", f"{base}:{mig_dir}"])
    if code != 0:
        return None
    files: dict[str, str] = {}
    for line in out.splitlines():
        # <mode> blob <sha>\t<name>
        meta, _, name = line.partition("\t")
        parts = meta.split()
        if len(parts) >= 3 and parts[1] == "blob":
            files[name.strip()] = parts[2]
    return files


def working_files(mig_dir: str) -> dict[str, str]:
    """Migration filename -> blob hash of the file as it is on disk."""
    files: dict[str, str] = {}
    for p in sorted(Path(mig_dir).glob("*.sql")):
        code, out = run(["git", "hash-object", str(p)])
        files[p.name] = out.strip() if code == 0 else ""
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--base",
        default="origin/main",
        help="branch the migrations must stay forward of (default origin/main)",
    )
    ap.add_argument("--dir", default="supabase/migrations")
    args = ap.parse_args()

    mig_path = Path(args.dir)
    if not mig_path.is_dir():
        print(f"error: {args.dir} is not a directory", file=sys.stderr)
        return 2

    problems: list[str] = []
    current = working_files(args.dir)

    # --- 3. shape and uniqueness, which need no base branch -----------------
    seqs: dict[str, list[str]] = {}
    for name in current:
        m = NAME_RE.match(name)
        if not m:
            problems.append(
                f"{name}: name must be <sequence>_<lower_snake_case>.sql, e.g. 0007_foundation_memberships.sql"
            )
            continue
        seqs.setdefault(m.group(1), []).append(name)
    for seq, names in sorted(seqs.items()):
        if len(names) > 1:
            problems.append(
                f"sequence {seq} is used by {len(names)} files: {', '.join(sorted(names))}"
            )

    # --- 1 and 2. the forward-only rules, which need the base branch ---------
    # An unverifiable base ref (not fetched, misspelled) is NOT the same as a
    # verified base that simply has no migrations directory yet. The first means
    # the check could not be performed and must fail loudly (exit 2) -- otherwise
    # a real forward-only violation would sail through as "every migration is new".
    if not ref_exists(args.base):
        print(
            f"error: base ref {args.base!r} cannot be verified (not fetched, or no "
            f"such ref). Refusing to pass by treating every migration as new.",
            file=sys.stderr,
        )
        return 2
    base = base_files(args.base, args.dir)
    if base is None:
        # The base ref exists but has no migrations directory yet -- the normal
        # state for the very first migration commit, so it is reported, not failed.
        print(
            f"note: {args.base}:{args.dir} not found on a verified base -- "
            f"treating every migration as new (first migration commit)"
        )
    else:
        highest_on_base = max(base, default="")

        for name in sorted(set(base) - set(current)):
            problems.append(
                f"{name}: deleted, but it is already on {args.base}. "
                f"An applied migration is immutable; correct it with a NEW file."
            )

        for name in sorted(set(base) & set(current)):
            if current[name] != base[name]:
                problems.append(
                    f"{name}: modified, but it is already on {args.base}. "
                    f"Databases that ran the old contents will never run the new. "
                    f"Correct it with a NEW file."
                )

        for name in sorted(set(current) - set(base)):
            if highest_on_base and name < highest_on_base:
                problems.append(
                    f"{name}: new, but it sorts before {highest_on_base}, which is already on "
                    f"{args.base}. Supabase records what it applied by filename, so a database "
                    f"that is up to date would skip this file forever. Renumber it after "
                    f"{highest_on_base}."
                )

    if problems:
        print(
            f"Migration guard FAILED -- {len(problems)} problem(s):\n", file=sys.stderr
        )
        for p in problems:
            print(f"  * {p}", file=sys.stderr)
        print(file=sys.stderr)
        return 1

    print(
        f"Migration guard OK -- {len(current)} migration(s) in {args.dir}, forward-only against {args.base}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
