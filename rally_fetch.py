#!/usr/bin/env python3
"""Simplified demo of the brief step: fetch one Rally card and write a markdown brief.

This is a trimmed-down example, not the full tool. It handles a single card and writes
the "structured criteria" section that build_collection.py and lint_spec.py read.
It does not implement --all, --milestone, --keywords, dependency lookup or related code.

Usage:
    python rally_fetch.py --demo --out examples/US000002_brief.md
    python rally_fetch.py US000002 --scope "Rate + Import criteria only" --out Briefs/US000002_brief.md

Set RALLY_API_KEY in a .env file next to this script. Read-only: only GET requests.
"""
import argparse
import html
import json
import os
import re
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BASE = "https://rally1.rallydev.com/slm/webservice/v2.0"
# Heading label -> is it in Postman test scope?
HEADINGS = {"Rate": True, "Import": True, "UI": False}

DEMO_CARD = {
    "FormattedID": "US000002",
    "Name": "Example coverage validation",
    "AcceptanceCriteria": (
        "<div>Rate: Verify a valid deductible is accepted.</div>"
        "<div>Rate: Verify a missing deductible is flagged.</div>"
        "<div>Import: Verify Import accepts a long waiting period.</div>"
        "<div>UI: Verify the deductible field shows a tooltip.</div>"
    ),
}


def load_dotenv(path):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def fetch_card(formatted_id):
    key = os.environ.get("RALLY_API_KEY")
    if not key:
        raise SystemExit("RALLY_API_KEY is not set. Put it in .env next to this script.")
    base = os.environ.get("RALLY_BASE_URL", DEFAULT_BASE)
    kind = "defect" if formatted_id.upper().startswith("DE") else "hierarchicalrequirement"
    query = urllib.parse.urlencode({"query": f"(FormattedID = {formatted_id})",
                                    "fetch": "FormattedID,Name,AcceptanceCriteria"})
    req = urllib.request.Request(f"{base}/{kind}?{query}", headers={"ZSESSIONID": key})
    with urllib.request.urlopen(req, timeout=30) as resp:
        results = json.load(resp)["QueryResult"]["Results"]
    if not results:
        raise SystemExit(f"{formatted_id} not found")
    return results[0]


def criteria_lines(card):
    text = re.sub(r"</(div|p|li|br)>|<br ?/?>", "\n", card.get("AcceptanceCriteria") or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return [l.strip() for l in text.splitlines() if l.strip()]


def build_brief(card, scope):
    lines = criteria_lines(card)
    out = [f"# {card['FormattedID']}: {card['Name']}", ""]
    if scope:
        out += [f"Scope: {scope}", ""]
    out += ["## Acceptance criteria (structured)", ""]
    n = 0
    for line in lines:
        m = re.match(r"^(\w+):\s*(.*)$", line)
        heading, body = (m.group(1), m.group(2)) if m and m.group(1) in HEADINGS else ("Rate", line)
        if "verify" not in body.lower():
            continue
        n += 1
        tag = f"{heading} - " + ("in" if HEADINGS.get(heading, True) else "not in") + " Postman test scope"
        out.append(f"- AC{n} [{tag}]: {body}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", nargs="?", help="Card ID, e.g. US000002")
    ap.add_argument("--scope", default="", help="Scope line for the top of the brief")
    ap.add_argument("--out", required=True, help="Brief file to write")
    ap.add_argument("--demo", action="store_true", help="Use a built-in sample card, no Rally access needed")
    args = ap.parse_args()
    load_dotenv(os.path.join(HERE, ".env"))
    if not args.demo and not args.card:
        ap.error("give a card ID or use --demo")
    card = DEMO_CARD if args.demo else fetch_card(args.card)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(build_brief(card, args.scope or ("Rate + Import criteria only" if args.demo else "")))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
