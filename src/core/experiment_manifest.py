"""Inputs and expected comparisons for the offline ClassSense experiment."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

from core import image_trials
import cv2
import numpy as np

ASTRONAUT_SHA256 = "88431cd9653ccd539741b555fb0a46b61558b301d4110412b5bc28b5e3ea6cb5"
SEEDS = {
    "seeds": range(401, 413),
    "validation_seeds": range(901, 925),
    "visitor_seeds": range(1801, 1841),
    "support_seeds": range(2101, 2141),
}
CONDITIONS = ("Reference", "Dim 35%", "Bright 160%", "Blur sigma 4",
              "Lower face covered", "Textured cover", "High cover",
              "Clutter below 35%", "Clutter below 40%", "Clutter below 45%", "Clutter below 50%")
MODES = ("Fast", "Balanced", "Balanced + retry")
RULES = ("Standard", "Paired", "Separated")


def load_fixture(path):
    """Read exactly the bundled source, without a download or user photo fallback."""
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != ASTRONAUT_SHA256:
        raise ValueError("Unexpected astronaut.png. Check the installed scikit-image fixture.")
    photo = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if photo is None or photo.shape != (512, 512, 3):
        raise ValueError("Cannot decode the expected 512 × 512 astronaut fixture.")
    return photo


def manifest():
    seeds = [seed for group in SEEDS.values() for seed in group]
    if len(seeds) != len(set(seeds)):
        raise ValueError("Synthetic roster seeds must be distinct across experiment groups.")
    return dict(version=2, face_size=image_trials.settings(), **{k: list(v) for k, v in SEEDS.items()},
                roster=100, present=80, absent=20,
                synthetic_source="NumPy default_rng, 512-dimensional vectors, five originals",
                truth="S000 through S079 present, S080 through S099 absent in every trial",
                fixture="scikit-image astronaut.png", fixture_sha256=ASTRONAUT_SHA256,
                image_scope="One source shared by reference and probes, sensitivity only",
                conditions=CONDITIONS, modes=MODES, texture_seed=808,
                retention="Temporary gallery removed on exit. Delete aggregate run folders manually.")


def check_trials(rows, seeds, cases):
    expected = Counter((seed, *case) for seed, case in product(seeds, cases))
    actual = Counter((r["seed"], r["checkpoints"], r["gallery"], r["rule"],
                      r.get("visitor_points")) for r in rows)
    if actual != expected:
        raise ValueError("Missing, duplicate or unexpected experiment comparison.")
    for row in rows:
        present = (row["true_marks"], row["present_review"], row["present_undetected"])
        absent = (row["false_marks"], row["absent_review"], row["absent_undetected"])
        if (any(type(n) is not int or n < 0 for n in present + absent)
                or sum(present) != 80 or sum(absent) != 20):
            raise ValueError(f"Invalid attendance counts for seed {row['seed']}.")


def check_results(rows, validation, visitors, support, images):
    galleries = ("Originals", "Adaptive", "Wrong updates")
    check_trials(rows, SEEDS["seeds"], (
        (points, gallery, rule, None) for points in (1, 6) for gallery in galleries
        for rule in (RULES if points == 6 else ("Standard",))))
    check_trials(validation, SEEDS["validation_seeds"],
                 product((6,), ("Adaptive",), RULES, (1, 2, 6)))
    check_trials(visitors, SEEDS["visitor_seeds"], product(
        (6,), ("Roster only", "Unregistered", "Half enrolled", "All enrolled"), ("Paired",), (None,)))
    check_trials(support, SEEDS["support_seeds"],
                 product((6,), ("Consistent", "Mixed"), ("Off", "On"), (None,)))
    image_trials.validate([r for r in images if "target_px" in r])
    if Counter((r["condition"], r["mode"]) for r in images if "target_px" not in r) != Counter(product(CONDITIONS, MODES)):
        raise ValueError("Incomplete or duplicate image stress comparison.")
