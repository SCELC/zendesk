# zendesk

CLI agent for the [Zendesk API](https://developer.zendesk.com/api-reference/).

## Setup

### 1. Create a Zendesk OAuth client

`zd` authenticates using the OAuth 2.0 Client Credentials flow (`POST /oauth/tokens`), which exchanges a client ID and secret for a short-lived Bearer token automatically on each run.

1. Sign in to Zendesk as an administrator and open **Admin Center**.
2. Go to **Apps and integrations** > **[OAuth clients](https://scelc.zendesk.com/admin/apps-integrations/apis/oauth-clients)**
3. Click **Add OAuth client** and fill in:
   - **Client Name**: a descriptive label (e.g. `zd CLI`).
   - **Unique Identifier**: this becomes your `ZENDESK_CLIENT_ID`.
   - **Client Kind**: select **Confidential** (required for Client Credentials).
   - **Redirect URL**: if required by the form, enter a placeholder such as `http://localhost` (Client Credentials does not use redirects).
   - **Allowed scopes** (recommended): select the specific API scopes you want to work with, e.g. `users:read` and `users:write`. Leaving this blank allows all scopes.
4. Click **Save** and immediately copy the generated **Secret** into a password manager or `.env` — Zendesk only displays it once.

### 2. Install dependencies and configure `.env`

```fish
uv sync
cp example.env .env # fill in ZENDESK_CLIENT_ID and ZENDESK_CLIENT_SECRET
```

Environment variables:

- `ZENDESK_CLIENT_ID` (required): Unique Identifier from your OAuth client.
- `ZENDESK_CLIENT_SECRET` (required): Secret generated when creating the OAuth client.
- `ZENDESK_DOMAIN` (optional, default `engage.scelc.org`): Zendesk hostname. If host-mapping rejects API calls, set this to your `<subdomain>.zendesk.com` domain.
- `ZENDESK_SCOPE` (optional, default `read write`): space-separated OAuth scopes, e.g. `read` for read-only exploration or `users:read users:write organizations:read` for contact updates.

When using [mise](https://mise.jdx.dev/), `.env` is loaded automatically via `mise.toml`.

## Usage

Send raw requests to the Zendesk API with `zd url`. Relative paths without a leading `/` automatically use `/api/v2/` on the configured domain:

```fish
# GET /api/v2/users/me
uv run zd url users/me
# GET 10 users with a query string parameter
uv run zd url users?per_page=10
# Pipe JSON output into jq
uv run zd url users | jq '.users[].email'
# POST or PUT a JSON file as the request body
uv run zd url --method POST --data user.json users
uv run zd url -X PUT -d update.json users/12345
```

## Development

```fish
uv run ruff check . # linting
uv run ruff format . # formatting
uv run pytest # tests
```

## License

[MIT License](https://opensource.org/license/mit) © 2026 SCELC.

## Disclaimer

SCELC releases open source software for the benefit of its members, affiliates, and the larger library community but cannot guarantee timely support. We recommend SCELC libraries submit support requests [through Engage](https://engage.scelc.org/hc/en-us/articles/38103681984660-How-do-I-submit-a-ticket-to-SCELC). We cannot guarantee issues created by external parties will be addressed.
