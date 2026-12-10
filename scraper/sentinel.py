#!/usr/bin/env python3
"""Protect curated tags and alternatives across automated metadata enrichment."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

PROTECTED_FIELDS = ("tags", "alternatives")
SNAPSHOT_VERSION = 1


def load_catalog(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        catalog = json.load(handle)
    if not isinstance(catalog, list):
        raise ValueError(f"Expected catalog JSON array at {path}")
    seen: set[str] = set()
    for index, record in enumerate(catalog):
        if not isinstance(record, dict):
            raise ValueError(f"Expected object at catalog index {index}")
        slug = record.get("slug")
        if not isinstance(slug, str) or not slug.strip():
            raise ValueError(f"Missing non-empty slug at catalog index {index}")
        if slug in seen:
            raise ValueError(f"Duplicate catalog slug: {slug}")
        seen.add(slug)
    return catalog


def write_json_atomically(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def create_snapshot(catalog_path: Path, snapshot_path: Path) -> int:
    catalog = load_catalog(catalog_path)
    protected: dict[str, dict[str, Any]] = {}
    for record in catalog:
        values = {
            field: record[field]
            for field in PROTECTED_FIELDS
            if field in record and record[field]
        }
        if values:
            protected[record["slug"]] = values
    payload = {"schema_version": SNAPSHOT_VERSION, "records": protected}
    write_json_atomically(snapshot_path, payload)
    return len(protected)


def restore_snapshot(catalog_path: Path, snapshot_path: Path) -> list[str]:
    catalog = load_catalog(catalog_path)
    with snapshot_path.open("r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != SNAPSHOT_VERSION:
        raise ValueError("Unsupported or malformed Sentinel snapshot")
    records = snapshot.get("records")
    if not isinstance(records, dict):
        raise ValueError("Sentinel snapshot 'records' must be an object")

    catalog_slugs = {record["slug"] for record in catalog}
    snapshot_slugs: set[str] = set()
    for slug, values in records.items():
        if not isinstance(slug, str) or not slug.strip():
            raise ValueError("Sentinel snapshot contains an invalid slug")
        if not isinstance(values, dict) or not values:
            raise ValueError(f"Malformed snapshot entry for {slug}")
        unknown_fields = set(values) - set(PROTECTED_FIELDS)
        if unknown_fields:
            raise ValueError(f"Snapshot entry for {slug} contains unsupported fields")
        for field, value in values.items():
            if (
                not isinstance(value, list)
                or not value
                or any(not isinstance(item, str) or not item.strip() for item in value)
            ):
                raise ValueError(
                    f"Snapshot field {field} for {slug} must be a non-empty list of non-empty strings"
                )
        snapshot_slugs.add(slug)

    missing_slugs = sorted(snapshot_slugs - catalog_slugs)
    if missing_slugs:
        raise ValueError(
            "Catalog is missing snapshotted records: " + ", ".join(missing_slugs)
        )

    restored: list[str] = []
    for record in catalog:
        original = records.get(record["slug"])
        if original is None:
            continue
        if not isinstance(original, dict):
            raise ValueError(f"Malformed snapshot entry for {record['slug']}")
        for field in PROTECTED_FIELDS:
            prior_value = original.get(field)
            if prior_value:
                current_value = record.get(field)
                if current_value != prior_value:
                    record[field] = prior_value
                    restored.append(f"{record['slug']}: {field}")

    if restored:
        write_json_atomically(catalog_path, catalog)
    return restored


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("snapshot", "restore"))
    parser.add_argument("--data", type=Path, default=Path("data/tools.json"))
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "snapshot":
        count = create_snapshot(args.data, args.snapshot)
        print(f"Sentinel snapshot created for {count} records: {args.snapshot}")
        return 0

    restored = restore_snapshot(args.data, args.snapshot)
    if restored:
        print(f"Sentinel restored {len(restored)} curated fields:")
        for item in restored:
            print(f" - {item}")
    else:
        print("Sentinel check passed: no curated tags or alternatives were lost.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
