"""Offline ClassSense experiment runner. Outputs aggregate attendance and single-source image measurements."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from html import escape
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.experiment_output import staged_run, verify_run, model_snapshot, check_models


def write_csv(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def pooled(rows):
    from core.experiments import metrics

    groups = {}
    for row in rows:
        key = row["checkpoints"], row["gallery"], row["rule"]
        groups.setdefault(key, []).append(row)
    for (points, gallery, rule), subset in groups.items():
        def total(key):
            return sum(r[key] for r in subset)
        counts = Counter({("present","Present"): total("true_marks"),
                          ("absent","Present"): total("false_marks"),
                          ("present","Review"): total("present_review"),
                          ("absent","Review"): total("absent_review"),
                          ("present","Not detected"): total("present_undetected"),
                          ("absent","Not detected"): total("absent_undetected")})
        yield dict(checkpoints=points, gallery=gallery, rule=rule, **metrics(counts))


def held_out(engine, seeds):
    """Paired scenarios on new rosters. Only the visitor duration varies within each seed."""
    from core.experiments import run_trial

    groups = {n: [] for n in (1, 2, 6)}
    for seed in seeds:
        for row in run_trial(engine, seed, 100, validation=True, variable_visitor=True):
            groups[row["visitor_points"]].append(row)
    for group in groups.values():
        yield from group


def validation_summary(trials):
    for points in (1, 2, 6):
        rows = list(pooled([r for r in trials if r["visitor_points"] == points]))
        base = next(r for r in rows if r["rule"] == "Standard")
        for row in rows:
            yield dict(visitor_points=points, **row,
                       false_marks_prevented=base["false_marks"]-row["false_marks"],
                       extra_misses=base["true_marks"]-row["true_marks"])


def report(summary, images, validation, visitors, support):
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClassSense • Experiment results</title>
<style>
body{background:#f6f5ef;color:#183b33;font:16px/1.5 'Segoe UI',sans-serif;margin:4% auto;max-width:1040px;padding:16px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:16px}
article{background:#fff;border-radius:18px;padding:20px;break-inside:avoid;overflow:auto}
h1,h2,h3{line-height:1.2;margin:12px 0}small{color:#48665d}
table{width:100%;font-size:14px;border-collapse:collapse;margin:12px 0}
td,th{padding:7px;border-bottom:1px solid #e3e7e3;text-align:right}td:first-child,th:first-child{text-align:left}
.matrix tbody tr:first-child td:nth-child(2){background:#def2e8}.matrix tbody tr:nth-child(2) td:nth-child(2){background:#fbe6cf}
progress{width:100%;accent-color:#11775e}label{display:grid;grid-template-columns:80px 1fr 64px;align-items:center;gap:10px}
@media print{body{margin:0;font-size:12px}section{grid-template-columns:1fr 1fr}article{padding:8px}}
</style><body><small>CLASSSENSE &nbsp; / &nbsp; OFFLINE EXPERIMENTS</small>
<h1>How much does a second look help?</h1>
<p>Simulation only. Each comparison uses the same 1,200 synthetic student sessions across twelve trials.
960 are scripted present and 240 absent. Each trial includes an unrelated visitor and a deliberately similar visitor.
The single view is the first of six checkpoints.</p>
<p>Originals uses five permanent vectors. Adaptive adds one separate simulated recent vector per student.
Wrong updates rotates 20 recent vectors among the wrong students in each roster.
Paired requires two qualifying checkpoints at least one minute apart. Separated requires a strong match and another qualifying checkpoint at least 60 seconds away.
These results describe the decision rules under constructed conditions. They cannot estimate classroom accuracy.</p><section>"""
    lookup = {(r["checkpoints"], r["gallery"], r["rule"]): r for r in summary}
    first = lookup[1, "Originals", "Standard"]
    repeated = lookup[6, "Originals", "Standard"]
    adaptive = lookup[6, "Adaptive", "Standard"]
    html += f"""<article style="grid-column:1/-1"><strong>False presence check</strong><br>
Originals produced {first['false_marks']} false marks at one checkpoint and {repeated['false_marks']} at six.
With adaptive references, six checkpoints produced {adaptive['false_marks']} false marks.
A repeated lookalike can reinforce an error. Compare false marks alongside F1.</article>"""
    html += """<article style="grid-column:1/-1"><h2>Returning visitors · separate validation trials</h2>
<p>Each row uses the same 2,400 synthetic sessions with six checkpoints and adaptive references.
A lookalike appears at the first one, two or all six checkpoints. Similarity varies by checkpoint.
Rows overlap. Do not add their sample sizes. A check against the standard rule shows the cost of each intervention.</p>
<table><thead><tr><th scope="col">Visits</th><th scope="col">Rule</th><th scope="col">False marks / 480</th><th scope="col">Missed or pending / 1,920</th>
<th scope="col">False marks prevented</th><th scope="col">Extra misses</th></tr></thead><tbody>"""
    for r in validation:
        html += f"""<tr><td>{r['visitor_points']}</td><td>{r['rule']}</td><td>{r['false_marks']}</td>
<td>{1920-r['true_marks']}</td><td>{r['false_marks_prevented']}</td><td>{r['extra_misses']}</td></tr>"""
    html += "</tbody></table></article>"
    html += """<article style="grid-column:1/-1"><h2>Distinct lookalikes · semester check</h2>
<p>Forty separate synthetic validation rosters with 80 present and 20 absent each. Four distinct visitors resemble
absent students. Each appears at six checkpoints. Four other enrollments resemble present students.
All rows use Paired with permanent references only. Only the available outside references change.
The check holds a match for review when an outside reference reaches the match cutoff and equals or exceeds the roster score. Unregistered visitors cannot be reliably excluded.</p>
<table><thead><tr><th scope="col">Visitor references</th><th scope="col">False marks / 800</th>
<th scope="col">Missed or pending / 3,200</th><th scope="col">Prevented</th><th scope="col">Extra misses</th></tr></thead><tbody>"""
    for row in visitors:
        html += f"""<tr><td>{row['gallery']}</td><td>{row['false_marks']}</td>
<td>{3200-row['true_marks']}</td><td>{row['false_marks_prevented']}</td><td>{row['extra_misses']}</td></tr>"""
    html += "</tbody></table></article>"
    html += """<article><h2>Permanent photo support</h2>
<p>Compare On and Off within each profile group. Mixed replaces one photo for eight students
per roster with a visitor reference. All rows use paired checkpoints and roster-only matching.</p>
<table><thead><tr><th scope="col">Profiles</th><th scope="col">Support</th><th scope="col">False marks / 800</th>
<th scope="col">Missed or pending / 3,200</th><th scope="col">Prevented</th><th scope="col">Extra misses</th></tr></thead><tbody>"""
    for row in support:
        html += f"""<tr><td>{row['gallery']}</td><td>{row['rule']}</td><td>{row['false_marks']}</td>
<td>{3200-row['true_marks']}</td><td>{row['false_marks_prevented']}</td><td>{row['extra_misses']}</td></tr>"""
    html += "</tbody></table></article>"
    for row in summary:
        n = row["checkpoints"]
        html += f"""<article><h3>{row['gallery']} · {row['rule']} · {n} checkpoint{'s' if n>1 else ''}</h3>
<table class="matrix"><thead><tr><th scope="col">Scripted</th><th scope="col">Present</th><th scope="col">Review</th><th scope="col">Not detected</th></tr></thead>
<tbody><tr><td>Present</td><td>{row['true_marks']}</td><td>{row['present_review']}</td><td>{row['present_undetected']}</td></tr>
<tr><td>Absent</td><td>{row['false_marks']}</td><td>{row['absent_review']}</td><td>{row['absent_undetected']}</td></tr></tbody></table>"""
        for key in ("precision","recall","f1"):
            value = row[key]
            label = f"{value:.1%}" if value is not None else "N/A"
            html += f'<label>{key.title()} <progress max="1" value="{value or 0}"></progress>{label}</label>'
        html += "</article>"
    html += """</section><p>F1 = 2TP / (2TP + FP + FN). Present students in Review or Not detected count as missed automatic marks.
An undefined rate is shown as N/A.</p><article><h2>Image stress test</h2>
<p>SCRFD and ArcFace on the bundled scikit-image astronaut photograph and ten transformations.
Masked retry checks a borderline candidate with the bottom 40% of the aligned face hidden in two orientations. Balanced adds one fixed crop (15% from the left, 0% from the top, 65% wide and high). The reference and probes share the same source. This tests sensitivity only. Scores are cosine similarities.
A dash means no named candidate. If Detected is positive and Embedded is zero, a face was found
but no usable embedding reached matching. Timings are single observations. See conditions.json for
source fingerprints, expected labels and seeds.</p>
<table><thead><tr><th scope="col">Condition</th><th scope="col">Mode</th><th scope="col">Detected</th><th scope="col">Embedded</th><th scope="col">Score</th><th scope="col">Proposal</th><th scope="col">Retries</th><th scope="col">Supported</th><th scope="col">Masked embeddings</th><th scope="col">ms</th></tr></thead><tbody>"""
    for row in images:
        if "target_px" not in row:
            html += "<tr>" + "".join(f"<td>{escape(str(v)) if v is not None else '—'}</td>" for v in row.values()) + "</tr>"
    probes = [r for r in images if "target_px" in r]
    if probes:
        html += """</tbody></table></article><article><h2>Face size and image quality</h2>
<p>Each frame is 512 × 512. The reference box is scaled to the target width and kept at the same location.
Clear, blur (σ 1.5 px), dim (35%) and bright (160%) are tested separately.
Fast and Balanced see the same pixels. Width is a simulation of image detail, not a seating distance.</p>
<p>Found requires at least 30% intersection over union with the expected box. Usable counts only that face
after quality filtering. Frame totals in images.csv include unrelated detections. Each cell below counts
usable views out of four transforms of one person. These are not independent students.</p>
<table><thead><tr><th scope="col">Target</th><th scope="col">Fast usable</th><th scope="col">Balanced usable</th></tr></thead><tbody>"""
        for width in sorted({r["target_px"] for r in probes}):
            html += f"<tr><th scope='row'>{width} px</th>"
            for mode in ("Fast", "Balanced"):
                group = [r for r in probes if r["target_px"] == width and r["mode"] == mode]
                html += f"<td>{sum(r['target_embedded'] for r in group)} / {len(group)}</td>"
            html += "</tr>"
        pairs = {}
        for row in probes:
            pairs.setdefault((row["target_px"], row["transform"]), {})[row["mode"]] = row
        gained = sum(p["Balanced"]["target_embedded"] > p["Fast"]["target_embedded"] for p in pairs.values())
        lost = sum(p["Balanced"]["target_embedded"] < p["Fast"]["target_embedded"] for p in pairs.values())
        changed = sum(p["Balanced"]["proposal"] != p["Fast"]["proposal"] for p in pairs.values())
        html += f"""</tbody></table><p>Across {len(pairs)} matched pairs, Balanced gained {gained} usable views
and lost {lost} compared with Fast. The single-capture proposal changed in {changed} pairs.
An embedding alone does not establish identity.</p><h3>Individual views</h3>
<table><thead><tr><th scope="col">Target px</th><th scope="col">Transform</th><th scope="col">Mode</th>
<th scope="col">Found px</th><th scope="col">Detected</th><th scope="col">Usable</th>
<th scope="col">Decision</th><th scope="col">Proposal</th><th scope="col">ms</th></tr></thead><tbody>"""
        for row in probes:
            html += "<tr>" + "".join(f"<td>{escape(str(row[k])) if row[k] is not None else '—'}</td>"
                for k in ("target_px", "transform", "mode", "detected_px", "target_detected",
                          "target_embedded", "outcome", "proposal", "processing_ms")) + "</tr>"
    return html + "</tbody></table></article></body></html>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--output", type=Path, default=ROOT/"experiments")
    action.add_argument("--verify", type=Path, help="Check saved output files without running inference")
    parser.add_argument("--check-models", action="store_true",
                        help="With --verify, also compare installed weights with the saved run")
    args = parser.parse_args()
    if args.check_models and not args.verify:
        parser.error("--check-models requires --verify and a saved run folder.")
    try:
        run(args)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def run(args):
    models = ROOT / "models"
    if args.verify:
        checked_metadata = verify_run(args.verify, models=models if args.check_models else None)
        if args.check_models:
            print("Installed recognition and stability model settings match the saved run.")
        print("All nine CSV files and the HTML report match conditions.json.")
        print("Run settings verified." if checked_metadata else
              "Legacy run. The settings have no checksum and remain unverified.")
        return

    snapshot = model_snapshot(models)
    import cv2
    import onnxruntime as ort
    import numpy as np
    import skimage
    from core.attendance import Policy
    from core.performance import LIGHT, THREADS
    from core.experiment_manifest import manifest, load_fixture, check_results
    from core.experiments import run_trial, stress_images, distinct_visitors
    from face_recognition_module import (FaceRecognitionModule, MIN_FACE_SIZE_RECO,
                                         MIN_DET_SCORE_RECO, BLUR_THRESHOLD_ENROLL)

    metadata = manifest()
    metadata["face_size"].update(min_face_side_px=MIN_FACE_SIZE_RECO, min_detection_score=MIN_DET_SCORE_RECO,
                                 min_laplacian_variance=BLUR_THRESHOLD_ENROLL)
    metadata.update(snapshot, onnxruntime=ort.__version__, inference_threads=THREADS,
                    light_mode=LIGHT, python=sys.version.split()[0])
    seeds = metadata["seeds"]
    validation_seeds = metadata["validation_seeds"]
    visitor_seeds = metadata["visitor_seeds"]
    support_seeds = metadata["support_seeds"]
    photo = load_fixture(Path(skimage.__file__).parent / "data/astronaut.png")
    with TemporaryDirectory() as folder:
        engine = FaceRecognitionModule(experiment_root=Path(folder) / "gallery")
        if (engine.stability is not None) != snapshot["stability_enabled"]:
            raise ValueError("Stability model could not be loaded consistently. Check stability.npz.")
        rows = [r for seed in seeds for r in run_trial(engine, seed, 100, expanded=True)]
        summary = list(pooled(rows))
        trials = list(held_out(engine, validation_seeds))
        validation = list(validation_summary(trials))
        distinct = [r for seed in visitor_seeds for r in distinct_visitors(engine, seed)]
        visitors = list(pooled(distinct))
        for row in visitors:
            row["false_marks_prevented"] = visitors[0]["false_marks"]-row["false_marks"]
            row["extra_misses"] = visitors[0]["true_marks"]-row["true_marks"]
        photo_trials = [r for mixed in (False, True) for seed in support_seeds
                        for r in distinct_visitors(engine, seed, mixed=mixed)]
        support = list(pooled(photo_trials))
        baseline = {r["gallery"]: r for r in support if r["rule"] == "Off"}
        for row in support:
            control = baseline[row["gallery"]]
            row["false_marks_prevented"] = control["false_marks"] - row["false_marks"]
            row["extra_misses"] = control["true_marks"] - row["true_marks"]
        images = list(stress_images(engine, photo))
    check_results(rows, trials, distinct, photo_trials, images)
    metadata.update(wrong_updates=20, separation_seconds=60, thresholds=asdict(Policy()),
                    numpy=np.__version__, opencv=cv2.__version__,
                    skimage=skimage.__version__)
    check_models(snapshot, models)
    with staged_run(args.output, metadata) as (out, final):
        write_csv(out/"trials.csv", rows)
        write_csv(out/"summary.csv", summary)
        write_csv(out/"images.csv", images)
        write_csv(out/"validation_trials.csv", trials)
        write_csv(out/"validation.csv", validation)
        write_csv(out/"support.csv", support)
        write_csv(out/"support_trials.csv", photo_trials)
        write_csv(out/"visitors.csv", visitors)
        write_csv(out/"visitor_trials.csv", distinct)
        (out/"report.html").write_text(report(summary, images, validation, visitors, support), encoding="utf8")
    print(final.resolve())


if __name__ == "__main__":
    main()
