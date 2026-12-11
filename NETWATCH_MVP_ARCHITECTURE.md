# NetWatch MVP architecture

## Goal

Add multi-tenant SaaS capabilities without replacing the working ergo_monitor
Telegram bot or its monitoring process in the first migration step. Keep the
existing bot and ESP32 flow operational while a new central application is
introduced alongside them.

## MVP components

1. **Current monitor** — retains Telegram commands, Imou checks, ESP32
   reporting, and notifications during the transition. Avoid changing its
   runtime contract until the replacement path is verified.
2. **Central API** — Django and Django REST Framework backed by PostgreSQL.
   Owns user accounts, organizations, sites, devices, check definitions,
   events, and notification preferences.
3. **Workers** — execute scheduled cloud checks, initially reusing the existing
   Imou integration where practical. Run independently from web requests.
4. **Site agents** — report signed or token-authenticated check results for one
   assigned site. Retain the ESP32 for its current Wi-Fi-to-monitor check;
   consider a Linux agent for broader local checks later.
5. **Web UI and notifications** — show organization-scoped status and incidents.
   Telegram can remain the first notification channel.

## Data ownership model

Every customer-owned record is reachable through an organization. The API must
derive the organization from the authenticated user or agent and enforce that
scope on every read and write; a client-supplied organization ID is not an
authorization check.

| Entity | Ownership and purpose |
| --- | --- |
| User | Account identity and authentication; may belong to several organizations. |
| Organization | Tenant boundary and customer account. |
| Membership | User-to-organization link with a role such as owner, admin, or viewer. |
| Site | Physical or logical monitored location owned by one organization. |
| Device | Camera, router, host, or other asset assigned to one site. |
| Agent | Credentialed reporter assigned to one site, with revocation and last-seen state. |
| Check | What is tested, its source, interval, and target device or site. |
| Check result | Timestamped observation with status, latency, source, and safe diagnostic details. |
| Incident | A grouped state change with open, acknowledged, and resolved timestamps. |
| Notification target | A user or channel subscribed to selected sites and incident types. |

Third-party credentials belong to an organization or integration record, not to
the global process configuration. Store encrypted values with the encryption
key managed outside PostgreSQL. Never send those values to browser clients or
site agents unless the check specifically requires them.

## Check semantics

Represent the observation and its source explicitly. Initial check types:

- `imou_cloud_device_status` — camera state reported by Imou Cloud.
- `agent_monitor_reachability` — whether the site agent can reach the NetWatch
  endpoint through a configured network.
- `agent_heartbeat` — whether an agent has reported within its expected window.
- Later: `http_endpoint`, `icmp_host`, `snmp_device`, or camera protocol checks,
  each with its own source and meaning.

An unavailable Imou API makes camera status unknown; it does not make the camera,
site router, or internet connection offline. An agent reachability result is
evidence about the tested path, not proof of router health. Preserve raw check
results separately from the derived incident state.

## Transition plan

1. Keep the Telegram bot and existing monitoring process as the working
   reference. Add no tenant behavior to bot handlers in this stage.
2. Agree on the entity names, roles, and check semantics above before creating
   persistent SaaS tables.
3. Add the Django/PostgreSQL service as a separate deployable application with
   organization-scoped API permissions. Do not point it at the existing
   SQLite database.
4. Add a worker and an authenticated agent-ingest API. Start with simulated
   results and mocked Imou responses; keep live integrations disabled until
   deployment configuration is reviewed.
5. Add a read-only dashboard for one organization, then incident acknowledgement
   and notification preferences.
6. Pilot with explicitly selected sites. Migrate site and device metadata only
   after a tested export/import and rollback procedure exists.
7. Retire or adapt existing bot commands only after equivalent workflows are
   available and verified. Keep Telegram notifications during the initial
   pilot.

## Decisions still needed before implementation

- Whether one Telegram user may administer several organizations.
- Which roles are required for the first pilot.
- Whether the pilot needs only Imou and ESP32 checks or also generic HTTP checks.
- Which hosting target and supported installation model to use.
- What event retention and customer data deletion policies the MVP promises.

These choices affect tenant permissions and the schema. They should be settled
before the first production migration, not guessed in a live database.
