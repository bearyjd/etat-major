# Planning roadmap export

`etat-major export planning --json` and `/project.json` include an optional
`roadmap` object in the existing `etat-major/planning@1` payload. Older
snapshots can omit it. The existing task states and evidence remain authoritative.

| Field | Meaning |
| --- | --- |
| `milestones` | Project-scoped milestone IDs, titles, horizons (`now`, `next`, `later`), outcomes and optional ISO target dates. `task_ids` comes from direct task assignments. `feature_ids` comes from feature milestone references. `checkpoints` lists up to 20 authored steps, each with an `id`, a `title`, a `proof` kind (`commit`, `pr`, `check`, `release` or `acceptance`) and `state`, which is always `unverified`. An empty list means the milestone has no checkpoints. The export never marks a checkpoint closed. |
| `task_details` | Planning task IDs, authored acceptance checklist text, whether the task was explicitly marked blocked, and unresolved dependency IDs when its derived lane is blocked. A dependency can be open, missing, or unavailable when a record has no derived state. |
| `feature_details` | Planning feature IDs and authored acceptance item IDs and text. Individual feature checklist items are `unverified`. A task's acceptance is separate and uses its existing `evidence.accepted` field. |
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
