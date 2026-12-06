# rally-to-postman-tests: how the workflow works

> **About this repo:** `rally_fetch.py` here is a simplified demo that handles a single card and has a `--demo` mode that needs no Rally access. The guide below describes the full workflow, and anything marked *(full version only)* is not implemented in this demo. The specs, templates and briefs in `specs/`, `templates/` and `examples/` are made-up placeholders that show the format.
>
> Try it without Rally:
>
> ```
> python rally_fetch.py --demo --out Briefs/US000002_brief.md
> python lint_spec.py specs/US000002.json --brief examples/US000002_brief.md
> python build_collection.py specs/US000002.json --brief examples/US000002_brief.md --out Briefs
> python build_milestone_collection.py MI0001 --index examples/MI0001_index.md --out Briefs
> ```

This guide explains the Rally-to-Postman workflow: what each script does, how to run it from the command line, and how to use the Claude skill in chat. The skill is named `rally-to-postman-tests`.

## What the tool does

The tool turns Rally user stories, defects, and test cases into a Postman v2.1 collection that tests a REST API. It runs in three stages:

1. **Brief.** `rally_fetch.py` reads the Rally card (read-only) and writes a markdown brief with the acceptance criteria. The full version also adds child test cases, discussion comments, dependencies, and related source code from your API repo.
2. **Spec.** A person or Claude reads the brief and writes a JSON spec in `specs\`. The spec lists each request, which acceptance criteria it covers, and what to assert. This is the judgment step.
3. **Collection.** `build_collection.py` turns the spec into a Postman collection and checks that every in-scope criterion is covered. `lint_spec.py` checks the spec before that.

Nothing in this workflow writes to Rally.

## Folder layout

| Item | Purpose |
|---|---|
| `rally_fetch.py` | Reads Rally cards and writes briefs. Read-only. |
| `build_collection.py` | Builds the Postman collection from a spec and checks coverage. |
| `lint_spec.py` | Checks a spec and its body templates before building. |
| `build_milestone_collection.py` | Merges the specs for a milestone's cards into one collection. |
| `specs\<ID>.json` | One spec per story. |
| `templates\*.json` | Request body templates, such as `rate_body.json` and `import_body.json`. |
| `Briefs\` | Briefs and collections. Feature folders go here too, for example `Briefs\F00001\`. |
| `.env` | Holds `RALLY_API_KEY` and optionally `RALLY_BASE_URL`, plus `RATING_REPO_PATH` *(full version only)*. Keep it private. |

## Setup (one time)

Create a `.env` file in the tool folder with your Rally API key:

```
RALLY_API_KEY=your-key-here
RATING_REPO_PATH=C:\path\to\your-api-repo
```

`RATING_REPO_PATH` is optional and *(full version only)*. If it is set, each brief includes a "Related code" section with matching source files from the API repo checkout. The scripts use only the Python standard library, so there is nothing to install. Run every command from the tool folder.

## Running the scripts

### 1. Make a brief for a card

```
python rally_fetch.py US000002 --scope "Rate + Import criteria only" --out Briefs\US000002_brief.md
```

This demo takes one card per run, so run it once per card. `--scope` is optional and goes at the top of the brief. `--demo` uses a built-in sample card instead of calling Rally. *(Full version only: several card IDs in one command, `--keywords "word1,word2"` for the related-code section, and `--no-deps` to skip the dependency lookup.)*

### 2. Make briefs for a whole feature *(full version only)*

```
python rally_fetch.py F00001 --all --out Briefs\F00001
```

This writes one `<ID>_brief.md` per story and defect in the feature, plus `F00001_index.md`, which is a table of those cards. Add `--index-only` to write only the index, which is useful for picking cards before you spend time on briefs. The script stops at 100 stories and 100 defects. A "Fetch warnings" section at the end of the index reports any failures.

### 2b. Make briefs for a milestone *(full version only)*

```
python rally_fetch.py --milestone MI0001 --out Briefs\MI0001
```

This reads the milestone (read-only) and writes `MI0001_index.md` plus one brief per story, defect, and feature child. Features are expanded to their own stories and defects. Give several milestone IDs to write one index for each. The milestone ID must be MI followed by digits. `--milestone` cannot be combined with `--all` or with card IDs, and it needs `--out`.

### 3. Write or edit the spec

Read the brief, then write `specs\<ID>.json`. Use `specs\US000002.json` as the reference. Each spec needs:

- `story`, `version`, `collection_name`, `description`
- `coverage_type`, the coverage object the changes apply to
- `bodies`, which maps names to files in `templates\`
- `exempt`, the criteria not tested through the API, each with a reason
- `folders`, which hold the requests. Each request has a name, the criteria it `covers` (such as "AC6"), a body, a path, assertions, and a description. An optional `test_name` sets a readable label that prefixes each of the request's test names.

Assertion types are `status`, `status_range`, `no_error`, and `knockout`.

### 4. Lint the spec

```
python lint_spec.py specs\US000002.json --brief Briefs\F00001\US000002_brief.md
```

This checks the spec's structure, that each body template exists and parses, that every criterion ID is real, and that any TODOs are called out. It exits with code 1 if there are errors. Warnings do not fail it.

### 5. Build the collection

```
python build_collection.py specs\US000002.json --brief Briefs\F00001\US000002_brief.md --out Briefs
```

This writes `US000002_v5_tests.postman_collection.json` (the name uses the spec's version) and prints a coverage report. Each criterion shows as covered, exempt, out of scope, or NOT COVERED. Fix any NOT COVERED line before you hand the collection off. Exit code 1 means a problem was found, but the collection is still written.

Each request in the collection gets its own test script. The script runs one `pm.test` per assertion, so a failure points to the exact check that broke. The test names start with the criteria the request covers:

- `[AC6] status is 200`
- `[AC6] someProperty KNOCKOUT present`
- `[AC4] Verify Import does not validate field X... - status 200-299` (when the request has a `test_name`)

Assertion labels by type: `status` gives "status is <code>", `status_range` gives "status <min>-<max>", `no_error` gives "no error in response", and `knockout` gives "<property> KNOCKOUT present" or "<property> KNOCKOUT absent".

Results are per request in the Postman runner, and each check shows pass or fail under its request. Postman does not roll results up by AC, so an AC with several requests shows its checks under each of those requests. Test names are not unique across requests, which is expected. The runner groups them by request.

### 5b. Merge a milestone into one collection (optional)

```
python build_milestone_collection.py MI0001 --index Briefs\MI0001\MI0001_index.md --out Briefs\MI0001
```

This reads the milestone index from step 2b and finds the spec in `specs\` for each story and defect. It copies each spec's folders into one collection named `MI0001_release_tests.postman_collection.json`. Each spec keeps its own bodies and coverage type, so templates are not shared or renamed. Cards without a spec are not invented. The script lists them after the merge, so you can see which cards are missing from the collection. Build the individual spec collections first (step 5) to check coverage. This script does not run the coverage check.

### 6. Use the collection in Postman

Import the file in Postman (File > Import), select your environment, and fill in the variables. The tool does not create an environment file.

To check results, open the collection runner, run it against your environment, and review the pass or fail line for each test. Start with the requests that cover the ACs you changed. Known defects, such as DE00002, are expected to fail until they are fixed. Check the test's description in the request before you file anything new.

## Using the skill in chat

The skill lets Claude run the steps above for you. Attach the `rally-to-postman-tests` folder to the chat first. Then send a message that names the IDs and says what you want. The skill does not start on its own from an empty message.

Some messages that work:

- **Feature briefs:** "Use the rally-to-postman-tests skill to make briefs for F00001." Claude runs the `--all` command, shows you the list of cards, and asks which ones you want collections for.
- **Collection for one story:** "Use the rally-to-postman-tests skill to make a Postman collection for US000002 from its brief in Briefs\F00001. Cover every structured criterion, and list any exempt ones with reasons."
- **Edit a spec:** "Update specs\US000002.json so AC6 has a request for the empty-value case, then lint and build."

Claude reads the brief and related code before writing a spec. It checks the field names and enum values against the code and docs and does not invent them. It runs lint and build, reports the coverage result, and lists any TODOs it could not confirm.

### Things to remember

- The chat needs the folder attached. Without it, Claude cannot read briefs or write specs.
- An empty message gets a question back, not a collection. Say what you want produced and for which IDs.
- Claude will not write to Rally, and it will not file defects. Known defects are referenced by ID in the request description.
- Dependencies from other teams, such as "in another team's system," are flagged in the brief. A failing test against a dependency may not be a defect in your story, so check whether that dependency is deployed to the test environment first.
- Attachments on Rally cards are not downloaded. If a mapping lives in an attachment, paste it into the chat or into the brief.

## Troubleshooting

- **"RALLY_API_KEY is not set":** check that `.env` is in the tool folder and that the key line has no quotes or extra spaces.
- **"F00001 not found":** check the ID and that your API key can see the project.
- **"No structured criteria in the brief":** the brief was created without `--scope`, or the acceptance criteria are empty on the card. Re-run `rally_fetch.py` with `--scope`.
- **NOT COVERED in the coverage report:** a criterion marked in-scope has no request. Add a request that covers it, or move it to `exempt` with a reason.
- **"No specs in specs\ match the N cards":** none of the milestone's cards has a spec file named `specs\<ID>.json`. Write specs for the cards you need first.
- **"--milestone takes MI + digits":** check the milestone ID, for example MI0001.
- **Lint errors about bodies:** a body name in the spec does not match a file in `templates\`, or the template is not valid JSON.
