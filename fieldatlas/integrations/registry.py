from .tavily import Tavily
from .base import SearchProvider, ReasoningProvider
from .openai import OpenAI

PROVIDERS = {"tavily": Tavily}
PRICING = {"tavily": ("2026-12-18-paygo", 0.008)}


def provider(name, key, timeout) -> SearchProvider:
    return PROVIDERS[name](key, timeout)


REASONERS = {"openai": OpenAI}


def reasoner(name, key) -> ReasoningProvider:
    return REASONERS[name](key)
