"""Offline, aggregate-only report for the paired replay runner."""
from html import escape


def report(images, sessions, stability):
    def table(labels, rows):
        header = "".join(f"<th>{escape(label)}</th>" for label in labels)
        body = "".join("<tr>"+"".join(f"<td>{escape(str(x))}</td>" for x in row)+"</tr>" for row in rows)
        return f'<div><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>'

    def percent(value):
        return f"{value:.1%}" if value is not None else "—"

    sections = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClassSense | Paired trials</title>
<style>
body{font:16px/1.55 'Segoe UI',sans-serif;color:#203c33;background:#f6f5ef;margin:4% auto;max-width:1060px;padding:16px}
h1{font-size:34px;margin:0}h2{margin:34px 0 4px}p{max-width:84ch}div{overflow:auto;border-radius:14px}
table{width:100%;border-collapse:collapse;background:#fff;font-variant-numeric:tabular-nums}
th{background:#215546;color:white}td,th{text-align:right;white-space:nowrap;padding:10px 12px}
td:first-child,th:first-child{text-align:left}tr:nth-child(even){background:#e7efe9}
a{color:#176248}strong{color:#864121}@media print{body{font-size:10pt}td,th{padding:4px}div{break-inside:avoid}}
</style><main><h1>ClassSense · Paired trials</h1>
<strong>Simulation only. No independent classroom identities were tested.</strong>
<h2>Attendance over a lecture</h2>
<p>Four simulated evaluation groups of 100 students. Presence means attending any part of the full lecture.
Twenty students per group join at point four. The outage removes points one and four.
Helped and harmed count changes in correct decisions versus originals on the same schedule.
Review counts as unconfirmed.</p>"""]
    sections.append(table(["Gallery","Points","Outage","Precision","Recall","False marks","Review","Helped","Harmed"],
        [(r["gallery"], r["scheduled"], "Yes" if r["outage"] else "No", percent(r["precision"]), percent(r["recall"]),
          r["false_marks"], r["present_review"]+r["absent_review"], r["helped"],r["harmed"]) for r in sessions]))
    sections.append("""<p>Prior uses simulated earlier updates. Contaminated deliberately substitutes the wrong update
for one in five students. <a href="evaluation_cases.csv">Inspect each simulated decision</a></p>
<h2>Camera mode and mirror retry</h2><p>One source photo, transformed and compared against its own reference
and a synthetic decoy. Added matches measure extra checkpoint support. A single probable match still needs review.
The time difference is the median of paired observations relative to mirror off.</p>""")
    sections.append(table(["Mode","Mirror","Trials","Retries","Added correct","Added incorrect","Median ms","Change ms"],
        [(r["mode"],"On" if r["mirror"] else "Off",r["trials"],r["retries"],r["added_correct"],
          r["added_incorrect"],r["median_ms"],r["paired_delta_ms"]) for r in images]))
    sections.append(f'<p>Process peak across all modes {max(r["process_peak_mib"] for r in images):.1f} MiB. '
                    '<a href="mode_scores.csv">Full metrics</a></p>')
    sections.append("""<h2>Embedding stability</h2><p>Mean absolute error against similarity to the clean crop.
Lower is better. Baselines fit on different degradation levels of the same photograph.
This cannot measure generalization to new people.</p>""")
    sections.append(table(["Predictor","Probes","Error"],[(r["model"],r["probes"],r["mae"]) for r in stability]))
    sections.append('<p><a href="conditions.json">Conditions and file hashes</a></p></main></html>')
    return "\n".join(sections)
