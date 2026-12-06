#!/usr/bin/env python3
"""Merge the existing specs for a milestone's cards into one Postman collection.

Usage:
    python build_milestone_collection.py MI0001 --index Briefs\\MI0001\\MI0001_index.md --out Briefs\\MI0001

Reads the milestone index (written by rally_fetch.py --milestone) to find every story and
defect in the milestone. For each card that has a spec in specs\\<ID>.json, the spec's folders
are copied into one collection. Each spec keeps its own bodies and coverage type, so
templates are not shared or renamed. Cards with no spec are listed, not invented.

Stdlib only. Writes only into --out.
"""
import argparse
import json
import os
import re
import sys

from build_collection import SCHEMA, folder_item, load_json

HERE = os.path.dirname(os.path.abspath(__file__))
ROW_RE = re.compile(r"^\| \[([A-Z]+\d+)\]", re.M)


def card_ids_from_index(path):
    with open(path, encoding="utf-8") as fh:
        return ROW_RE.findall(fh.read())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("milestone", help="Milestone ID, e.g. MI0001 (used in the file and collection names)")
    ap.add_argument("--index", required=True, help="Milestone index written by rally_fetch.py --milestone")
    ap.add_argument("--out", required=True, help="Folder to write the collection to")
    args = ap.parse_args()

    cards = card_ids_from_index(args.index)
    if not cards:
        sys.exit(f"No story or defect rows found in {args.index}.")

    folders, matched, unmatched = [], [], []
    seen_specs = set()
    for cid in cards:
        spec_path = os.path.join(HERE, "specs", f"{cid}.json")
        if cid in seen_specs:
            continue
        if not os.path.isfile(spec_path):
            unmatched.append(cid)
            continue
        seen_specs.add(cid)
        spec = load_json(spec_path)
        matched.append(cid)
        folders += [folder_item(spec, f) for f in spec["folders"]]

    if not folders:
        sys.exit(f"No specs in specs\\ match the {len(cards)} cards in {args.milestone}.")

    collection = {
        "info": {
            "name": f"{args.milestone} - Release tests",
            "description": (f"Merged from the specs for {len(matched)} card(s) in {args.milestone}. "
                            f"Cards without a spec are not in this collection. Host is {{{{domain}}}}. "
                            "Select your environment in Postman."),
            "schema": SCHEMA,
        },
        "variable": [{"key": "token", "value": ""}],
        "item": folders,
    }
    os.makedirs(args.out, exist_ok=True)
    out = os.path.join(args.out, f"{args.milestone}_release_tests.postman_collection.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(collection, fh, indent=2)
    print(f"Wrote {out}")
    print(f"Specs merged ({len(matched)}): {', '.join(matched)}")
    print(f"Cards with no spec ({len(unmatched)}): {', '.join(unmatched)}")


if __name__ == "__main__":
    main()
