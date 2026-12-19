import argparse
import json
import os
from pathlib import Path

from .pipeline import ingest
from .report import export
from .source import acquire
from .verify import verify


def main():
    parser = argparse.ArgumentParser(description="Houston CMS office research")
    parser.add_argument("command", choices=["fetch", "ingest", "audit", "verify", "shortlist"])
    args = parser.parse_args()
    data = Path("data")
    if args.command == "fetch":
        print(json.dumps(acquire(data)[0], indent=2))
    elif args.command == "verify":
        print(json.dumps(verify(data), indent=2))
    elif args.command == "ingest":
        print(json.dumps(ingest(data, os.environ.get("INPUT")), indent=2))
    else:
        target = os.environ.get("TARGET", "orthopedic")
        stats, picks = export(data, Path("outputs"), target)
        if args.command == "audit":
            print(json.dumps({k: v for k, v in stats.items() if k != "specialties"}, indent=2))
        else:
            for item in picks:
                print(item["rank"], item["facility_name"], item["adr_ln_1"],
                      item["adr_ln_2"] or "", item["evidence"])
            print(f"{len(picks)} selections. See outputs/report.md")


if __name__ == "__main__":
    main()
