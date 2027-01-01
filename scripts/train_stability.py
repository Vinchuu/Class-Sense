"""Train a small stability predictor and run a separate two-view recognition experiment."""
import argparse
from hashlib import sha256
from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from core.inference import LocalAnalysis, embed_crops, norm_crop
from core.registry import unit
from core.quality import Stability, features, second_view
from core.attendance import Policy


def distort(img, rng):
    yield "clean", img
    for size in (48,32,24,16,12):
        small = cv2.resize(img, (size,size), interpolation=cv2.INTER_AREA)
        yield "small", cv2.resize(small,(112,112))
    for sigma in (1,2,3,4):
        yield "blur", cv2.GaussianBlur(img,(0,0),sigma)
    for brightness in (.15,.32,.55,1.5):
        yield "exposure", np.clip(img*brightness,0,255).astype(np.uint8)
    for sigma in (8,18,32):
        yield "noise", np.clip(img + rng.normal(0,sigma,img.shape),0,255).astype(np.uint8)
    for quality in (5,12,30):
        data = cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,quality])[1]
        yield "jpeg",cv2.imdecode(data,cv2.IMREAD_COLOR)


def collect(source, app):
    seen = set()
    folders = sorted(p for p in source.iterdir() if p.is_dir())
    rows = []
    skipped = 0
    rng = np.random.default_rng(71)
    for identity,folder in enumerate(folders):
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in {".png",".jpg",".jpeg",".webp"}:
                continue
            img = cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_COLOR)
            if img is None:
                skipped += 1
                continue
            fingerprint = sha256(str(img.shape).encode() + img.tobytes()).digest()
            if fingerprint in seen:
                raise ValueError("Duplicate decoded image in training input. Remove repeated sources.")
            seen.add(fingerprint)
            boxes, points = app.det_model.detect(img,threshold=.5,max_num=0)
            if len(boxes)!=1 or points is None:
                skipped += 1
                continue
            crop = norm_crop(img,landmark=points[0])
            conditions, crops = zip(*distort(crop,rng))
            model = app.models["recognition"]
            vectors = embed_crops(model,crops)
            mirrored = embed_crops(model,[cv2.flip(c,1) for c in crops])
            rows.append((identity,conditions,np.stack([features(c,v) for c,v in zip(crops,vectors)]),
                         np.stack([unit(v) for v in vectors]),np.stack([unit(v) for v in mirrored])))
            print("Processed",len(rows),"portraits",flush=True)
    if len({r[0] for r in rows}) < 2:
        raise ValueError("Provide at least two different identity folders.")
    return rows,skipped


def trial(rows):
    policy = Policy()
    # Exclude the query source and all its derivatives from the original gallery.
    results = {}
    for i,(key,conditions,_,native,flip) in enumerate(rows):
        ids = sorted({r[0] for r in rows})
        gallery = {k:np.array([r[3][0] for j,r in enumerate(rows) if j!=i and r[0]==k]) for k in ids}
        if len(gallery[key])<3:
            continue
        def score(probes):
            return {k:np.sort(probes@refs.T,axis=1)[:,-3:].mean(axis=1) for k,refs in gallery.items()}

        original = score(native)
        mirrored = score(flip)
        combined = score(np.stack([unit(a+b) for a,b in zip(native,flip)]))
        selective = {k:array.copy() for k,array in original.items()}
        for j in range(len(conditions)):
            def rank(values):
                return sorted(((k,float(v[j])) for k,v in values.items()),key=lambda pair:-pair[1])
            initial = rank(original)
            improvement = second_view(policy,initial,rank(mirrored),rank(combined))
            if improvement is not None:
                selective[initial[0][0]][j] = improvement
        for label,scores in [("original",original),("two_view",combined),("selective",selective)]:
            other = np.max([v for k,v in scores.items() if k!=key],axis=0)
            for cond,correct,wrong in zip(conditions,scores[key],other):
                for group in (cond,"overall"):
                    row = results.setdefault(group,{}).setdefault(label,dict(n=0,supported=0,wrong=0,mean=0.))
                    row["n"] += 1
                    row["supported"] += int(correct >= .50 and correct-wrong >= .05)
                    row["wrong"] += int(wrong >= .50 and wrong-correct >= .05)
                    row["mean"] += float(correct)
    for group in results.values():
        for row in group.values():
            row["mean"] = round(row["mean"]/row["n"],4)
    return results


def fit(rows, dest):
    ids = sorted({r[0] for r in rows})
    if len(ids) < 2:
        raise ValueError("Separate training and holdout identities required.")
    cutoff = min(len(ids)-1,max(1,int(.8*len(ids))))
    def arrays(keys):
        selected = [r for r in rows if r[0] in keys]
        return np.vstack([r[2] for r in selected]), np.concatenate([r[3]@r[3][0] for r in selected])
    train,y = arrays(ids[:cutoff])
    test,target = arrays(ids[cutoff:])
    installed_mae = float(np.mean(abs(Stability().predict(test)-target)))
    scaler = StandardScaler().fit(train)
    net = MLPRegressor(hidden_layer_sizes=(16,8),solver="lbfgs",alpha=.15,
                       max_iter=2000,random_state=71,tol=1e-6)
    net.fit(np.clip(scaler.transform(train),-5,5),y)
    params = dict(mean=scaler.mean_,scale=scaler.scale_)
    for i,(w,b) in enumerate(zip(net.coefs_,net.intercepts_)):
        params.update({f"w{i}":w,f"b{i}":b})
    with TemporaryDirectory() as folder:
        path = Path(folder)/"candidate.npz"
        np.savez(path,**params)
        pred = Stability(path).predict(test)
        np.testing.assert_allclose(pred,np.clip(net.predict(np.clip(scaler.transform(test),-5,5)),0,1),atol=1e-6)
        mae = float(np.mean(abs(pred-target)))
        baseline = float(np.mean(abs(np.median(y)-target)))
        if not mae < baseline:
            raise ValueError(f"Stability head MAE {mae} did not beat constant baseline {baseline}.")
        dest.mkdir(exist_ok=True,parents=True)
        (dest/"candidate.tmp").write_bytes(path.read_bytes())
        (dest/"candidate.tmp").replace(dest/"stability.npz")
    return dict(installed_mae=round(installed_mae, 6), beats_installed=mae < installed_mae,
                candidate_sha256=sha256((dest/"stability.npz").read_bytes()).hexdigest(),
                train_identities=cutoff,holdout_identities=len(ids)-cutoff,train_views=len(y),
                holdout_views=len(target),mae=round(mae,4),constant_mae=round(baseline,4))


def publish(rows, skipped, parent):
    """Publish an immutable experiment folder without replacing deployed weights."""
    from core.experiment_output import model_snapshot
    parent = Path(parent).resolve()
    if parent.is_relative_to((ROOT / "models").resolve()):
        raise ValueError("Choose an experiment folder outside the installed models.")
    parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=parent) as work:
        stage = Path(work)/"candidate"
        stats = dict(portraits=len(rows), skipped=skipped, seed=71,
                     installed=model_snapshot(ROOT/"models"),
                     recognition=trial(rows), stability=fit(rows,stage))
        (stage/"experiment.json").write_text(json.dumps(stats,indent=2,allow_nan=False),encoding="utf8")
        dest = parent / ("stability-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        stage.rename(dest)
        return dest


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,help="One directory per identity with single-face images")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    app=LocalAnalysis(ROOT/"models/buffalo_l")
    app.prepare(ctx_id=0)
    rows,skipped=collect(args.source,app)
    print(publish(rows, skipped, args.output))
