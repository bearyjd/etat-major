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
