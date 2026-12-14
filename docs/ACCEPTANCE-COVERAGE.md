# Acceptance coverage (design)

**Status: proposal for maintainer review. Nothing here is decided or built.**

This note records no Decision and changes no rule. It describes options for practice 4 in
[ROADMAP-PRACTICES.md](ROADMAP-PRACTICES.md) so the maintainer can choose, defer or drop it.

## 1. Problem and practice 4

A feature lists acceptance items. A milestone lists checkpoints, each with a proof type. Today
nothing says which checkpoint would show a given acceptance item is met, so an item can be
forgotten: the milestone looks complete while an item has no proof step. Practice 4 asks for a
read-only list of acceptance items that no checkpoint covers, in the planning export, with no
stored status.

## 2. What exists today

- `Checkpoint` has `id`, `title` and `proof` only, and the model forbids extra keys
  (`src/etat_major/planning.py`, class `Checkpoint`). It stores no status.
- A feature's acceptance items are `Acceptance` records with `id` and `text`
  (`src/etat_major/records.py`, classes `Acceptance` and `Feature`).
- Feature acceptance ids are free text and not unique in stored records: `Acceptance.id` is a
  non-empty string with no pattern (`records.py`). Draft imports (`roadmap_preview.py`) and
  `record propose` (`record_proposal.py`, `_check_lists`) reject a duplicate, while stored
  records that repeat an entry stay valid (`CHANGELOG.md`, Unreleased/Fixed). So an id may repeat, or be one a fragment cannot spell
  (for example `A 1` or `x#y`). Checkpoint ids differ: they have a pattern and must be unique
  (`planning.py`, `Checkpoint.id` and `_unique_checkpoint_ids`).
- A task's acceptance items are plain strings with no id (`src/etat_major/taskfile.py`,
  field `acceptance: tuple[Text, ...]`).
- A feature points at many milestones (`Feature.milestones`, `records.py`). A task points at
  at most one (`milestone` in `taskfile.py`).
- Nothing links a checkpoint to an acceptance item. The reference grammar accepts a `#fragment`
  only on research references (`src/etat_major/refs.py`, `parse_ref`), so a feature item cannot
  be named by a reference today.
- The planning export lists each checkpoint's id, title, proof and a derived state that is
  always `unverified` (`CheckpointRow` in `src/etat_major/planning_roadmap.py` and
  `docs/contracts/schemas/planning.schema.json`).
- The export already lists each milestone's `feature_ids` (`MilestoneRow`) and each feature's
  acceptance items with state `unverified` (`Roadmap.feature_details[].acceptance`,
  `FeatureDetail` and `AcceptanceItem`). The data option C needs is therefore already exported.

## 3. Worked example: public NetLens records, as they are

Read from the NetLens repository (`docs/etat-major/`). They are quoted, not changed, and this
proposal suggests no edit to NetLens.

Milestone `milestones/netlens/m4-roadmap.md`:

```yaml
checkpoints:
- id: c1
  title: Checks cover fresh results, a failed refresh with cached results, and the
    absence of scan data
  proof: check
- id: c2
  title: Maintainer verifies refresh feedback and TalkBack announcements on a phone
  proof: acceptance
```

Feature `features/netlens/0092-roadmap.md` (`milestones: [milestone:netlens/m4]`):

```yaml
acceptance:
- id: a1
  text: On a successful refresh, show the new results and their capture time.
- id: a2
  text: If a refresh fails and cached results remain, keep their original capture
    time and identify them as earlier results in text.
- id: a3
  text: With no cached data, show an empty state with the available recovery action.
    Announce refresh outcomes through TalkBack.
```

Task `tasks/netlens/0104-checks-for-scan-freshness-states.md` (`milestone: m4`) has three
plain-string acceptance lines, one per check, and says it is the proof for checkpoint c1.

Reading these by eye: c1 plausibly relates to a1, a2 and a3 (the three states), and c2
plausibly relates to the TalkBack sentence in a3. A person made that judgement; the records do
not state it. An acceptance item such as a3 also contains two claims (empty state, TalkBack),
which shows a link is a human judgement, not something to infer. Whether any item is
"uncovered" depends on those judgements, so a tool cannot compute it from today's records.

## 4. Options

### A. Optional `covers` list on a checkpoint

```yaml
- id: c1
  title: ...
  proof: check
  covers: [feature:netlens/0092#a1, feature:netlens/0092#a2]
```

