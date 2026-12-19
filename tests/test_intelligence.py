"""Only isolated fixtures, plus the dated public evidence for the BHS regression."""
import csv
import json
from pathlib import Path

import pytest

from fieldatlas.intelligence.analysis import compare, distributions
from fieldatlas.intelligence.engine import best, evaluate, compute
from fieldatlas.intelligence.evidence import active, assess
from fieldatlas.intelligence.model import read_config, validate, commercial, decide, score
from fieldatlas.intelligence.outputs import publish
from fieldatlas.intelligence.store import run, replay
from fieldatlas.pipeline import connect, ingest
from test_pipeline import row, save

ROOT = Path(__file__).resolve().parents[1]
SHA = "a"*64


@pytest.fixture
def cfg():
    return read_config(ROOT/"config/scoring.toml")


def site(**overrides):
    base = row(phone="0123456789")
    base.update(target="orthopedic",observed_clinicians=5,target_clinicians=3,
                houston_sites=1, group_count=1,specialty_mix="ORTHOPEDIC SURGERY (3)",
                source_sha256=SHA,release_date="unknown",reported_phones=base["phone"],
                review_blockers="",group_rank=1,decision="selected",quality_flags="")
    return base | overrides


def proof(kind, value="yes", status="verified", **overrides):
    return dict(evidence_id=kind,organization_id="0000000001",address_id="00000A",
                evidence_type=kind,source_name="Fixture",source_url="https://example.com/",
                observed_value=value,verification_status=status,checked_at="2026-12-18",
                reviewer="test",notes="fixture check",source_sha256=SHA,supersedes="") | overrides


@pytest.mark.parametrize("n,eligible,factor", [(2,False,.4),(3,True,.6),(5,True,1),(14,True,1),
                                               (20,True,.7),(21,False,14/21)])
def test_size_and_concentration(n,eligible,factor,cfg):
    reasons, features = commercial(site(observed_clinicians=n,target_clinicians=1),cfg)
    assert (not reasons) == eligible
    assert features["concentration"][0] == 1/n
    assert features["size"][0] == factor
    assert features["expansion"][0] == 0


def test_boundaries_and_overrides(cfg):
    assert score({"x":0}) == 0
    for branches in [6,113]:
        account,parts = evaluate(site(target_clinicians=5,houston_sites=branches),[],cfg)
        assert account["commercial_fit"] == 100
        assert parts["balanced"]["expansion"]["points"] == 15
    cfg["specialties"]["orthopedic"].update(preferred=[6,12],eligibility={"min_target":4},
        balanced=dict(alignment=0,size=0,concentration=100,expansion=0))
    validate(cfg)
    a, _ = evaluate(site(),[],cfg)
    assert not a["eligible"] and a["commercial_fit"] == 60
    assert evaluate(site(target="cardiology"),[],cfg)[0]["eligible"]


@pytest.mark.parametrize("section,key,value",[
    ("confidence","address",-1),("confidence","identity",26),("bands","high",101),
    ("eligibility","min_site",0),("fit","preferred",[14,4]),("policy","missing",-1),
    ("policy","unverified",0),("readiness","call_requires_address","false")])
def test_config_rejected(cfg,section,key,value):
    cfg[section][key] = value
    with pytest.raises(ValueError):
        validate(cfg)


def test_weight_sum_and_negative(cfg):
    w = cfg["scenarios"]["expansion"]
    w["expansion"] += 5
    with pytest.raises(ValueError,match="Weights"):
        validate(cfg)
    w.update(size=-1,expansion=61)
    with pytest.raises(ValueError,match="Weights"):
        validate(cfg)


def test_unknown_negative_missing_not_applicable(cfg):
    u = assess(site(),[],cfg)
    assert (u["confidence"],u["coverage"],u["observed_quality"]) == (75,50,100)
    assert u["states"]["telephone"] == "unverified"
    m = assess(site(phone=None),[],cfg)
    assert m["states"]["telephone"] == "missing" and m["confidence"] == 65
    n = assess(site(),[proof("public_address","absent","negative")],cfg)
    assert n["confidence"] == 60 and n["coverage"] == 80 and n["observed_quality"] == 62.5
    na = assess(site(),[proof("telephone","none","not_applicable")],cfg)
    assert na["coverage"] == 62.5 and na["confidence"] == 81.25
    assert assess(site(quality_flags="suite_suppressed"),[],cfg)["confidence"] == 68.75


