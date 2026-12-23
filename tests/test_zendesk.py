import json
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

from zendesk import ApiResponse, User, ZendeskClient, ZendeskConfig
from zendesk.cli import main


def make_config(**overrides: str) -> ZendeskConfig:
    defaults = {
        "domain": "engage.scelc.org",
        "client_id": "zd-cli-client",
        "client_secret": "super-secret",
        "scope": "read write",
    }
    defaults.update(overrides)
    return ZendeskConfig(**defaults)


def test_config_from_env_defaults_and_normalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ZENDESK_DOMAIN", raising=False)
    monkeypatch.delenv("ZENDESK_SCOPE", raising=False)
    monkeypatch.setenv("ZENDESK_CLIENT_ID", "my-client")
    monkeypatch.setenv("ZENDESK_CLIENT_SECRET", "sec123")

    config = ZendeskConfig.from_env()
    assert config.domain == "engage.scelc.org"
    assert config.base_url == "https://engage.scelc.org"
    assert config.scope == "read write"
    assert "sec123" not in repr(config)

    monkeypatch.setenv("ZENDESK_DOMAIN", "https://custom.zendesk.com/")
    monkeypatch.setenv("ZENDESK_SCOPE", "users:read users:write")
    updated = ZendeskConfig.from_env()
    assert updated.domain == "custom.zendesk.com"
    assert updated.scope == "users:read users:write"


def test_config_from_env_missing_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ZENDESK_CLIENT_ID", raising=False)
    monkeypatch.delenv("ZENDESK_CLIENT_SECRET", raising=False)

    with pytest.raises(ValueError, match="ZENDESK_CLIENT_ID, ZENDESK_CLIENT_SECRET"):
        ZendeskConfig.from_env()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("users.json", "https://engage.scelc.org/api/v2/users.json"),
        ("api/v2/users.json", "https://engage.scelc.org/api/v2/users.json"),
        ("/api/v2/users.json", "https://engage.scelc.org/api/v2/users.json"),
        (
            "https://other.zendesk.com/api/v2/users.json",
            "https://other.zendesk.com/api/v2/users.json",
        ),
    ],
)
def test_resolve_url(raw: str, expected: str) -> None:
    with ZendeskClient(make_config()) as client:
        assert client.resolve_url(raw) == expected


def test_client_oauth_token_exchange_and_reuse() -> None:
    token_requests: list[dict[str, object]] = []
    api_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/tokens":
            token_requests.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "access_token": "oauth-tok-xyz",
                    "token_type": "bearer",
                    "expires_in": 1800,
                    "scope": "read write",
                },
            )

        api_requests.append(
            {
                "method": request.method,
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                "body": json.loads(request.content) if request.content else None,
            }
        )
        return httpx.Response(201, json={"user": {"id": 42, "name": "Jane Doe"}})

    transport = httpx.MockTransport(handler)
    with ZendeskClient(make_config(), transport=transport) as client:
        first = client.request(
            "post", "users.json", data={"user": {"name": "Jane Doe"}}
        )
        second = client.request("get", "users/42.json")

    assert len(token_requests) == 1
    assert token_requests[0] == {
        "grant_type": "client_credentials",
        "client_id": "zd-cli-client",
        "client_secret": "super-secret",
        "scope": "read write",
    }
    assert api_requests[0] == {
        "method": "POST",
        "url": "https://engage.scelc.org/api/v2/users.json",
        "auth": "Bearer oauth-tok-xyz",
        "body": {"user": {"name": "Jane Doe"}},
    }
    assert api_requests[1]["auth"] == "Bearer oauth-tok-xyz"
    assert first.ok
    assert first.status_code == 201
    assert second.ok


def test_client_request_empty_and_error_responses() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/tokens":
            return httpx.Response(200, json={"access_token": "tok"})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(404, json={"error": "RecordNotFound"})

    transport = httpx.MockTransport(handler)
    with ZendeskClient(make_config(), transport=transport) as client:
        deleted = client.request("DELETE", "users/1.json")
        missing = client.request("GET", "users/999.json")

    assert deleted.ok
    assert deleted.data is None
    assert deleted.text is None

    assert not missing.ok
    assert missing.status_code == 404
    assert missing.data == {"error": "RecordNotFound"}


def test_user_model_parses_zendesk_payload_and_preserves_extras() -> None:
    user = User.model_validate(
        {
            "id": 987,
            "name": "Jane Doe",
            "email": "jane@example.org",
            "organization_id": 123,
            "user_fields": {"tier": "member"},
            "verified": True,
        }
    )

    assert user.id == 987
    assert user.user_fields == {"tier": "member"}
    assert user.model_dump(exclude_none=True)["verified"] is True


def test_cli_url_help_lists_methods() -> None:
    result = CliRunner().invoke(main, ["url", "--help"])
    assert result.exit_code == 0
    assert "get|post|put|patch|delete" in result.output.lower()


def test_cli_url_get_and_post_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ZENDESK_CLIENT_ID", "my-client")
    monkeypatch.setenv("ZENDESK_CLIENT_SECRET", "super-secret")

    calls: list[tuple[str, str, object]] = []

    def fake_request(
        self: ZendeskClient, method: str, target: str, *, data: object = None
    ) -> ApiResponse:
        calls.append((method, target, data))
        return ApiResponse(
            status_code=200,
            url=self.resolve_url(target),
            data={"ok": True, "received": data},
        )

    monkeypatch.setattr(ZendeskClient, "request", fake_request)

    runner = CliRunner()
    get_res = runner.invoke(main, ["url", "users.json"])
    assert get_res.exit_code == 0
    assert json.loads(get_res.output) == {"ok": True, "received": None}

    payload_file = tmp_path / "user.json"
    payload_file.write_text(json.dumps({"user": {"name": "Jane"}}), encoding="utf-8")

    post_res = runner.invoke(
        main, ["url", "-X", "POST", "-d", str(payload_file), "users.json"]
    )
    assert post_res.exit_code == 0
    assert calls[-1] == ("POST", "users.json", {"user": {"name": "Jane"}})


def test_cli_url_validation_and_http_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = CliRunner()

    payload_file = tmp_path / "payload.json"
    payload_file.write_text("{}", encoding="utf-8")

    # --data with default GET should fail
    get_with_data = runner.invoke(main, ["url", "-d", str(payload_file), "users.json"])
    assert get_with_data.exit_code != 0
    assert "--data cannot be used with GET" in get_with_data.output

    # Invalid JSON file should fail
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    bad_res = runner.invoke(
        main, ["url", "-X", "POST", "-d", str(bad_json), "users.json"]
    )
    assert bad_res.exit_code != 0
    assert "Invalid JSON" in bad_res.output

    # Non-2xx response exits 1
    monkeypatch.setenv("ZENDESK_CLIENT_ID", "my-client")
    monkeypatch.setenv("ZENDESK_CLIENT_SECRET", "super-secret")
    monkeypatch.setattr(
        ZendeskClient,
        "request",
        lambda self, method, target, *, data=None: ApiResponse(
            status_code=403,
            url=self.resolve_url(target),
            data={"error": "Forbidden"},
        ),
    )
    err_res = runner.invoke(main, ["url", "users.json"])
    assert err_res.exit_code == 1
    assert "HTTP 403" in err_res.output