- Record keys touched: `Checkpoint` (new optional `covers`); milestone records only.
- Reference grammar: needs a feature fragment `feature:P/ID#aN`, so `parse_ref` allows a
  fragment on feature references. Today only research takes one. There is no acceptance-id
  pattern to reuse (see section 2), and none may be added to `Acceptance.id`, since records that
  validate today would fail. The fragment pattern applies only when reading a `covers` entry.
  An item whose id is duplicated in its feature, or that the pattern cannot express, cannot be
  named: warn and leave it unnamed (it shows in the derived list), never reject the record.
- Planning export would add: per checkpoint, its `covers` list; per milestone, the derived
  uncovered list (section 5).
- Author: the person who writes the milestone, usually after the research handoff. Natural
  where the checkpoint is drafted.
- Trade-off: one place to read "what does this checkpoint prove". Unlike B, it depends on
  free-text, non-unique acceptance ids, so some items can never be named (B's target ids are
  patterned and unique, which favours B on this point; A still wins on leaving features and
  their revisions untouched). A checkpoint can name an item
  of a feature that does not point at that milestone; that needs a rule (warn, do not reject).

### B. Optional checkpoint reference on a feature acceptance item

```yaml
- id: a1
  text: ...
  checkpoint: milestone:netlens/m4#c1
```

- Record keys touched: `Acceptance` in `records.py` (new optional key); feature records only.
- Reference grammar: needs a checkpoint fragment on milestone references
  (`milestone:P/ID#cN`), the mirror of A. No feature fragment is needed.
- Planning export would add: per feature acceptance row, its checkpoint reference; the derived
  list.
- Author: the person who writes the feature. Reads naturally ("this item is proven by...") but
  one item with several claims can name only one checkpoint unless the key is a list.
- Trade-off: it touches the feature acceptance entry that `_validate_values` and
  `exported_acceptance` already pin to exactly `id` and `text`, and feature revisions change
  for features that use it.

### C. No stored link, consumer-side comparison list (plugin only)

No new keys and no core change. The planning export already carries, for each milestone, its
`feature_ids` and its checkpoints, and for each feature its acceptance items (state
`unverified`). A consumer such as the plugin can list the acceptance items of every feature
that points at a milestone beside that milestone's checkpoints, so a person compares by eye.

- Record keys touched: none. Export keys added: none.
- Reference grammar: unchanged.
- Author: nobody; derived by the consumer from the existing export.
- Release: no exporter change, so the exporter version and the plugin gate stay as they are.
- Trade-off: nothing to maintain and no core contract change, but it cannot say an item is
  uncovered, only that it needs reading. For m4 the export already has `feature_ids` with
  feature 0092 and its a1 to a3 next to checkpoints c1 and c2; the reader judges the match.

## 5. Derived output

Whichever option is chosen, the planning export may carry a read-only list of acceptance items
that no checkpoint names. Rules:

- It is a list, never a status and never a percentage.
- "Covered" means only that a checkpoint names the item. A covered item is still `unverified`;
  completion still needs evidence under the project's hard constraints.
- Task acceptance strings have no ids, so they cannot be named (see questions).
- With option C the list is "items to compare", not "uncovered".

## 6. Compatibility check (versioning policy in `CHANGELOG.md`)

- Marker: new optional keys keep `etat-major/planning@1`. The policy lets a new key that comes
  with its schema update keep the marker. The JSON Schema is closed, so the new keys must be
  added to it (and to `docs/contracts`) in the same change.
- Revision digest: `milestone_revision` hashes `model_dump(mode="json")` of the whole record
  (`milestone_proposal.py`). A new defaulted field on `Checkpoint` would add `"covers": []` to
  every dump and change every milestone revision. The example proposals
  (`docs/examples/netlens-milestone-proposal.json`, `docs/examples/netlens-record-proposal.json`,
  and `tests/test_milestone_proposal.py`, `tests/test_planning_roadmap.py`) base on
  `28792dccb53a3d68` (a milestone revision, pinned in `tests/test_planning_roadmap.py`) and
  `78a5ba3123962908` (a task revision, record 0042, which neither option touches). Only the
  milestone base guards option A, so it must keep matching: empty values must be left out of
  the digest (dump checkpoints with `exclude_defaults` or an equivalent). Option B has the same
  issue for feature revisions: `record_revision` in `record_proposal.py` dumps the whole model,
  and `exported_acceptance` (same file) pins the entry shape. For B, a pinned feature revision
  must stay unchanged, for example NetLens demo feature 0031 as used in
  `tests/test_record_proposal.py`, or the `feature_details` revisions in the planning export.
