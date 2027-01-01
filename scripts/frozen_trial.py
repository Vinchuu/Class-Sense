"""Freeze on synthetic calibration sessions before opening the Day 20 holdout."""
import argparse
import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.frozen_trial import RULES, Policy, replay, select, summarize

VERSION = "day20-v1"
LOCK = ROOT / "research" / (VERSION + ".json")
OUTPUT = ROOT / "experiments" / VERSION
FILES = ("scores.csv","cases.csv","failures.csv","report.html")


def code_version():
    files = ["core/" + name for name in ("frozen_trial","paired_trials","attendance","database",
                                         "capture_schedule","registry","experiments")]
    result = {name:sha256((ROOT/"src"/(name+".py")).read_text(encoding="utf8").encode()).hexdigest()
            for name in files + ["face_recognition_module"]}


def freeze():
    if LOCK.exists():
        raise ValueError("This version is already frozen.")
    policy = Policy()
    seeds = list(range(32001,32025))
    scores = summarize(replay(seeds, policy, RULES))
    budget = .015
    lock = dict(version=VERSION, scope="Synthetic decision replay only", policy=asdict(policy),
                calibration=seeds, evaluation=list(range(42001,42061)), rules=RULES,
                selected=select(scores,budget), calibration_scores=scores, max_recall_loss=budget,
                visitor_points=[1,2,6], outage_slots=[1,4], size=100, gallery="prior",
                interval_seconds=600, solo_increment=.10, numpy=np.__version__, code=code_version())
    LOCK.parent.mkdir(exist_ok=True)
    with LOCK.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(lock,stream,indent=2)
        stream.write("\n")
    print(LOCK, lock["selected"])


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify():
    manifest = json.loads((OUTPUT/"manifest.json").read_text(encoding="utf8"))
    if manifest["lock"] != digest(LOCK) or any(manifest["files"][f] != digest(OUTPUT/f) for f in FILES):
        raise ValueError("Saved files differ from the original run.")
    print("Verified", OUTPUT/"report.html")


def table(rows):
    body = ""
    for row in rows:
        body += (f"<tr><td>{row['rule']}</td><td>{'1 and 4' if row['outage'] else 'None'}</td>"
                 f"<td>{row['false_marks']}</td><td>{row['true_marks']}</td>"
                 f"<td>{row['present_review']}</td><td>{row['present_undetected']}</td>"
                 f"<td>{row['precision']:.2%}</td><td>{row['recall']:.2%}</td></tr>")
    return ("<table><tr><th>Rule</th><th>Lost slots</th><th>False marks</th><th>True marks</th>"
            "<th>Present in review</th><th>Present undetected</th><th>Precision</th><th>Recall</th></tr>"
            + body + "</table>")


def report(lock, scores):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>ClassSense · Day 20</title>
<style>body{{background:#f6f5ef;color:#173c32;font:16px/1.6 'Segoe UI',sans-serif;margin:4% auto;max-width:1100px;padding:16px}}
table{{width:100%;background:white;border-collapse:collapse;border-radius:14px;overflow:hidden}}
th,td{{padding:10px;text-align:right}}th{{background:#175745;color:white}}tr:nth-child(even){{background:#e6efe9}}
a{{color:#12634f}}p{{max-width:85ch}}h2{{margin-top:32px}}</style>
<h1>ClassSense · Day 20</h1><strong>Synthetic attendance decisions · {VERSION}</strong>
<p>The calibration selected {lock['selected']} before evaluation. Each session contains 100 generated identities.
80 are present, including 20 who arrive at the fourth checkpoint. A similar visitor appears at one, two or six checkpoints.
The same sessions are replayed with and without camera outages. Do not add the two groups together.</p>
<h2>Reserved evaluation · 60 sessions</h2>{table(scores)}
<p>Each row covers 4,800 present and 1,200 absent identities. Both Review and Not detected count as missed
when a student is present. A simulated absence in Review is unresolved but is not a false mark.</p>
<a href="failures.csv">Failures and pending cases</a> · <a href="cases.csv">All decisions</a> · <a href="scores.csv">All metrics</a>
<h2>Calibration · 24 separate sessions</h2>{table(lock['calibration_scores'])}
<p>Minimize false marks subject to losing at most 1.5 percentage points of recall versus Standard in each condition.
These generated vectors bypass the camera and do not establish classroom accuracy. No live setting was changed.</p></html>"""


def evaluate():
    lock = json.loads(LOCK.read_text(encoding="utf8"))
    if (lock["code"] != code_version() or lock["rules"] != RULES or lock["numpy"] != np.__version__
            or lock["selected"] != select(lock["calibration_scores"],lock["max_recall_loss"])
            or lock["policy"] != asdict(Policy()) or lock["gallery"] != "prior"
            or lock["calibration"] != list(range(32001,32025)) or lock["max_recall_loss"] != .015
            or lock["version"] != VERSION or lock["evaluation"] != list(range(42001,42061))
            or set(lock["calibration"]) & set(lock["evaluation"])):
        raise ValueError("Inconsistent freeze or changed code. Leave the reserved run untouched.")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.mkdir()  # Exclusive reservation. Never silently replay this holdout.
    policy = Policy(**lock["policy"])
    cases = list(replay(lock["evaluation"],policy,dict.fromkeys(("Standard",lock["selected"])),lock["gallery"]))
    scores = summarize(cases)
    failures = [r for r in cases if r["result"]=="Review" or (r["result"]=="Present") != r["present"]]
    for file,rows in zip(FILES[:3],(scores,cases,failures),strict=True):
        with (OUTPUT/file).open("x",encoding="utf8",newline="") as stream:
            writer = csv.DictWriter(stream,fieldnames=list(rows[0] if rows else cases[0]))
            writer.writeheader()
            writer.writerows(rows)
    (OUTPUT/"report.html").write_text(report(lock,scores),encoding="utf8")
    (OUTPUT/"manifest.json").write_text(json.dumps(dict(lock=digest(LOCK),
        files={file:digest(OUTPUT/file) for file in FILES}),indent=2),encoding="utf8")
    verify()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step",choices=("freeze","evaluate","verify"))
    args = parser.parse_args()
    {"freeze":freeze,"evaluate":evaluate,"verify":verify}[args.step]()
