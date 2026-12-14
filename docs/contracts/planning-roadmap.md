# Planning roadmap export

`etat-major export planning --json` and `/project.json` include an optional
`roadmap` object in the existing `etat-major/planning@1` payload. Older
snapshots can omit it. The existing task states and evidence remain authoritative.

| Field | Meaning |
| --- | --- |
| `milestones` | Project-scoped milestone IDs, titles, horizons (`now`, `next`, `later`), outcomes and optional ISO target dates. `task_ids` comes from direct task assignments. `feature_ids` comes from feature milestone references. `checkpoints` lists up to 20 authored steps, each with an `id`, a `title`, a `proof` kind (`commit`, `pr`, `check`, `release` or `acceptance`) and `state`, which is always `unverified`. An empty list means the milestone has no checkpoints. The export never marks a checkpoint closed. `revision` is a 16-character digest of the milestone's authored fields and body. Send it back as `base` in a milestone proposal so a change made after the export is refused as stale. |
| `task_details` | Planning task IDs, authored acceptance checklist text, whether the task was explicitly marked blocked, and unresolved dependency IDs when its derived lane is blocked, plus `depends_on` (every declared dependency, scoped IDs, at most 20) and a `revision` digest of the task record. A dependency can be open, missing, or unavailable when a record has no derived state. |
| `feature_details` | Planning feature IDs and authored acceptance item IDs and text, plus a `revision` digest of the feature record. Individual feature checklist items are `unverified`. A task's acceptance is separate and uses its existing `evidence.accepted` field. |
| `complete` | False when the scoped intent has blocking issues, references to missing milestones, or data was omitted. An empty complete milestone list means the project has no milestones. An absent or incomplete section cannot establish that. |
| `omitted` | Counts of capped rows, references or acceptance items. Missing counters mean zero. |

Rows and ID lists are sorted by ID. The export caps each row list at 100
entries, each membership, blocker or checklist list at 20, and scoped IDs at
128 characters. When the formatted roadmap section exceeds 256 KiB, the
export sends a partial empty section with row omission counts and keeps the
rest of Planning usable. The export reads the same validated intent and derived
task states as Planning and introduces no additional inputs.

The producer and consumer should handle this field as an additive change to
[Planning's JSON Schema](schemas/planning.schema.json).

## Milestone proposals and stale data

`etat-major milestone propose FILE --project P --workspace D` turns a bounded
proposal for one existing milestone into a Git patch. It writes nothing. The
file is JSON with exactly these keys:

| Key | Meaning |
| --- | --- |
| `schema` | `etat-major/milestone-proposal@1` |
| `milestone` | The milestone ID inside the project, such as `m3` |
| `base` | The `revision` the author saw in the export |
| `set` | One or more of `horizon`, `outcome`, `target_date` (`null` removes it) and `checkpoints` |

The command refuses with exit 1 and a message that starts with `stale` when the
record's current revision differs from `base`, so a proposal never rests on
data older than the Git record. Invalid or unsupported input exits 2. Milestones
have no blocker or acceptance fields: blockers derive from task dependencies,
and acceptance items live on features and tasks, so those edits need their own
proposal types.

A client detects newer records by calling the command, or by comparing a fresh
export's `revision` with the one it holds.

## Task and feature proposals

`etat-major record propose FILE --project P --workspace D` accepts
`etat-major/record-proposal@1`: `schema`, `kind` (`task` or `feature`), `record` (the ID
inside the project), `base` (the `revision` from `task_details` or `feature_details`) and
`set`.

| Kind | Settable keys |
| --- | --- |
| `task` | `acceptance` (up to 20 strings), `depends_on` (task IDs in the project: they must exist, not be the task itself and not form a cycle) and `status` (`draft`, `ready` or `blocked`) |
| `feature` | `acceptance` (up to 20 `{id, text}` items with unique IDs) |

Blockers are the dependencies plus a stored `blocked` status, which is how Planning
derives them. A done task and an accepted feature are refused, and `done` and the
`accepted_*` keys are not settable, so only a human records acceptance. A stale `base`
exits 1 with a message starting `stale`. The patch rewrites only the changed keys, and
nothing is written.

Usage errors (exit 2, empty stdout) also cover repeated entries: duplicate IDs in
`depends_on`, exact-duplicate strings in a task's `acceptance` and a repeated `id` in a
feature's `acceptance`. The export shows at most 20 acceptance items and 20 `depends_on`
IDs, and a proposal replaces the whole list, so a proposal that sets `acceptance` or
`depends_on` on a record whose current list has more than 20 entries is refused: edit the
file in Git instead. Exported text is cut at 256 characters and redacted, so such text
must not be sent back as a replacement. Existing records with repeated entries stay
valid; only proposals are checked. Text is written as readable Unicode, while control and
bidirectional characters stay refused. So do invisible fillers and variation selectors,
and text that is not in Unicode NFC form (decomposed accents), because the patch would show
them as ordinary text. Space separators other than the plain space (no-break, narrow
no-break, en, em, ideographic) are written as plain spaces, so French typography round-trips.
