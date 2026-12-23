"""The ``plan propose`` command: a patch on stdout, and what it leaves out on stderr."""

import argparse
import sys
from pathlib import Path

from etat_major.plan_import import FORMATS, PlanOptions, plan_patch


def plan_parser(parser: argparse.ArgumentParser) -> None:
    propose = parser.add_subparsers(dest="action", required=True).add_parser(
        "propose",
        help="turn a Spec Kit or OpenSpec folder into a patch of proposed records; "
        "nothing is written",
    )
    propose.add_argument("folder", type=Path, help="project folder that holds specs or openspec")
    propose.add_argument("--project", required=True)
    propose.add_argument("--workspace", type=Path, required=True)
    propose.add_argument("--from", choices=tuple(FORMATS), help="needed only when both are there")
    propose.add_argument(
        "--only", action="append", default=[], metavar="NAME", help="one folder; repeatable"
    )
    propose.add_argument("--owner", help="owner of the draft tasks; needs --initiative")
    propose.add_argument("--initiative", help="initiative of the draft tasks; needs --owner")


def run_plan(args: argparse.Namespace) -> int:
    options = PlanOptions(
        project=args.project,
        source_format=getattr(args, "from"),
        only=tuple(args.only),
        owner=args.owner,
        initiative=args.initiative,
    )
    patch, left_out = plan_patch(args.folder, args.workspace, options)
    sys.stdout.write(patch)
    print(f"not imported: {len(left_out)} entries", file=sys.stderr)
    for line in left_out:
        print(f"  {line}", file=sys.stderr)
    return 0
