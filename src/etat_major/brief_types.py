"""Questions of the feature-comparison and market briefs for a project."""

_LABELS = """## Labels

Start every claim with exactly one of these labels:

- Shipped: available now, according to product documentation or release notes.
- Publicly announced: the vendor said so in public, and it is not available yet.
- User requested: users asked for it. A request does not show that it is planned.
- Inferred: your own reading. State what could disprove it.

Do not infer absence from a missing mention. When you find nothing, write not found.
"""

_SECTIONS = """## Response sections

Return the research findings in one response section using the exact Answer format below.
Keep everything else in its own section, so only the findings are pasted into the importer.
A finding without a source URL and a publication date is imported as unsourced and does not
count as evidence. Do not propose a roadmap in this answer.
"""

COMPARISON_QUESTIONS = f"""## Feature comparison

Compare products serving the same users or jobs, capability by capability. Name each
product and explain why it is comparable. Start from the capabilities this project has or
plans, then add those users of the other products rely on.

Return a table with one row per capability and one column per product. Every filled cell
carries one label and cites its source: the source URL and the number of the finding that
supports it, such as F3. Write not found in a cell you could not support.

Then return one finding per filled cell. In Claim, give the label, the product and what it
does. In Capability, repeat the row name exactly, in at most 80 characters, without URLs,
host names or paths. When two sources disagree about a cell, return one finding for each
and link them in Conflicts.

{_LABELS}
{_SECTIONS}"""

MARKET_QUESTIONS = f"""## Users and jobs

Who uses products like this one, and what job are they trying to get done? Name what they
use today, including doing without a product, and what makes them switch or stop.

## Segments

Which groups of users differ in needs, budget or constraints? For each, say what sets it
apart and which products serve it. Give a size only with a source, its date and its method.

## Pricing

What do comparable products charge? Give the plan, amount, currency, billing period, region
and the date the price was seen. Separate list prices from what users report paying.

## Positioning

How does each product describe itself, and to whom? Compare that with what its users say.
Name the needs no product claims to serve, as Inferred unless a source says so.

{_LABELS}
{_SECTIONS}"""
