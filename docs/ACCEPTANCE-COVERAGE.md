# Acceptance coverage (design)

**Status: proposal for maintainer review. Nothing here is decided or built.**

This note records no Decision and changes no rule. It describes options for practice 4 in
[ROADMAP-PRACTICES.md](ROADMAP-PRACTICES.md) so the maintainer can choose, defer or drop it.

Checked on 2026-12-14 against this repository, the NetLens records at commit `92ceb5b` of
`netlens-android` (under `docs/etat-major/`) and the Paseo plugin `paseo-etat-major` at v0.10.2.
Paths without a repository name are in this repository.

## 1. Problem and practice 4

A feature lists acceptance items. A milestone lists checkpoints, each with a proof type. No
record says which checkpoint would show that a given acceptance item is met, so an item can be
forgotten: the milestone looks planned in full while one item has no proof step. Practice 4 asks
for a read-only list of acceptance items that no checkpoint covers, in the planning export, with
no stored status. The [delivery roadmap](DELIVERY-ROADMAP.md) schedules it under Next with this
exit evidence: "Build only after real milestones with checkpoints exist. A reviewer finds a real
gap with it."

## 2. What exists today

Records:

- `Checkpoint` has `id`, `title` and `proof` only and forbids other keys. It stores no status.
  The id has a pattern, and a milestone holds at most 20 checkpoints with unique ids
  (`src/etat_major/planning.py`, `Checkpoint`, `Milestone.checkpoints`,
  `_unique_checkpoint_ids`).
- A feature's acceptance items are `Acceptance` entries with `id` and `text` and no other key
  (`src/etat_major/records.py`, `Acceptance`, `Feature.acceptance`).
- `Acceptance.id` is any non-empty string. It has no pattern, and a stored record may repeat an
  id (`records.py`). Two commands refuse a repeated id in the input they are given:
  `record propose` (`src/etat_major/record_proposal.py`, `_check_lists`) and
  `research roadmap-preview` (`src/etat_major/roadmap_preview.py`, `_validate_links`). A stored
  record that repeats an id stays valid (`CHANGELOG.md`, Unreleased, Fixed). So an id can be
  repeated, or be one a reference fragment cannot spell, such as `A 1` or `x#y`.
- A task's acceptance items are plain strings with no id (`src/etat_major/taskfile.py`,
  `Task.acceptance`).
- A feature points at any number of milestones (`Feature.milestones` in `records.py`). A task
  points at one at most (`Task.milestone` in `taskfile.py`).

References:

- Nothing links a checkpoint to an acceptance item. `parse_ref` takes a `#fragment` only on
  research references (a finding) and on Trail references (a symbol). It rejects
  `feature:netlens/0092#a1` and `milestone:netlens/m4#c1` (`src/etat_major/refs.py`).
- `parse_ref` is shared. `Decision.features` and `Feature.milestones` read feature and milestone
  references through it (`FeatureRef` and `MilestoneRef` in `records.py`).

Planning export (`src/etat_major/planning_roadmap.py`, `docs/contracts/planning-roadmap.md`,
`docs/contracts/schemas/planning.schema.json`):

- Each milestone row lists its checkpoints with `id`, `title`, `proof` and a `state` that is
  always `unverified` (`CheckpointRow`), and the `feature_ids` and `task_ids` that point at it
  (`MilestoneRow`).
- Each `feature_details` row lists the feature's acceptance items with `id`, `text` and state
  `unverified` (`FeatureDetail`, `AcceptanceItem`). Each `task_details` row lists the task's
  acceptance strings.
- Only features of the exported project, and only their references to milestones of that
  project, are counted (`build_roadmap`).
- Lists are capped at 20 entries and row lists at 100. Ids and text can be cut, redacted or
  escaped (`exported_checkpoint` in `src/etat_major/milestone_proposal.py`, `exported_acceptance`
  in `record_proposal.py`). `complete` and `omitted` report what was left out.

Plugin:

- The milestone detail already shows, for one milestone, the acceptance text of each feature
  that points at it and the milestone's checkpoints as unverified steps (`paseo-etat-major`:
  `client/roadmap-view-model.ts`, `buildRoadmapVm`; `client/MilestoneView.tsx`; README,
  "Milestones"). It shows the item text without the item id.

## 3. Worked example: public NetLens records, as they are

Read from `netlens-android` at the commit named above. The records are quoted, not changed, and
this proposal suggests no edit to NetLens.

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

Feature `features/netlens/0092-roadmap.md`, whose only milestone is `milestone:netlens/m4`:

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

Five draft tasks have `milestone: m4` (0101 to 0105 under `tasks/netlens/`). Their bodies carry
these sentences:

