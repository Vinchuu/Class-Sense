"""Day 20 paired confirmation replay. No camera, student records or model downloads."""
from collections import Counter

from core.attendance import Lecture, Policy
from core.database import FaceDatabase
from core.experiments import metrics
from core.paired_trials import session_inputs
from face_recognition_module import FaceRecognitionModule

RULES = {"Standard":{}, "Paired":{"paired_timing":True}, "Guarded":{"guarded_timing":True},
         "Separated":{"strict_timing":True}}


def replay(seeds, policy, rules, gallery="prior"):
    # Only the actual ranking and resolution methods are needed for synthetic vectors.
    engine = FaceRecognitionModule.__new__(FaceRecognitionModule)
    engine.db = FaceDatabase.__new__(FaceDatabase)
    for i, seed in enumerate(seeds):
        duration = (1,2,6)[i%3]
        keys, arrivals, captures = session_inputs(engine,seed,visitor_points=duration,policy=policy)
        for outage in (False,True):
            views = [v for v in captures[gallery] if not outage or v.checkpoint not in (1,4)]
            for name in rules:
                lecture = Lecture("Frozen",keys,policy,"09:00",captures=views,**RULES[name])
                predictions, counts = lecture.assess()
                for key in keys:
                    yield dict(seed=seed, rule=name, outage=outage, visitor_points=duration,
                               source=key, arrival=arrivals[key], present=bool(arrivals[key]),
                               result=predictions[key], counted=counts[key],
                               outcome=("false_mark" if not arrivals[key] and predictions[key]=="Present"
                                        else "missed_present" if arrivals[key] and predictions[key]!="Present"
                                        else "absent_review" if predictions[key]=="Review" else "correct"))


def summarize(rows):
    groups = {}
    for row in rows:
        counts = groups.setdefault((row["rule"],row["outage"]),Counter())
        counts["present" if row["present"] else "absent",row["result"]] += 1
    return [dict(rule=name,outage=outage,**metrics(counts)) for (name,outage),counts in groups.items()]


def select(scores, budget=.015):
    """Require the recall budget in both arms. Break false-mark ties by true marks."""
    arms = {(r["rule"],r["outage"]):r for r in scores}
    def recall(row):
        return row["true_marks"] / (row["true_marks"]+row["present_review"]+row["present_undetected"])
    def eligible(name):
        return all(recall(arms["Standard",outage])-recall(arms[name,outage]) <= budget+1e-12
                   for outage in (False,True))
    def rank(name):
        rows = [arms[name,b] for b in (False,True)]
        return sum(r["false_marks"] for r in rows), -sum(r["true_marks"] for r in rows)
    return min((name for name in RULES if eligible(name)),key=rank)
