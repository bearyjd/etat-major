# Research and decision proposals

Three commands prepare the human steps of the research loop as a patch. Each prints a patch to
stdout and writes nothing, makes no network or model call, and holds no credential. A person
reads the patch, applies it from the workspace's Git root and then runs
`etat-major workspace validate --workspace D`. Patch text follows
[How patches show text](planning-roadmap.md#how-patches-show-text).

## The boundary

Tooling writes only `proposed`, `unreviewed` or `draft` values (see
[TRACEABILITY.md](../TRACEABILITY.md)). So:

- No patch here contains `status: reviewed`, `status: approved`, `decided_by` or `decided_on`.
  A person adds those lines where they apply the patch, which is the act of reviewing or
  deciding.
- A patch can carry a person's explicit inputs (reviewer name, review date, evidence class,
  a source date they found, the text of a decision). It never invents them and fills no default.
- A patch cannot make a finding sourced. It never adds or changes a source URL.

## `research import FILE --workspace D --preview [--id NNNN]`

Same answer file, parsing, limits and stamping as `research import`
(see [research-answer-format.md](research-answer-format.md)). It prints the patch that creates
`research/NNNN-chatgpt-research.md`. The added lines equal, byte for byte, the file a real
import writes. Without `--id` the preview takes the next free ID: the highest numeric ID prefix
in `research/` plus one, as four digits (`0001` when there is none). An existing `--id` is
refused. The workspace need not contain a `research/` directory, and none is created. Without
`--preview`, `--id` is still required.

## `research import FILE --workspace D --requests [--id NNNN]`

Reads feature requests and prints the patch that creates `research/NNNN-feature-requests.md`.
It always prints and never writes, so `--preview` changes nothing. `--id` and the next free ID
work as above. No network call is made: you paste the list or export the file yourself.

The format follows the file suffix:

| Suffix | Shape |
|---|---|
| `.csv` | A header row, then one request per row |
| `.json` | An array of objects, for example `gh issue list --json title,url,createdAt` run by you |
| any other | A pasted list, one request per line: `text \| source \| date`, the last two optional; a bullet or number is dropped |

CSV columns and JSON keys are matched without case. The text is the first non-empty of `title`,
`request`, `summary`, `text`; the URL of `url`, `link`; a plain source name of `source` (a
`source` that is an HTTP(S) URL counts as the URL); the date of `date`, `created_at`,
`createdat`, `created`. Every other column or key is ignored, so author fields are not imported.
A date is `YYYY-MM-DD`, or a timestamp starting with one.

The record is `status: unreviewed`, `provenance: human`. Each request is a finding with
`evidence: unverified` and a `request` key holding `origin` (a source that is not a URL),
`requested_on` and, only after grouping, `same_as`. A request with a URL and a date is sourced.
Any other is unsourced: its URL, source name or date is still kept. Nothing is grouped or linked.
You may review sources with `research review propose` as for any record. That command records one
date per URL, so it can refuse to date a finding whose URL another request dated differently.

Limits: 1 MiB, 1 to 50 requests (what one record shows on Discover; split a larger export), 500
characters of text and 120 of source name. Invalid input is refused as a whole, naming the line
or item: unknown shapes, repeated keys, a date that is not one, a URL with credentials, control
characters and angle brackets.

**Redaction is best effort, not a privacy guarantee.** Read the whole patch before you apply it,
and before you commit it: Git keeps what you commit.

In the text and the source name these are replaced, in this order:

- every URL (`scheme://...`), as `[redacted location]`;
- email addresses, also written with `%40` or an HTML entity, and with a quoted local part;
- `@handles` of two or more characters, including dots inside them (`@jane.bsky.social`);
- IPv4 addresses;
- phone numbers: any run of digits, separated by spaces, dots, dashes, slashes or brackets, that
  holds 9 digits or more, or 7 or more after a `+`. Order numbers, timestamps and other long
  numbers are replaced too. Dates written `YYYY-MM-DD`, `DD-MM-YYYY`, `DD.MM.YYYY` or
  `DD/MM/YYYY` are kept;
- other locations and known token shapes.

A source URL keeps its numeric IDs, so it is judged more narrowly. A number counts there only
when it starts with `+` or `0` (9 digits or more after a `0`), or is written like `555-123-4567`.
A query or fragment holding personal data is dropped, and the whole URL is dropped when its host
or path holds an email address or phone number.

**Not recognised**, among others:

