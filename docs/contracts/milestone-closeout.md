# Milestone closeout comparison

When the work on a milestone ends, compare the wording a person approved with the wording now and
with the recorded evidence. Then print a patch for any wording you want to correct.

```sh
etat-major milestone closeout m3 --project netlens --workspace workspace \
  --repo checkout --prs prs.json --releases releases.json --junit junit.xml
```

The command writes nothing and stores nothing. `--repo`, `--prs` and `--releases` go together.
Without them, only the acceptance and Decisions in the workspace count. `--junit` is optional and
follows [acceptance test evidence](acceptance-tests.md). Closing a milestone, accepting work and
deferring it stay a person's step in Git.

## The approved version

Only a Decision records an approval, and a Decision names features. The command reads the Git
history of the workspace, from `HEAD` and with every merged branch. It uses every Decision and
feature file in that history, not the files and links of today, so an approval still counts after
its feature or Decision was deleted, unlinked or moved out of the milestone:

- **Feature.** Its approved version is the one in the commit that recorded `status: approved` on a
  Decision that was linked to the feature in that same commit, from either side. If there are
  several, the newest counts. A new `decided_on` is a new approval. A rename is not. An approval
  still counts after the Decision becomes `postponed`, `rejected` or `superseded`.
- **Milestone and tasks.** No record approves them. Their approved version is taken from the
  *earliest* commit that recorded such an approval while the feature belonged to the milestone. So
  approving another feature later, or the same one again, does not hide an edit: a milestone's or
  task's wording that was approved again still reads `changed` against the first version. A
  feature's reads `unchanged`, because its newest approval counts. The output names the commit,
  Decision and feature.

One approval is earlier than another only if the later commit contains it. Commit dates do not
count, because they can be set to anything. If approvals were recorded on parallel branches, there
may be no earliest or no newest one. Then the command says that their order is not known and
compares nothing, whichever way the branches were merged. For a feature, an approval recorded after
the merge is the newest again. For a milestone, nothing recorded later settles which was first.

"Now" is the working tree, so uncommitted edits count. Without an approved version the command
gives the reason and compares nothing. That happens when:

- the workspace is not in a Git repository, or its history cannot be read within the limits;
- the clone is shallow, because then the first commit seems to have added everything;
- for the milestone and its tasks, no commit records the approval of a feature while that feature
  was in the milestone and the milestone file existed. This includes a feature that was approved
  first and put in the milestone later, which can still have an approved version of its own;
- for a feature, no commit records the approval of a Decision while it was linked to the feature and
  the feature file existed, for example because the link was added later or the approval is not
  committed;
- approvals were recorded on parallel branches, so the earliest or the newest is not known;
- an earlier version of a Decision, feature or milestone that the answer rests on cannot be read.
  For the milestone that is a version from before its first readable approval, for a feature one
  from after its newest, and for both also one on a parallel branch. A version that cannot be read
  counts against a feature only if a readable version links that Decision and that feature. No
  other approval is used instead. For a task, it is its version in the milestone's approved commit.

History is followed by folder and ID. If the workspace or project folder was moved, or a milestone
got a new ID, versions from before that are not found, and the commit that moved them reads as the
approval.

## Reading the result

Wording and delivery are separate. Evidence names an item by its ID, so a changed item can read
`delivered`, and that does not say which wording was tested or accepted.

| `wording` | Meaning |
| --- | --- |
| `unchanged`, `changed` | The full text is compared. The text shown is redacted and cut at 1,000 characters |
| `added`, `removed` | The field or item exists only now, or only in the approved version |
| `no-approved-version` | Not compared |

| `delivery` | Meaning |
| --- | --- |
| `delivered` | A checkpoint is proven, a task is `done` with a person's acceptance, a feature is `verified` or `released`, or a test that names the acceptance item passed at the current `HEAD` of `--repo`. The test counts for every feature listed that still exists, also one that has left the milestone |
| `deferred` | A linked Decision is `postponed`, so the feature's derived state is `postponed`. A blocked task, a `later` horizon or a rejected Decision does not read deferred |
| `unverified` | Everything else, including merged work that no person accepted. What is recorded is still listed as evidence |

`scope` says whether a feature or task was in the milestone in its approved version: `planned`,
`added` since, or `dropped` from it. `left` means that it was not in that version and is not in the
milestone now, but a Decision approved it in the milestone at another time. Without an approved
version of the milestone, `scope` is `unknown` for every record, also for one that is not in the
milestone now. It is also `unknown` when the file is in the approved commit but cannot be read
there, and when an error in the workspace may hide the record now. In that last case nothing is compared, and `reason` says so. A file that cannot be
read never reads as `added` or `dropped`, or as a record that no longer exists. Unreadable files of
the approved commit without a row of their own are named in `unreadable_approved`, because they may
have been in the milestone. A milestone has no `delivery` of its
own, and there is no total or percentage. A feature that was approved in the milestone at any time
is listed, also when its file is gone. One that no Decision approved has no approved wording.

Acceptance items of a task have no IDs. They are lined up in order by their text, so a reworded item
reads `changed`, and an item that was moved can read as removed and added.

The text of a feature file below the frontmatter is not read, so it is not compared.

## The patch

`--format json` lists `proposals`: the current wording as
[milestone and record proposals](planning-roadmap.md#milestone-proposals-and-stale-data), one per
record. Save one, edit its text and pass it back:

```sh
etat-major milestone closeout m3 --project netlens --workspace workspace \
  --wording milestone.json --wording feature.json > closeout.patch
git apply --check closeout.patch
```

With `--wording` the command prints only the patch and reads no evidence. It accepts new text for a
milestone's `outcome` and checkpoint titles, and for existing acceptance items of its features and
tasks. It refuses every other field, and any change to the number, order or IDs of items or
to a checkpoint's proof. Task items have no IDs, so a task's list is refused when the text of an
existing item stands at another place. An item that is both moved and reworded cannot be told from
new text, so check the patch for that. It cannot set `done`, acceptance, a review or a Decision. As in
`milestone propose` and `record propose`, a done task and an accepted feature are refused, and a
record that changed since is refused as stale (exit 1). Such records, and text that those commands
cannot edit, are left out of `proposals`: edit the file in Git instead. A title is not settable
either. Text you write is yours: the command does not judge whether it is true.

## Skipping it

Closeout is optional. No record says whether it was done, no command or state depends on it, and
differences do not change the exit code. The output says so, with `closeout: not-recorded` in JSON.
The loopback Planning page says the same under a milestone whose checkpoints are all proven.

## Exit codes and limits

Exit 0 is a completed comparison, whatever it shows. Exit 1 means that the workspace has validation
errors (the comparison is still printed) or that a `--wording` file is stale. Exit 2 is a usage
error, such as an unknown milestone.

A comparison covers up to 100 features, 100 tasks and 20 acceptance items per record. It lists up
to 20 references per line and reads up to 200 changes per Decision. [Limits](../LIMITS.md)
says when a merge counts as a change. Reading the Git history stops after 60 seconds, 4,000 Git
calls or 128 MiB of record versions and folder listings. Then `reason` says that the history needs
more than the limit, and nothing is compared. Records are read together, so features and
Decisions that have nothing to do with the milestone cost no calls of their own, but their versions
count for the time and size limits. [Limits](../LIMITS.md) names the exceptions. A record version
that Git cannot read, for example because its stored object is damaged, counts as unreadable for that
record only.
`omitted` counts the records and items left out. `unreadable_approved` names up to 100 records. JSON follows [the CLI contract](cli-json.md) and
[this schema](schemas/milestone-closeout.schema.json).
