"""Agent configuration, plus the few secrets it reads from the git-ignored .env file."""
from functools import lru_cache
import os
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("GEMINI_API_KEY", "FIELDATLAS_AGENT_MODEL")


@lru_cache(maxsize=1)
def config():
    with (ROOT / "config/agent.toml").open("rb") as f:
        result = tomllib.load(f)
    private = ROOT / "config/customers.toml"
    result["customers"] = (
        tomllib.loads(private.read_text())["customers"] if private.is_file() else []
    )
    return result


def value(name):
    """The shell wins over .env. Read each time, so adding a key needs no restart."""
    if name not in NAMES:
        raise KeyError(name)
    if found := os.environ.get(name, "").strip():
        return found
    path = Path(os.environ.get("FIELDATLAS_ENV_FILE", ROOT / ".env"))
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        key, mark, text = line.strip().removeprefix("export ").partition("=")
        if mark and key.strip() == name:
            return text.strip().strip("\"'")
    return ""


def model():
    return value("FIELDATLAS_AGENT_MODEL") or config()["model"]
