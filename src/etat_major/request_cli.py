"""Arguments and output for request intake. Both paths print a patch and write nothing."""

import sys
from argparse import ArgumentParser, Namespace, _SubParsersAction
from pathlib import Path

from etat_major.request_import import request_patch
from etat_major.request_proposal import request_links_patch


def add_request_arguments(paste: ArgumentParser, actions: _SubParsersAction) -> None:
    """Add `research import --requests` and `research requests propose`."""
    paste.add_argument(
        "--requests",
        action="store_true",
        help="read feature requests (list, .csv or .json) and print a patch; nothing is written",
    )
    requests = actions.add_parser("requests", help="group and link imported requests")
    propose = requests.add_subparsers(dest="requests_action", required=True).add_parser(
        "propose", help="validate grouping and linking and print a patch; nothing is written"
    )
    propose.add_argument("file", type=Path)
    propose.add_argument("--workspace", type=Path, required=True)


def run_requests(args: Namespace) -> None:
    if args.action == "requests":
        sys.stdout.write(request_links_patch(args.file, args.workspace))
    else:
        sys.stdout.write(request_patch(args.file, args.workspace, args.id))
