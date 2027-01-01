"""Isolated paired replays. Never load institutional registrations or camera feeds."""
from collections import Counter
from hashlib import sha256
from statistics import median

import cv2
import numpy as np

from core.attendance import Capture, Detection, Lecture, Policy
from core.experiments import metrics
from core.inference import embed_crops, norm_crop
from core.quality import features
from core.registry import unit


def split_manifest(seed, size):
    # A source and every derivative inherit the same split.
    return [dict(source=f"sim-{seed}-{i:03}", seed=seed, references=5,
                 update_day=1, probe_day=2) for i in range(size)]


def check_split(left, right):
    seen = set()
    for group in (left, right):
        if not group:
            raise ValueError("Empty identity split")
        for row in group:
            if row["source"] in seen:
                raise ValueError("Overlapping source identities")
            if row["update_day"] >= row["probe_day"]:
                raise ValueError("Updates must predate probes")
            seen.add(row["source"])


def session_inputs(engine, seed, size=100, *, visitor_points=6, policy=None):
    """Simulated truth is physical presence at any scheduled slot, including outages."""
    policy = policy or Policy()
    rng = np.random.default_rng(seed)
    keys = tuple(row["source"] for row in split_manifest(seed, size))
    def noise():
        return unit(rng.normal(size=512))

    def vary(v, weight):
        return unit(weight*v + np.sqrt(1-weight**2)*noise())

    base = {k: noise() for k in keys}
    engine.db.data = {k:[vary(v,.94) for _ in range(5)] for k,v in base.items()}
    current = {k:vary(v,rng.uniform(.48,.96)) for k,v in base.items()}
    updates = {k:[vary(v,.94)] for k,v in current.items()}
    wrong = dict(updates)
    for i in range(0,size,5):
        wrong[keys[i]] = updates[keys[(i+5)%size]]
    galleries = {"original":{}, "prior":updates, "contaminated":wrong}
    arrivals = {key:(1 if i < .6*size else 4 if i < .8*size else 0) for i,key in enumerate(keys)}
    captures = {name:[] for name in galleries}
    for point in range(1,7):
        probes = [vary(current[k],rng.uniform(.65,.95)) for k in keys
                  if 0 < arrivals[k] <= point and rng.random() < .85]
        probes.append(vary(current[keys[-1]],.81))  # similar visitor
        if point > visitor_points:
            probes.pop()
        ranks = engine.db.candidates(probes, keys)
        for name, gallery in galleries.items():
            engine.recent = gallery
            faces = [Detection((), *engine.resolve(p, policy, r)) for p,r in zip(probes,ranks,strict=True)]
            counts = Counter(f.student for f in faces if f.student)
            for f in faces:
                if f.student and counts[f.student] > 1:
                    f.decision = "conflict"
            captures[name].append(Capture(str(point),faces,None,checkpoint=point,
                                          metrics={"elapsed_s": (point-1)*600}))
    return keys, arrivals, captures


def sessions(engine, seed, size=100):
    keys, arrivals, captures = session_inputs(engine, seed, size)
    for outage in (False,True):
        for slots in (1,6):
            outputs = {}
            for name, views in captures.items():
                usable = [v for v in views[:slots] if not outage or v.checkpoint not in (1,4)]
                outputs[name] = Lecture("Simulation",keys,Policy(),"09:00",captures=usable).results()
            for k in keys:
                yield dict(seed=seed, outage=outage, scheduled=slots, observed=len(usable),
                           source=k, arrival=arrivals[k], present=bool(arrivals[k]),
                           **{name:result[k] for name,result in outputs.items()})


def session_scores(rows):
    for outage in (False,True):
        for slots in (1,6):
            subset = [r for r in rows if r["outage"] == outage and r["scheduled"] == slots]
            for name in ("original","prior","contaminated"):
                counts = Counter(("present" if r["present"] else "absent",r[name]) for r in subset)
                def correct(r, field):
                    return (r[field] == "Present") == r["present"]
                yield dict(outage=outage, scheduled=slots, gallery=name,
                           helped=sum(correct(r,name) and not correct(r,"original") for r in subset),
                           harmed=sum(not correct(r,name) and correct(r,"original") for r in subset),
                           **metrics(counts))


