"""Bounded HTTPS GETs. No URL joining, redirects, cookies or proxy inheritance."""
import http.client
import json
import ssl
from time import monotonic, sleep
from urllib.parse import urlencode, urlsplit

from .contract import Problem, get, require, safe_path

LIMIT = 2 * 1024 * 1024
MAX_ROWS = 20000


class Reader:
    def __init__(self, cfg, secret):
        self.cfg, self.secret = cfg, secret
        self.origin = urlsplit(cfg.base_url)
        self.used = 0
        self.received = 0
        self.deadline = monotonic() + 90

    def fetch(self, r, params):
        path = self.origin.path + r.path
        if params:
            path += "?" + urlencode(params)
        headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
        if self.cfg.auth == "bearer":
            headers["Authorization"] = "Bearer " + self.secret
        else:
            headers[self.cfg.header] = self.secret
        for attempt in range(self.cfg.retries + 1):
            require(
                self.used < self.cfg.budget,
                "Request budget exhausted. No partial import.",
            )
            left = self.deadline - monotonic()
            require(left > 0, "Operation timed out.")
            self.used += 1
            # The TLS destination is fixed before adding authentication. Only
            # relative paths validated by Resource reach this origin-form request.
            connection = http.client.HTTPSConnection(
                self.origin.hostname,
                self.origin.port or 443,
                timeout=min(left, self.cfg.timeout),
                context=ssl.create_default_context(),
            )
            try:
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
                status = response.status
                if status == 200:
                    require(
                        response.getheader("Content-Encoding", "identity").lower()
                        == "identity",
                        "Compressed response unsupported.",
                    )
                    body = bytearray()
                    while chunk := response.read1(65536):
                        self.received += len(chunk)
                        require(
                            len(body) + len(chunk) <= LIMIT
                            and self.received <= 16 * LIMIT,
                            "Response size limit exceeded.",
                        )
                        require(monotonic() < self.deadline, "Operation timed out.")
                        body.extend(chunk)
                    try:
                        data = json.loads(body.decode("utf-8"))
                    except (ValueError, RecursionError):
                        raise Problem("Expected valid JSON.") from None
                    require(
                        isinstance(data, (dict, list)),
                        "Expected a JSON object or array.",
                    )
                    return data
                if status in (401, 403):
                    raise Problem(
                        "Access denied. Check credentials and read permissions."
                    )
                if 300 <= status < 400:
                    raise Problem(
                        "Redirect refused. Configure the final HTTPS endpoint."
                    )
                if status == 429:
                    raise Problem("CRM rate limit reached. Retry later.")
                if status not in (502, 503, 504):
                    raise Problem("CRM rejected the request (HTTP %d)." % status)
                error = "CRM temporarily unavailable."
            except ssl.SSLError:
                raise Problem("TLS verification or negotiation failed.") from None
            except (OSError, http.client.HTTPException):
                error = "Connection failed or timed out."
            finally:
                connection.close()
            if attempt < self.cfg.retries:
                sleep(0.2 * (2**attempt))
        raise Problem(error)

    def pages(self, r, watermark):
        token = None
        position = r.start
        cursors = set()
        while True:
            args = {}
            if watermark and r.since:
                args[r.since] = watermark
            if r.size_parameter:
                args[r.size_parameter] = r.size
            if r.pagination in ("page", "offset"):
                args[r.parameter] = position
            elif token is not None:
                args[r.parameter] = token
            response = self.fetch(r, args)
            rows = records(response, r)
            yield rows
            if r.pagination == "single":
                return
            if r.pagination == "cursor":
                token = get(response, r.next_cursor)
                if token is None or token == "":
                    return
                require(
                    type(token) in (str, int)
                    and len(str(token)) <= 1500
                    and not any(
                        k in str(token) for k in ("://", "//", "\n", "\r", self.secret)
                    ),
                    "Invalid cursor. URL pagination is unsupported.",
                )
                require(str(token) not in cursors, "Repeated cursor. Check pagination.")
                cursors.add(str(token))
            else:
                if not rows:
                    return
                position += 1 if r.pagination == "page" else len(rows)


def records(data, r):
    rows = get(data, r.items)
    require(
        isinstance(rows, list) and all(isinstance(x, dict) for x in rows),
        "Select the array of records in the response.",
    )
    return rows


def inspect(data, r, secret):
    """Describe shape only. Expose no values, dynamic IDs, unrestricted text or blocked subtrees."""
    arrays = []
    paths = {}

    def walk(obj, prefix="", fields=False):
        if isinstance(obj, list) and not fields:
            arrays.append(prefix)
        if not isinstance(obj, dict) or prefix.count(".") >= 7:
            return
        for k, v in obj.items():
            path = (prefix + "." if prefix else "") + k
            if not safe_path(path) or secret in path or len(paths) + len(arrays) >= 120:
                continue
            if fields and v is not None and type(v) in (int, float, str, bool):
                paths[path] = {
                    str: "text",
                    int: "integer",
                    float: "number",
                    bool: "boolean",
                }[type(v)]
            else:
                walk(v, path, fields)

    walk(data)
    array = get(data, r.items)
    valid = isinstance(array, list) and all(isinstance(x, dict) for x in array)
    sample = array[:25] if valid else []
    for obj in sample:
        walk(obj, fields=True)
    return dict(
        arrays=arrays,
        paths=paths,
        valid=valid,
        sampled=len(sample),
        populated={
            p: sum(get(obj, p) not in ("", None) for obj in sample) for p in paths
        },
    )
