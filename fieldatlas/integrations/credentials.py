"""Fieldatlas-only entry. Never delegate to an arbitrary or plaintext backend."""
import hashlib
import os
import sys
import re
from dataclasses import dataclass, field

SERVICE = "com.fieldatlas.tavily"
ACCOUNT = "local"
ENV = {"tavily": "TAVILY_API_KEY", "openai": "OPENAI_API_KEY"}
SERVICES = {"tavily": SERVICE, "openai": "com.fieldatlas.openai"}
PATTERNS = {
    "tavily": r"tvly-[a-zA-Z0-9_-]{8,200}",
    "openai": r"sk-[a-zA-Z0-9_-]{16,500}",
}


@dataclass(frozen=True)
class Credential:
    value: str = field(repr=False)
    source: str
    secure: bool

    @property
    def identity(self):
        return hashlib.sha256(self.value.encode()).hexdigest() if self.value else None


def backend():
    if sys.platform != "darwin" or os.getenv("FIELDATLAS_NO_KEYCHAIN"):
        return None
    from keyring.backends.macOS import Keyring

    return Keyring()


def read(provider="tavily"):
    value = os.environ.get(ENV[provider], "").strip()
    if value:
        return Credential(value, "Environment", False)
    try:
        store = backend()
        secret = (
            (store.get_password(SERVICES[provider], ACCOUNT) or "") if store else ""
        )
        return Credential(
            secret, "macOS Keychain" if secret else "None", store is not None
        )
    except Exception:
        return Credential("", "None", False)


def write(value, provider="tavily"):
    if os.getenv(ENV[provider], "").strip():
        return False
    try:
        store = backend()
        if not store:
            return False
        if value is None:
            store.delete_password(SERVICES[provider], ACCOUNT)
        elif re.fullmatch(PATTERNS[provider], value):
            store.set_password(SERVICES[provider], ACCOUNT, value)
        else:
            return False
        return True
    except Exception:
        return False
