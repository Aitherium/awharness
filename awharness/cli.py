"""CLI for awharness — the super agent harness umbrella."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from awharness import __version__, bring_up, probe_stack, resolve_control_plane


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="awharness",
        description="Unified super agent harness CLI for awdk, awsh, cognitive bricks & MicroSec.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd_name, help_text in (
        ("parts", "List every composed brick with installed status and version"),
        ("status", "Show full harness brick + local daemon readiness"),
        ("doctor", "Run a fast readiness check across all harness parts"),
    ):
        p = sub.add_parser(cmd_name, help=help_text)
        p.add_argument("--json", action="store_true", dest="as_json")
        p.add_argument("--no-daemons", action="store_true", dest="no_daemons")

    p_up = sub.add_parser("up", help="Bring up local harness daemons via adk harness up")
    p_up.add_argument("--dry-run", action="store_true")
    p_up.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in ("parts", "status", "doctor"):
        report = probe_stack(check_daemons=not args.no_daemons and args.command != "parts")
        if args.as_json:
            payload = report.to_dict()
            if args.command == "doctor":
                payload["control_plane"] = resolve_control_plane()
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"awharness {__version__}: "
                f"{report.installed_count}/{len(report.parts)} parts installed"
            )
            for p in report.parts:
                mark = "OK  " if p.installed else "MISS"
                ver = f" v{p.version}" if p.version else ""
                print(f"  [{mark}] {p.name:12s} ({p.category:10s}){ver}")
            if report.daemons:
                for dname, dinfo in report.daemons.items():
                    state = "UP" if dinfo.get("ok") else "DOWN"
                    print(f"  daemon {dname:14s}: {state} ({dinfo.get('url', '')})")
            if args.command == "doctor":
                cp = resolve_control_plane()
                print(f"  control_plane : {cp['genesis_api_base']} ({cp['source']})")
        return 0

    if args.command == "up":
        res = bring_up(dry_run=args.dry_run)
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(json.dumps(res))
        return 0 if res.get("ok") else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
