"""Self-contained printable Day 20 comparisons. Values come from local runs."""
from html import escape

from core.image_trials import WIDTHS, MODES
from core.condition_study import CONDITIONS


def reconstruction_chart(rows):
    """A common cosine scale for the paired offline experiment."""
    marks = []
    for row in rows:
        marks.append(f'<b>{int(row["width"])} px</b>')
        for key in ("single_best", "reconstructed"):
            value = float(row[key])
            if not -1 <= value <= 1:
                raise ValueError("Invalid cosine similarity")
            marks.append(f'<span>{value:.4f}<meter min="-1" max="1" value="{value}"></meter></span>')
    return """<section><h2>Four-frame reconstruction</h2>
<p>Cosine similarity from −1 to 1 on one aligned portrait, using simulated half-pixel offsets.
This experiment assumes perfect registration. It cannot establish live recognition gains.</p>
<div style="display:grid;grid-template-columns:1fr 2fr 2fr;gap:12px">
<b>Crop</b><b>Best single frame</b><b>Four frames</b>""" + "".join(marks) + "</div></section>"


def render(camera, images, failures, reconstruction=None):
    def bar(n, total):
        if not 0 <= n <= total or total <= 0:
            raise ValueError("Invalid study count")
        return f'<td><b>{n:,} / {total:,}</b><meter min="0" max="{total}" value="{n}"></meter></td>'

    def section(title, summary, headers, rows):
        return (f'<section><h2>{title}</h2><p>{summary}</p><table><thead><tr>' +
                ''.join(f'<th>{h}</th>' for h in headers) + '</tr></thead><tbody>' +
                ''.join(rows) + '</tbody></table></section>')

    attendance = []
    for key, name in (("single_camera", "One camera"), ("two_cameras", "Two cameras"),
                      ("reconciled", "Two + conflict check")):
        row = camera[key]
        attendance.append(f'<tr><th scope="row">{name}</th>' +
                          bar(row['true_marks'], 1600) + bar(row['false_marks'], 400) +
                          f'<td>{row["present_review"]}</td><td>{row["present_undetected"]}</td></tr>')
    panels = [section("Attendance decisions", "20 synthetic lectures · 80 present and 20 absent per lecture. "
                      "Six returning visitors resemble absent students. Lower false marks are better.",
                      ("Setup", "Correct marks", "False marks", "In review¹", "Unseen¹"), attendance)]
    for title, summary, labels in (
        ("Face width", "Each width is tested under six conditions. Width is a proxy for distance.",
         [f"{w} px" for w in WIDTHS]),
        ("Image conditions", "Seven widths per condition. Tilt is a 20° image rotation, not a change in head yaw.",
         CONDITIONS)):
        rows = []
        for label in labels:
            cells = [f'<tr><th scope="row">{label}</th>']
            for mode in MODES:
                counts = images[label][mode]
                cells.extend(bar(counts[key], counts["total"]) for key in ("detected", "matched"))
            rows.append(''.join(cells) + '</tr>')
        panels.append(section(title, summary, ("Input", "Fast detected", "Fast matched",
                                                "Balanced detected", "Balanced matched"), rows))
    status = ("Regression detected · " + escape(" / ".join(failures)) if failures
              else "No regression against the saved attendance baseline")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ClassSense · Day 20 comparisons</title>
<style>
body{font:16px/1.5 'Segoe UI',sans-serif;color:#203c34;background:#f6f5ed;margin:4% auto;max-width:980px;padding:0 16px}
header,section{border-radius:20px;padding:20px 28px;margin:16px 0;background:#fff;overflow:auto}
header{color:white;background:#155747}h1,h2,p{margin:4px 0 12px}h1{font-size:32px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;border-bottom:1px solid #e4ebe6;padding:9px;min-width:90px}
thead{color:#52655d;font-size:14px}meter{width:100%;display:block;accent-color:#217b65}
footer{padding:0 16px;font-size:14px}@media print{body,header{background:white;color:black;font-size:12px}
section{break-inside:avoid;padding:6px;overflow:visible}}
</style><header>CLASSSENSE &nbsp; / &nbsp; DAY 20<h1>Camera coverage and recognition</h1>""" + status + """
</header>""" + panels[0] + """<footer>¹ Present students only. Each camera setup uses the same synthetic identities.
The simulation does not run the image detector.</footer>
<h2>One portrait, 42 views per mode</h2><p>A match requires a probable or strong score on the target face.
These are two breakdowns of the same images. They cannot establish demographic fairness, classroom accuracy
or false match rates.</p>""" + ''.join(panels[1:]) + (reconstruction_chart(reconstruction) if reconstruction else '') + """
<footer>Source and model hashes are in manifest.json. Raw counts are in results.json.</footer></html>"""