def image_replay(engine, photo):
    """Measure real inference on one local source with simulated roster impostors."""
    from core.image_trials import views
    import win32api
    import win32process
    face = max(engine.app.get(photo),key=lambda f:f.det_score)
    vector = unit(face.embedding)
    rng = np.random.default_rng(135)
    offset = unit(rng.normal(size=512))
    offset = unit(offset - (offset @ vector)*vector)
    decoy = unit(.47*vector + np.sqrt(1-.47**2)*offset)
    engine.recent = {}
    # Warm up before timing. Each configuration sees the same frame and roster.
    engine.db.data = {"target":[vector]}
    engine.observe(photo.copy(), Lecture("Warmup",("target",),Policy(),"09:00"),"09:00")
    for i,(width, condition, _, frame) in enumerate(views(photo,face.bbox)):
        if width not in (16,40,88):
            continue
        for positive in (True,False):
            engine.db.data = {"target":[vector if positive else decoy]}
            for balanced in (False,True):
                for mirror in ((False,True) if i%2 else (True,False)):
                    lecture = Lecture("Replay",("target",),Policy(),"09:00", balanced=balanced,
                                      retry_mirror=mirror,zones={1:[(15,0,65,65)]})
                    capture,_ = engine.observe(frame.copy(),lecture,"09:00")
                    lecture.captures.append(capture)
                    peak = win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())["PeakWorkingSetSize"]
                    yield dict(width=width, condition=condition, positive=positive,
                               frame=sha256(frame).hexdigest(), mode="Balanced" if balanced else "Fast",
                               mirror=mirror, status=lecture.results()["target"],
                               counted=bool(lecture.counts()["target"]), retries=capture.metrics["retries_mirror"],
                               latency_ms=capture.metrics["total_ms"], process_peak_mib=round(peak/2**20,2))


def image_scores(rows):
    for mode in ("Fast","Balanced"):
        baseline = {}
        for mirror in (False,True):
            selected = [r for r in rows if r["mode"] == mode and r["mirror"] == mirror]
            pairs = {(r["width"],r["condition"],r["frame"],r["positive"]):r for r in selected}
            if not pairs or len(pairs)!=len(selected):
                raise ValueError("Missing or duplicate image trials")
            if not mirror:
                baseline = pairs
            if pairs.keys()!=baseline.keys():
                raise ValueError("Image pair mismatch")
            added = [r for k,r in pairs.items() if r["counted"] and not baseline[k]["counted"]]
            counts = Counter(("present" if r["positive"] else "absent",r["status"]) for r in selected)
            yield dict(mode=mode, mirror=mirror, trials=len(selected),
                       retries=sum(r["retries"] for r in selected),
                       added_correct=sum(r["positive"] for r in added),
                       added_incorrect=sum(not r["positive"] for r in added),
                       median_ms=round(median(r["latency_ms"] for r in selected),2),
                       paired_delta_ms=round(median(r["latency_ms"]-baseline[k]["latency_ms"] for k,r in pairs.items()),2),
                       process_peak_mib=max(r["process_peak_mib"] for r in selected), **metrics(counts))


def stability_replay(engine, photo):
    face = max(engine.app.get(photo),key=lambda f:f.det_score)
    crop = norm_crop(photo,face.kps)
    # Fit baselines on odd degradation levels and compare on even levels.
    probes = [crop]
    for level in range(1,9):
        probes.extend([cv2.GaussianBlur(crop,(0,0),level*.6),
                       cv2.convertScaleAbs(crop,alpha=1-level*.1),
                       cv2.resize(cv2.resize(crop,(90-level*10,)*2),(112,112))])
    embeddings = embed_crops(engine.app.models["recognition"],probes)
    x = np.stack([features(c,v) for c,v in zip(probes,embeddings,strict=True)])
    y = np.array([unit(v) @ unit(embeddings[0]) for v in embeddings])
    test = (np.arange(len(x))+2)//3 % 2 == 0
    test[0] = False
    design = np.column_stack([np.ones(len(x)),x[:,1:3],x[:,5]])
    weights = np.linalg.lstsq(design[~test],y[~test],rcond=None)[0]
    outputs = {"median":np.full(test.sum(),np.median(y[~test])),
               "light_contrast_focus":np.clip(design[test] @ weights,0,1),
               "installed_network":engine.stability.predict(x[test])}
    for model, values in outputs.items():
        yield dict(model=model, probes=int(test.sum()), independent_identities=0,
                   mae=round(float(np.abs(values-y[test]).mean()),6))
