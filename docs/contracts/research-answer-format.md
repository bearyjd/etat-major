# Manual research answer format

`etat-major research brief feature:<project>/<id> --workspace D --out FILE` writes
a Markdown prompt for human review. It includes the Feature's project, title,
problem, desired outcome, and optional `research_questions` list. If the list is
empty, the prompt asks about the problem and outcome or falls back to the title.
It then asks for two or three approaches with trade-offs, at most five clarifying
questions (their own section, not findings, never imported) and the UI, UX and
workflow checklist for the feature's screens or flows (Kind: ux). The checklist is the
same text the project brief uses. The feature brief carries no roadmap JSON.

For competitor research across a project, run
`etat-major research brief project:PROJECT --workspace D --out FILE` or copy
the project brief in Discover. It requires `visions/PROJECT.md` and adds the
project's vision, goals, and up to 20 features, decisions, and milestones per
section. The external researcher returns importable findings separately from
feature ideas and draft Now, Next, and Later milestones. Paste only the findings
into the import command. Save the separate roadmap JSON as described below.

`--type` selects one of three project briefs. All three use the same project context and the
same redaction check, and you paste and import each one by hand. A `feature:` brief refuses
the option.

| `--type` | Asks for |
| --- | --- |
| `competitor` (default) | The brief described above, unchanged when the option is omitted |
| `comparison` | A table of capabilities against products. Every filled cell cites a source and comes back as one finding with a `Capability` line |
| `market` | Users and jobs, segments, pricing and positioning, in the answer format without `Capability` |

The `comparison` and `market` briefs ask for every claim to start with one label: Shipped,
Publicly announced, User requested or Inferred. The label is part of the claim text. The
importer does not check it, so check it when you review the sources. Neither brief asks for
a roadmap JSON.

## Preview a proposed roadmap

The JSON uses the two arrays shown below. Use provisional IDs that are free
in the workspace. The preview assigns the project and the feature status
`proposed`. Research and milestone links are optional. When linking a finding,
substitute the real research ID you chose during import. Milestones may have
an optional ISO `target_date` and up to 20 optional `checkpoints`. A checkpoint has an `id`, a
`title` and a `proof`: one of `commit`, `pr`, `check`, `release` or `acceptance`. It records the
step and the kind of evidence that would close it. It has no status field, so it stays
`unverified` until that evidence exists. Planning and the exports do not show checkpoints yet.

```json
{
  "schema": "etat-major/roadmap-proposal@1",
  "milestones": [
    {
      "id": "m4",
      "title": "Explain changes during a scan",
      "horizon": "next",
      "outcome": "Users can see when a local host stops responding and recovers",
      "checkpoints": [
        {"id": "c1", "title": "Timeout and recovery rows render in order", "proof": "pr"},
        {"id": "c2", "title": "Maintainer accepts the timeline on a phone", "proof": "acceptance"}
      ]
    }
  ],
  "features": [
    {
      "id": "0098",
      "title": "Local host event timeline",
      "problem": "A latency graph alone can obscure timeouts",
      "outcome": "Show when a local host times out and recovers",
      "milestones": ["milestone:netlens/m4"],
      "research": ["research:0007#f1"],
      "acceptance": [{"id": "a1", "text": "Show the timeout and recovery in order"}]
    }
  ]
}
```

The optional `schema` key must be exactly `etat-major/roadmap-proposal@1`; any other value or
type is refused with an error naming `schema`. A file without it is the legacy shape sent by
Paseo plugin v0.10.4 and earlier. It is still accepted and gives the same patch. New producers
should send the key.

Run `etat-major research roadmap-preview PROPOSALS.json --project netlens --workspace D > roadmap.patch`.
The command accepts up to 20 proposals per array in a JSON file of up to 64 KiB.
It validates the proposed records, checks for ID collisions and unresolved or
ambiguous links, and prints a patch containing new files relative to the workspace root.
Accented text is written as readable Unicode, and characters that may not show as
themselves keep their escapes; see
[How patches show text](planning-roadmap.md#how-patches-show-text).
The preview itself leaves the workspace untouched. Generate it against the
workspace revision where you intend to apply it, and rerun the preview if that
workspace changes. Review and apply the selected changes from the workspace
root, then run
`etat-major workspace validate --workspace D` and inspect the roadmap in Planning.

After the import, check the sources and record the review with
[`research review propose`](research-decision-proposals.md#research-review-propose-file---workspace-d),
and write a Decision with `decision propose`. `research import --preview` prints the patch an
import would create without writing it. All three print patches and write nothing; see
[Research and decision proposals](research-decision-proposals.md).

## Import the research findings

Use one block per finding. Start each with `### F<n>`, where `n` is a unique
positive integer without leading zeroes. Include every field below once in the order
shown, with one line per field. Blank lines may separate blocks. Paste the blocks
without an introduction or code fences.

~~~text
### F<n>
Claim:
Source URL:
Date:
Kind: reddit|github-issue|docs|article|store-review|ux|other
Evidence: firsthand|author|secondhand|opinion|unverified
Conflicts:
Not verified:
~~~

A block may end with one more line, `Capability:`, directly after `Not verified:`. It names
the capability a feature-comparison finding is about:

~~~text
Not verified:
Capability: Background scan
~~~

Capability is a single line of at most 80 characters. It is stored as `capability` on the
finding. Leave the line out, leave it blank or write not found when it does not apply, and
nothing is stored. The import refuses a value that is too long, holds a forbidden character
or fails the brief's redaction check (paths, host names, addresses or credentials). The error
names `Capability` and the line, and does not repeat the value. An unsourced cell is flagged
like any other finding without a dated source. Discover shows the capability next to the
finding; the Discover JSON export does not include it.

Enter one listed value each for Kind and Evidence. Use a full HTTP(S) Source URL
and a publication Date in YYYY-MM-DD format. Use Conflicts for a comma-separated
list of other finding headings such as `F2, F3` or for a short description of
conflicting views with their URLs. Use Not verified for details that need
follow-up. When information is missing, do not invent threads or citations; write not found instead.
Source URL, Date, Conflicts, Not verified and Capability may also be left blank.

`etat-major research import FILE --workspace D --id NNNN` imports at least one
finding into `research/NNNN-chatgpt-research.md`. It refuses an existing ID and
reports malformed input with the file, field and line number. Field values reject
control, format, line-separator, paragraph-separator and private-use characters,
as well as raw angle brackets. Human-only lifecycle fields are reserved in
structured metadata. Their names may appear in prose.

Imports use `status: unreviewed` and `provenance: ai-generated`. Source URLs with
credentials are rejected. Other source URLs are preserved verbatim in the draft. A finding missing a URL or date uses `evidence: unverified`
and is displayed as unsourced. An undated URL is retained on the finding with
`source_date_missing: true` so another finding's date cannot make it appear
sourced. Drafts may contain an empty source list. The importer records unresolved
notes and leaves source verification and review to the human.
