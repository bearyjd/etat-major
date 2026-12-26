"""``etat-major advice``: print an advice prompt, or the patch of a decision made on advice."""

import json
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path

from etat_major.advice import StaleAdvice, advice_check, advice_prompt
from etat_major.advice_decision import advice_decision_patch
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_text, safe


def advice_parser(parser: ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    prompt = actions.add_parser(
        "prompt", help="print the prompt that asks for advice on a feature; nothing is sent"
    )
    prompt.add_argument("ref", help="feature:<project>/<id>")
    prompt.add_argument("--workspace", type=Path, required=True)
    prompt.add_argument(
        "--round", type=Path, help="JSON with the last answer, to ask for the case against it"
    )
    prompt.add_argument("--format", choices=("json", "text"), default="text")
    check = actions.add_parser(
        "check", help="check that a person could decide on an answer; nothing is written"
    )
    check.add_argument("ref", help="feature:<project>/<id>")
    check.add_argument("--workspace", type=Path, required=True)
    check.add_argument("--round", type=Path, required=True, help="JSON with the final answer")
    decide = actions.add_parser(
        "decide", help="print a patch with a person's decision on advice; nothing is written"
    )
    decide.add_argument("file", type=Path)
    decide.add_argument("--workspace", type=Path, required=True)


def _prompt(args: Namespace) -> None:
    result = advice_prompt(args.workspace, args.ref, args.round)
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False))
    else:
        sys.stdout.write(result["prompt"])
        print(f"base: {result['base']}", file=sys.stderr)


def run_advice(args: Namespace) -> int:
    try:
        if args.action == "prompt":
            _prompt(args)
        elif args.action == "check":
            advice_check(args.round, args.workspace, args.ref)
            print("ok")
        else:
            sys.stdout.write(advice_decision_patch(args.file, args.workspace))
    except TaskFileError as exc:
        print(safe(public_text(f"error: {exc}")), file=sys.stderr)
        return 1 if isinstance(exc, StaleAdvice) else 2
    return 0
