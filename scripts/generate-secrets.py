#!/usr/bin/env python3
"""Generate high-entropy deployment secrets into a private .env file.

The command never prints generated values, never overwrites an existing file,
and creates the output with owner-only permissions where supported.
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import sys
from pathlib import Path

VARIABLE_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")


def parse_variables(raw: str) -> list[str]:
    names = [item.strip() for item in raw.split(",") if item.strip()]
    if not names:
        raise ValueError("Provide at least one environment variable name.")
    invalid = [name for name in names if not VARIABLE_NAME.fullmatch(name)]
    if invalid:
        raise ValueError("Invalid environment variable name(s): " + ", ".join(invalid))
    if len(names) != len(set(names)):
        raise ValueError("Duplicate environment variable names are not allowed.")
    return names


def generate_env_file(names: list[str], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    contents = "".join(f"{name}={secrets.token_urlsafe(32)}\n" for name in names)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(output, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            output.unlink()
        except FileNotFoundError:
            pass
        raise
    try:
        output.chmod(0o600)
    except OSError:
        # Some filesystems do not support POSIX permission bits.
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vars",
        required=True,
        help="Comma-separated environment variable names to generate.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(".env"),
        help="Output path (default: .env). Existing files are never overwritten.",
    )
    args = parser.parse_args()
    try:
        names = parse_variables(args.vars)
        generate_env_file(names, args.output)
    except FileExistsError:
        print(
            f"Refusing to overwrite existing file: {args.output}. "
            "Back it up or choose a new output path.",
            file=sys.stderr,
        )
        return 2
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Generated {len(names)} secret(s) in {args.output}. Values were not printed.")
    print("Keep this file private; do not commit it to version control.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
