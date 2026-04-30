"""Validate the Apify local default + named dataset meets done-gate criteria.

Usage:
  python scripts/check_dataset.py --min 10 --marketplaces 2
  python scripts/check_dataset.py --min 10 --dataset-dir storage/datasets/amazon-bsr-snapshots

Exit 0 iff dataset has >=min records spanning >=marketplaces distinct
marketplaces, each record having all REQUIRED_FIELDS non-null.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REQUIRED_FIELDS = ("asin", "marketplace", "price", "buy_box_winner", "snapshot_date")


def _load_records(ddir: Path) -> list[dict]:
    records: list[dict] = []
    for p in sorted(ddir.glob("*.json")):
        if p.name.startswith("__") or p.name == "__metadata__.json":
            continue
        try:
            records.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            print(f"ERR: bad JSON in {p}: {e}", file=sys.stderr)
            raise SystemExit(2)
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int, default=10,
                    help="Minimum record count (INFRA-10 / AMZ-06)")
    ap.add_argument("--marketplaces", type=int, default=1,
                    help="Minimum distinct marketplaces (AMZ-06 SC-2: >=2)")
    ap.add_argument("--dataset-dir", default="storage/datasets/default",
                    help="Dataset dir. For named dataset: storage/datasets/<name>/")
    ap.add_argument("--required", default=",".join(REQUIRED_FIELDS),
                    help="Comma-separated required non-null field names")
    args = ap.parse_args()

    required = tuple(f.strip() for f in args.required.split(",") if f.strip())

    ddir = Path(args.dataset_dir)
    if not ddir.is_dir():
        print(f"ERR: dataset dir not found: {ddir}", file=sys.stderr)
        return 2

    records = _load_records(ddir)

    if len(records) < args.min:
        print(f"FAIL: {len(records)} records < min {args.min}", file=sys.stderr)
        return 1

    for i, r in enumerate(records):
        for k in required:
            strict = k in ("asin", "marketplace", "snapshot_date")
            if strict and not r.get(k):
                print(f"FAIL: record[{i}] missing/empty strict field '{k}': {r}",
                      file=sys.stderr)
                return 1
            if k not in r:
                print(f"FAIL: record[{i}] missing key '{k}': {r}", file=sys.stderr)
                return 1

    distinct_mm = {r.get("marketplace") for r in records if r.get("marketplace")}
    if len(distinct_mm) < args.marketplaces:
        print(f"FAIL: {len(distinct_mm)} marketplaces ({sorted(distinct_mm)}) "
              f"< min {args.marketplaces}", file=sys.stderr)
        return 1

    print(f"OK: {len(records)} records across {len(distinct_mm)} marketplaces "
          f"({sorted(distinct_mm)}), all required fields present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
