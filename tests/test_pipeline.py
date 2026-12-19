import csv
import json
import zipfile

import pytest

from fieldatlas import source
from fieldatlas.verify import verify
from fieldatlas.pipeline import ingest, connect


def row(n=1, group=1, site="00000A", **changes):
    r = dict(npi=f"{n:010}", ind_enrl_id=f"I{n}", org_pac_id=f"{group:010}",
             adrs_id=site, facility_name=f"Test, Group {group}", pri_spec="Orthopedic surgery",
             adr_ln_1="10 Test", adr_ln_2="Ste " + site[-2:], ln_2_sprs="",
             city=" houStoN ", state=" tx ", zip_code="001230000", phone="",
             num_org_mem="099")
    return {**r, **changes}


def save(tmp, rows, name="test.csv"):
    p = tmp / name
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["  " + h.swapcase() + " " for h in source.HEADERS.values()])
        writer.writerows([r[k] for k in source.FIELDS] for r in rows)
    return p


def query(tmp, sql):
    with connect(tmp, read_only=True) as db:
        return db.execute(sql).fetchall()


def test_identity_and_repeat(tmp_path):
    p = save(tmp_path, [row(), row(), row(ind_enrl_id="I2"), row(2),
                        row(site="00000B"), row(group=2), row(state="OH"), row(city="Katy")])
    for _ in range(2):
        m = ingest(tmp_path, p)
        assert m["source_rows"] == 8 and m["houston_rows"] == 6
        assert m["release"] == "unknown" and m["origin"] == p.as_uri()
        assert query(tmp_path, "SELECT * FROM clinicians ORDER BY npi") == [
            ("0000000001",), ("0000000002",)]
        assert query(tmp_path, """SELECT org_pac_id, adrs_id, facility_name, zip_code, phone,
           observed_clinicians, num_org_mem, houston_sites, group_count, affiliation_count
           FROM offices ORDER BY 1,2""") == [
            ("0000000001", "00000A", "TEST, GROUP 1", "001230000", None, 2, "099", 2, 2, 3),
            ("0000000001", "00000B", "TEST, GROUP 1", "001230000", None, 1, "099", 2, 1, 1),
            ("0000000002", "00000A", "TEST, GROUP 2", "001230000", None, 1, "099", 1, 2, 1)]
        assert query(tmp_path, "SELECT source_row FROM records WHERE disposition='duplicate'") == [(2,)]
        assert query(tmp_path, "SELECT max(clinicians) FROM specialty_counts") == [(2,)]


def test_missing_conflicts_and_ambiguity(tmp_path):
    rows = [row(), row(2, org_pac_id=""), row(3, adrs_id=""), row(npi=""),
            row(5, ind_enrl_id=""), row(6), row(6, pri_spec="Other"),
            row(7, group=2, facility_name="Different"), row(8, group=2),
            row(9, group=2, adr_ln_2="Other"), row(npi="abc"), row(org_pac_id="bad"),
            row(10, group=3, adr_ln_2="", ln_2_sprs="Y", phone="0012345678")]
    ingest(tmp_path, save(tmp_path, rows))
    assert query(tmp_path, "SELECT source_row FROM unresolved") == [(2,)]
    assert dict(query(tmp_path, "SELECT disposition,count(*) FROM records GROUP BY 1")) == {
        "accepted": 5, "invalid_key": 5, "ungrouped": 1, "conflict": 2}
    reasons = set(query(tmp_path, "SELECT source_row,reason FROM review"))
    assert {(2, "missing_group"), (3, "missing_address_id"), (4, "missing_npi"),
            (5, "missing_enrollment"), (6, "conflicting_affiliation"),
            (7, "conflicting_affiliation"), (8, "inconsistent_name"),
            (9, "ambiguous_location"), (11, "invalid_npi"), (12, "invalid_group")} <= reasons
    assert query(tmp_path, """SELECT adr_ln_2,ln_2_sprs,phone FROM offices
                           WHERE org_pac_id='0000000003'""") == [(None,"Y","0012345678")]
    assert query(tmp_path, "SELECT * FROM shortlist") == []


