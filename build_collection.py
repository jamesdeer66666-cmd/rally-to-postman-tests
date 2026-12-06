#!/usr/bin/env python3
"""Build a Postman v2.1 collection from a story spec and check criteria coverage.

Usage (from the rally-to-postman-tests folder):
    python build_collection.py specs\\US000002.json --brief Briefs\\US000002_brief.md --out <folder>

Stdlib only. Request bodies come from the templates in templates\\, with the spec's
per-request coverage changes applied. The collection uses {{domain}} and the variables
from the spec. No environment file is written; select your environment in Postman.

Coverage: every in-scope criterion in the brief's structured section must be covered by
a request ("covers" in the spec) or listed under "exempt" in the spec. Otherwise the
script reports it and exits 1. The collection is still written so you can review it.
"""
import argparse
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CRITERION_RE = re.compile(r"^- (AC\d+) \[([^\]]*)\]:", re.M)
SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def find_coverage(node, cov_type):
    """First object in the body whose "type" equals cov_type (depth-first)."""
    if isinstance(node, dict):
        if node.get("type") == cov_type:
            return node
        children = list(node.values())
    elif isinstance(node, list):
        children = node
    else:
        return None
    for child in children:
        found = find_coverage(child, cov_type)
        if found is not None:
            return found
    return None


def build_body(spec, request):
    template = os.path.join(HERE, spec["bodies"][request["body"]])
    body = copy.deepcopy(load_json(template))
    change = request.get("coverage")
    if change:
        # A request may override the spec-level coverage_type (for example a second coverage type).
        cov_type = request.get("coverage_type", spec["coverage_type"])
        cov = find_coverage(body, cov_type)
        if cov is None:
            raise SystemExit(f"{request['name']}: {cov_type} not found in template {spec['bodies'][request['body']]}")
        for key in change.get("unset", []):
            cov.pop(key, None)
        cov.update(change.get("set", {}))
    return body


def assertion_check(a):
    """Return (label, lines) for one assertion. Each assertion becomes its own pm.test."""
    kind = a["type"]
    if kind == "status":
        code = int(a["code"])
        return f"status is {code}", [f"pm.response.to.have.status({code});"]
    if kind == "status_range":
        lo, hi = int(a["min"]), int(a["max"])
        return f"status {lo}-{hi}", [f"pm.expect(pm.response.code).to.be.within({lo}, {hi});"]
    if kind == "no_error":
        return "no error in response", [
            "pm.expect(pm.response.json().error, 'Request returned an error').to.be.undefined;"]
    if kind == "knockout":
        present = a["expect"] == "present"
        word = "present" if present else "absent"
        cmp = ".to.be.above(0);" if present else ".to.eql(0);"
        # api_type_contains is optional. When omitted, match on property name only,
        # so an unverified apiTypeName guess cannot make an "absent" check pass vacuously.
        type_filter = ""
        if a.get("api_type_contains"):
            type_filter = f" && (x.apiTypeName || '').includes({json.dumps(a['api_type_contains'])})"
        return f"{a['property']} KNOCKOUT {word}", [
            "const content = pm.response.json().content || {};",
            "const changes = content.validationChanges || [];",
            "const hits = changes.filter(x => x.status === 'KNOCKOUT'"
            + type_filter +
            f" && x.apiPropertyName === {json.dumps(a['property'])});",
            f"pm.expect(hits.length, 'Expected {a['property']} knockout {word}. Response: ' + JSON.stringify(content))" + cmp,
        ]
    raise SystemExit(f"unknown assertion type: {kind}")


def request_tests(request):
    """One pm.test per assertion, named with the criteria the request covers,
    so the Postman runner shows pass/fail per check and per AC."""
    covers = request.get("covers", [])
    ac_tag = "/".join(covers) if covers else "no AC"
    base = request.get("test_name")
    tests = []
    for a in request["assert"]:
        label, lines = assertion_check(a)
        name = f"[{ac_tag}] {base + ' - ' if base else ''}{label}"
        block = [f"pm.test({json.dumps(name)}, function () {{"]
        block += ["    " + line for line in lines] + ["});"]
        tests += block
    return tests


def request_item(spec, request):
    test = request_tests(request)
    path = request["path"]
    return {
        "name": request["name"],
        "request": {
            "method": request.get("method", "POST"),
            "header": [
                {"key": "Content-Type", "value": "application/json"},
                {"key": "Authorization", "value": "Bearer {{token}}"},
            ],
            "body": {"mode": "raw", "raw": json.dumps(build_body(spec, request), indent=2)},
            "url": {"raw": "{{domain}}" + path, "host": ["{{domain}}"],
                    "path": [s for s in path.split("/") if s]},
            "description": request.get("description", ""),
        },
        "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": test}}],
    }


def folder_item(spec, folder):
    return {"name": folder["name"], "description": folder.get("description", ""),
            "item": [request_item(spec, r) for r in folder["requests"]]}


def in_scope(tag):
    return "in Postman test scope" in tag and "not in Postman test scope" not in tag


def check_coverage(spec, brief_path):
    with open(brief_path, encoding="utf-8") as fh:
        criteria = {m.group(1): m.group(2) for m in CRITERION_RE.finditer(fh.read())}
    if not criteria:
        raise SystemExit(f"No structured criteria in {brief_path}. Re-run rally_fetch.py with --scope.")
    covered = {}
    for folder in spec["folders"]:
        for r in folder["requests"]:
            for cid in r.get("covers", []):
                covered.setdefault(cid, []).append(r["name"])
    exempt = spec.get("exempt", {})
    problems = []
    print("Coverage:")
    for cid, tag in criteria.items():
        if cid in covered:
            status = "covered by " + "; ".join(covered[cid])
        elif cid in exempt:
            status = "exempt: " + exempt[cid]
        elif in_scope(tag):
            status = "NOT COVERED"
            problems.append(f"{cid} is in Postman scope but no request covers it")
        else:
            status = "out of Postman scope"
        print(f"  {cid} [{tag}]: {status}")
    for cid in list(covered) + list(exempt):
        if cid not in criteria:
            problems.append(f"{cid} is referenced in the spec but is not in the brief")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", help="Path to a spec JSON, e.g. specs\\US000002.json")
    ap.add_argument("--brief", help="Brief to check coverage against")
    ap.add_argument("--out", default=".", help="Folder to write the collection to")
    args = ap.parse_args()

    spec = load_json(args.spec)
    problems = []
    if args.brief:
        problems = check_coverage(spec, args.brief)
    else:
        print("Note: no --brief given, so coverage was not checked.")

    collection = {
        "info": {"name": spec["collection_name"], "description": spec.get("description", ""), "schema": SCHEMA},
        "variable": [{"key": "token", "value": ""}],
        "item": [folder_item(spec, f) for f in spec["folders"]],
    }
    out = os.path.join(args.out, f"{spec['story']}_{spec['version']}_tests.postman_collection.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(collection, fh, indent=2)
    print(f"Wrote {out}")
    if problems:
        print("Problems:")
        for p in problems:
            print("  " + p)
        sys.exit(1)


if __name__ == "__main__":
    main()
