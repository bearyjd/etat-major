# Plan import

`etat-major plan propose DIR --project P --workspace D` turns a local
[Spec Kit](https://github.com/github/spec-kit) or
[OpenSpec](https://github.com/Fission-AI/OpenSpec) project into a Git patch of new records. It
writes nothing, runs nothing from the folder and makes no network or model call.

```bash
etat-major plan propose path/to/project --project netlens --workspace path/to/workspace \
  --owner maintainer --initiative networking > plan.patch
```

Read the whole patch and the list on stderr first. The [redaction check](#the-redaction-check) does
not find every credential. Then apply the patch from the workspace's Git root, then run
`etat-major workspace validate --workspace D`.

| Option | Meaning |
| --- | --- |
| `DIR` | The project folder that holds `specs/` (Spec Kit) or `openspec/` (OpenSpec) |
| `--from spec-kit` or `--from openspec` | Needed only when `DIR` holds both folders |
| `--only NAME` | Import one feature or change folder. Repeat it for more. The others are listed. |
| `--owner`, `--initiative` | Both are required fields of a task, and neither format has them. Without them no task is written, and the groups are listed. |

## The boundary

- A feature is always `proposed` and a task is always `draft`. No patch has `accepted_by`,
  `accepted_on`, `evidence`, a review field, a milestone or a Decision.
- A ticked box, or `**Status**: Approved` in the source, is a claim and not evidence. The task's
  body says how many items the source ticks. The status stays `draft`.
- Every record's body names its source paths, relative to `DIR`. A task also names the lines of
  its first and last item.
- IDs follow the highest number in the project's `features/` and `tasks/` folders. Running the
  command again after applying a patch proposes new copies, because records are not matched to
  their source.

## What is mapped

| Record field | Spec Kit: `specs/<name>/` | OpenSpec: `openspec/changes/<name>/` |
| --- | --- | --- |
| Feature `title` | `# Feature Specification:` heading in `spec.md`, else the folder name | Heading of `proposal.md` unless it only says "Proposal", else the folder name |
| Feature `problem` | The `**Input**` line | The text under `## Why`, as far as it fits |
| Feature `outcome` | Not set | The text under `## What Changes`, as far as it fits |
| Feature `acceptance` | `FR-`, `NFR-` and `SC-` items with their IDs, then the `Given` items of each user story as `US1-1`, also when nested under an "Acceptance Scenarios" bullet | One item per requirement under `ADDED`, `MODIFIED` or `REMOVED Requirements`, as `R1`, `R2`. The last two start with that word. |
| Task | Each phase in `tasks.md` that has checkboxes. See [task titles](#task-titles). | Each group in `tasks.md` that has checkboxes |
| Task `acceptance` | The checkbox items | The checkbox items |

A record holds at most 20 items, like the other proposal commands. A longer task group becomes
several tasks. A longer list of requirements is cut, and every item left out is listed.

## What is listed instead

stderr starts with `not imported: N entries`, then one line per entry with the source path and,
inside a file, the line number. It covers:

- files with no matching record, such as `plan.md`, `design.md` and contracts;
- sections that still hold text no field took, with the number of blocks left;
- `heading not kept`: a heading whose title no record holds, even when items under it were
  imported. Read these first, because a heading such as "Deferred to version 2" changes what the
  items under it mean. `## Why`, `## What Changes` and the plain `ADDED`, `MODIFIED` and
  `REMOVED Requirements` headings are not listed when their content is imported, because the
  record's fields stand for them;
- checkbox marks other than a space or `x`, such as `[-]`. The item itself is imported;
- `FR-`, `NFR-` and `SC-` items with no text, or whose ID is not followed by a colon or a space,
  such as `FR-001.1` or `**FR-001 [P1]**`. The ID is never shortened;
- items refused one by one: over a limit, a repeated ID, control or formatting characters, or a
  hit in the redaction check (an address, an absolute path, a URL or a credential). The text itself
  is not repeated;
- text that the check recognizes as ending in a credential label with its separator, such as
  `api-key:`, and the heading, paragraph or list item after it. This is best effort: a label and
  its value in two places can still be imported, and
  [the known examples](#the-redaction-check) are not a complete list. An ordinary line such as
  `Rotate these tokens:` also costs the item after it. The check looks past empty items. Under
  `## Why` and `## What Changes` it also looks past checkbox items, which those fields leave out,
  and it can refuse a later paragraph that starts with `:`, `=` or `is` when the label before it
  was left out. An item is refused whole when the check finds a label before a plain sub-item
  joined into it;
- a task group's heading that cannot stand in the task's title;
- folders without a `spec.md` or `proposal.md`, and folders left out by `--only`, each as one line;
- every file of a folder whose `spec.md` or `proposal.md` has nothing to import, while another
  folder is imported;
- `.specify/`, `openspec/specs/` (what exists, not planned work) and `openspec/changes/archive/`
  (finished work), each as one line.

## The redaction check

The check reads the text as written, then again without the marks Markdown puts inside words. It
lets a match through only when all of it is an ordinary relative file name or path, such as
`src/history/schema.kt`, because plans use them on most lines, or an ordinary hyphenated word. It
looks for these and refuses what it recognizes:

- a credential word with a value after `:`, `=` or `is`, such as `api-key: ...`,
  `CLIENT_SECRET=...` or `**access key**: ...`. The words are `password`, `passwd`, `passphrase`,
  `passcode`, `pwd`, `token`, `secret`, `credential` and `bearer`, and `key` after `api`, `access`,
  `private`, `secret`, `client`, `signing` or `encryption`, also written like `clientKey`. This
  includes ordinary sentences such as `password-reset: add a form`;
- a dotted host. `cc`, `java`, `md`, `py`, `rs`, `sh` and `tf` are code extensions and also
  top-level domains, so a file name with one of them may hold no other dot: `setup.sh` is kept and
  `build.example.sh` is refused, and so is a file such as `README.fr.md`. Names with other code
  extensions may hold up to two more dots, as in `vite.config.prod.ts`;
- API routes such as `/system/history` and dotted names such as `minio.default`, which look like
  paths and hosts.

Add refused items by hand. A heading, file name or folder name that the check refuses is printed as
`(withheld)`, with its line where there is one. A change or feature folder, or an OpenSpec spec
folder, named after a host or credential is not imported, because its source path would name it.

The check is best effort and does not find every credential. Read the patch before applying it.
These are known examples of what is still kept. The list is not complete, and other shapes are kept
too:

- a value with no label: a password or key of under 32 characters in no format the check knows, or
  words of lowercase letters joined by hyphens, at any length;
- a long key used as a file name, such as `src/<40 hex digits>.py`, unless it switches often between
  letters and digits;
- a label that is not in the list above, such as `key`, `MY_KEY`, `DB_PASS`, `pin`, `masterKey`,
  `sshKey`, `Authorization: Basic ...`, `session cookie`, or a word in another language;
- a credential word that runs on in letters, such as `passwordHash: ...` or `secretValue=...`;
- a label without `:`, `=` or `is` right after it: `api-key ...`, `api-key -> ...`,
  `password (...)`, `password was ...`, `password[prod]: ...` or `password for prod: ...`;
- a value written before its label, as in `... is the password`;
- a value after a file name and a colon, as in `password.txt: ...`, which reads like a note on the
  file. With `=` it is refused;
- a label and a value in two places, when the label has no separator (the heading `API key`, then an
  item with the value), when a quote, bracket or other mark follows the separator (an item
  `Set "api-key:"`, `(api-key:)`, `[api-key:](x.md)` or `api-key: <!-- x -->`, then an item with the
  value), when the label is in a code or HTML block, when other text stands between
  them, or when they are in different files. A heading is other text, and so is a checkbox item,
  except under `## Why` and `## What Changes` as described above;
- a value whose only label is the folder name or a requirement ID: an item or feature title with
  the value in the folder `db_password`, or `**FR-SECRET**: ...`;
- a value that is itself the name of a folder or file, in the source path;
- a host that looks exactly like a file name, such as `build01.sh` or `example.com.yml`.

## Task titles

A task's title is the folder name and the group's heading, as in `add-login: Phase 1`. The check
reads the joined title, because a folder `db_password` and a heading can form a credential together.
A title it refuses is not written:

- the heading is listed as `group title:` with its line and without its text;
- the title is then `<folder>: Tasks`, or `Tasks for <folder>, group 2` when the folder name itself
  ends in a label. An ordinary folder such as `add-api-key` also loses its phase names this way,
  because `add-api-key: Phase 1` has the same form as a key. The number is the group's place among
  the groups with checkboxes. Add the names by hand;
- a folder name the check refuses in text, such as one of 32 characters or more with digits, is
  written with spaces for `-`, `_` and `.`.

## Titles and research briefs

A project's [research brief](../BRIEF-HANDOFF.md) holds feature titles, and one title it refuses
stops the whole brief. A feature title therefore gets the brief's own check, which also refuses
file names and unbroken names of 32 characters or more:

- a refused heading is listed as `title:` with its line, and the folder name is used;
- a refused folder name is written with spaces for `-`, `_` and `.`, or as `Imported feature` if
  that is refused too, and listed as `folder name:`. The record's source path keeps the original.

The feature's `problem` and `outcome` may still name files. They are not in a project brief, but
`research brief feature:<project>/<id>` prints them, so it can exit 2 and name the record and the
field. Reword that field to get the brief.

## Refused input

These exit 2 with one line on stderr and no patch: a symlink or special file in a folder being
imported, a file that is not UTF-8 or has control characters, a code fence with no closing line, very deep
nesting, anything over the [read limits](../LIMITS.md#enforced-caps), more than 20 folders, a
folder with nothing to import, and an unsafe project ID. Exit 0 means a patch was printed.

## Versions read

Both formats were read in their own repositories on 2026-12-23, then tried on public projects in
throwaway clones. Each patch applied to a copy of the demo workspace, and `workspace validate`
printed `ok`. The three project research briefs were then written from each copy.

| Format | Read at | Tried on | Patch |
| --- | --- | --- | --- |
| Spec Kit | v1.5.1 is the latest release; templates read at commit `571736d35db0f0611f2faf90bc0703f2eb632670` | [grycap/oscar](https://github.com/grycap/oscar) at `566004c1cd6a71859a6fc93c7305853b6fd0a458` | 5 features, 36 draft tasks, 386 entries listed |
| Spec Kit (project made with 0.14.3) | As above | [mnriem/spec-kit-dotnet-cli-demo](https://github.com/mnriem/spec-kit-dotnet-cli-demo) at `100d45108be5fd83d4aa69afb2b7871fbdb29b2e` | 1 feature, 9 draft tasks, 86 entries listed |
| OpenSpec | v2.4.2 is the latest release; templates and parser read at commit `cbd4eddfba9997ad58bdc51c69b3f1d39013a239` | The same repository's own `openspec/` folder | 6 features, 39 draft tasks, 461 entries listed |

None of these files is copied here. The fixtures in `tests/fixtures/plans/` were written for the
tests.
