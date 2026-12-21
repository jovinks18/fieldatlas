"""Review thresholds and optional CRM links. Local preferences, never sent anywhere."""
import re
from typing import Literal
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator

from ..integrations.crm.contract import Strict, code
from ..source import now


class Settings(Strict):
    inactive_days: int = Field(default=14, ge=1, le=365)
    stage_days: int = Field(default=30, ge=1, le=365)
    stage_limits: dict[str, int] = Field(default_factory=dict, max_length=80)
    overdue_grace_days: int = Field(default=0, ge=0, le=60)
    demo_window_days: int = Field(default=7, ge=1, le=60)
    timezone: str = "America/Chicago"
    qualified_stages: list[str] = Field(default_factory=list, max_length=80)
    links: dict[Literal["opportunities", "organizations", "partners"], str] = Field(
        default_factory=dict
    )

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value):
        try:
            ZoneInfo(value)
        except Exception:
            raise ValueError("Unknown time zone") from None
        return value

    @field_validator("stage_limits")
    @classmethod
    def valid_limits(cls, value):
        if any(not code(k) or not 1 <= v <= 365 for k, v in value.items()):
            raise ValueError("Invalid stage limit")
        return value

    @field_validator("qualified_stages")
    @classmethod
    def valid_stages(cls, value):
        if any(not code(k) for k in value):
            raise ValueError("Invalid stage")
        return sorted(set(value))

    @field_validator("links")
    @classmethod
    def valid_links(cls, value):
        value = {k: v for k, v in value.items() if v}
        for link in value.values():
            u = urlsplit(link)
            if (
                len(link) > 300
                or u.scheme != "https"
                or not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", u.netloc)
                or link.count("{id}") != 1
                or "{id}" in u.netloc
                or re.search(r"[\s<>\"'\\]", link)
            ):
                raise ValueError("Use an HTTPS record address containing {id} once")
        return value

    def link(self, resource, external_id):
        template = self.links.get(resource)
        if not template or not external_id:
            return None
        return template.replace("{id}", quote(external_id, safe=""))


def load(db, source):
    row = db.execute(
        "SELECT config FROM performance_settings WHERE source=?", [source]
    ).fetchone()
    return Settings.model_validate_json(row[0]) if row else Settings()


def save(db, source, settings):
    db.execute(
        "INSERT OR REPLACE INTO performance_settings VALUES (?,?,?)",
        [source, settings.model_dump_json(), now()],
    )
