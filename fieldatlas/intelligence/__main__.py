import argparse
import json
import os
from pathlib import Path

from ..pipeline import connect
from ..report import rows
from .analysis import distributions
from .model import read_config
from .outputs import publish
from .store import replay, run


def main():
    parser = argparse.ArgumentParser(description="Fieldatlas account intelligence")
    parser.add_argument("command",choices=["score","intelligence","scenarios","replay"])
    command = parser.parse_args().command
    data = Path("data")
    if command == "replay":
        with connect(data,read_only=True) as db:
            result = replay(db,os.environ["RUN_ID"])
            print(f"Reproduced {len(result[0])} sites and {len(result[2])} briefs")
        return
    cfg = read_config(Path(os.getenv("CONFIG","config/scoring.toml")))
    observations = json.loads(Path(os.getenv("EVIDENCE","config/evidence.json")).read_text())
    targets = [os.getenv("TARGET","orthopedic")] if command=="score" else list(cfg["specialties"])
    with connect(data) as db:
        profile = distributions(db)
        for target in targets:
            result = run(db,target,cfg,observations)
            root = Path("outputs/intelligence")
            if target != "orthopedic":
                root /= target
            saved = rows(db,"SELECT * EXCLUDE(config_json,source_json,evidence_json) FROM scoring_runs WHERE run_id=?",
                         [result[0][0]["run_id"]])[0]
            stats = publish(root,result,cfg,profile,saved)
            print(target, saved["run_id"], stats["eligible"]["readiness"],root)


if __name__ == "__main__":
    main()
