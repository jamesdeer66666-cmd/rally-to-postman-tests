---
name: "rally-to-postman-tests"
description: "Given Rally story, defect, or test case IDs (US/DE/TC) or a feature ID (F-number), run rally_fetch.py to get briefs and related API repo code, then build a Postman v2.1 collection from a story spec with build_collection.py, checking criteria coverage. Also answers help questions by pointing to the README."
---

# Rally to Postman test drafting

## Demo version note

This repo ships a simplified `rally_fetch.py` that handles one card per run, plus `--scope`, `--out` and `--demo`. The feature workflow (`--all`), milestone briefs (`--milestone`), several IDs in one command, `--keywords`, `--no-deps`, child test cases, discussion comments, dependency lookup and related-code sections are full-version only. If the user asks for one of these and `python rally_fetch.py --help` does not list it, say it is not available in this version and offer the closest option, such as running the single-card command once per card. Do not invent flags or output the script does not produce.

Use this when the user gives Rally FormattedIDs (for example US000001, DE00001, TC0001) or a feature ID (for example F00001) and wants Postman requests to test them.

## Help and documentation

If the user asks for help, how to use this, what the commands are, or where the instructions are, do not start the workflow. Tell them the full guide is at README.md in the tool folder. Then give a short answer to their specific question, using the commands below. Offer to open the README if they want the full version.

Quick commands, run from the tool folder:

- Brief for a card (several IDs in one command: full version only): `python rally_fetch.py <IDs> --scope "<scope>" --out Briefs\<ID>_brief.md`
- Briefs for a feature (full version only): `python rally_fetch.py F<number> --all --out Briefs\F<number>`
- Lint a spec: `python lint_spec.py specs\<ID>.json --brief Briefs\<ID>_brief.md`
- Build the collection: `python build_collection.py specs\<ID>.json --brief Briefs\<ID>_brief.md --out Briefs`

## Location

The tool lives in the folder this skill is installed from. It contains:

- rally_fetch.py: reads Rally cards and writes a brief. Read-only.
- build_collection.py: builds the Postman collection from a spec and checks criteria coverage.
- specs\<ID>.json: one spec per story. Lists requests, the criteria each covers, coverage changes, and assertions.
- templates\*.json: request body templates (for example rate_body.json, import_body.json).
- Briefs\: briefs and their output.
- .env: RALLY_API_KEY and RATING_REPO_PATH.

Run scripts from the tool folder. Write briefs to Briefs\. Write collections to Briefs\ unless the user names another folder. Never write briefs or collections into the tool folder itself.

## Feature (F-number) workflow (full version only)

Use this when the user gives a feature ID such as F00001 and wants briefs for all of its stories and defects.

1. Run `python rally_fetch.py --all F<number> --out Briefs\F<number>`. This writes one `<ID>_brief.md` per story and defect, plus `F<number>_index.md`. Add `--index-only` to write just the index. Add `--scope "<scope>"` if the user gives one.
2. Read the index first and list the cards to the user. Do not create specs for cards the user has not asked about.
3. For each card the user picks, continue with the Steps below, using `Briefs\F<number>\<ID>_brief.md` as the brief path and `specs\<ID>.json` as the spec.
4. Check the "Fetch warnings" section of the index. If it reports a failed fetch, say so before going further.

## Steps

1. Run `python rally_fetch.py <IDs> --scope "<scope>" --out Briefs\<ID>_brief.md`. The brief has the card fields, child test cases with steps, Discussion comments, the original acceptance criteria, a "structured" criteria section (one item per Verify statement, tagged by heading and "in Postman test scope" or "not in Postman test scope"), and a Related code section. Use --keywords to narrow repo matches.
2. Set the scope from the user's request, for example "Rate + Import criteria only". Reference Tool and CS UI criteria are not API tests unless the user says otherwise.
3. Read the brief and the related repo files. Keyword matches are only leads. Open the translation classes and check field names and enums.
4. Read the endpoint docs under docs/api/public for the real paths and enums.
5. If a spec for the story exists, edit it. If not, create specs\<ID>.json with: story, version, collection_name, description, coverage_type (the coverage object type the changes apply to), bodies (names mapped to template files), exempt (criteria not tested through the API, each with a reason), and folders. Each request has: name, covers (criterion IDs such as "AC6"), body, path (starting with /, using {{domain}}-relative paths with {{tenantId}}, {{entityId}}, {{productId}} as needed), optional method, optional coverage (set and unset fields on the coverage_type object), assert, and description.
6. Body templates go in templates\. Take them from a docs snippet and apply only the fixes the API requires. Do not invent values. Required fields come from the rater's knockouts or value lists. Never leave in a sample value that the team reports as rejected.
7. Assertion types: status (code), status_range (min, max), no_error, and knockout (api_type_contains, property, expect present or absent).
8. Run `python build_collection.py specs\<ID>.json --brief Briefs\<ID>_brief.md --out Briefs`. The script writes <ID>_<version>_tests.postman_collection.json and prints a coverage report. Fix any NOT COVERED or problem lines before handing off. Exit code 1 means a problem was found, but the collection is still written.
9. Do not create an environment file. The user selects their own environment in Postman.
10. Mark anything unconfirmed with a TODO in the request description, and list the TODOs in the reply. Do not invent endpoint paths, enum values, or field names. Ask for the research sheet or spec if mappings are missing, since attachments are not downloaded.
11. Tell the user to import the collection in Postman (File > Import), select their environment, and fill in the variables.

## Rules

- Do not write to Rally. This workflow is read-only.
- Do not assume system fields or workflows. Use only what the card, docs, and code show.
- Map each in-scope criterion to at least one request. Keep the collection small.
- "Does not accept X and instead accepts Y" needs two requests.
- Treat Dev Work and Smoke test sections as implementation notes, not criteria.
- Flag cross-team dependencies (for example "in another team's system") so a failing test is not misread as a defect.
- If a known defect covers a failing test, reference the defect ID in the request description, and do not file a new defect.
- If the user's message names a feature or IDs but does not say what to produce, ask whether they want briefs only or collections, and for which IDs, before running anything.
