# Planning and Fleet

Planning shows the recorded intent and evidence for one configured project.
Features link to the components and tasks explicitly named in the workspace.
Component rows show repository-relative ownership declarations and parent links.
The board status and evidence rungs use the same rules as the CLI.

## Open Planning in Paseo

Use the [État-major plugin for Paseo](https://github.com/bearyjd/paseo-etat-major)
for the native Planning, Discover, and Milestones views. On the selected
Paseo host, set the plugin's executable, intent workspace, and project.
Use a plugin release that supports the pinned exporter version. See the
[deployment handoff](NEXT.md) for the verified combination and rollout status.

For a NetLens rollout, record the approved plugin tag and exporter version,
the current plugin tag, and the executable, workspace, project and optional
recording settings privately. Keep the prior exporter installation available.
If the exporter changes, install the candidate alongside the prior exporter.
Install or update the approved plugin instance to its compatible published tag,
then select the pinned executable in its settings. Use the instance's runtime ID
when operating on a separate project installation.
Check Planning, Discover, and Milestones in Paseo, including recorded evidence,
and open and return from an existing linked session if one is configured.
If any applicable check fails, restore the previous plugin tag together with
its exporter and settings, then verify the prior views before continuing.

The plugin consumes the CLI exports directly. With plugin v0.9.0 and exporter
v0.5.1, choose **Generate project brief** in Discover, review it, then choose
**Copy brief**. Use the terminal to import findings and preview the proposed
roadmap patch. See the [research workflow](contracts/research-answer-format.md).
For the browser Discover and Fleet views, run the loopback service below.

## Run locally

Install the optional web extra from a local checkout or wheel. The core CLI
can be installed independently.

```sh
pip install '.[web]'
etat-major serve --workspace workspace --project netlens
```

Open `http://127.0.0.1:8765/` on the machine running the service. Use
`--port` to select another loopback port. The server snapshots the inputs at
startup. After changing a record or replacing an artifact, select **Update Planning**
or **Update Fleet** to reload the same configured local inputs. Both views
share the new snapshot and show its load time. Existing record errors and
invalid sources can remain while other data updates. An update that cannot load
the project, introduces a record error, or makes another source invalid keeps
the previous snapshot and displays a brief reason. If there are over 512 record
errors, a change to the excess diagnostics can also cause an update to be refused.
Restart the service to change its configured paths, project, or port. Open the
page again if its Update link was loaded before a service restart.

| Option | Input |
| --- | --- |
| `--components` | Component YAML for the configured project. Defaults to `workspace/components/PROJECT.yaml`. A complete seed file can be viewed as a proposal. A proposal delta that relies on existing parents needs to be resolved in the workspace first. |
| `--graph` | Recorded Floorplan graph JSON. |
| `--trail` | Recorded Trail wiring JSON. |
| `--source-revision` | Trusted full Git commit SHA of the selected source snapshot. |
| `--floorplan-revision`, `--trail-revision` | Trusted full Git commit SHA for each respective recording. |
| `--immutable-source` | Directory of an immutable export of the selected revision, maintained by the operator. |
| `--prs` | Recorded pull-request JSON. |
| `--releases` | Recorded release JSON. |
| `--repo` | Local repository for read-only Git history and release containment. |
| `--meute` | [Recorded Meute snapshot](contracts/meute-recording.md) for the configured project. |
| `--manual-review` | [Manual Anthropic API review descriptor](contracts/manual-review.md) for an existing task. |
| `--execution-links` | [Recorded execution links](contracts/execution-links.md) for matching tasks. |
| `--junit` | [Recorded JUnit XML](contracts/acceptance-tests.md) whose tests name acceptance items. |
| `--junit-revision` | Full Git commit SHA at which the `--junit` file was recorded. |
| `--codeman-origin` | Optional trusted HTTPS origin used to display Codeman session URLs. |

**Understand** opens the component inspector at `./understand`. Follow a component to an owned file and select a symbol to inspect its recorded callers and callees. The inspector uses the same refreshed snapshot as Planning and Fleet. Excerpts require an immutable source export and matching source and Trail revisions. Leave `--immutable-source` unset for a working tree. Revisions apply to the recording bytes loaded at startup. After a refresh replaces a recording, its revision is unknown and changed Trail recordings have no excerpts. Restart with the matching revisions to establish a new baseline.

**Recordings differ from the repository HEAD** appears at the top of Planning and
Understand when a usable Floorplan or Trail recording has a revision
(`--floorplan-revision`, `--trail-revision`) other than the `HEAD` of `--repo`. It
names the recording, both revisions, the facts that may be out of date and the step
to refresh it: `etat-major floorplan refresh` ([Floorplan runner](FLOORPLAN-RUNNER.md))
or `run_trail()` ([Trail adapter](contracts/trail-adapter.md#building-a-fresh-local-graph)).
A person runs that step and restarts the service with the new revision. To keep
excerpts, also update `--source-revision` and `--immutable-source`. Different
revisions do not prove that a fact is wrong or which revision is older.
With no known revision or no readable `HEAD`, the recording is listed as not
compared. A match shows nothing. `HEAD` is read when the snapshot loads, so select
**Update Planning** after new commits. Pull-request, release and Meute recordings
carry no repository revision and are not compared. The JSON exports are unchanged.

Missing or invalid optional inputs are listed under Sources. Planning shows
details for diagnostics attributed to the selected project and counts for
shared decision and research diagnostics. The shared counts are reported
separately from the project diagnostic limit and omit shared record names
and details. A valid component file can establish that a linked declaration
is present or stale. A missing or invalid file leaves the link unverified. Seed rows marked
`inferred_from_gradle` appear as proposed. Ownership paths show declarations.
The root build's `**` catch-all can own files outside named modules, so full
ownership coverage would not imply module-level precision.

Each feature lists its architecture links in two groups: **Planned (new)**, and
**Existing code (modifies, uses)**. A link shows its relation and the state
`etat-major trace` computes for the same recordings:

| State | Meaning |
| --- | --- |
| `built` | A `new` target is in the recorded graph or wiring. |
| `gap` | A `new` target is not in the recording. |
| `existing` | A `modifies` or `uses` target is in the recording, or a component is declared in the component model, whatever the relation. |
| `stale` | A `modifies` or `uses` target is not in the recording, or a component is not declared. |
| `unverified` | No usable recording or component model was supplied for this kind of link. |

These states compare intent with recordings. None of them is progress, which
comes only from task evidence. Planning reads the workspace component file by
default, while `trace` needs `--components`, so pass the same file to compare
the two. The page lists the first 20 links of a feature and counts the rest by
state. Links to another project are counted without their name. The JSON export
is unchanged: it has no such count and no 20-link cap.

Each task lists what it depends on and what needs it, with each task's derived
board state and links to the tasks on the page. **Blocked by** names the unmet
dependencies of a blocked task. A task blocked by its own record says so.
**Dependencies** lists every linked task of the project once, after the tasks it
depends on. Tasks in a dependency cycle, or depending on one, follow under
**No order**. A dependency with no loaded task record shows as `missing` without
a link, and validation reports the cause under Sources. The view is read-only
and stores nothing. It uses the [roadmap export limits](contracts/planning-roadmap.md)
(100 tasks, 20 dependencies per task) and says when they may hide a dependency.

**Missing checkpoint links** lists the project's milestones without checkpoints
and the checkpoints that no task record names in its `checkpoint` field.
Checkpoint evidence is read only from linked tasks, so nothing recorded can
count for an unlinked checkpoint yet. That includes `acceptance` checkpoints:
they need a linked task that is `done` with `accepted_by` and `accepted_on`,
not acceptance recorded elsewhere. Being listed does not mean the work is
missing or failed, and a linked checkpoint can still be `unverified`. Each list
stops at 100 rows and counts the rest. The list is derived on each load, stores
nothing, is not a status or a score, and is not in the JSON export. It appears
only when there is something to list, and says when task or milestone records
have problems that may hide a link.

When every checkpoint of a milestone is proven, **Checkpoints** adds that its closeout is not
recorded and that skipping it blocks nothing. `etat-major milestone closeout` compares the approved
wording with the result. See the [closeout contract](contracts/milestone-closeout.md).

## Changes since review

A record can change after a person approved it. Discover shows this for research with
`status: reviewed` and for approved, rejected and postponed Decisions. Planning shows it for
features and tasks with `accepted_by`. Other records show nothing about it.

| Shown | Meaning |
| --- | --- |
| Unchanged since commit … | The file reads the same as in the commit that recorded the review. |
| Changed since commit … | It differs. Open **Show what changed** for the changed lines. The page says when some edits are not committed. |
| unverified | Git cannot tell, and the page says why: no repository, a review that is not committed, a shallow history, an unreadable file or version, several matches, or a limit. |

The commit is found from the record's own review fields: the status (research and Decisions)
with `reviewed_by` and `reviewed_on`, `decided_by` and `decided_on`, or `accepted_by` and
`accepted_on`. It is the commit from which every later version of the file holds the same
values. Recording the review again with another value, or withdrawing and recording it again,
starts from the newer commit.

Renames are followed by record ID first, then by similarity. This includes a move to another
project or workspace folder. The result is `unverified` when Git shows more than one possible
earlier file, or when a file that is no longer in use, with the same record ID in any project or
workspace folder, already held the same review. That is how a rename split over two commits
reads, one that adds the new file and one that removes the old. So does a commit that renames a
file with a new record ID and an edit too large for Git to match the two. An unrelated record that was
removed or moved can cause it too, if it held the same review values.
Any result from a history that was cut off, such as a shallow clone, is also `unverified`.

Discover and Planning share one limit on Git calls and time. Each first gets an equal share, so
many reviewed research records cannot use up what accepted features and tasks need. What is left
then goes to the records that were not reached. Records that Discover does not list are not
compared.

What it cannot see:

- An edit made in the same commit as the review, which includes a squash merge that joins them.
- A rename that also changes the record ID and is spread over two commits. The commit that added
  the new file then counts as the one that recorded the review.
- What a hidden value was. Links, paths and some well-known token formats are redacted, so a
  changed line can look the same on both sides. Line-ending changes are ignored.

The redaction is best effort, not secret scanning. Other secrets and private details in a changed
line, such as passwords, API keys, bearer tokens, private keys, email addresses and host names,
are shown as written on the page and in the export. Check a diff before you share it.

The repository is the nearest one at or above `--workspace`, not `--repo`. Git runs read-only
with the hardened settings, nothing is stored, and no review is changed or withdrawn. See
[LIMITS](LIMITS.md) for the caps and the [export contract](contracts/cli-json.md#review_changes)
for the JSON.

## Diagrams

List Mermaid files in the project's vision file (`visions/PROJECT.md`):

```yaml
diagrams: [diagrams/latency-flow.mmd]
```

The page draws each one under **Diagrams** and always includes its escaped source. The
source is what you see in a tab that allows no scripts, such as a frame with a bare
`sandbox` attribute. A frame with `sandbox="allow-scripts"` draws the diagrams, and its
origin stays opaque.

- The page shows the first 10 diagrams and counts the rest. Each file may have at most 48 KiB,
  and at most 50,000 characters as shown, which is Mermaid's limit. A tab counts as up to four
  spaces, and an escaped character or a redaction as the text that replaces it.
- A missing, oversized, symlinked, empty or non-UTF-8 file gets a message with its name.
  So does a diagram that Mermaid cannot draw, and its source stays open. These messages do
  not block **Update Planning** and are not in the JSON export, which is unchanged.
- Locations and tokens in the source are redacted as in other fields, and the page says so.
  That covers URLs and text such as `/api/scan`, also in a label like `a[/api/scan]`, and
  can keep a diagram from being drawn. Only a complete slanted shape with no other slash in
  its text, such as `a[/Input/]`, keeps its slashes, so a single name there is shown.
- Links, click handlers, images and HTML labels in a diagram do nothing. Directives and
  front matter cannot change the security settings.

Mermaid 13.0.0 (MIT) ships inside the package and is served from the loopback server. Its
license, source URL and hash are in `src/etat_major/vendor/mermaid/`. A browser may keep this one
file, because its address holds the release and changes with it. Pages and data keep `no-store`.

Safeguards, in order:

1. Mermaid runs with `securityLevel: "strict"` and no link schemes. It ignores those keys
   in diagram text.
2. The drawing is parsed as an inert SVG document. Only listed SVG elements are kept, and
   event attributes and links that leave the page are removed. It then goes into a shadow
   root in a clipped box, so its styles cannot reach or cover the page.
3. A page with a diagram to draw adds `script-src 'self'` to the policy, and nothing else.
   There is no `unsafe-eval`, inline script or remote origin, and images, fonts and
   connections stay blocked. `'self'` is used because the page can also be served through a
   proxy prefix, and because one rendered snapshot answers many requests, so a nonce would
   repeat. Pages without a diagram to draw keep the earlier policy.
4. Styles need no new exception. The policy already allowed inline styles for the page's
   own style block, and Mermaid's drawings use the same allowance.

A diagram can still be slow to lay out, which can hold up its own tab.

## JSON and recorded evidence

The same view is available as JSON at `/project.json`. Both routes use the
startup configuration. The browser page includes its styles inline and uses
fragment links for task navigation.

To include Meute evidence, start Planning with `--meute path/to/snapshot.yaml`.
Sources shows the capture time. A report with an explicit key matching an
existing task in the project appears under that task's Generated evidence
with its reference, timestamp, and outcome. Reports without a matching task
appear in Sources. A valid snapshot appears as `meute` in `/project.json`.
In Planning, an unlinked report whose key belongs to another project appears
without that key. Meute evidence fills only the Generated rung.

With `--manual-review path/to/review.yaml`, that task's Generated evidence
includes the labeled manual review alongside recorded Meute reports. A valid
descriptor appears under `manual_review` in `/project.json`.

With `--junit path/to/junit.xml`, **Acceptance test evidence** lists each acceptance item
with the tests that named it, their result and their revision, and
`/project.json` carries `acceptance_tests`. Only results at the `HEAD` of `--repo`
count as current. A pass is not human acceptance and changes no state. See
[acceptance test evidence](contracts/acceptance-tests.md).

Configured execution links appear under **Recorded handoff context** on the
matching task and in `execution_links` in `/project.json`. Copy a session URL
or job reference to use it outside the sandboxed tab. Each handoff also shows a
copyable return URL such as `http://127.0.0.1:8765/planning#task-netlens-0042`.
Use it from a Codeman terminal link to return to the task. Codeman preserves the
path and fragment but matches saved tabs by protocol and loopback port. If
Planning and Fleet share a port, the task can open in the saved Fleet tab. Give
the views distinct service ports when preserving their separate tab identities
matters.

## Copy a task's context

Each task has a **Context pack**: one block of Markdown with the goal, acceptance items,
linked decisions with the options not chosen, cited research, constraints, evidence so far
and open questions. Open it, read it, then select and copy the text. The page has no copy
button and runs no script for it. Nothing is sent, started or queued.

The same text comes from the command line:

```bash
etat-major task context task:netlens/0042 --workspace path/to/workspace
```

Add `--repo`, `--prs`, `--releases` and `--junit` to include the same evidence as this page.
Text copied from a record is always on a line that starts with `>`, below the name of the
record. The page shows up to 50 packs, open tasks first, within [size limits](LIMITS.md);
other tasks show the command. See the [contract](contracts/cli-json.md#task-context-markdown).

## Discover page

`GET /discover` is a read-only page of the research and decisions in the
workspace, including rejected decisions with their rationale and alternatives.
Research and decisions are not scoped to a project, so all are shown with the
project and features they link to. Each record shows its own status and
provenance badges, and each finding is marked `sourced` or `unsourced`. Source
URLs are plain text, never links. A citation badge only means the citation
resolves. Review means a person edits the record file. A banner reports how
many decision or research files failed to load, and says when a rejected
refresh left the previous snapshot in place. `?q=` filters decisions by text
(at most 128 printable characters; anything else gives HTTP 400). The
Planning page links to Discover only when there is something to show, which
includes a feature to brief. The data
is not part of `/project.json`.

With a project vision, Discover shows a copyable competitor research and
roadmap brief. It asks an external research tool for sourced findings and
separate feature and milestone drafts. The same brief is available from
`research brief project:PROJECT`. See the [answer format](contracts/research-answer-format.md)
for research import and the `research roadmap-preview` command, which validates
the proposed records and prints a patch for review. The feature-comparison and
market briefs (`--type comparison` and `--type market`) are written by the CLI
only. A finding that carries a `capability` shows it next to its source.

**UI and UX findings** groups findings whose recorded source has kind `ux` by
the features whose records cite them in `research`. A reference to a whole
record (`research:0007`) links all its UX findings, and `research:0007#f1` links
only that one. A finding cited by two features appears under both. The rest are
under **Not linked to a feature**, or **Linked only to features of other
projects**, which are not named. Nothing is guessed from the text, and links
through a Decision are not followed. Each entry keeps its source or `unsourced`
label and the review status and provenance of its research. A finding whose
source URL has no recorded kind cannot be recognized as UX and stays under
Research. The page shows up to 50 entries and counts the rest.

The page also shows a research brief for each feature of the served project, up
to 20, in a read-only text box. It is the text `research brief` writes (findings questions, approaches, clarifying
questions and the UX checklist), with the same redaction check; a refused field is named, and neither the brief nor the
title is shown. A duplicated feature ID gets no brief. A feature whose text or
brief is over 8,192 characters is left to the CLI. When the page would be too
large, the diffs under [changes since review](#changes-since-review) are dropped first, then the briefs, then the review checklists, then the UX groups, and last the rest of the changes since review. The Discover page runs no script, so select and copy the text yourself, and
read it before it leaves your machine. Importing the answer stays a CLI step.
Unreviewed research gets a short review checklist; marking it `reviewed` is
still your own edit of the record file. Briefs are in no export.

## Portfolio page

`GET /portfolio` is a read-only page of every project in the workspace: vision,
Now, Next and Later milestones, checkpoint states, blocked tasks and record
errors. Planning links to it. A project with no records or only invalid ones
still has a card, so it does not hide the others. Component files are not
checked there.

Evidence is configured for one project. Its card shows the same states as this
page. In the other projects, checkpoints that need a commit, pull request, check
or release read `unverified`, and the page says why. To see their evidence, start
another service with that `--project`. Acceptance is part of the task record, so
it counts in every project.

The page lists up to 50 projects and 20 milestones, blocked tasks and record
errors per project, stays under 256 KiB, and says what was cut. The order is not
a ranking, and nothing is scored or added up across projects. **Update
Portfolio** reloads the snapshot of all the pages. A new error in another project,
or in any vision, appears on the card and does not refuse the update. The data is
in no export. See the [design](PORTFOLIO.md).

## Share chosen milestones

`etat-major export snapshot` writes the milestones you pick to one HTML file that
anyone can open without État-major:

```bash
etat-major export snapshot --workspace path/to/workspace --project netlens \
  --milestone m4 --milestone m5 --out roadmap.html
```

Add `--repo`, `--prs` and `--releases` to show the same states as this page. The file
is a copy and never updates; its source revision tells an old copy from a new one. Read
it before you send it. The [contract](contracts/cli-json.md#export-snapshot-html) lists
what is shown and what is always left out.

## Add a legacy Codeman Planning tab

Historical setup for the Codeman pilot. The current session host uses the [Paseo plugin](#open-planning-in-paseo).

1. On the Codeman server machine, start the loopback service.
2. Open the chevron beside **Run**, then select **Web / URL** and **Add dashboard…**.
3. Name the tab **Planning** and enter `http://127.0.0.1:8765/`, or use the
   configured port. Keep **Open sandboxed** enabled and save.

Use Codeman’s **Test** to check loopback reachability from its server. Open the
saved tab to verify that the sandboxed browser can render the page and follow
its task and component links.
[Codeman Web Tabs documentation](https://github.com/Ark0N/Codeman/blob/master/docs/web-tabs.md)

## Add a legacy Codeman Fleet tab

Add a second **Web / URL** dashboard named **Fleet** with
`http://127.0.0.1:8765/fleet` or the configured port. Keep **Open sandboxed**
enabled. Fleet reads the same optional `--meute` snapshot as Planning. It
shows the capture time, recorded reports and outcomes, and links to matched
Planning tasks inside the same tab. Those links use the `/planning` alias so
they work when Codeman serves Fleet at the Web Tab root. Use **Update Fleet**
after replacing the snapshot. Meute's native UI is where you operate jobs.

## Local verification

For the current rollout, see the [deployment handoff](NEXT.md). The
[read-only runbook](DEPLOYMENT-READ-ONLY-RUNBOOK.md) covers loopback staging
and the historical Codeman tab checks.

During pilot verification, Chromium rendered the installed wheel from a separate working directory inside
an iframe at a simulated `/webview/recorded/` prefix. The frame had an opaque
origin. At 1440 × 1000 and 375 × 812, the page fit the viewport and the
keyboard and fragment links reached the recorded component, its feature, and
the linked task evidence. The run used a real NetLens Floorplan graph, recorded
Trail wiring, and a component proposal seeded from that workspace.
