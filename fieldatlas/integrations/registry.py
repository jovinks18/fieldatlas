from .tavily import Tavily
from .base import SearchProvider

PROVIDERS = {"tavily": Tavily}
PRICING = {"tavily": ("2026-12-18-paygo", 0.008)}


def provider(name, key, timeout) -> SearchProvider:
    return PROVIDERS[name](key, timeout)
