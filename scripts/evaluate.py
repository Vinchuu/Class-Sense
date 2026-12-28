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


def evaluate(path):
    totals = Counter()
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not set(COLUMNS).issubset(reader.fieldnames or ()):
            raise ValueError("Expected CSV columns " + ", ".join(COLUMNS))
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Duplicate CSV column names. Keep one copy of each column.")
        for row in reader:
            index = reader.line_num
            if None in row or any(row[key] is None for key in COLUMNS):
                raise ValueError(f"Unexpected number of CSV fields on line {index}.")
            identity = (row["session"].strip(), row["student"].strip())
            if not all(identity) or identity in seen:
                raise ValueError(f"Missing or duplicate student/session on line {index}.")
            seen.add(identity)
            truth = (row["actual"] or "").strip().lower()
            status = row["proposed"]
            if truth not in {"present", "absent"}:
                raise ValueError(f"Enter Present or Absent in actual on line {index}.")
            if status not in {"Present", "Review", "Not detected"}:
                raise ValueError(f"Unknown proposed status on line {index}.")
            totals[(truth, status)] += 1
    if not seen:
        raise ValueError("No verified observations found.")
    return totals


def display(totals):
    def rate(numerator, denominator):
        return f"{numerator / denominator:.1%}" if denominator else "undefined"

    correct = totals["present", "Present"]
    false_marks = totals["absent", "Present"]
    all_present = sum(count for (actual, _), count in totals.items() if actual == "present")
    reviews = sum(count for (_, status), count in totals.items() if status == "Review")
    print("Teacher-verified student sessions", sum(totals.values()))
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
    args = parser.parse_args()
    try:
        if args.export:
            total = export(ROOT / "data", args.export, args.session)
            print(f"Exported {total} rows. Fill actual with Present or Absent for each row.")
        else:
            display(evaluate(args.score))
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
