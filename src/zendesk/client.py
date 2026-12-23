from types import TracebackType
from typing import Any, Self

import httpx

from zendesk.models import ApiResponse, OAuthToken, ZendeskConfig


class ZendeskClient:
    def __init__(
        self,
        config: ZendeskConfig,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config
        self._token: OAuthToken | None = None
        self._client = httpx.Client(
            headers={"Accept": "application/json"},
            timeout=30.0,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get_token(self) -> OAuthToken:
        # shortcut: no mid-session refresh on expires_in yet, add if a single run exceeds token TTL
        if self._token is None:
            response = self._client.post(
                f"{self.config.base_url}/oauth/tokens",
                json={
                    "grant_type": "client_credentials",
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "scope": self.config.scope,
                },
            )
            response.raise_for_status()
            self._token = OAuthToken.model_validate(response.json())

        return self._token

    def resolve_url(self, path_or_url: str) -> str:
        target = path_or_url.strip()

        if target.startswith(("http://", "https://")):
            return target

        if target.startswith("/"):
            return f"{self.config.base_url}{target}"

        if target.startswith("api/"):
            return f"{self.config.base_url}/{target}"

        return f"{self.config.base_url}/api/v2/{target}"

    def request(self, method: str, url: str, *, data: Any = None) -> ApiResponse:
        # shortcut: no automatic 429 retry/backoff yet, add when batch CSV updates land
        token = self.get_token()
        full_url = self.resolve_url(url)
        response = self._client.request(
            method.upper(),
            full_url,
            headers={"Authorization": f"Bearer {token.access_token}"},
            json=data,
        )

        parsed_json: Any = None
        raw_text: str | None = None

        if response.content:
            try:
                parsed_json = response.json()
            except ValueError:
                raw_text = response.text

        return ApiResponse(
            status_code=response.status_code,
            url=str(response.url),
            data=parsed_json,
            text=raw_text,
        )