- 0101: "Maps to feature 0092 acceptance a1."
- 0102: "Maps to feature 0092 acceptance a2."
- 0103: "Maps to feature 0092 acceptance a3."
- 0104: "This is the proof for milestone m4 checkpoint c1 (a passing check)."
- 0105: "This is the proof for milestone m4 checkpoint c2."

What the records state: three tasks each name one acceptance item, and two tasks each name one
checkpoint. That is prose in task bodies. No tool interprets it, and the planning export does
not carry task bodies (task rows in `docs/contracts/schemas/planning.schema.json`). No record
states which checkpoint covers which acceptance item.

Reading by eye: c1 plausibly relates to a1, a2 and the first sentence of a3 (the three states),
and c2 to the second sentence of a3 (TalkBack). On that reading no item of 0092 lacks a
checkpoint. That is one reader's judgement, not a recorded fact. Item a3 holds two claims that
two different checkpoints would prove, so a link is many-to-many and cannot be inferred from the
text. A tool cannot compute "uncovered" from today's records.

Milestones m5 and m6 also have two checkpoints each. Each has one feature (0093, 0094) and no
tasks.

## 4. Options

### A. Optional `covers` list on a checkpoint

```yaml
- id: c1
  title: ...
  proof: check
  covers: [feature:netlens/0092#a1, feature:netlens/0092#a2]
```

- Record keys touched: `Checkpoint` gains an optional `covers`. Only milestone records change.
- Reference grammar: needs a feature-item fragment, `feature:P/ID#ITEM`. The fragment must be
  read only inside `covers`. If `parse_ref` itself accepted it, `Decision.features` would start
  to accept a fragment too, and records that fail today would pass. The research finding pattern
  (`_FINDING` in `refs.py`) fits every acceptance id in NetLens and the demo workspace today
  (all are `a1` to `a3`). [TRACEABILITY.md](TRACEABILITY.md), "Reference grammar", would list
  the new form.
- Acceptance ids stay as they are. No pattern or uniqueness rule is added to `Acceptance.id`,
  because records that validate today would fail. An item whose id is repeated in its feature,
  or that the fragment pattern cannot spell, cannot be named. It stays on the derived list, and
  its feature validates as before.
- A `covers` entry that matches no item, or more than one, needs a rule. The precedent is a
  research finding reference: one that does not resolve is a blocking `missing` issue
  (`src/etat_major/workspace.py`, `_check_feature`). See question 3.
- Planning export would add: each checkpoint's `covers`, and the derived list (section 5).
- Author: whoever writes the milestone, in the place where the proof steps are drafted.
- Trade-off: one record type changes, and features and their revisions stay untouched. Several
  checkpoints can name the same item, which suits an item like a3. The targets are free-text
  ids, so some items can never be named.

### B. Optional checkpoint references on a feature acceptance item

```yaml
- id: a1
  text: ...
  checkpoints: [milestone:netlens/m4#c1]
```

- Record keys touched: `Acceptance` gains an optional key. Only feature records change. The key
  is a list, because one item can hold several claims.
- Reference grammar: needs a checkpoint fragment, `milestone:P/ID#CHECKPOINT`. The targets are
  patterned and unique, so every checkpoint can be named. The fragment must be read only inside
  the new key, because `Feature.milestones` uses the same parser.
- Planning export would add: each acceptance row's references, and the derived list.
- Author: whoever writes the feature. It reads naturally ("this item is proven by ...").
- Trade-off: it changes the acceptance entry, which three places fix at exactly `id` and `text`:
  `_validate_values` in `roadmap_preview.py`, `exported_acceptance` in `record_proposal.py` and
  the plugin's `Item` (`paseo-etat-major`, `shared/record-contract.ts`). Feature revisions change
  for every feature with acceptance items unless the empty key is kept out of the digest
  (section 6). `record propose` refuses an accepted feature (`record_patch` in
  `record_proposal.py`), so links on an accepted feature could be edited only in Git.

### C. No stored link: a comparison list in the consumer

No new key and no core change. The export already carries each milestone's checkpoints and
`feature_ids`, and each feature's acceptance items. The plugin already shows both in the
milestone detail (section 2). Option C is a presentation change there: show the item ids and put
the items beside the checkpoints, under a heading that says they are to be compared by a person.

- Record keys touched: none. Export keys added: none. Reference grammar: unchanged.
- Author: nobody. The list is derived from the existing export.
- Release: no exporter change, so the exporter version and the plugin's gate stay as they are.
  It needs a plugin release, which is the maintainer's call.
- Trade-off: nothing to maintain and no contract change. It cannot say an item is uncovered,
  only that it is there to read. It sees only same-project features and at most 20 items per
  list, as the export does. For m4 the reader would see a1 to a3 of feature 0092 beside c1 and
  c2 and judge the match.

