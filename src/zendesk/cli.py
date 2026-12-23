import json
from pathlib import Path

import click
import httpx

from zendesk.client import ZendeskClient
from zendesk.models import ZendeskConfig

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """Zendesk API CLI."""


@main.command()
@click.argument("target", metavar="URL")
@click.option(
    "-X",
    "--method",
    type=click.Choice(HTTP_METHODS, case_sensitive=False),
    default="get",
    show_default=True,
    help="HTTP method to send.",
)
@click.option(
    "-d",
    "--data",
    "data_path",
    type=click.Path(
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        path_type=Path,
    ),
    default=None,
    help="Path to a JSON file to send as the request body.",
)
def url(target: str, method: str, data_path: Path | None) -> None:
    """Send a raw request to the Zendesk API.

    URL may be a v2 resource path (users.json), a root-relative path
    (/api/v2/users.json), or a full URL.
    """
    http_method = method.upper()
    payload = None

    if data_path is not None:
        if http_method == "GET":
            raise click.UsageError("--data cannot be used with GET requests.")

        try:
            payload = json.loads(data_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise click.BadParameter(
                f"Invalid JSON in {data_path}: {exc}",
                param_hint="'--data'",
            ) from exc

    try:
        config = ZendeskConfig.from_env()
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    try:
        with ZendeskClient(config) as client:
            response = client.request(http_method, target, data=payload)
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text.strip()
        msg = f"OAuth request failed (HTTP {exc.response.status_code})"
        if detail:
            msg = f"{msg}: {detail}"
        raise click.ClickException(msg) from exc
    except httpx.HTTPError as exc:
        raise click.ClickException(f"Request failed: {exc}") from exc

    output = (
        json.dumps(response.data, indent=2)
        if response.data is not None
        else (response.text or "")
    )

    if not response.ok:
        click.echo(f"HTTP {response.status_code} {response.url}", err=True)
        if output:
            click.echo(output, err=True)
        raise SystemExit(1)

    if output:
        click.echo(output)
