#!/usr/bin/env python3
"""Copy city-data results into public/city-data/<city-key>.json for callers.

The repository is public, so Property Portal can read each file at
https://raw.githubusercontent.com/StaticxViper/cjm-dev/city-data-results/public/city-data/<city-key>.json
without any token. The city key matches Property Portal's cityKey():
lower-case city with non-alphanumerics turned into "-", then "-", then the
lower-case state abbreviation.

Run this file, or import main(), to publish. It is a helper, not a Script Manager script.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from scripts.city_data.city_data_scraper import normalize_state  # noqa: E402


PUBLISHED_FIELDS = (
    "city",
    "state",
    "ok",
    "urls",
    "population",
    "income",
    "housing",
    "cost_of_living",
    "education",
    "crime",
    "scraped_at",
    "fallback",
    "fallback_note",
)


def city_key(city: str, state: str) -> str | None:
    c = re.sub(r"[^a-z0-9]+", "-", str(city or "").strip().lower()).strip("-")
    try:
        abbr, _ = normalize_state(state)
    except ValueError:
        return None
    if not c:
        return None
    return f"{c}-{abbr.lower()}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(REPO / "scripts/city_data/city_data_output.json"))
    parser.add_argument("--dest", default=str(REPO / "public/city-data"))
    args = parser.parse_args(argv)

    source = Path(args.input)
    if not source.is_file():
        print(f"No city-data output at {source}")
        return 0
    data = json.loads(source.read_text(encoding="utf-8"))
    scraped_at = data.get("scraped_at") or datetime.now(timezone.utc).isoformat()
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for result in data.get("results") or []:
        if not isinstance(result, dict):
            continue
        key = city_key(result.get("city"), result.get("state"))
        if not key or result.get("ok") is False:
            continue
        record = {field: result[field] for field in PUBLISHED_FIELDS if field in result}
        record.setdefault("scraped_at", scraped_at)
        (dest / f"{key}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        written.append(key)
    index_path = dest / "index.json"
    keys = sorted(p.stem for p in dest.glob("*.json") if p.name != "index.json")
    previous = None
    if index_path.is_file():
        try:
            previous = json.loads(index_path.read_text(encoding="utf-8")).get("cities")
        except (OSError, ValueError):
            previous = None
    if previous != keys:
        index_path.write_text(json.dumps({"cities": keys}, indent=2) + "\n", encoding="utf-8")
    print(f"Published {len(written)} city file(s): {', '.join(written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