- names, user names written without `@` (such as `u/name`), postal addresses and account or
  customer numbers of fewer than 9 digits;
- phone numbers of fewer than 9 digits without a `+` (local numbers, and many 8-digit national
  ones), numbers spelled in words, glued to letters (`tel0612345678`) or separated by other
  characters such as commas or underscores;
- email addresses spelled out (`jane at example dot com`) or with spaces around the `@`;
- IPv6 and MAC addresses, and host names written without a scheme or path;
- handles in a URL path, and in a source URL any number that does not match the rule above.

## `research requests propose FILE --workspace D`

Prints one patch for the duplicates you name and the requests you link. Nothing is matched by
text.

```json
{
  "schema": "etat-major/request-proposal@1",
  "duplicates": [{"same_as": "research:0008#f1", "requests": ["research:0008#f2"]}],
  "link": {"feature": "feature:netlens/0031", "requests": ["research:0008#f1"]}
}
```

At least one of `duplicates` and `link` is needed, each list holding 1 to 20 entries.
`duplicates` sets `request.same_as` on each listed request. Groups are one level deep, may span
records, and a grouped request is changed again only by editing the file. `link` appends the
references to the feature's `research` list. A feature lists those requests and the duplicates you
grouped under them. An accepted feature, a superseded record, a finding that is not an imported
request and a proposal that changes nothing are refused. The patch is made from the files as they
are when you run the command (there is no `base` revision), and `git apply` refuses it if the
changed lines differ later. Editing `findings` rewrites that list, so comments inside it are lost.

## `research review revision NNNN --workspace D`

Prints the 16-character revision of one research record: a digest of its authored fields. A
review proposal sends it back as `base`.

## `research review propose FILE --workspace D`

Records a person's source review of one research record. The file is JSON of at most 64 KiB
with exactly these keys (example:
[netlens-review-proposal.json](../examples/netlens-review-proposal.json)):

| Key | Meaning |
| --- | --- |
| `schema` | `etat-major/research-review-proposal@1` |
| `research` | Four-digit research ID |
| `base` | The revision from `research review revision` |
| `reviewer` | The person's name, as they want it recorded (no email, host or path) |
| `reviewed_on` | The review date, `YYYY-MM-DD`, chosen by the person |
| `findings` | 1 to 20 entries: `id`, `evidence` and optionally `date` and `kind` |

The patch sets `reviewed_by` and `reviewed_on` (both optional on a research record, valid only
together), sets each listed finding's `evidence`, and, for a finding whose URL had no date,
records the date the person found as a dated source (and removes `source_date_missing`). It
leaves `status` alone: the person changes `unreviewed` to `reviewed` themselves once satisfied.

Refused with exit 2 and no output:

- a finding with no source URL and any evidence other than `unverified`, or a `date` or `kind`
  for it (it stays unsourced);
- a `date` or `kind` together with `unverified`;
- a sourced but undated finding with a verified class and no `date`, or a `date` for a source
  that is already dated differently;
- an unknown or repeated finding ID, an unsupported evidence class or kind, a date that is not a
  real calendar date, a `superseded` record, and text that fails the redaction check;
- a proposal that changes nothing.

A `base` that differs from the record's current revision exits 1 with a message starting
`stale`, like `milestone propose`.

## `decision propose FILE --workspace D`

Creates a Decision from fields a person supplies. The file is JSON with `schema`
(`etat-major/decision-proposal@1`), `question`, `chosen`, `rationale`, `alternatives`
(1 to 20 entries of `option` and `why_not`) and `evidence` (1 to 20 research references such as
`research:0007#f1`), plus an optional four-digit `id`. Example:
[netlens-decision-proposal.json](../examples/netlens-decision-proposal.json).

The patch creates `decisions/NNNN-decision.md` with `status: proposed`. Without `id` it takes
the next free one; an ID that is already in use is refused. Every reference must resolve to a
finding in a research record whose status is `reviewed`, so unreviewed AI research cannot back
a Decision. Any other key, including `status`, `decided_by` and `decided_on`, is refused. To
record the decision, a person edits the file: sets `status` to `approved`, `rejected` or
`postponed`, and adds `decided_by: human` and `decided_on`.

## Exit codes

0 patch printed; 1 stale base; 2 usage error (invalid or refused input; stderr names the file
and field, never an absolute path). These commands print patches, not the `--format json`
envelope, and the proposal inputs have no JSON Schema files, like the other proposal files.
