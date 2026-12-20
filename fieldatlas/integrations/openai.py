"""Single Responses API call. Never retry or persist provider text or secrets."""
import json
import httpx
from .base import ProviderError, ReasoningResult

# Standard USD / million tokens, input, cached input and output respectively.
RATES = {
    "gpt-5.4-mini-2026-03-17": (0.75, 0.075, 4.50),
    "gpt-5.4-2026-03-05": (2.50, 0.25, 15.0),
}


class OpenAI:
    def __init__(self, key, transport=None):
        self.key = key
        self.transport = transport

    def reason(self, model, instructions, evidence, schema):
        rates = RATES[model]
        try:
            with httpx.Client(
                transport=self.transport, timeout=40, trust_env=False
            ) as client:
                response = client.post(
                    "https://api.openai.com/v1/responses",
                    headers={"Authorization": "Bearer " + self.key},
                    json=dict(
                        model=model,
                        store=False,
                        instructions=instructions,
                        input=json.dumps(evidence, sort_keys=True),
                        max_output_tokens=1200,
                        text={
                            "format": dict(
                                type="json_schema",
                                name="brief_plan",
                                strict=True,
                                schema=schema,
                            )
                        },
                    ),
                )
            if not response.is_success:
                raise ProviderError("PROVIDER_ERROR", response.status_code)
            data = response.json()
            usage = data["usage"]
            inputs = usage["input_tokens"]
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
            outputs = usage["output_tokens"]
            if (
                not all(type(n) is int and n >= 0 for n in (inputs, cached, outputs))
                or cached > inputs
            ):
                raise ValueError
            cost = (
                sum(n * p for n, p in zip((inputs - cached, cached, outputs), rates))
                / 1e6
            )
            parts = [
                c
                for m in data.get("output", [])
                if m.get("type") == "message"
                for c in m.get("content", [])
            ]
            text = ""
            if (
                data.get("status") == "completed"
                and data.get("model") == model
                and len(parts) == 1
                and parts[0].get("type") == "output_text"
            ):
                text = parts[0].get("text", "")
            return ReasoningResult(text, inputs, cached, outputs, cost)
        except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
            raise ProviderError("PROVIDER_ERROR") from None
