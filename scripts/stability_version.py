"""Inspect or explicitly change the advisory network for the next app start."""
import argparse
from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from core.model_versions import state, switch

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--activate", type=Path)
    group.add_argument("--rollback", action="store_true")
    group.add_argument("--bundled", action="store_true")
    group.add_argument("--compare", type=Path, nargs="+")
    args = parser.parse_args()
    root = ROOT/"data"/"stability_versions"
    if args.compare:
        for run in args.compare:
            print(run.name, json.loads((run/"experiment.json").read_bytes())["stability"])
    elif args.activate or args.rollback or args.bundled:
        print("Next start", switch(root,args.activate,bundled=args.bundled))
    else:
        print("Active, previous", *state(root))
