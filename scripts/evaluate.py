"""Export a lecture for independent labeling, or score a completed review CSV."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sqlite3
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["session", "student", "proposed", "observations", "actual"]


def export(directory, destination, key):
    database = Path(directory).resolve() / "lectures.sqlite"
    if not database.is_file():
        raise ValueError("Complete a lecture before exporting.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        if key is None:
            row = db.execute("SELECT id FROM lectures ORDER BY recorded DESC LIMIT 1").fetchone()
            if not row:
                raise ValueError("No lecture sessions found.")
            key = row[0]
        rows = db.execute("""SELECT lecture, student, status, sightings FROM observations
                             WHERE lecture=? ORDER BY student""", (key,)).fetchall()
    if not rows:
        raise ValueError("No observations found for that session.")
    with Path(destination).open("x", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for session, student, status, sightings in rows:
            writer.writerow([session, student, status, sightings, ""])
    return len(rows)


def _records(path, *, original=False):
    records = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if not set(COLUMNS).issubset(reader.fieldnames or ()):
            raise ValueError("Expected CSV columns " + ", ".join(COLUMNS))
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Duplicate CSV column names. Keep one copy of each column.")
        for row in reader:
            index = reader.line_num
            if None in row or any(row[key] is None for key in COLUMNS):
                raise ValueError(f"Unexpected number of CSV fields on line {index}.")
            identity = (row["session"].strip(), row["student"].strip())
            if not all(identity) or identity in records:
                raise ValueError(f"Missing or duplicate student/session on line {index}.")
            truth = (row["actual"] or "").strip().lower()
            status = row["proposed"]
            count = row["observations"].strip()
            if not count.isascii() or not count.isdecimal():
                raise ValueError(f"Expected a non-negative observation count on line {index}.")
            if original and truth:
                raise ValueError("Use the original export with blank actual labels for --against.")
            if not original and truth not in {"present", "absent"}:
                raise ValueError(f"Enter Present or Absent in actual on line {index}.")
            if status not in {"Present", "Review", "Not detected"}:
                raise ValueError(f"Unknown proposed status on line {index}.")
            records[identity] = status, int(count), truth
    if not records:
        raise ValueError("No observations found.")
    return records


def evaluate(path, against=None):
    records = _records(path)
    if against is not None:
        expected = _records(against, original=True)
        missing = expected.keys() - records.keys()
        extra = records.keys() - expected.keys()
        if missing or extra:
            raise ValueError(f"Review differs from export. {len(missing)} missing, {len(extra)} unexpected.")
        changed = sum(records[key][:2] != row[:2] for key, row in expected.items())
        if changed:
            raise ValueError(f"Proposal or observation count changed in {changed} rows.")
    return Counter((truth, status) for status, _, truth in records.values())


def display(totals):
    def rate(numerator, denominator):
        return f"{numerator / denominator:.1%}" if denominator else "undefined"

    correct = totals["present", "Present"]
    false_marks = totals["absent", "Present"]
    all_present = sum(count for (actual, _), count in totals.items() if actual == "present")
    reviews = sum(count for (_, status), count in totals.items() if status == "Review")
    print("Labeled student sessions", sum(totals.values()))
    print("                         Present     Review   Not detected")
    for actual in ("present", "absent"):
        print(f"Actual {actual:<12} {totals[actual, 'Present']:>12} {totals[actual, 'Review']:>10}"
              f" {totals[actual, 'Not detected']:>14}")
    print("Automatic presence precision", rate(correct, correct + false_marks))
    print("Automatic presence recall", rate(correct, all_present))
    print("False presence marks", false_marks)
    print("Present students awaiting review or missed", all_present - correct)
    print("Review rate", rate(reviews, sum(totals.values())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--export", type=Path, help="New CSV path for the most recent lecture")
    action.add_argument("--score", type=Path, help="CSV with teacher-verified actual column")
    parser.add_argument("--session", help="Lecture report filename without extension")
    parser.add_argument("--against", type=Path, help="Untouched CSV export to check before scoring")
    args = parser.parse_args()
    if args.export and args.against:
        parser.error("--against requires --score.")
    if args.score and args.session is not None:
        parser.error("--session selects a lecture for export only.")
    try:
        if args.export:
            total = export(ROOT / "data", args.export, args.session)
            print(f"Exported {total} rows. Keep this export and fill actual in a separate copy.")
        else:
            totals = evaluate(args.score, args.against)
            print("All rows and proposals match the original export." if args.against else
                  "Coverage unchecked. Supply --against with the original export to check for missing rows.")
            display(totals)
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
