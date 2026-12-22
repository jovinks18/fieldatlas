"""Specialties that the national scoring run does not count.

They use the same scoring rules, with counts read from each office's stored
specialty mix. Market totals still cover the three scored specialties only.
"""
import re

from ..agent.settings import config


def config_for(base):
    """The scored configuration plus the added specialties. The base is not changed."""
    extra = {
        name: {k: v for k, v in s.items() if k != "labels"}
        for name, s in config()["specialties"].items()
    }
    return base | {"specialties": base["specialties"] | extra}


def count(row, target):
    """Clinicians listing the specialty. A person can carry two labels, so cap at the site."""
    labels = config()["specialties"][target]["labels"]
    total = 0
    for part in (row["specialty_mix"] or "").split(" | "):
        found = re.fullmatch(r"(.+) \((\d+)\)", part)
        if found and found[1] in labels:
            total += int(found[2])
    return min(total, row["observed_clinicians"])