def test_readiness_precedence(cfg):
    evidence = [proof("public_address","10 TEST")]
    def action(**attrs):
        return evaluate(site(**attrs),evidence,cfg)[0]["readiness"]
    assert action() == "RESEARCH_REQUIRED"
    evidence.append(proof("telephone","0123456789"))
    assert action() == "CALL_FIRST"
    evidence.append(proof("outpatient"))
    assert action() == "CALL_FIRST"
    evidence.append(proof("vendor_access"))
    assert action() == "VISIT_READY"
    assert action(quality_flags="shared_address",group_count=4) == "CALL_FIRST"
    assert action(roster_collision=True) == "CALL_FIRST"
    evidence.append(proof("unit"))
    assert action(quality_flags="shared_address") == "VISIT_READY"
    evidence.append(proof("telephone","9999999999",evidence_id="other"))
    assert action(target_clinicians=5,houston_sites=6) == "HOLD"
    assert action(target_clinicians=0) == "EXCLUDED"


def test_bhs_real_evidence_cannot_be_overridden_by_fit(cfg):
    evidence = [e for e in json.loads((ROOT/"config/evidence.json").read_text())
                if e["organization_id"] == "7315019593" and e["address_id"] == "TX770902602HO17080DRXX400"]
    assert len(evidence) == 3
    a = site(org_pac_id=evidence[0]["organization_id"],adrs_id=evidence[0]["address_id"],
             phone="2185392900",quality_flags="shared_address",group_count=6,
             observed_clinicians=13,target_clinicians=8,houston_sites=9)
    for extra in ([],[proof("outpatient"),proof("vendor_access"),proof("unit")]):
        item,_ = evaluate(a,evidence+extra,cfg)
        assert item["readiness"] == "HOLD" and "telephone" in item["next_action"]
        assert item["commercial_fit"] > 90
    assert evaluate(a|{"org_pac_id":"0000000999"},evidence,cfg)[0]["readiness"] == "HOLD"


def test_explicit_access_and_replacement():
    with pytest.raises(ValueError,match="Explicit"):
        active([proof("vendor_access","no")],SHA)
    prior = proof("telephone","1111111111","conflicting")
    replacement = proof("telephone","0123456789",supersedes="telephone",evidence_id="review")
    assert list(active([prior,replacement],SHA).values()) == [[replacement]]
    assert not active([prior],"f"*64)
    with pytest.raises(ValueError):
        active([prior,replacement|{"organization_id":"0000000011"}],SHA)


def test_historical_replay_and_empty_queues(tmp_path,cfg):
    fixture = [row(i,phone="0123456789") for i in range(1,5)]
    fixture += [row(1,ind_enrl_id="OTHER",phone="0123456789")]
    src = ingest(tmp_path,save(tmp_path,fixture))
    with connect(tmp_path) as db:
        first = run(db,"orthopedic",cfg,[])
        a = first[0][0]
        assert a["observed_clinicians"] == a["target_clinicians"] == 4
        assert first == run(db,"orthopedic",cfg,[])
        assert db.execute("SELECT count(*) FROM scoring_runs").fetchone()[0] == 1
        cfg["version"]="2.0.1"
        cfg["fit"]["preferred"] = [4,14]
        second = run(db,"orthopedic",cfg,[])
        assert second[0][0]["commercial_fit"] > a["commercial_fit"]
        check = proof("telephone","0123456789",source_sha256=src["sha256"])
        third = run(db,"orthopedic",cfg,[check])
        assert third[0][0]["confidence"] > second[0][0]["confidence"]
        assert db.execute("SELECT count(*) FROM scoring_runs").fetchone()[0] == 3
        with pytest.raises(ValueError,match="Immutable"):
            run(db,"orthopedic",cfg,[check|{"notes":"changed"}])
        empty = run(db,"cardiology",cfg,[])
        publish(tmp_path/"out",empty,cfg,distributions(db),{"created_utc":"test"})
        for name in ("visit_ready","research_required","verification_conflicts","call_first","top_commercial"):
            with (tmp_path/"out"/(name+".csv")).open() as f:
                table = csv.DictReader(f)
                assert "readiness" in table.fieldnames and not list(table)
    ingest(tmp_path,save(tmp_path,[row(7)]))
    with connect(tmp_path,read_only=True) as db:
        assert replay(db,a["run_id"]) == first
        assert replay(db,third[0][0]["run_id"]) == third
        assert db.execute("SELECT count(*) FROM verification_evidence").fetchone()[0] == 1


def test_ranking_dedup_and_overlap(cfg):
    items = [site(org_pac_id=f"{i:010}",adrs_id=branch,group_rank=i if branch=="A" else None)
             for i in range(1,13) for branch in ("B","A")]
    source = dict(origin="fixture",release="unknown",sha256=SHA,dataset_id="test")
    accounts,_,briefs = compute(items,{},cfg,source,"run")
    assert len(briefs)==24 and len(briefs[0]["commercial_hypotheses"]["discovery_questions"])==3
    winners = best(accounts)
    assert len(winners)==12 and winners==best(reversed(accounts))
    assert all(a["adrs_id"]=="A" for a in winners)
    _, changes, overlap = compare(accounts,accounts)
    assert all(o["jaccard"]==1 for o in overlap) and sum(c["always_top10"] for c in changes)==10
    assert all(o["jaccard"] is None for o in compare([],[])[2])
