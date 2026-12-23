"""Plain-text rendering of traces. Deterministic: same input, same bytes."""

from __future__ import annotations

from etat_major.code_trace import CodeTrace, FeatureReason, Match
from etat_major.consequences import Consequences, FeatureLine
from etat_major.text_safety import public_source_url, public_text, safe
from etat_major.trace import ArchLine, DecisionLine, ResearchLine, Trace


def _research(r: ResearchLine) -> list[str]:
    lines = [safe(f"  {r.ref}  {r.status}  {r.provenance}  {public_text(r.title)}").rstrip()]
    for f in r.findings:
        flag = "unsourced" if f.unsourced else "sourced"
        url = public_source_url(f.source)
        src = f" ({url})" if url else ""
        lines.append(f"    {f.id}  {flag}  {f.provenance}  {public_text(f.text)}{src}")
    return lines


def _decision(d: DecisionLine) -> list[str]:
    lines = [
        safe(
            f"  {d.ref}  {d.status}  {d.relation}  {d.provenance}  {public_text(d.question)}"
        ).rstrip()
    ]
    lines += [f"    cites {c.ref}  {c.state}" for c in d.cites]
    return lines


def _architecture(a: ArchLine) -> list[str]:
    lines = [f"  {public_text(str(a.ref))}  {a.relation}  {a.state}  {a.provenance}"]
    if a.paths is not None:
        lines.extend(f"    path: {path}" for path in a.paths)
        chain = " -> ".join(a.ancestors) or "(none)"
        lines.append(f"    ancestors: {chain}")
    return lines


def _feature(f: FeatureLine) -> list[str]:
    lines = [f"  {f.ref}  {f.status}  {f.provenance}  {public_text(f.title)}".rstrip()]
    for link in f.reached_by:
        side = "both sides" if link.listed_by == "both" else link.listed_by
        lines.append(f"    via {link.ref}  {link.status}  listed by {side}")
    if not f.found:
        return lines
    if f.outcome is None:
        lines.append("    outcome  (none stated)")
    else:
        lines.append(f"    outcome  {f.outcome.state}  {public_text(f.outcome.text)}")
    lines.append("    ARCHITECTURE")
    links = [line for a in f.architecture for line in _architecture(a)]
    lines += [f"    {line}" for line in links or ["  (none)  unverified"]]
    lines.append("    TASKS")
    tasks = [f"  {task.ref}  {task.state}" for task in f.tasks]
    return lines + [f"    {line}" for line in tasks or ["  (none)  unverified"]]


def render_consequences(found: Consequences) -> str:
    out = [f"CONSEQUENCES OF {found.subject}", "RESEARCH"]
    out += [line for r in found.research for line in _research(r)] or ["  (none)  unverified"]
    out.append("DECISIONS")
    out += [line for d in found.decisions for line in _decision(d)] or [
        "  (none)  no decision cites this"
    ]
    out.append("FEATURES")
    out += [line for f in found.features for line in _feature(f)] or ["  (none)  no linked feature"]
    if found.warnings:
        out.append("WARNINGS")
        out += [f"  {public_text(w)}" for w in found.warnings]
    return "\n".join(map(safe, out)) + "\n"


def render_trace(trace: Trace) -> str:
    f = trace.feature
    out = [f"feature:{f.project}/{f.id}  {f.status}  human  {public_text(f.title)}"]
    if f.outcome:
        out.append(f"  outcome: {public_text(f.outcome)}")
    out.append("RESEARCH")
    out += [line for r in trace.research for line in _research(r)] or ["  (none)  unverified"]
    out.append("DECISIONS")
    out += [line for d in trace.decisions for line in _decision(d)] or ["  (none)  unverified"]
    out.append("ARCHITECTURE")
    out += [line for a in trace.architecture for line in _architecture(a)] or [
        "  (none)  unverified"
    ]
    out.append("ACCEPTANCE")
    out += [
        f"  {public_text(a.id)}  {a.state}  {a.provenance}  {public_text(a.text)}"
        for a in trace.acceptance
    ]
    if trace.links:
        out.append("TASKS AND MILESTONES")
        out += [f"  {link.ref}  {link.state}" for link in trace.links]
    if trace.warnings:
        out.append("WARNINGS")
        out += [f"  {public_text(w)}" for w in trace.warnings]
    return "\n".join(map(safe, out)) + "\n"


def _match(m: Match) -> str:
    if m.via is not None:
        label = f"{m.match} through the component model via {m.via}"
    else:
        label = "same file, not this reference" if m.match == "same_file" else m.match
    return f"    {label}  {public_text(str(m.ref))}  {m.relation}  {m.state}  {m.provenance}"


def _reason(row: FeatureReason) -> list[str]:
    trace = row.trace
    f = trace.feature
    out = [f"  feature:{f.project}/{f.id}  {f.status}  human  {public_text(f.title)}"]
    out += [_match(m) for m in row.matches]
    out.append("    DECISIONS")
    decisions = [line for d in trace.decisions for line in _decision(d)]
    out += [f"    {line}" for line in decisions or ["  (none)  unverified"]]
    out.append("    RESEARCH")
    research = [line for r in trace.research for line in _research(r)]
    out += [f"    {line}" for line in research or ["  (none)  unverified"]]
    return out


def render_code_trace(code: CodeTrace) -> str:
    out = ["CODE", f"  {public_text(str(code.ref))}  {code.state}"]
    out += [f"  owned by {owner}" for owner in code.owners]
    out += [
        f"  tied: {public_text(tie.path)}  {', '.join(map(str, tie.components))}"
        for tie in code.ties
    ]
    out += [f"  component matches: {code.component_matches}", "FEATURES"]
    out += [line for row in code.features for line in _reason(row)] or [
        "  (none)  no feature references this"
    ]
    warnings = dict.fromkeys(w for row in code.features for w in row.trace.warnings)
    if warnings:
        out.append("WARNINGS")
        out += [f"  {public_text(w)}" for w in warnings]
    return "\n".join(map(safe, out)) + "\n"
