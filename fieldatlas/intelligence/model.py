"""Pure, deterministic business rules for one site and one specialty."""
import math
import tomllib

FIT = ("alignment", "size", "concentration", "expansion")
CONFIDENCE = ("address", "public_address", "telephone", "identity")
WORKFLOWS = ("Patient scheduling", "Referral coordination", "Eligibility and benefits verification",
             "Prior authorization", "Patient recalls")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_config(path):
    with path.open("rb") as f:
        cfg = tomllib.load(f)
    validate(cfg)
    return cfg


def validate(cfg):
    try:
        _validate(cfg)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Invalid scoring configuration near {error}") from error


def _validate(cfg):
    def check_weights(w, keys):
        require(set(w) == set(keys) and all(type(v) in (int, float) and 0 <= v <= 100
                for v in w.values()) and math.isclose(sum(w.values()), 100),
                f"Weights must be nonnegative and sum to 100 for {keys}")

    def positive(value):
        return type(value) is int and value > 0

    require(set(cfg) == {"version","bands","eligibility","fit","scenarios","confidence","policy",
                         "readiness","specialties"} and set(cfg["fit"]) == {"preferred","expansion_cap"}
            and set(cfg["bands"]) == {"medium","high"}, "Invalid configuration keys")
    require(isinstance(cfg["version"], str) and cfg["version"].strip(), "Missing model version")
    require(set(cfg["scenarios"]) == {"balanced", "concentration", "expansion"}, "Invalid scenarios")
    for w in cfg["scenarios"].values():
        check_weights(w, FIT)
    check_weights(cfg["confidence"], CONFIDENCE)
    require(cfg["confidence"]["address"] + cfg["confidence"]["identity"] > 0,
            "Include at least one internal check")
    require(set(cfg["policy"]) == {"missing","unverified","conflicting","negative","suppressed"}
            and all(type(v) in (float, int) and 0 <= v <= 1 for v in cfg["policy"].values())
            and cfg["policy"]["unverified"] > max(cfg["policy"]["negative"], cfg["policy"]["conflicting"]),
            "Invalid missing evidence policy")
    require(set(cfg["readiness"]) == {"call_requires_address", "visit_requires_address",
            "shared_requires_unit", "suppressed_requires_unit", "flag_roster_collision"}
            and all(type(v) is bool for v in cfg["readiness"].values()), "Invalid readiness rules")
    require(0 <= cfg["bands"]["medium"] < cfg["bands"]["high"] <= 100, "Invalid bands")
    require(set(cfg["specialties"]) == {"orthopedic","cardiology","gastroenterology"},
            "Missing specialty")
    for s in cfg["specialties"].values():
        require(set(s) <= {"label","persona","workflows","questions","preferred","eligibility",
                          "expansion_cap","balanced"}, "Unknown specialty key")
        for name, length in [("questions",3), ("workflows",len(WORKFLOWS))]:
            require(isinstance(s[name], list) and len(s[name]) == length and
                    all(isinstance(x, str) and x.strip() for x in s[name]), f"Invalid {name}")
        require(all(isinstance(s[k],str) and s[k].strip() for k in ("persona","label")),
                "Missing persona or label")
        e = cfg["eligibility"] | s.get("eligibility", {})
        low, high = s.get("preferred", cfg["fit"]["preferred"])
        cap = s.get("expansion_cap", cfg["fit"]["expansion_cap"])
        require(set(e) == {"min_site","max_site","min_target"} and
                all(positive(v) for v in [low, high, cap, *e.values()]) and cap > 1 and
                e["min_site"] <= low <= high <= e["max_site"] and e["min_target"] <= e["max_site"],
                "Invalid size, expansion or eligibility thresholds")
        if "balanced" in s:
            check_weights(s["balanced"], FIT)


def weights(cfg, target, scenario):
    if scenario == "balanced" and "balanced" in cfg["specialties"][target]:
        return cfg["specialties"][target]["balanced"]
    return cfg["scenarios"][scenario]


def commercial(row, cfg):
    s = cfg["specialties"][row["target"]]
    e = cfg["eligibility"] | s.get("eligibility", {})
    n, t, sites = (row[k] for k in ("observed_clinicians", "target_clinicians", "houston_sites"))
    require(0 <= t <= n and n >= 1 and sites >= 1, "Inconsistent CMS counts")
    low, high = s.get("preferred", cfg["fit"]["preferred"])
    cap = s.get("expansion_cap", cfg["fit"]["expansion_cap"])
    reasons = [x.replace("_", " ") for x in row["review_blockers"].split("|") if x]
    if not e["min_site"] <= n <= e["max_site"]:
        reasons.append(f"{n} observed clinicians outside {e['min_site']}–{e['max_site']}")
    if t < e["min_target"]:
        reasons.append(f"{t} target clinicians below {e['min_target']}")
    return reasons, {
        "alignment": (float(t > 0), f"{t} distinct NPIs with primary label {s['label']}. Presence only."),
        "size": (min(1, n / low, high / n), f"{n} observed NPIs against preferred {low}–{high}."),
        "concentration": (t / n, f"{t} of {n} site NPIs in the target specialty."),
        "expansion": (math.log(min(sites, cap), cap), f"{sites} Houston group sites, capped at {cap}.")
    }


def contributions(features, w):
    return {k: round(w[k] * features[k][0], 6) for k in FIT}


def score(points):
    return min(100, max(0, round(sum(points.values()), 2)))


def band(value, cfg):
    for key in ("high", "medium"):
        if value >= cfg["bands"][key]:
            return key
    return "low"


def decide(excluded, states, risks, rules):
    """Fit has no part in access, contact or conflict decisions."""
    conflicts = [k for k,v in states.items() if v == "conflicting"]
    if excluded:
        return "EXCLUDED", "Outside the active segment. " + ". ".join(excluded)
    if conflicts:
        return "HOLD", "Resolve conflicting evidence before outreach. Check " + ", ".join(conflicts)
    if states["outpatient"] == "negative":
        return "HOLD", "The outpatient location check was negative. Reconfirm the site."
    verified = {k for k,v in states.items() if v == "verified"}
    visit = {"outpatient", "vendor_access", "address", "identity"}
    if rules["visit_requires_address"]:
        visit.add("public_address")
    if (("shared_address" in risks and rules["shared_requires_unit"]) or
            ("suite_suppressed" in risks and rules["suppressed_requires_unit"])):
        visit.add("unit")
    if "roster_collision" in risks and rules["flag_roster_collision"]:
        visit.add("unit")
    if states["unit"] == "negative":
        return "HOLD", "Unit check was negative. Reconcile the office location before outreach."
    if visit <= verified and states["public_address"] != "negative":
        return "VISIT_READY", "Outpatient location and vendor access confirmed. Follow the documented access policy."
    if states["public_address"] == "negative":
        return "HOLD", "Published location check was negative. Resolve the address before outreach."
    gaps = ", ".join(sorted(visit - verified)).replace("_", " ")
    if "telephone" in verified and ("public_address" in verified or not rules["call_requires_address"]):
        return "CALL_FIRST", f"Corroborated business phone. Call to qualify remotely. Review {gaps} before visiting."
    return "RESEARCH_REQUIRED", f"Check the public location and business number before calling. Visit checks outstanding for {gaps}."
