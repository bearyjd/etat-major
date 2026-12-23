# Acceptance test evidence (JUnit XML)

Show, for each acceptance item of a feature, which recorded tests named it, their result and the
revision they ran at. État-major reads one JUnit XML file that you supply. It runs no test.

```sh
etat-major progress --workspace workspace --repo checkout --prs prs.json --releases releases.json --junit junit.xml
etat-major serve --workspace workspace --project netlens --repo checkout --junit junit.xml
etat-major export planning --json --workspace workspace --project netlens --repo checkout --junit junit.xml
```

A pass is recorded test evidence. It is not human acceptance: task, feature and checkpoint states,
`accepted` and exit codes stay the same with or without the file. Nothing is stored in a record.

## Naming an item

A test names an item with one JUnit property inside its `testcase`:

| Property | Value |
| --- | --- |
| `etat-major.acceptance` | `feature:<project>/<feature id>#<item id>`, for example `feature:netlens/0031#a1` |

Everything after the first `#` is the item id, compared exactly. Repeat the property to name
several items. A property on a `testsuite` names no test and does not count.

```xml
<testsuite name="pytest">
  <properties><property name="etat-major.revision" value="<full commit SHA>"/></properties>
  <testcase classname="test_scan" name="test_latency_updates">
    <properties><property name="etat-major.acceptance" value="feature:netlens/0031#a1"/></properties>
  </testcase>
</testsuite>
```

With pytest, call `record_property("etat-major.acceptance", "feature:netlens/0031#a1")` in the test
and set `junit_family=xunit1` to avoid a warning. Other test runners need a way to write
`testcase` properties.

## Revision

The revision is a full commit SHA. It comes from `--junit-revision`, or from the property
`etat-major.revision` on a `testsuites`, `testsuite` or `testcase` element, where it covers the
tests inside. It is never guessed from a file date, a timestamp or `HEAD`. If two different
revisions apply to one test that names an item, the file is refused.

The current revision is the `HEAD` of `--repo`. Uncommitted changes are not visible to this check,
so record the file from a clean checkout. `serve` applies `--junit-revision` only to the file bytes
it read at startup. After **Update Planning** reads a replaced file, only its own property counts.

## What is shown

| Item state | Meaning |
| --- | --- |
| `passed` | A test that names the item passed at the current revision, and none did worse. |
| `failed` | At least one such test failed or had an error at the current revision. |
| `skipped` | None failed, and at least one was skipped at the current revision. |
| `other-revision` | Results exist only for a different revision. |
| `unknown-revision` | No result is current, and at least one cannot be compared: the file states no revision, or `HEAD` is unknown. |
| `unnamed` | No recorded test names the item. |
| `unverified` | The records repeat the feature or item id, or a test has a result attribute that État-major does not know. |

Each test keeps its own `result`, `revision` and `comparison` (`current`, `other` or `unknown`).
Results come from the `failure`, `error` and `skipped` elements, and from the `status` and `result`
attributes that some tools write. A flaky test that its runner finally reports as passed is a pass.

A name that matches no item is listed with a `reason`: `malformed`, `unknown-feature`,
`unknown-item`, `repeated-item` or `not-on-a-test`. Planning only counts names of items in other
projects (`other_projects`). `progress` covers every project in the workspace.

## Output

The optional key `acceptance_tests` appears in the [Planning export](schemas/planning.schema.json),
`/project.json` and the data of [`progress --format json`](schemas/progress.schema.json), only when
a readable file is supplied. Planning also lists the source `Acceptance tests (JUnit XML)`. Text is
redacted and escaped as elsewhere. Feature and item ids match `roadmap.feature_details`.

At most 100 features, 20 items per feature, 20 tests per item and 100 unmatched names are shown,
within 256 KiB. Failures are listed first, and the state uses every test, also those not shown.
Over the size limit, names that match no item are cut first, then the tests listed per item. If
that is not enough, items are left out: those that no test names first, failed ones last.
`complete` is false and `omitted` counts what was left out. `milestone closeout` does not apply the
size limit, so an item it calls `delivered` always names up to 20 of its tests.

## Refused files

`progress` exits 2 with the file and field. Planning marks the source `invalid` and lists the issue.

- A document type declaration or any entity declaration.
- Malformed XML, text that is not UTF-8, or a root other than `testsuites` or `testsuite`.
- More than 8 MiB, 32 levels, 50,000 tests or 50,000 item names.
- A symlink in any part of the path, or anything but a regular file.
- A short or invalid revision, a misplaced property of this contract, or another property name
  that starts with `etat-major.`.
