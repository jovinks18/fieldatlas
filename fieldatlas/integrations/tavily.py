from .base import Search, Result, Response, ProviderError, Capability
import math
import re
import json
import httpx


def count(v):
    return v if type(v) is int and v >= 0 else None


class Tavily:
    def __init__(self, key: str, timeout=12, transport=None):
        self._key = key
        self.timeout = timeout
        self.transport = transport

    def get_capabilities(self) -> set[Capability]:
        return {"search", "discovery"}

    def estimate_usage(self, spec: Search):
        return 2 if spec.depth == "advanced" else 1

    def _request(self, path, body=None):
        if not self._key:
            raise ProviderError("NOT_CONFIGURED")
        headers = {
            "Authorization": "Bearer " + self._key,
            "Accept-Encoding": "identity",
        }
        try:
            with httpx.Client(
                trust_env=False,
                follow_redirects=False,
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                with client.stream(
                    "POST" if body else "GET",
                    "https://api.tavily.com/" + path,
                    headers=headers,
                    json=body,
                ) as r:
                    code = r.status_code
                    if code != 200:
                        state = {
                            400: "INVALID_REQUEST",
                            401: "INVALID_CREDENTIALS",
                            403: "INVALID_CREDENTIALS",
                            422: "INVALID_REQUEST",
                            429: "RATE_LIMITED",
                            432: "QUOTA_EXHAUSTED",
                            433: "QUOTA_EXHAUSTED",
                        }.get(code, "PROVIDER_UNAVAILABLE")
                        delay = r.headers.get("Retry-After", "")
                        raise ProviderError(
                            state,
                            code,
                            int(delay)
                            if delay.isdecimal()
                            else 60
                            if code == 429
                            else 0,
                        )
                    data = bytearray()
                    for chunk in r.iter_bytes(16384):
                        data.extend(chunk)
                        if len(data) > 1500000:
                            raise ProviderError("INVALID_RESPONSE", code)
                    obj = json.loads(data)
                    if not isinstance(obj, dict) or self._key in json.dumps(obj):
                        raise ProviderError("INVALID_RESPONSE", code)
                    return obj
        except ProviderError:
            raise
        except httpx.TimeoutException:
            raise ProviderError("TIMEOUT") from None
        except Exception:
            raise ProviderError("PROVIDER_UNAVAILABLE") from None

    def validate_connection(self):
        data = self._request("usage")
        k, a = data.get("key"), data.get("account")
        if not isinstance(k, dict) or not isinstance(a, dict):
            raise ProviderError("INVALID_RESPONSE", 200)
        cap, used = count(a.get("plan_limit")), count(a.get("plan_usage"))
        left = None if cap is None or used is None else max(0, cap - used)
        limit = count(k.get("limit"))
        if limit is not None and left is not None:
            usage = count(k.get("usage"))
            left = min(left, max(0, limit - usage)) if usage is not None else None
        return Response(
            [],
            remaining=left,
            allowance=min(cap, limit) if cap is not None and limit is not None else cap,
        )

    def search(self, spec: Search):
        data = self._request(
            "search",
            dict(
                query=spec.query,
                topic=spec.topic,
                search_depth=spec.depth,
                max_results=spec.maximum,
                include_domains=spec.include,
                exclude_domains=spec.exclude,
                auto_parameters=False,
                include_usage=True,
                include_answer=False,
                include_raw_content=False,
                include_images=False,
                include_image_descriptions=False,
                include_favicon=False,
            ),
        )
        if not isinstance(data.get("results"), list):
            raise ProviderError("INVALID_RESPONSE", 200)
        items = []
        for pos, r in enumerate(data["results"][: spec.maximum], 1):
            if (
                not isinstance(r, dict)
                or not isinstance(r.get("url"), str)
                or not isinstance(r.get("title"), str)
            ):
                continue
            if len(r["url"]) > 2048 or not re.match("^https?://", r["url"]):
                continue
            v = r.get("score")
            relevance = (
                v
                if type(v) in (int, float) and 0 <= v <= 1 and math.isfinite(v)
                else None
            )
            items.append(
                Result(
                    url=r["url"],
                    title=r["title"][:180],
                    rank=pos,
                    relevance=relevance,
                    excerpt=r["content"][:750]
                    if isinstance(r.get("content"), str)
                    else "",
                )
            )
        ref = data.get("request_id")
        usage = data.get("usage")
        return Response(
            items,
            count(usage.get("credits")) if isinstance(usage, dict) else None,
            ref
            if isinstance(ref, str) and re.fullmatch("[a-zA-Z0-9_-]{1,90}", ref)
            else None,
        )
