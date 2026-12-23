import os
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_DOMAIN = "engage.scelc.org"
DEFAULT_SCOPE = "read write"


class ZendeskConfig(BaseModel):
    domain: str = DEFAULT_DOMAIN
    client_id: str = Field(min_length=1)
    client_secret: str = Field(min_length=1, repr=False)
    scope: str = DEFAULT_SCOPE

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str) -> str:
        # Accept bare hostnames or full URLs in ZENDESK_DOMAIN
        cleaned = (
            value.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
        )
        if not cleaned:
            raise ValueError("ZENDESK_DOMAIN cannot be empty")

        return cleaned

    @property
    def base_url(self) -> str:
        return f"https://{self.domain}"

    @classmethod
    def from_env(cls) -> Self:
        domain = os.environ.get("ZENDESK_DOMAIN") or DEFAULT_DOMAIN
        client_id = os.environ.get("ZENDESK_CLIENT_ID", "").strip()
        client_secret = os.environ.get("ZENDESK_CLIENT_SECRET", "").strip()
        scope = os.environ.get("ZENDESK_SCOPE", "").strip() or DEFAULT_SCOPE

        missing = [
            name
            for name, value in (
                ("ZENDESK_CLIENT_ID", client_id),
                ("ZENDESK_CLIENT_SECRET", client_secret),
            )
            if not value
        ]
        if missing:
            raise ValueError(
                f"Missing required environment variable(s): {', '.join(missing)}"
            )

        return cls(
            domain=domain,
            client_id=client_id,
            client_secret=client_secret,
            scope=scope,
        )


class OAuthToken(BaseModel):
    access_token: str = Field(min_length=1, repr=False)
    token_type: str | None = None
    expires_in: int | None = None
    scope: str | None = None


class ApiResponse(BaseModel):
    status_code: int
    url: str
    data: Any = None
    text: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


class User(BaseModel):
    # Extra Zendesk fields are preserved so API responses round-trip cleanly;
    # serialize partial updates with model_dump(exclude_none=True).
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    organization_id: int | None = None
    role: str | None = None
    active: bool | None = None
    external_id: str | None = None
    tags: list[str] | None = None
    user_fields: dict[str, Any] | None = None
