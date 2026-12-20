"""Initialize local databases and check for incomplete reference sets."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import DATA_DIR, REPORTS_DIR
from core.terms import Terms
from core.history import History


def setup():
    History(REPORTS_DIR)
    registry = Terms(DATA_DIR).active()
    originals, updates = registry.gallery()
    print(f"{len(registry.students())} registered, {len(originals)} enrolled, {len(updates)} adapted")
    if any(len(samples) != 5 for samples in originals.values()):
        raise ValueError("Incomplete reference set detected.")


if __name__ == "__main__":
    setup()