def test_rank_and_exports(tmp_path):
    from fieldatlas.report import export
    inputs = [row(n, group=g) for g in range(1, 9) for n in range(1, 4)]
    inputs += [row(n, group=7, site=s) for s in ("00000C", "00000B") for n in range(1, 5)]
    inputs += [row(4, group=8, pri_spec="Other"), row(1, group=7, ind_enrl_id="other")]
    inputs += [row(n, group=9) for n in range(1, 22)]
    inputs += [row(1, group=10), row(2, group=10)]
    inputs += [row(n, group=11, pri_spec="Other") for n in range(1, 21)]
    inputs += [row(1, group=11, pri_spec="ORTHOPEDIC   SURGERY", ind_enrl_id="I111")]
    out = tmp_path / "out"
    for data in (inputs, inputs[::-1]):
        ingest(tmp_path, save(tmp_path, data))
        stats, picks = export(tmp_path, out, "orthopedic")
        assert verify(tmp_path)["rankings"]["orthopedic"]["eligible_groups"] == 9
        assert [int(p["org_pac_id"]) for p in picks] == [7, 8, 1, 2, 3]
        assert picks[0]["adrs_id"] == "00000B"
        assert all(p["evidence"] and p["verification_question"] and
                   p["visit_status"] == "unverified" for p in picks)
        assert stats["office_decisions"]["higher_ranked_branch"] == 2
        assert stats["office_decisions"]["above_20"] == 1
        assert stats["office_decisions"]["below_3"] == 1
        assert stats["office_decisions"]["outside_top_five"] == 4
        assert sum(stats["houston_dispositions"].values()) == len(inputs)
        assert json.loads((out / "audit.json").read_text())["target"] == "orthopedic"
        with (out / "trace.csv").open() as f:
            assert len(list(csv.DictReader(f))) == 4
        assert "TEST, GROUP 7" in (out / "report.md").read_text()
    _, none = export(tmp_path, out, "cardiology")
    assert none == [] and "No eligible" in (out / "report.md").read_text()


def test_specialty_mapping(tmp_path):
    labels = ["  gastroenterology ", "Cardiovascular Disease (Cardiology)",
              "INTERVENTIONAL CARDIOLOGY", "ORTHOPEDIC SURGERY ASSISTANT"]
    ingest(tmp_path, save(tmp_path, [row(i, pri_spec=s) for i,s in enumerate(labels)]))
    assert dict(query(tmp_path, "SELECT target,target_clinicians FROM shortlist")) == {
        "cardiology": 1, "gastroenterology": 1}


def test_failure_keeps_snapshot(tmp_path):
    first = ingest(tmp_path, save(tmp_path, [row()]))
    bad = tmp_path / "bad.csv"
    bad.write_text("NPI,State\n0,TX\n")
    with pytest.raises(ValueError, match="Missing required CMS fields.*adrs_id"):
        ingest(tmp_path, bad)
    save(tmp_path, [row()], "bad.csv")
    with bad.open("a") as f:
        f.write("wrong,width\n")
    with pytest.raises(ValueError, match="Malformed data record 2"):
        ingest(tmp_path, bad)
    with pytest.raises(ValueError, match="No usable offices"):
        ingest(tmp_path, save(tmp_path, [row(npi="")]))
    assert query(tmp_path, "SELECT sha256 FROM snapshot") == [(first["sha256"],)]
    assert query(tmp_path, "SELECT observed_clinicians FROM offices") == [(1,)]


def test_zip_and_tamper(tmp_path, monkeypatch):
    csv_file = save(tmp_path, [row()])
    archive = tmp_path / "release.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(csv_file, "release/source.csv")
    meta = ingest(tmp_path, archive)
    assert meta["member"] == "release/source.csv"
    assert ingest(tmp_path, csv_file) == meta
    monkeypatch.setattr(source, "MAX_BYTES", 10)
    with pytest.raises(ValueError, match="limit"):
        ingest(tmp_path, archive)
    projection = tmp_path / "sources" / meta["sha256"] / "houston.csv"
    projection.write_text("tampered")
    with pytest.raises(ValueError, match="checksum"):
        source.read_snapshot(tmp_path, meta["sha256"])


@pytest.mark.parametrize("entry", ["../a.csv", "/a.csv", "C:\\a.csv", "nested/../../a.csv"])
def test_unsafe_zip(tmp_path, entry):
    zfile = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(zfile, "w") as z:
        z.writestr(entry, "unsafe")
    with pytest.raises(ValueError, match="Unsafe ZIP"):
        ingest(tmp_path, zfile)


def test_catalog_stream_and_failed_refresh(tmp_path, monkeypatch):
    import io
    from email.message import Message

    payload = save(tmp_path, [row()]).read_bytes()
    url = "https://data.cms.gov/release.csv"
    catalog = {"identifier": source.DATASET, "released": "test-date",
               "distribution": [{"downloadURL": url, "mediaType": "text/csv"}]}
    responses = {source.CATALOG: json.dumps(catalog).encode(), url: payload}

    def request(link, timeout):
        r = io.BytesIO(responses[link])
        r.url, r.status, r.headers = link, 200, Message()
        r.headers["Content-Type"] = "text/csv"
        r.headers["Content-Length"] = str(len(payload))
        return r

    monkeypatch.setattr(source, "urlopen", request)
    meta, _ = source.acquire(tmp_path)
    assert meta["release"] == "test-date"
    responses[url] = payload[:-1]
    with pytest.raises(ValueError, match="incomplete"):
        source.acquire(tmp_path)
    assert not list((tmp_path / "sources").glob(".partial-*"))
    assert ingest(tmp_path) == meta
