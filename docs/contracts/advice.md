# Advice on a feature

A person should not have to fill in a form to decide. `etat-major advice` prepares a recommendation,
the case against it and a way ahead that survives that case. The person reads one page and answers.

État-major calls no model and no network. It prints a prompt, checks the answer that comes back and
prints a patch. The Paseo plugin may send the prompt to one labelled session and read its reply, each
on the person's own click ([hard constraint 4](../../CLAUDE.md)). Without the plugin the same steps
work by copy and paste.

## `advice prompt feature:<project>/<id> --workspace D [--round FILE] [--format json|text]`

Prints the prompt for one round. It holds the feature, the findings it cites with their source URLs
and review status, and earlier decisions. A feature that already has an approved or rejected Decision
is refused; a postponed one can be advised again. A feature may cite at most 20 findings. Text that
fails the redaction check is refused.

| Round | `--round` file | Asks for |
| --- | --- | --- |
| 1 | none | A recommendation, alternatives and one source check per cited finding |
| 2 | `base` and `answer` from round 1 | The strongest case against that recommendation, then a way ahead that survives it |
| again | `base`, `answer` from round 2 and the person's `note` | The same as round 2, taking the remark into account |

The file is `{"schema": "etat-major/advice-round@1", "base": "...", "answer": {...}, "note": "..."}`.
JSON output is `{"schema": "etat-major/advice-prompt@1", "feature", "base", "round", "findings",
"prompt"}`. `base` is a digest of the feature, its cited findings and its earlier decisions. An answer is
only accepted with the same `base`, so a changed record makes it stale.

Each entry of `findings` has `finding`, `claim`, `source` and `access`:

| `access` | Meaning | Who can confirm the source |
| --- | --- | --- |
| `open` | The prompt shows the whole address | The agent, or the person if it could not open the page |
| `withheld` | The address may be private: an internal host, credentials, a sign-in or session key, or an email address. It is not shown | The person |
| `undated` | The prompt shows the whole address, but the research has no date for it, so the finding is unsourced | The person |
| `none` | The finding has no address, or its research is superseded | Nobody |

The privacy check is best effort: it cannot recognise every private address. A doubtful one is withheld. Review
the prompt before you send it, as with every handoff.

An `undated` page is common: product documentation rarely has a date. When the person opens it and confirms the
claim, the Decision stores the day of the decision in `checked_on`. An agent that says the page contradicts the claim
(`not-supported`) rules it out as backing, as for a dated page. The research record is not changed, so the finding stays
`unsourced` there and `trace` still warns that an approved Decision cites it.

Advice stops when a decision record is invalid or missing, because it may already settle the feature.

### The answer

```json
{
  "recommendation": "change",
  "chosen": "Show results as they arrive.",
  "rationale": "The report backs slow scans.",
  "alternatives": [{"option": "Scan in parallel", "why_not": "It floods the network."}],
  "checks": [{"finding": "research:0007#f1", "result": "supported", "quote": "scans take minutes"}],
  "against": ["Only one person reported it."],
  "changed": "The parallel scan was cut.",
  "would_change": "A second report that disagrees."
}
```

Round 1 has only the first five keys. `recommendation` is `approve`, `change` (build a different or
smaller version), `postpone` or `reject`. `result` is `supported`, `partly`, `not-supported` or
`could-not-open`. Only the first two carry a quote. Every cited finding needs exactly one check. A
finding whose `access` is not `open` cannot be supported by the agent; it answers `could-not-open`, or
`not-supported` when an undated page contradicts the claim. Every string is untrusted, single-line text of at
most 1000 characters that must pass the redaction check.

## `advice check feature:<project>/<id> --workspace D --round FILE`

Prints `ok` when a person could decide on the round 2 answer in the file (`base` and `answer`, no `note`).
It makes the same checks as `advice decide`. It also refuses advice to build that nobody could agree to, because no
source supports it and none is left for the person to open. The person can still decide against such advice with
`advice decide`. A decision file holds more than the answer, so keep an answer under 48 KiB; both files may have 64 KiB.

## `advice decide FILE --workspace D`

Prints a patch that creates one Decision from the person's answer. It writes nothing. Example:
[netlens-advice-decision.json](../examples/netlens-advice-decision.json).

| Key | Meaning |
| --- | --- |
| `schema` | `etat-major/advice-decision@1` |
| `feature`, `base` | From the prompt |
| `advice` | The round 2 answer, unchanged |
| `answer` | `agree`, `postpone` or `reject`: the person's own choice |
| `decided_name`, `decided_on` | Who decided and when, in `YYYY-MM-DD` format |
| `note` | Optional, only when the person overrules the advice. Their own words |
| `opened` | Optional. Findings the agent could not open, which the person opened and confirmed |

`agree` records what was recommended: `approve` and `change` become `approved`. When the person
overrules the advice, the Decision does not borrow its reasons: it holds the note, or says that no reason
was given, and lists the advice as the option not taken.

The Decision holds `decided_by: human`, `decided_name`, `decided_on` and an `advice` block with the
recommendation, the case against it and every source check.

## What the record does and does not claim

- `advice.provenance` is always `ai-generated`.
- When the person agrees, the choice, reasons and alternatives are the agent's words. The Discover page, its
  export and the record itself (`advice.followed: true`) and task context packs say so.
- `checked_by: ai` is an agent's claim that it opened a page. It is not a review, and État-major cannot
  verify it. The research record is never changed: it stays `unreviewed` until a person reviews it.
- `checked_by: person` with `checked_on` means that the person says, on that day, that they opened the page and that it
  supports the claim. It is not a review of the research record.
- An approval needs at least one finding that is `supported` or `partly`, or that the person confirmed. Only those become `evidence`.
  A page that nobody could open never backs an approval.
- The feature file is not changed, so `workspace validate` warns about a one-sided link until the feature lists
  the decision. The warning does not block anything. If the way ahead differs from the feature as written, change the
  feature with `record propose`.
- The patch becomes a Decision when a person applies or merges it.

Exit codes: 0 printed, 1 stale base, 2 refused input. Errors name the field, never an absolute path.

État-major 0.9.0 and earlier refuse a Decision with `advice` or `decided_name`. Remove those keys before
you roll back.
