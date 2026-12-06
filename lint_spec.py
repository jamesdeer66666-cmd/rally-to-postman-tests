#!/usr/bin/env python3
"""Lint a story spec and its body templates before building a collection.

Usage (from the rally-to-postman-tests folder):
    python lint_spec.py specs\\US000002.json [--brief Briefs\\US000002_brief.md]

Checks:
  - Spec: required top-level keys, folders and requests are well formed, request names are unique.
  - Bodies: each entry in "bodies" points to a file that exists and parses as JSON.
  - Requests: "body" names a defined body, "path" starts with "/" and has no host,
    "assert" is a non-empty list, each assertion has the keys its type needs,
    and any "coverage" set/unset targets a coverage object that exists in the body template.
  - Covers: every "covers" ID is well formed (AC<n>) and, with --brief, exists in the brief.
    Every "exempt" key exists in the brief and has a reason.
  - Required fields: if the spec has an optional "required" map
    (coverage type -> list of field names on that coverage object), each listed field must be
    present in every body template containing that coverage type. The lint does not invent this list.
  - Warnings: TODO text left in descriptions, requests with no covers, unused bodies.

Exit code 0 when there are no errors (warnings do not fail). Exit code 1 otherwise.
Stdlib only. Reuses helpers from build_collection.py in the same folder.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build_collection import CRITERION_RE, find_coverage, load_json  # noqa: E402

COVER_ID_RE = re.compile(r"^AC\d+$")
ASSERT_KEYS = {
    "status": ["code"],
    "status_range": ["min", "max"],
    "no_error": [],
    "knockout": ["property", "expect"],
}
TODO_RE = re.compile(r"\bTODO\b", re.I)


class Lint:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def lint_bodies(spec, lint):
    bodies = {}
    for name, rel in spec.get("bodies", {}).items():
        path = os.path.join(HERE, rel)
        if not os.path.isfile(path):
            lint.error(f"body '{name}': template not found: {rel}")
            continue
        try:
            bodies[name] = load_json(path)
        except ValueError as exc:
            lint.error(f"body '{name}': {rel} is not valid JSON ({exc})")
    return bodies


def lint_required(spec, bodies, lint):
    """spec["required"] maps coverage type -> field names that must be in the template's
    coverage object. Each coverage type is checked in every body template that contains it."""
    required = spec.get("required", {})
    for cov_type, fields in required.items():
        found_any = False
        for body_name, body in bodies.items():
            cov = find_coverage(body, cov_type)
            if cov is None:
                continue
            found_any = True
            for field in fields:
                if field not in cov:
                    lint.error(f"required: field '{field}' missing from {cov_type} in body '{body_name}'")
        if not found_any:
            lint.error(f"required: {cov_type} not found in any body template")


def lint_requests(spec, bodies, brief_ids, lint):
    seen_names = set()
    used_bodies = set()
    for folder in spec.get("folders", []):
        if not folder.get("name"):
            lint.error("folder without a name")
        for r in folder.get("requests", []):
            name = r.get("name")
            label = name or "<unnamed request>"
            if not name:
                lint.error(f"{folder.get('name')}: request without a name")
            elif name in seen_names:
                lint.error(f"duplicate request name: {name}")
            seen_names.add(name)

            body_name = r.get("body")
            used_bodies.add(body_name)
            if body_name not in spec.get("bodies", {}):
                lint.error(f"{label}: body '{body_name}' is not defined in bodies")

            path = r.get("path", "")
            if not path.startswith("/"):
                lint.error(f"{label}: path must start with '/': {path!r}")
            if re.match(r"^https?://", path):
                lint.error(f"{label}: path must not include a host; use {{{{domain}}}} via the builder")

            covers = r.get("covers", [])
            if not covers:
                lint.warn(f"{label}: no covers listed")
            for cid in covers:
                if not COVER_ID_RE.match(cid):
                    lint.error(f"{label}: covers entry '{cid}' is not in the form AC<n>")
                elif brief_ids is not None and cid not in brief_ids:
                    lint.error(f"{label}: covers {cid}, which is not in the brief")

            asserts = r.get("assert")
            if not isinstance(asserts, list) or not asserts:
                lint.error(f"{label}: assert must be a non-empty list")
                asserts = []
            for a in asserts:
                kind = a.get("type")
                if kind not in ASSERT_KEYS:
                    lint.error(f"{label}: unknown assertion type '{kind}'")
                    continue
                for key in ASSERT_KEYS[kind]:
                    if key not in a:
                        lint.error(f"{label}: assertion '{kind}' is missing '{key}'")
                if kind == "knockout" and a.get("expect") not in ("present", "absent"):
                    lint.error(f"{label}: knockout expect must be 'present' or 'absent', got {a.get('expect')!r}")

            cov_change = r.get("coverage")
            if cov_change:
                unknown = set(cov_change) - {"set", "unset"}
                if unknown:
                    lint.error(f"{label}: coverage has unknown keys {sorted(unknown)}")
                cov_type = r.get("coverage_type", spec.get("coverage_type"))
                if body_name in bodies:
                    if find_coverage(bodies[body_name], cov_type) is None:
                        lint.error(f"{label}: {cov_type} not found in body '{body_name}'")
            for field in ("description", "test_name"):
                text = r.get(field, "")
                if TODO_RE.search(text):
                    lint.warn(f"{label}: TODO left in {field}")
    for body_name in spec.get("bodies", {}):
        if body_name not in used_bodies:
            lint.warn(f"body '{body_name}' is defined but no request uses it")


def lint_exempt(spec, brief_ids, lint):
    for cid, reason in spec.get("exempt", {}).items():
        if not COVER_ID_RE.match(cid):
            lint.error(f"exempt key '{cid}' is not in the form AC<n>")
        if not str(reason).strip():
            lint.error(f"exempt {cid}: reason is empty")
        if brief_ids is not None and cid not in brief_ids:
            lint.error(f"exempt {cid}: not in the brief")


def lint_top(spec, lint):
    for key in ("story", "version", "collection_name", "coverage_type", "bodies", "folders"):
        if key not in spec:
            lint.error(f"spec is missing top-level key '{key}'")
    if "folders" in spec and not isinstance(spec["folders"], list):
        lint.error("folders must be a list")


def read_brief_ids(path):
    with open(path, encoding="utf-8") as fh:
        return {m.group(1) for m in CRITERION_RE.finditer(fh.read())}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", help="Path to a spec JSON, e.g. specs\\US000002.json")
    ap.add_argument("--brief", help="Brief to check covers and exempt IDs against")
    args = ap.parse_args()

    lint = Lint()
    try:
        spec = load_json(args.spec)
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot read spec: {exc}")
        sys.exit(1)

    brief_ids = None
    if args.brief:
        brief_ids = read_brief_ids(args.brief)
        if not brief_ids:
            lint.error(f"no structured criteria in {args.brief}; re-run rally_fetch.py with --scope")
            brief_ids = None

    lint_top(spec, lint)
    bodies = lint_bodies(spec, lint)
    lint_required(spec, bodies, lint)
    lint_requests(spec, bodies, brief_ids, lint)
    lint_exempt(spec, brief_ids, lint)

    if not args.brief:
        lint.warn("no --brief given, so covers and exempt IDs were not checked against criteria")

    for w in lint.warnings:
        print(f"WARN  {w}")
    for e in lint.errors:
        print(f"ERROR {e}")
    print(f"Lint: {len(lint.errors)} error(s), {len(lint.warnings)} warning(s)")
    sys.exit(1 if lint.errors else 0)


if __name__ == "__main__":
    main()