## 5. Derived output

With option A or B the planning export may carry a read-only list of acceptance items that no
checkpoint names. Proposed rules:

- It is a list of items. It is never a status, a count shown as progress, or a percentage.
- "Named" means only that a checkpoint and an item are linked by a person. A named item is still
  `unverified`. Completion still needs evidence under hard constraint 3 in `CLAUDE.md`.
- An item is listed when its feature points at one or more milestones of the project and no
  checkpoint of those milestones names it. A feature with no milestone is not reported.
  Question 4 asks whether this should be judged per milestone instead.
- Task acceptance strings have no ids, so they cannot be named (question 2).
- The list is computed from the records, not from the capped export rows. When `complete` is
  false or `omitted` counts acceptance items or references, the list is marked incomplete. An
  empty list then proves nothing.
- With option C there is no such list. The plugin shows items to compare.

## 6. Compatibility check

Versioning policy: `CHANGELOG.md`, "Versioning policy". This section applies to options A and B.
Option C changes nothing here.

- Marker and schema. The policy lets a new key that comes with its schema update keep the
  marker, so `etat-major/planning@1` stays. The schema is closed (`additionalProperties: false`
  on `roadmapCheckpoint`, `roadmapMilestone` and the acceptance rows of `roadmapFeature`), so the
  schema and `docs/contracts/planning-roadmap.md` change with the code. A client that validates
  strictly with the 0.6 schema would reject the new export. The policy already says such a
  client needs the schema of the release that produced the document.
- Revision digest. `milestone_revision` (`milestone_proposal.py`) and `record_revision`
  (`record_proposal.py`) hash the whole model dump except `warnings`. A new key with an empty
  default adds `"covers": []` to every checkpoint in the dump. That changes the revision of
  every milestone that has a checkpoint, such as NetLens m4 (`72e633c6f198f4b9` today). For B it
  changes every feature with an acceptance item. Clients send the revision back as `base`
  (`docs/contracts/planning-roadmap.md`), so a proposal built before the upgrade would be refused
  as stale, and the plugin would count every such record as changed until it refreshes
  (`paseo-etat-major` README, "Settings and RPCs", `etat-major.planning.changes`). The new key
  must therefore stay out of the digest while it is empty. Only that key: the dump already
  includes a null `target_date`, an empty body and an empty `checkpoints` list, so a model-wide
  `exclude_defaults` or `exclude_none` would itself change today's revisions.
- Revision tests. No existing test pins a revision that either option would move. The pinned
  milestone revision `28792dccb53a3d68` (`tests/test_milestone_proposal.py`,
  `tests/test_planning_roadmap.py`, `docs/examples/netlens-milestone-proposal.json`) belongs to
  demo milestone m3, which has no checkpoints, so option A cannot move it. `78a5ba3123962908`
  (`docs/examples/netlens-record-proposal.json`) is the revision of demo task 0042, which neither
  option touches. `tests/test_record_proposal.py` computes the revision of demo feature 0031 at
  run time, so it would follow a change instead of catching it. An implementation must first
  pin, as literals taken from today's code, the revision of a milestone that has checkpoints
  (A) or of a feature that has acceptance items (B).
- Proposal validation. `_validate_values` (`roadmap_preview.py`) accepts a checkpoint entry with
  exactly `id`, `title` and `proof` and an acceptance entry with exactly `id` and `text`.
  `milestone propose`, `record propose` and `research roadmap-preview` all go through it, so
  each refuses the new key today with exit 2. It also runs the prose redaction check on every
  string outside fields named `research` or `milestones`. That check refuses a scoped reference:
  `_contains_sensitive("feature:netlens/0092#a1", prose=True)` in
  `src/etat_major/research_brief.py` returns true. The new key needs the same exemption and its
  values checked as references.
- List replacement. A proposal replaces the whole list and is built from the export
  (`docs/contracts/planning-roadmap.md`). The plugin parses the export with plain `z.object`
  schemas, which drop unknown keys (`paseo-etat-major`, `shared/roadmap-schema.ts`). It sends
  checkpoints as `id`, `title` and `proof` (`shared/milestone-contract.ts`,
  `MilestoneCheckpoint`; `server/milestone-patch.ts`, `changedFields`) and acceptance items as
  `id` and `text` (`shared/record-contract.ts`). A plugin that accepts the new exporter but does
  not carry the new key would send a list without it when the user edits checkpoints (A) or
  feature acceptance (B), and the patch would delete the authored links. No existing check in
  the core would refuse that. The stale check passes because the record did not change, and the
  guards for entries the export alters compare only id and title (`_check_checkpoints` in
  `milestone_proposal.py`) or id and text (`_export_gap` in `record_proposal.py`).
