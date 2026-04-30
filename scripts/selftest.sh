#!/usr/bin/env bash
# Self-test harness: runs the actor locally against live Amazon, then validates
# the named dataset against the done-gate criteria (>=N valid records, >=2 marketplaces).
#
# Usage:
#   ./scripts/selftest.sh                          # default: 10 records, 2 marketplaces, 5 ASINs x US+UK
#   MIN_RECORDS=20 MIN_MARKETPLACES=2 ./scripts/selftest.sh   # override (e.g., second-run accumulation)
#
# Exit 0 iff actor produced >=MIN_RECORDS spanning >=MIN_MARKETPLACES, with all required keys present.
# Machine-checkable Plan 02-04 done-gate.
set -euo pipefail

MIN_RECORDS="${MIN_RECORDS:-10}"
MIN_MARKETPLACES="${MIN_MARKETPLACES:-2}"
DATASET_NAME="${DATASET_NAME:-amazon-bsr-snapshots}"

cd "$(dirname "$0")/.."
ACTOR_ROOT="$(pwd)"
echo "[selftest] actor=$ACTOR_ROOT"
echo "[selftest] dataset=$DATASET_NAME min_records=$MIN_RECORDS min_marketplaces=$MIN_MARKETPLACES"

# Fresh local storage (ONLY if MIN_RECORDS == 10 — preserves accumulation for second-run mode).
if [ "$MIN_RECORDS" = "10" ]; then
  rm -rf storage
  mkdir -p storage/key_value_stores/default
fi

# Build input.json if not present (default 5 ASINs x US+UK = 10 Cartesian targets).
if [ ! -f input.json ]; then
  cat > input.json <<JSON
{
  "asins": ["B08N5WRWNW", "B07FZ8S74R", "B09B8YWXDF", "B07XJ8C8F5", "B082B7RMZY"],
  "marketplaces": ["US", "UK"],
  "datasetName": "$DATASET_NAME",
  "maxSnapshots": 50,
  "cookies": [],
  "proxyConfiguration": {"useApifyProxy": true, "apifyProxyGroups": ["RESIDENTIAL"]}
}
JSON
fi
cp input.json storage/key_value_stores/default/INPUT.json 2>/dev/null || true

# Run the actor module directly. Bypasses apify-cli package auto-detection (matches Phase 1 pattern).
APIFY_LOCAL_STORAGE_DIR=./storage \
APIFY_DEFAULT_KEY_VALUE_STORE_ID=default \
APIFY_DEFAULT_DATASET_ID=default \
APIFY_DEFAULT_REQUEST_QUEUE_ID=default \
APIFY_HEADLESS=1 \
  .venv/bin/python -m src

# Validate the NAMED dataset (not default).
.venv/bin/python scripts/check_dataset.py \
  --min "$MIN_RECORDS" \
  --marketplaces "$MIN_MARKETPLACES" \
  --dataset-dir "storage/datasets/$DATASET_NAME"
