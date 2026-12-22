"""Common contract. Search metadata can nominate a URL, never supply evidence."""
from typing import Protocol, Literal
from dataclasses import dataclass
from pydantic import BaseModel, Field, ConfigDict

Capability = Literal[
    "search",
    "discovery",
    "extract",
    "map",
    "contacts",
    "intelligence",
    "geocode",
    "crm",
]


class ProviderError(Exception):
    def __init__(self, status, code=None, delay=0):
        super().__init__(status)
        self.status, self.code, self.delay = status, code, delay


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=400)
    depth: Literal["basic", "advanced", "fast", "ultra-fast"] = "basic"
    maximum: int = Field(default=5, ge=1, le=20)
    topic: Literal["general", "news", "finance"] = "general"
    include: list[str] = Field(default_factory=list, max_length=10)
    exclude: list[str] = Field(default_factory=list, max_length=40)


class Result(BaseModel):
    url: str
    title: str
    rank: int
    relevance: float | None = None
    excerpt: str = ""


@dataclass
class Response:
    items: list[Result]
    credits: int | None = None
    request_id: str | None = None
    remaining: int | None = None
    allowance: int | None = None


class SearchProvider(Protocol):
    def search(self, spec: Search) -> Response:
        ...

    def validate_connection(self) -> Response:
        ...

    def estimate_usage(self, spec: Search) -> int:
        ...

    def get_capabilities(self) -> set[Capability]:
        ...


@dataclass(frozen=True)
class ReasoningResult:
    output: str
    inputs: int
    cached: int
    outputs: int
    usd: float


class ReasoningProvider(Protocol):
    def reason(
        self, model: str, instructions: str, evidence: dict, schema: dict
    ) -> ReasoningResult:
        ...