- Research brief. The project brief tells the research partner the shapes: checkpoints with id,
  title and proof, and acceptance with id and text (`research_brief.py`;
  `docs/contracts/research-answer-format.md`). Unless the brief changes, a pasted answer never
  carries the new key, and a person writes it by hand.
- Release number and plugin gate. A new export key is a feature, so under the 0.x rule the next
  release would be 0.7.0. The plugin accepts exporter minors 1 to 6 only (`paseo-etat-major`,
  `server/runner.ts`, `parseVersion`). Its README says `v0.10.0` and newer accept
  `>=0.1.0 <0.7.0` ("Deployment host") and the project research brief needs `>=0.5.1 <0.7.0`
  ("Project research brief"). Every released plugin, v0.10.2 included, would therefore refuse a
  0.7.0 exporter until a plugin release widens the gate. That plugin release must also carry the
  new key through its edit forms, for the reason given under list replacement.

## 7. Recommendation and conditions

Recommendation: build no stored link yet.

- The exit evidence is a reviewer finding a real gap. NetLens now has three milestones with
  checkpoints. The one with tasks, m4, shows no gap when read by eye (section 3).
- The plugin already shows a milestone's checkpoints and its features' acceptance items
  together. Option C makes that comparison easier at the cost of a plugin release only, and it
  is the next step if the maintainer wants one now.
- If a stored link is wanted, prefer option A. Checkpoints can share an item, only milestone
  records change, and feature records and revisions stay untouched. Option B is the better
  choice only if naming every target matters more than that, since checkpoint ids are patterned
  and unique.

An implementation of A or B is additive only if all of these hold:

1. New optional keys only. No key is removed, renamed or retyped, and no rule is added to
   `Acceptance.id`.
2. The marker stays `etat-major/planning@1`, with the schema and `docs/contracts` updated in the
   same change.
3. No stored status and no percentage anywhere. Named never means verified.
4. Records without the new key keep their revision, checked against a pinned literal for a
   milestone with checkpoints (A) or a feature with acceptance items (B).
5. Existing reference fields still reject a fragment. Only the new key reads one.
6. The core refuses a list replacement that leaves the new key off an entry that has it stored
   (exit 2, edit in Git). An entry that sends an empty list removes the links on purpose.
7. Existing NetLens and demo records validate with identical output.
8. The plugin carries the new key through its edit forms in the release that widens its gate,
   and that release ships before the 0.7.0 exporter is deployed.

Tests an implementation must start with:

- pin today's revision of a milestone that has checkpoints (A) or a feature that has acceptance
  items (B) as a literal, and show it unchanged afterwards; `28792dccb53a3d68` also still
  matches; a record that uses the new key gets a different revision;
- an entry without the key goes through `milestone propose` or `record propose` and
  `research roadmap-preview` with identical output; an entry with the key is accepted, a
  reference in it is not refused by the redaction check, and a malformed or unresolved reference
  is refused with the existing error shape;
- `Decision.features` and `Feature.milestones` still reject a reference with a fragment;
- a feature with a repeated acceptance id, or an id the fragment cannot spell, validates with
  unchanged output and revision, and its item stays on the derived list;
- a replacement list that omits the key on an entry that has it stored is refused with exit 2;
- the export names NetLens-shaped items as authored, does not report a feature with no
  milestone, and marks the list incomplete when `omitted` is not empty;
- the schema and `docs/contracts` match the output, and the smoke baseline pin
  (`test_full_baseline_tracks_public_cli_leaves`) is updated if a CLI leaf changes;
- the `CHANGELOG.md` Unreleased entry names the 0.7.0 and plugin-gate consequence.

Open questions for the maintainer:

1. Which option, A, B or C, or none yet? Do NetLens m4 to m6 count as the real milestones with
   checkpoints that practice 4 waits for?
2. Are task acceptance strings in scope? They have no ids, so naming them needs ids or an index,
   which is a larger change. The NetLens tasks already state their links in prose (section 3).
   Should a link go through tasks instead?
3. For A: when a `covers` entry matches no item or a repeated id, or names an item of a feature
   that does not point at that milestone, is that a blocking issue or a warning?
4. For a feature that points at several milestones, is an item named once it is named anywhere,
   or must each milestone name it?
5. How should the plugin word the list? "Not named by any checkpoint" claims less than
   "uncovered".
6. For A or B: is a 0.7.0 release for this alone acceptable, or should it ship with other export
   additions? The plugin release that widens the gate has to come first.
7. For A or B: are both guards against dropped links wanted (the core refusal in condition 6 and
   the plugin carrying the key in condition 8), or is the core refusal enough at first?
8. Should the project research brief ask the research partner for the links, or are they always
   written by hand?
