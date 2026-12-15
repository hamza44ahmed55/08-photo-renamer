"""Command line for the photo renamer.

Three commands, and the order between them is the point:

    plan   reads the folder and prints what it would do. Writes nothing.
    apply  writes the journal, then renames.
    undo   reads the last batch out of the journal and puts the names back.

Exit codes, because a script needs to tell the difference:
  0  everything asked for was done
  1  done, but some files could not be read, and they are listed
  2  nothing was done (no such folder, a template that cannot work, a name clash)
"""

from __future__ import annotations

import argparse
import json
import sys

from photo_renamer import formatting, journal, naming, plan as planner

EXIT_CLEAN = 0
EXIT_PROBLEMS = 1
EXIT_FAILED = 2


class CliError(Exception):
    """A problem the person can fix, printed without a traceback."""


class Parser(argparse.ArgumentParser):
    """argparse that raises CliError instead of dumping usage."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliError(message)


def build_parser() -> Parser:
    """The command line surface."""
    parser = Parser(
        prog="photo_renamer.py",
        description="Rename a folder of photos by the day they were taken.",
    )
    sub = parser.add_subparsers(dest="command", parser_class=Parser)

    def common(sp: Parser, with_template: bool = True) -> None:
        sp.add_argument("folder", help="the folder of photos")
        if with_template:
            sp.add_argument("--template", default=naming.DEFAULT_TEMPLATE,
                            help="name template, default " + naming.DEFAULT_TEMPLATE)
        sp.add_argument("--journal", default=None, help="where the rename journal lives")
        sp.add_argument("--lang", default="en", choices=["ar", "en"])
        sp.add_argument("--json", action="store_true")

    dry = sub.add_parser("plan", help="show what would change, and change nothing")
    common(dry)

    do = sub.add_parser("apply", help="rename the files, after writing the journal")
    common(do)

    back = sub.add_parser("undo", help="put back the names from the last apply")
    common(back, with_template=False)
    return parser


def plan_payload(plan: planner.Plan) -> dict:
    """The plan as JSON, with the source of every date in it."""
    return {
        "folder": plan.folder,
        "template": plan.template,
        "renames": plan.renames,
        "unchanged": len(plan.unchanged),
        "skipped": len(plan.skipped),
        "problems": [{"file": problem.path, "reason": problem.reason} for problem in plan.problems],
        "sources": plan.sources(),
        "entries": [
            {"from": entry.old_name, "to": entry.new_name, "source": entry.source,
             "taken_at": entry.taken_at.isoformat(timespec="seconds"), "note": entry.note}
            for entry in plan.entries
        ],
    }


def cmd_plan(args: argparse.Namespace) -> int:
    plan = planner.build_plan(args.folder, args.template)
    if args.json:
        print(json.dumps(plan_payload(plan), ensure_ascii=False, indent=1))
    else:
        print(formatting.plan_text(plan, args.lang))
    return EXIT_PROBLEMS if plan.problems else EXIT_CLEAN


def cmd_apply(args: argparse.Namespace) -> int:
    plan = planner.build_plan(args.folder, args.template)
    if not plan.entries:
        if args.json:
            print(json.dumps(plan_payload(plan), ensure_ascii=False, indent=1))
        else:
            print(formatting.plan_text(plan, args.lang))
        return EXIT_PROBLEMS if plan.problems else EXIT_CLEAN

    # Checked before the journal is written, so the record only ever holds
    # renames that can actually happen.
    planner.validate_plan(plan)
    # The journal is written before the first file moves: if the machine dies in
    # the middle, the record of what was going to happen is already on disk.
    target = journal.write(args.folder, [(entry.old_name, entry.new_name) for entry in plan.entries],
                           args.journal)
    try:
        moved = planner.apply_plan(plan)
    except (OSError, ValueError) as error:
        raise CliError(
            f"renaming stopped: {error}. The journal at {target} lists every name, "
            "so undo puts back whatever moved"
        ) from error

    if args.json:
        print(json.dumps({
            "folder": plan.folder,
            "renamed": len(moved),
            "journal": target,
            "problems": [{"file": problem.path, "reason": problem.reason} for problem in plan.problems],
            "moved": [{"from": entry.old_name, "to": entry.new_name} for entry in moved],
        }, ensure_ascii=False, indent=1))
    else:
        print(formatting.applied_text(moved, target, args.lang))
        if plan.problems:
            print()
            print(formatting.table(
                [formatting.label(args.lang, "old"), formatting.label(args.lang, "reason")],
                [[problem.path, problem.reason] for problem in plan.problems],
            ))
    return EXIT_PROBLEMS if plan.problems else EXIT_CLEAN


def cmd_undo(args: argparse.Namespace) -> int:
    rows = journal.undo(args.folder, args.journal)
    failed = [row for row in rows if not row.ok]
    if args.json:
        print(json.dumps({
            "folder": args.folder,
            "restored": len(rows) - len(failed),
            "failed": [{"file": row.new_name, "reason": row.reason} for row in failed],
        }, ensure_ascii=False, indent=1))
    else:
        print(formatting.undo_text(rows, args.lang))
    return EXIT_PROBLEMS if failed else EXIT_CLEAN


HANDLERS = {"plan": cmd_plan, "apply": cmd_apply, "undo": cmd_undo}


def main(argv: list[str] | None = None) -> int:
    """Run one command and return the exit code."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] in ("-h", "--help", "help"):
            print("usage: photo_renamer.py <command> FOLDER [options]")
            print("commands: plan (default dry run), apply, undo")
            print("  plan  ~/Pictures/phone            what would change, and nothing changes")
            print("  apply ~/Pictures/phone            write the journal, then rename")
            print("  undo  ~/Pictures/phone            put the last batch back")
            print("  " + formatting.template_help())
            print("exit: 0 done, 1 done with unreadable files, 2 nothing done")
            return EXIT_CLEAN
        if not argv:
            raise CliError("no command given (use one of: plan, apply, undo)")
        if argv[0] not in HANDLERS:
            raise CliError(f"unknown command: {argv[0]} (use one of: plan, apply, undo)")
        args = build_parser().parse_args(argv)
        return HANDLERS[args.command](args)
    except CliError as error:
        message = str(error)
    except naming.TemplateError as error:
        message = f"{error}"
    except ValueError as error:
        message = str(error)
    except OSError as error:
        message = f"cannot read or write a file: {error.filename or error}"
    except Exception as error:  # never show a traceback to someone's photo folder
        message = f"unexpected error: {error}"
    print(f"error: {' '.join(message.split())}", file=sys.stderr)
    return EXIT_FAILED
