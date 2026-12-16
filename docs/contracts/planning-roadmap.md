# Planning roadmap export

`etat-major export planning --json` and `/project.json` include an optional
`roadmap` object in the existing `etat-major/planning@1` payload. Older
snapshots can omit it. The existing task states and evidence remain authoritative.

Every milestone, `task_details` row and `feature_details` row always carries `revision`, and
the JSON Schema requires it from this release. The exporter has emitted it since 0.6.0, so the
marker stays `etat-major/planning@1`. A consumer validating an export from an exporter older
than 0.6.0 needs that release's schema. The `roadmap` object itself stays optional.

| Field | Meaning |
| --- | --- |
| `milestones` | Project-scoped milestone IDs, titles, horizons (`now`, `next`, `later`), outcomes and optional ISO target dates. `task_ids` comes from direct task assignments. `feature_ids` comes from feature milestone references. `checkpoints` lists up to 20 authored steps, each with an `id`, a `title`, a `proof` kind (`commit`, `pr`, `check`, `release` or `acceptance`) `state` (`unverified` or `proven`) and `proofs` (sorted proof refs, at most 20, empty unless proven). An empty list means the milestone has no checkpoints. The record stores no status: a checkpoint is `proven` only when a task that names it with `checkpoint: <id>` and the same `milestone` has recorded evidence of the checkpoint's proof kind, and `unverified` otherwise (including when no task is linked). `commit` needs a linked commit reachable from the default branch (`commit:<oid>`). `pr` needs a merged PR (`pr:<n>`). `check` needs a recorded passing check on a merged PR (`pr:<n>/check:<i>`); a check on an open, draft or closed-unmerged PR proves nothing. `pr` and `check` rest on the recorded `prs.json` and are not re-verified against Git; `commit` and `release` are checked against the repository. `release` needs a release tag containing the PR merge commit (`tag:<name>`). `acceptance` needs the task's human `accepted_by` and `accepted_on` (`task:<project>/<id>`). One linked task with the proof is enough: a checkpoint shared by several tasks is `proven` even if the others lack it, and `proofs` names the tasks that have it. A status, an agent's estimate or an open or draft PR proves nothing. The export carries no percentage or count of progress. A task whose `checkpoint` is not listed on its milestone is a blocking workspace issue, so `complete` is false. Proof refs beyond 20 add to `omitted.references`. `revision` is a 16-character digest of the milestone's authored fields and body. Send it back as `base` in a milestone proposal so a change made after the export is refused as stale. |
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
[Planning's JSON Schema](schemas/planning.schema.json). Widening `checkpoints[].state` from the
constant `unverified` to `unverified` or `proven` is the one change a strict consumer can see.
The marker stays `etat-major/planning@1` because a milestone with no linked task still exports
`unverified`; a consumer that validates `state` against the old constant needs a coordinated
plugin release before the first task is linked.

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

A proposal replaces the whole `checkpoints` list and is built from the export. When the
export shows an existing checkpoint differently from the record (a title cut at 256
characters, redacted or escaped), setting `checkpoints` is refused with exit 2: edit the
file in Git instead. The other keys can still change. Patch text follows
[How patches show text](#how-patches-show-text).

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

Usage errors (exit 2, empty stdout) also cover a repeated entry: the same ID twice in
`depends_on`, the same string twice in a task's `acceptance`, or the same `id` twice in a
feature's `acceptance`. Only the proposal is checked. A record that already repeats an
entry stays valid.

A proposal replaces the whole list and is built from the export. So `record propose`
refuses to set a list that the export does not show in full, and the answer is to edit
the file in Git instead. This applies when:

- the record's `acceptance` has more than 20 entries, or its `depends_on` has more than
  20 different IDs (the export lists each ID once);
- the export leaves out a `depends_on` ID because its scoped form is over 128 characters;
- the export shows an existing acceptance entry differently from the record, because it
  cuts it (text at 256 characters, a feature item `id` at 128), redacts it or escapes it.

Only the list being set is checked. A proposal that leaves that list alone is not
affected, so a task with 21 acceptance items can still change its `status`.

## How patches show text

`milestone propose`, `record propose` and `research roadmap-preview` write text as
readable Unicode: `é`, `—` and `«` appear as themselves, not as `\xE9` escapes. A
character is written as itself only when it is sure to show as itself. That means a
left-to-right letter, digit, punctuation mark or symbol, in text that is in Unicode NFC
form. Everything else stays a YAML escape in a double-quoted string, as before:

- no-break and other special spaces (`\_`, `\u202F`);
- combining marks, decomposed accents and variation selectors;
- blank fillers such as the Hangul fillers and the braille blank;
- right-to-left letters.

The stored value is the same either way, so French spacing before `:` and `?` survives
the round trip, and two entries that differ only by such a character still look
different in the patch. Control and bidirectional formatting characters are refused, as
before. Letters of another script that look like Latin letters (Cyrillic `а` for `a`)
are not detected.
