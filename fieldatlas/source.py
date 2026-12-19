"""Immutable, content-addressed CMS downloads and Houston projections."""
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
from urllib.parse import urlsplit
from urllib.request import urlopen
import zipfile

DATASET = "mj5m-pzi6"
CATALOG = f"https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/{DATASET}"
MAX_BYTES = 4 * 1024**3
FIELDS = ("npi", "ind_enrl_id", "org_pac_id", "adrs_id", "facility_name",
          "pri_spec", "adr_ln_1", "adr_ln_2", "ln_2_sprs", "city", "state",
          "zip_code", "phone", "num_org_mem")
HEADERS = {k: k for k in FIELDS}
HEADERS.update(facility_name="Facility Name", city="City/Town",
               zip_code="ZIP Code", phone="Telephone Number")


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize(value):
    return " ".join(value.split()).upper()


def header_map(header):
    names = [normalize(x) for x in header]
    missing = [v for v in HEADERS.values() if normalize(v) not in names]
    if missing:
        raise ValueError("Missing required CMS fields: " + ", ".join(missing))
    if len(names) != len(set(names)) or "" in names:
        raise ValueError("Duplicate or empty column names")
    return {k: header[names.index(normalize(v))] for k, v in HEADERS.items()}


def project(source, dest):
    """Strict structural errors abort the entire refresh, including outside TX."""
    with source.open(encoding="utf-8-sig", newline="") as inp, \
            dest.open("w", encoding="utf-8", newline="") as out:
        rows = csv.reader(inp, strict=True)
        header = next(rows, [])
        mapping = header_map(header)
        indexes = [header.index(name) for name in mapping.values()]
        city, state = header.index(mapping["city"]), header.index(mapping["state"])
        writer = csv.writer(out)
        writer.writerow(["source_row", "row_hash", *FIELDS])
        total = houston = 0
        try:
            for total, row in enumerate(rows, 1):
                if len(row) != len(header) or any("\0" in s for s in row):
                    raise ValueError(f"Malformed data record {total}, physical line {rows.line_num}")
                if normalize(row[state]) == "TX" and normalize(row[city]) == "HOUSTON":
                    # Hash parsed fields before dropping personal columns. NUL is forbidden.
                    digest = hashlib.sha256("\0".join(row).encode()).hexdigest()
                    writer.writerow([total, digest, *(row[i] for i in indexes)])
                    houston += 1
        except csv.Error as exc:
            raise ValueError(f"CSV error at line {rows.line_num}: {exc}") from exc
    if not houston:
        raise ValueError("No Houston TX records. Refusing empty refresh.")
    return dict(header_map=mapping, source_columns=len(header), source_rows=total,
                houston_rows=houston)


def transfer(stream, dest, expected=None):
    digest = hashlib.sha256()
    count = 0
    with dest.open("xb") as f:
        while chunk := stream.read(1024**2):
            count += len(chunk)
            if count > MAX_BYTES:
                raise ValueError("Source exceeds 4 GiB limit")
            digest.update(chunk)
            f.write(chunk)
    if not count or (expected is not None and count != int(expected)):
        raise ValueError("Empty or incomplete source")
    return digest.hexdigest()


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unpack(archive, dest):
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > 100 or sum(x.file_size for x in members) > MAX_BYTES:
            raise ValueError("Archive exceeds member or size limit")
        for item in members:
            path = PurePosixPath(item.filename)
            if (path.is_absolute() or ".." in path.parts or "\\" in item.filename
                    or ":" in item.filename or stat.S_ISLNK(item.external_attr >> 16)
                    or item.flag_bits & 1):
                raise ValueError("Unsafe ZIP member")
        csvs = [x for x in members if x.filename.lower().endswith(".csv")]
        if len(csvs) != 1:
            raise ValueError("Expected exactly one CSV in ZIP")
        with z.open(csvs[0]) as stream:
            return transfer(stream, dest, csvs[0].file_size), csvs[0].filename


def cms_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "data.cms.gov":
        raise ValueError("Unexpected CMS URL")
    return url


def download(dest):
    with urlopen(CATALOG, timeout=60) as r:
        cms_url(r.url)
        if r.status != 200:
            raise ValueError("CMS catalog unavailable")
        dataset = json.loads(r.read(2**20))
    links = [d["downloadURL"] for d in dataset["distribution"]
             if d.get("mediaType") == "text/csv"]
    if dataset["identifier"] != DATASET or len(links) != 1:
        raise ValueError("Unexpected CMS dataset or distribution")
    url = cms_url(links[0])
    with urlopen(url, timeout=120) as r:
        cms_url(r.url)
        if r.status != 200 or r.headers.get_content_type() not in (
                "text/csv", "application/octet-stream"):
            raise ValueError("Unexpected HTTP status or CSV content type")
        digest = transfer(r, dest, r.headers.get("Content-Length"))
    return dict(origin=url, release=dataset.get("released") or "unknown",
                modified=dataset.get("modified") or "unknown", sha256=digest)


def read_snapshot(data, digest):
    if len(digest) != 64 or any(x not in "0123456789abcdef" for x in digest):
        raise ValueError("Invalid snapshot hash")
    root = data / "sources" / digest
    meta = json.loads((root / "manifest.json").read_text())
    if (meta["sha256"] != digest or checksum(root / "release.csv") != digest
            or checksum(root / "houston.csv") != meta["projection_sha256"]):
        raise ValueError("Snapshot checksum mismatch")
    return meta, root / "houston.csv"


def acquire(data, local=None):
    sources = data / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=sources, prefix=".partial-") as temp:
        tmp = Path(temp)
        source = tmp / "release.csv"
        if local:
            path = Path(local).resolve(strict=True)
            meta = dict(origin=path.as_uri(), release="unknown", modified="unknown")
            if path.suffix.lower() == ".zip":
                meta["zip_sha256"] = checksum(path)
                meta["sha256"], meta["member"] = unpack(path, source)
            else:
                with path.open("rb") as stream:
                    meta["sha256"] = transfer(stream, source)
        else:
            meta = download(source)
        digest = meta["sha256"]
        root = sources / digest
        if root.exists():
            result = read_snapshot(data, digest)
        else:
            dest = tmp / "houston.csv"
            meta.update(dataset_id=DATASET, retrieved_utc=now(), bytes=source.stat().st_size)
            meta.update(project(source, dest), projection_sha256=checksum(dest))
            (tmp / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
            tmp.rename(root)
            result = meta, root / dest.name
        if not local:
            with tempfile.NamedTemporaryFile(dir=data, mode="w", delete=False) as f:
                f.write(digest + "\n")
            os.replace(f.name, data / "fetched")
        return result
