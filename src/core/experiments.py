"""Reproducible decision trials. No register, network or camera access."""
from collections import Counter
from copy import copy
from dataclasses import replace
import numpy as np

from core.attendance import Capture, Detection, Lecture, Policy
from core.registry import unit


def metrics(counts):
    tp, fp = counts["present", "Present"], counts["absent", "Present"]
    pending = counts["present", "Review"]
    missed = pending + counts["present", "Not detected"]
    def ratio(a, b):
        return round(a/b, 6) if b else None
    return dict(precision=ratio(tp, tp+fp), recall=ratio(tp, tp+missed),
                f1=ratio(2*tp, 2*tp+fp+missed), true_marks=tp, false_marks=fp,
                present_review=pending, present_undetected=missed-pending,
                absent_review=counts["absent", "Review"],
                absent_undetected=counts["absent", "Not detected"])


def run_trial(engine, seed, size, *, expanded=False, visitor_points=6, variable_visitor=False, validation=False):
    """Hold the roster and all other probes fixed when varying visitor duration."""
    if validation and (visitor_points != 6 or expanded):
        raise ValueError("Validation runs all visitor durations with the adaptive gallery.")
    if not 0 <= visitor_points <= 6:
        raise ValueError("Visitor duration must be zero to six checkpoints.")
    engine = copy(engine)
    engine.db = copy(engine.db)
    rng = np.random.default_rng(seed)
    visitor_rng = np.random.default_rng(seed+20000)
    roster = tuple(f"S{i:03}" for i in range(size))
    present = set(roster[:size*4//5])
    def noise():
        return unit(rng.standard_normal(512))
    def mix(base, weight):
        return unit(weight*base + np.sqrt(1-weight**2)*noise())

    bases = {key: noise() for key in roster}
    current = {key: mix(base, rng.uniform(.47, 1)) for key, base in bases.items()}
    engine.db.data = {key: [mix(base, .92) for _ in range(5)] for key, base in bases.items()}
    engine.recent = {key: [mix(base, .95)] for key, base in current.items()}
    galleries = {"Adaptive": engine.recent}
    if expanded:
        # A separate RNG keeps all probes identical to the clean run.
        shuffled = np.random.default_rng(seed+10000).permutation(roster)[:size//5]
        wrong = engine.recent.copy()
        for i, key in enumerate(shuffled):
            wrong[key] = engine.recent[shuffled[i-1]]
        galleries["Wrong updates"] = wrong
    lectures = {name: Lecture("Synthetic", roster, Policy(), "09:00") for name in galleries}
    if validation:
        lectures = {n: Lecture("Synthetic", roster, Policy(), "09:00") for n in (1,2,6)}
    for point in range(1, 7):
        probes = [mix(current[key], rng.uniform(.60, .93)) for key in roster
                  if key in present and rng.random() < .82]
        # One unrelated visitor and a deliberately similar visitor challenge false marks.
        similarity = visitor_rng.uniform(.60, .93) if variable_visitor else .78
        probes.extend([noise(), mix(current[roster[-1]], similarity)])
        if point > visitor_points:
            probes.pop()
        ranks = engine.db.candidates(probes, roster)
        # All validation scenarios share embeddings and rankings. Resolve each probe
        # once, then omit the visitor before checking same-view conflicts.
        resolved = {}
        for name, lecture in lectures.items():
            gallery = "Adaptive" if validation else name
            if gallery not in resolved:
                engine.recent = galleries[gallery]
                resolved[gallery] = [engine.resolve(v, lecture.policy, rank)
                                     for v, rank in zip(probes, ranks, strict=True)]
            candidates = resolved[gallery]
            if validation and point > name:
                candidates = candidates[:-1]
            faces = [Detection((), *match) for match in candidates]
            seen = Counter(f.student for f in faces if f.student)
            for face in faces:
                if face.student and seen[face.student] > 1:
                    face.decision = "conflict"
            lecture.captures.append(Capture(f"09:{(point-1)*10:02}", faces, b"", checkpoint=point,
                                            metrics={"elapsed_s": (point-1)*600}))
    rows = []
    for points in ((6,) if validation else (1, 6)):
        for name in (lectures if validation else ("Originals", *galleries)):
            lecture = lectures[name] if validation else lectures.get(name, lectures["Adaptive"])
            for rule in (("Standard", "Paired", "Separated") if (expanded or validation) and points == 6 else ("Standard",)):
                subset = replace(lecture, captures=lecture.captures[:points],
                                 strict_timing=rule=="Separated", paired_timing=rule=="Paired")
                result = subset.results(name != "Originals")
                counts = Counter(("present" if k in present else "absent", status)
                                 for k, status in result.items())
                row = dict(seed=seed, roster=size, checkpoints=points, gallery=name,
                           rule=rule, **metrics(counts))
                if validation:
                    row = dict(visitor_points=name, **row)
                    row["gallery"] = "Adaptive"
                rows.append(row)
    return rows


def stress_images(engine, photo):
    """Compare both camera modes on the same locally bundled image."""
    import cv2
    engine = copy(engine)
    engine.db = copy(engine.db)
    faces = engine.app.get(photo)
    if not faces:
        raise ValueError("No face detected in the bundled reference.")
    face = max(faces, key=lambda f: f.det_score)
    engine.db.data = {"fixture": [unit(face.embedding)]}
    engine.recent = {}
    left, top, right, bottom = map(int, face.bbox)
    covered = photo.copy()
    covered[(top+bottom)//2:bottom, left:right] = 100
    patterned = photo.copy()
    rng = np.random.default_rng(808)
    region = patterned[(top+bottom)//2:bottom, left:right]
    region[:] = rng.integers(0, 256, region.shape, dtype=np.uint8)
    severe = photo.copy()
    severe[top+round((bottom-top)*.34):bottom, left:right] = 127
    partial = []
    for fraction in (.35, .40, .45, .50):
        clutter = photo.copy()
        section = clutter[top+round((bottom-top)*fraction):bottom, left:right]
        section[:] = rng.integers(0, 256, section.shape, dtype=np.uint8)
        partial.append((f"Clutter below {fraction:.0%}", clutter))
    cases = [("Reference", photo), ("Dim 35%", cv2.convertScaleAbs(photo, alpha=.35)),
             ("Bright 160%", cv2.convertScaleAbs(photo, alpha=1.6)),
             ("Blur sigma 4", cv2.GaussianBlur(photo, (25,25), 4)),
             ("Lower face covered", covered), ("Textured cover", patterned),
             ("High cover", severe), *partial]
    from core.image_trials import views, measure

    def compare(name, frame, probe=None):
        modes = ((False, False), (True, False)) if probe else ((False, False), (True, False), (True, True))
        for balanced, retry in modes:
            lecture = Lecture("Stress", ("fixture",), Policy(), "09:00", balanced=balanced, retry_covered=retry,
                              zones={1: [(15, 0, 65, 65)]})
            view, _ = engine.observe(frame.copy(), lecture, "09:00", 1, 1)
            lecture.captures.append(view)
            candidates = [d.score for d in view.detections if d.student == "fixture"]
            row = dict(condition=name, mode="Balanced + retry" if retry else view.metrics["mode"], detections=len(view.detections),
                       usable=view.metrics["embedded"], candidate_score=round(max(candidates), 4) if candidates else None,
                       proposal=lecture.results()["fixture"], retries=view.metrics["retries_covered"],
                       supported=view.metrics["supported_covered"], masked_embeddings=view.metrics["masked_embeddings"], processing_ms=view.metrics["total_ms"])
            if probe:
                row.update(measure(view, *probe, frame))
            yield row

    for name, frame in cases:
        yield from compare(name, frame)
    for target, label, projected, frame in views(photo, face.bbox):
        yield from compare(f"{target} px {label}", frame, (target, label, projected))


def distinct_visitors(engine, seed, *, mixed=None, guard_margin=None, outside_quality=.92):
    """Separate synthetic identities, with matched probes across registration conditions."""
    db = copy(engine.db)
    rng = np.random.default_rng(seed)

    def noise():
        return unit(rng.standard_normal(512))

    def mix(base, weight):
        return unit(weight*base + np.sqrt(1-weight**2)*noise())

    roster = tuple(f"S{i:03}" for i in range(100))
    present = roster[:80]
    bases = {key: noise() for key in roster}
    # Four visitors resemble absentees. Four additional similar enrollments
    # challenge genuine students even though those other people never visit.
    visitors = tuple(f"V{i}" for i in range(4))
    for i in range(4):
        bases[visitors[i]] = mix(bases[roster[-1-i]], rng.uniform(.70,.94))
        bases[f"D{i}"] = mix(bases[roster[i]], rng.uniform(.70,.94))
    current = {key: mix(base, rng.uniform(.68,.99)) for key, base in bases.items()}
    db.data = {key: [mix(base, .92 if key in roster else outside_quality) for _ in range(5)]
               for key, base in bases.items()}
    enrolled = [key for key in bases if key not in visitors]
    cases = {"Roster only": (), "Unregistered": enrolled,
             "Half enrolled": enrolled + list(visitors[:2]), "All enrolled": list(bases)}
    if mixed is not None:
        from core.quality import check_support
        if mixed:
            for i, visitor in enumerate(visitors):
                for target in (roster[i], roster[-1-i]):
                    db.data[target][4] = bases[visitor]
        cases = {"Roster only": (), "Support": ()}
    trials = {label: Lecture("Distinct", roster, Policy(), "09:00", paired_timing=guard_margin is None,
                          guarded_timing=guard_margin is not None)
              for label in cases}
    for point in range(1, 7):
        probes = [mix(current[k], rng.uniform(.65,.96)) for k in present if rng.random() < .82]
        probes += [mix(current[k], rng.uniform(.65,.96)) for k in visitors]
        rankings = db.candidates(probes, roster)
        faces = [Detection((), *trials["Roster only"].policy.decide(rank)) for rank in rankings]
        seen = Counter(f.student for f in faces if f.student)
        for f in faces:
            if f.student and seen[f.student] > 1:
                f.decision = "conflict"
        for label, lecture in trials.items():
            held = db.roster_conflicts(probes, faces, roster, cases[label], lecture.policy,
                                       guard_margin=bool(guard_margin)) if cases[label] else set()
            checked = [replace(f, decision="roster conflict") if i in held else f for i, f in enumerate(faces)]
            if label == "Support":
                checked = [replace(f) for f in faces]
                check_support(lecture, checked, probes, db.data)
            lecture.captures.append(Capture(f"09:{(point-1)*10:02}", checked, b"", checkpoint=point,
                                            metrics={"elapsed_s": (point-1)*600}))
    for label, lecture in trials.items():
        counts = Counter(("present" if k in present else "absent", status)
                         for k, status in lecture.results().items())
        gallery = label if mixed is None else ("Mixed" if mixed else "Consistent")
        rule = "Paired" if mixed is None else ("On" if label == "Support" else "Off")
        if guard_margin is not None:
            rule = "Guarded margin" if guard_margin else "Guarded tie"
        yield dict(seed=seed, gallery=gallery, checkpoints=6, rule=rule, **metrics(counts))
