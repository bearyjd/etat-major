# Playbook: run the research-to-roadmap loop on another repository

This is the loop the maintainer ran by hand for the first time on 2026-12-18, written so it can be repeated on any repository that has an État-major workspace. Nothing here is automatic: a person starts every step, and État-major starts no agent and makes no network call. See [ROADMAP-PRACTICES](ROADMAP-PRACTICES.md) for why the loop looks like this and [BRIEF-HANDOFF](BRIEF-HANDOFF.md) for the proposal to shorten its first hop.

## What you need

- A workspace in the target repository, by convention `docs/etat-major/` with `visions/`, `features/`, `milestones/`, `decisions/` and `research/`. Check `etat-major workspace validate --workspace <dir>` first.
- An exporter on the machine that runs the plugin, installed per version and pointed to by the plugin settings (see [DEPLOYMENT-READ-ONLY-RUNBOOK](DEPLOYMENT-READ-ONLY-RUNBOOK.md)). The Paseo plugin accepts a fixed exporter range, so when the exporter's minor version changes, release the plugin range first.
- A research partner you read yourself. ChatGPT is the preferred one, especially for Reddit. The handoff stays manual.

## The loop

1. **Brief.** Generate the project brief (plugin Discover, the Discover page or `etat-major research brief project:<id>`). Read it before it leaves the machine. It holds the vision, goals, features, decisions and milestones.
2. **Handoff.** Paste it into the research partner yourself. Ask for the format the brief names: findings as `### F<n>` blocks with `Source URL`, `Date`, `Kind` and `Evidence`, then approaches, at most five clarifying questions, a prioritization rationale and one JSON object of draft `milestones` and `features`.
3. **Answer.** Save the whole answer. Open the cited links yourself before you rely on any finding.
4. **Rehearse on a disposable copy.** Never import into the live checkout first. Copy the workspace directory to a scratch location and run steps 5 to 7 there.
5. **Import.** First `etat-major research import <answer-file> --workspace <copy> --preview` to print the patch (it picks the next free ID and writes nothing), then `etat-major research import --workspace <copy> --id <next free four-digit id> <answer-file>`. Findings become `ai-generated` and `unreviewed`. A finding with no source date is flagged as missing it, so treat it as unsourced. Pass the file the findings only, with no prose, so local paths and other chatter never enter Git.
6. **Link features to research.** The answer's JSON usually has no `research` links, so each feature lands with `research: []` and the chain Research → Feature is not recorded. Add `research:<id>#<finding>` links (for example `research:0094#f2`) to each feature, only for findings that support that feature's own claim. The builder refuses a link that does not resolve.
7. **Preview.** `etat-major research roadmap-preview <json> --project <project> --workspace <copy> > patch`. It writes nothing. Check that it applies, that `workspace validate` passes afterwards, and that the reverse patch restores the tree.
8. **Apply on a branch in the real repository.** Use a separate git worktree cut from the default branch, so the person's checkout and its uncommitted work are untouched. Import there, rebuild the patch and compare it with the rehearsed one, then apply and validate. Leave it uncommitted for review.
9. **Review.** `etat-major research review propose` turns the reviewer's own checks into a patch (reviewer, date, evidence classes), and `etat-major decision propose` turns the reviewer's own decision fields into a `proposed` Decision. Both print a patch and write nothing; the person sets `status: reviewed` and records the decision themselves ([contract](contracts/research-decision-proposals.md)). The maintainer verifies citations, decides what to adopt, trims what is not needed and commits. Features are written as `proposed`, milestones have no stored status and every checkpoint is `unverified` until proof exists. Only a human records a Decision or acceptance.
10. **Refresh.** After the reviewed change reaches the configured workspace, refresh Discover and Planning to see it across Now, Next and Later.

## Things that went wrong, and the fix

| Trap | Fix |
| --- | --- |
| `git apply` run from `docs/etat-major/` printed "applied" and changed nothing. The patch paths are relative to the workspace root, and git silently skips paths outside the current subdirectory. | Run it from the repository root with `git apply --directory=docs/etat-major patch`. Then check `git status` shows the new files. |
| The default branch is not always `main`. | Read `origin/HEAD` before you cut the worktree. |
| Importing into the live checkout changes `research/` on whatever branch it is on, next to unrelated uncommitted work. | Always rehearse on a copy, then use a worktree. |
| The answer's prose can hold local file paths and links. | Save only the `### F<n>` blocks and the JSON. |
| A first milestone in the answer repeats an existing phone check. | Compare the draft with existing milestones and tasks before adopting it, and trim. |
| After a new exporter install the plugin says the binary is unavailable. The install was made under a umask of 002, so the executable and its directories were group-writable, and the plugin refuses an executable or a parent directory that others can write. | Run `umask 022` before you create the virtual environment. To repair an existing install, run `chmod -R go-w <install dir>`, then reload the plugin. `find <install dir> -perm /022 -not -type l` should print nothing for the executable and its directories. |
| The next free research ID is not obvious. | List `research/` and take the next number. The importer refuses an existing ID. |

## Releasing État-major or the plugin around the loop

- Read the tags and releases before you pick a number. Another session may already have cut the version you meant to use. A published tag is never moved or reused.
- The versioning policy in the changelog decides the number while the major version is 0: new features and breaking changes raise the minor version.
- Order: widen the plugin's accepted exporter range first, then tag the exporter, then switch the host: plugin update, then exporter settings with a backup and a rollback line. Install each exporter version into its own virtual environment under `umask 022`, so the plugin accepts the executable, and keep the previous version's environment in place for rollback.
- The maintainer tags the exporter, as [RELEASING](RELEASING.md) says. Stage only the files you mean to commit, so no scratch file rides along into a release.
- An automated merge can be blocked by the session's permission check. If so, report it and let the maintainer merge. Do not look for another route.

## Working hygiene on a shared machine

- Put scratch work in the session's scratchpad, and keep one clone and one virtual environment at a time. A full inode table, not a full disk, stopped one run, and it shows up as "no space left" even with free space.
- Remove worktrees and merged branches when you finish. Before you delete a branch, check that its tip is in the default branch or equals a merged PR head.
- Record the live state in `NEXT.md` without a hostname, and say plainly what has not been checked on a device.

## What a person must still do

Review sources, decide adoption, commit and merge, tag releases, register publishing identities, switch the live host and do the phone check. No agent can record these.
