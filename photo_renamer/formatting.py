"""The lines a person reads: the plan, the outcome, and the undo.

A dry run is only useful if it is readable at a glance, so the plan is a table
with the old name, the new name and where the date came from. Anything that
rests on the file's own timestamp rather than the photo's is marked, because a
name built on a guess should look different from one built on the camera's own
record.
"""

from __future__ import annotations

from photo_renamer import naming
from photo_renamer.journal import UndoRow
from photo_renamer.plan import Plan

LABELS = {
    "ar": {
        "folder": "المجلد",
        "template": "القالب",
        "files": "ملفات",
        "photos": "صور",
        "renames": "أسماء هتتغير",
        "unchanged": "أسماء صح بالفعل",
        "skipped": "مش صور",
        "problems": "مش قادر يتقري",
        "old": "الاسم الحالي",
        "new": "الاسم الجديد",
        "from": "مصدر التاريخ",
        "note": "ملاحظة",
        "exif": "من الصورة",
        "file time": "من وقت الملف",
        "dry": "ده عرض تجريبي: مفيش أي ملف اتغير. استخدم apply لما توافق.",
        "applied": "اتغير",
        "journal": "السجل",
        "undo": "رجعت",
        "failed": "فشلت",
        "reason": "السبب",
        "nothing": "مفيش أي حاجة تتغير.",
    },
    "en": {
        "folder": "Folder",
        "template": "Template",
        "files": "Files",
        "photos": "Photos",
        "renames": "Names that would change",
        "unchanged": "Already named correctly",
        "skipped": "Not photos",
        "problems": "Cannot be read",
        "old": "Now",
        "new": "Becomes",
        "from": "Date from",
        "note": "Note",
        "exif": "the photo",
        "file time": "the file time",
        "dry": "This is a dry run: nothing has been renamed. Run apply when the list looks right.",
        "applied": "Renamed",
        "journal": "Journal",
        "undo": "Put back",
        "failed": "Could not",
        "reason": "Reason",
        "nothing": "There is nothing to change.",
    },
}


def label(lang: str, key: str) -> str:
    """The word for a key in that language."""
    return LABELS.get(lang, LABELS["en"]).get(key, key)


def table(headers: list[str], rows: list[list[str]]) -> str:
    """A plain table that lines up in a terminal."""
    widths = [len(head) for head in headers]
    for row in rows:
        for index, cell in enumerate(row):
            if index < len(widths):
                widths[index] = max(widths[index], len(cell))
    lines = ["  ".join(head.ljust(widths[index]) for index, head in enumerate(headers)).rstrip()]
    lines.append("  ".join("-" * width for width in widths).rstrip())
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)).rstrip())
    return "\n".join(lines)


def plan_text(plan: Plan, lang: str = "en") -> str:
    """The dry run: what was found, what would change, and what rests on a guess."""
    lines = [
        f"{label(lang, 'folder')}: {plan.folder}",
        f"{label(lang, 'template')}: {plan.template}",
        f"{label(lang, 'photos')}: {len(plan.entries) + len(plan.unchanged)}   "
        f"{label(lang, 'renames')}: {plan.renames}   "
        f"{label(lang, 'unchanged')}: {len(plan.unchanged)}   "
        f"{label(lang, 'skipped')}: {len(plan.skipped)}   "
        f"{label(lang, 'problems')}: {len(plan.problems)}",
    ]
    if plan.entries:
        rows = []
        for entry in plan.entries:
            source = label(lang, "exif") if entry.source == "exif" else label(lang, "file time")
            rows.append([entry.old_name, entry.new_name, source, entry.note])
        lines.append("")
        lines.append(table(
            [label(lang, "old"), label(lang, "new"), label(lang, "from"), label(lang, "note")],
            rows,
        ))
    else:
        lines.append("")
        lines.append(label(lang, "nothing"))
    if plan.problems:
        lines.append("")
        lines.append(table(
            [label(lang, "old"), label(lang, "reason")],
            [[problem.path, problem.reason] for problem in plan.problems],
        ))
    lines.append("")
    lines.append(label(lang, "dry"))
    return "\n".join(lines)


def applied_text(moved: list, journal: str, lang: str = "en") -> str:
    """What actually happened, and where the way back is written down."""
    lines = [f"{label(lang, 'applied')}: {len(moved)}", f"{label(lang, 'journal')}: {journal}"]
    if moved:
        lines.append("")
        lines.append(table(
            [label(lang, "old"), label(lang, "new")],
            [[entry.old_name, entry.new_name] for entry in moved],
        ))
    return "\n".join(lines)


def undo_text(rows: list[UndoRow], lang: str = "en") -> str:
    """What went back and what did not, with the reason for each refusal."""
    done = [row for row in rows if row.ok]
    failed = [row for row in rows if not row.ok]
    lines = [f"{label(lang, 'undo')}: {len(done)}   {label(lang, 'failed')}: {len(failed)}"]
    if failed:
        lines.append("")
        lines.append(table(
            [label(lang, "new"), label(lang, "reason")],
            [[row.new_name, row.reason] for row in failed],
        ))
    return "\n".join(lines)


def template_help() -> str:
    """The tokens, for the help text and for a template that was refused."""
    return "tokens: " + ", ".join("{" + token + "}" for token in naming.TOKENS)