- Proposal validation: `_validate_values` in `roadmap_preview.py` accepts checkpoint entries
  with exactly `id`, `title` and `proof`, and acceptance entries with exactly `id` and `text`.
  `milestone propose` and `roadmap-preview` need the optional key allowed, with its values
  checked as references. This is also why the same strictness would reject B until changed.
- Project research brief: `research_brief.py` tells the research partner the checkpoint shape
  (id, title, proof). It would need the optional key, or the brief stays as is and the key is
  authored by hand.
- Release number: a new export key is a feature, so under the 0.x rule the next release would
  be 0.7.0. The plugin's exporter gate is `>=0.1.0 <0.7.0` (paseo-etat-major README), so
  v0.10.0 of the plugin rejects a 0.7.0 exporter until its gate is widened and released.
  This applies to A and B. Option C needs no exporter change, so no 0.7.0 and no gate bump.
- Data loss under A: `milestone propose` replaces the whole checkpoints list
  (`docs/contracts/planning-roadmap.md`), and the plugin builds that list from the export with a
  checkpoint type limited to `id`, `title` and `proof` (`server/milestone-patch.ts` and
  `shared/milestone-contract.ts` in paseo-etat-major); zod objects strip unknown keys. If the
  gate is widened without round-tripping `covers`, editing m4's checkpoints in Edit details
  sends a list without `covers`, and the patch silently deletes the authored links. The core's
  stale check compares only `id` and `title` (`exported_checkpoint`), so nothing refuses it.

## 7. Recommendation and conditions

Recommendation: wait, as practice 4 already says, for the first real milestone whose
checkpoints are authored after the handoff. If the maintainer proceeds, prefer option A: the
milestone author is already writing checkpoints, the link is one list in one place, and
feature records and their revisions stay untouched. Option C is the cheapest first step if a
stored link feels premature: it is plugin-only and needs no core release.

Implementation is additive only if all of these hold:

1. New optional keys only; no key is removed, renamed or retyped.
2. The marker stays `etat-major/planning@1`, with the schema and `docs/contracts` updated.
3. No stored status and no percentage anywhere; covered never means verified.
4. Revisions of existing records are unchanged (empty values omitted from the digest; the
   milestone base `28792dccb53a3d68` still matches for A, and a pinned feature revision stays
   unchanged for B).
4b. A checkpoints replacement never drops an authored `covers` it was not sent: either
   `milestone propose` refuses it (exit 2, edit in Git), or the plugin round-trips `covers`
   before its gate accepts 0.7.0.
5. Validated workspace results are unchanged: existing NetLens and demo records validate with
   identical output.

Tests an implementation must start with:

- the milestone base revision `28792dccb53a3d68` still matches (A), or a pinned feature
  revision still matches (B), and a checkpoint with `covers` gets a different
  revision from one without;
- a checkpoint without the key round-trips identically through `milestone propose` and
  `roadmap-preview`; one with the key is accepted, and malformed or unknown references are
  rejected with the existing error shape;
- a feature with a duplicate acceptance id, or one the fragment pattern cannot express, still
  validates with unchanged output and revision; a `covers` entry naming it warns and is left
  unnamed;
- `parse_ref` accepts `feature:P/ID#aN` and still rejects fragments on tasks and milestones;
- the export lists NetLens m4 items as covered or uncovered as authored, and a feature with no
  milestone is not reported;
- schema and `docs/contracts` match the output, and the smoke baseline pin
  (`test_full_baseline_tracks_public_cli_leaves`) is updated if a CLI leaf changes;
- for A, a checkpoints replacement that omits an existing `covers` value is refused with exit 2
  (or the plugin round-trips it);
- for A or B, the `CHANGELOG.md` Unreleased entry names the 0.7.0 gate consequence.

Open questions for the maintainer:

1. Which option, A, B or C, or none yet?
2. Are task acceptance strings in scope? They have no ids; naming them needs ids or an index,
   which is a larger change.
3. Should a checkpoint naming an item of a feature that does not point at its milestone be a
   warning or an error?
4. How should the plugin word the list ("not named by any checkpoint" rather than "uncovered"),
   and, for A or B, is a plugin gate bump to accept 0.7.0 wanted with it, and must it round-trip
   `covers` first, or should `milestone propose` refuse a replacement that drops it? (Option C
   needs neither.)
5. For A or B, is it acceptable to bump to 0.7.0 for this alone, or should it ship with other export
   additions?
