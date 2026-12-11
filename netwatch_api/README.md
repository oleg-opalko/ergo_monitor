# NetWatch API skeleton

This Django service is separate from the existing Telegram monitor. It uses a
local SQLite database by default and accepts a PostgreSQL `DATABASE_URL` for
deployment. It does not read or modify the existing monitor database.

## Local setup

From the repository root, install the updated requirements in the existing
virtual environment, then run:

```powershell
cd netwatch_api
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py createsuperuser
..\.venv\Scripts\python.exe manage.py runserver
```

The health endpoint is `http://127.0.0.1:8000/api/health/`. Authenticated
users can list only organizations where they have a membership at
`/api/organizations/`, and sites at
`/api/organizations/<organization-uuid>/sites/`.

Create organizations and memberships through Django admin. Organization
members with owner or admin roles can add sites and devices from the dashboard;
the server checks membership and role on every submission. Agent checks remain
admin-managed for this initial step.

## Site agent reports

Create an agent for a site with `manage.py create_agent <site-uuid> --name
<agent-name> --token-file <private-path>`. The command stores only a token hash
in the database and writes the bearer token once to a new file outside this
repository. Store the file in a user-only protected directory and install its
value in the agent's secret configuration; the command never prints the token.

Agents post JSON to `/api/agent/report/` using `Authorization: Bearer <token>`:

```json
{
  "results": [
    {
      "check_id": "<configured-check-uuid>",
      "status": "online",
      "latency_ms": 42
    }
  ]
}
```

Reports are accepted only for active agent checks configured on that agent's
site. The endpoint returns only those checks' IDs, types, and intervals. It
does not accept Imou results from agents or expose Wi-Fi credentials.

## Imou worker

Set `NETWATCH_CREDENTIALS_ENCRYPTION_KEY` from a secret manager before saving
credentials. It must be a Fernet key and must remain available after restarts;
losing it makes stored credentials unreadable. Organization Owners and Admins
can configure credentials from **Settings → Imou**. The App Secret is encrypted
before storage, is not shown again, and saving does not call Imou. The platform
operator can also use `manage.py configure_imou <organization-uuid>`; it prompts
for the App Secret without terminal echo and does not call Imou.

When a customer adds a camera with its Imou device ID in the dashboard, NetWatch
creates an active **Imou Cloud device status** check with a 10-minute interval.
An operator can also configure checks manually in Django admin. Run one pass with
`manage.py run_imou_checks`. This command makes real Imou Cloud API requests.
For continuous monitoring, run `manage.py run_imou_worker` as one long-running
process. It polls for due checks every 30 seconds by default; each check still
observes its configured interval. Run only one worker instance to avoid
duplicate checks. The one-pass command is useful for manual operation, but
should not run alongside the worker. Both commands make real Imou Cloud API
requests. API failures or missing device IDs become `unknown`, never `offline`.
Credentials and refreshed tokens are encrypted per organization and are not
shared with the legacy Telegram bot.

## Configuration

- `NETWATCH_DEBUG` defaults to `1` for local development.
- Set `NETWATCH_SECRET_KEY` before setting `NETWATCH_DEBUG=0`.
- Set `NETWATCH_ALLOWED_HOSTS` to a comma-separated host list for deployment.
- Serve production traffic over HTTPS; production settings redirect HTTP and
  mark session and CSRF cookies secure.
- Set `DATABASE_URL` to a PostgreSQL URL to use PostgreSQL; otherwise the
  service creates its own ignored `netwatch.sqlite3` file in this directory.

Do not reuse the existing monitor's secrets or database for this service.
