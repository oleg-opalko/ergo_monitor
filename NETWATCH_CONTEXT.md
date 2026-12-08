# NetWatch — project handoff

## Goal

Turn the existing `ergo_monitor` project into the foundation of **NetWatch**, a commercial infrastructure-monitoring product (initially a small SaaS MVP).

The intended customers may include small businesses, offices, CCTV installers, and IT administrators. The longer-term market is Ukraine and international customers.

## Product direction

NetWatch should monitor network infrastructure and report meaningful state changes:
- routers and network connectivity;
- CCTV cameras and camera-cloud availability;
- remote sites that do not have public IP addresses;
- monitoring agents such as the existing ESP32 solution;
- incident history, uptime/downtime and notifications.

Potential integrations discussed:
- existing Imou Open Platform API integration;
- existing ESP32 agent;
- HTTP/HTTPS checks;
- ICMP where reachable and appropriate;
- later, standards-based integrations such as SNMP, RTSP and ONVIF where they fit the device and monitoring use case.

Do not claim that one signal proves another. For example, an offline camera does not necessarily mean the router or internet connection is down. Show the source and meaning of each check clearly.

## Existing project

Repository: https://github.com/oleg-opalko/ergo_monitor

The project archive supplied in the ChatGPT conversation was named `ergo_monitor-main.zip`.

Previously discussed project elements include Python, aiogram, SQLite, APScheduler, Imou API, an ESP32 agent, a read-only web panel, and automated checks/notifications. Verify all of these against the actual checked-out source before relying on them. Do not assume earlier summaries are fully current.

## Product architecture direction

The preferred direction is a **hybrid architecture**:
- central cloud application for accounts, organizations, sites, devices, events, dashboards and subscriptions;
- local/remote agents for networks and devices that cannot be reached directly from the public internet;
- integrations with camera/cloud APIs where appropriate.

A possible future stack discussed:
- Django + Django REST Framework for the central backend;
- PostgreSQL for multi-tenant application data;
- Python monitoring workers;
- existing ESP32 agent retained where practical;
- Telegram notifications initially, with email as a later option;
- a simple web dashboard.

This is a proposal, not an instruction to rewrite everything immediately. First inspect the existing code and recommend the smallest safe evolution path. Keep working monitoring logic where possible.

## Business constraints

- Initial development budget: $0; use existing equipment and free tiers where practical.
- Available development time: about 2–5 hours per week.
- Revenue target: $500–$1,000/month, aspirational and not guaranteed.
- Markets: Ukraine and international.
- Prefer a maintainable product with recurring subscription revenue, but validate demand before building billing and advanced features.

## Important security requirements

Treat the repository and its history as potentially containing sensitive infrastructure data.

Before any deployment or public release:
1. Inspect tracked files and Git history for API keys, tokens, Wi-Fi passwords, Basic Auth credentials, device identifiers, and private database files.
2. Do not print secrets in logs, summaries, commits, or chat output.
3. Never commit live `.env` files, SQLite databases containing real data, Wi-Fi credentials, API tokens, or device provisioning secrets.
4. Use placeholders in `.env.example`.
5. Recommend rotating any credential that may have been exposed. Do not rotate credentials automatically; ask the owner before actions that affect live devices or services.
6. Plan encryption at rest for stored third-party credentials and Wi-Fi secrets, with key management separated from the database.
7. Enforce tenant isolation server-side on every organization-owned object and API operation.
8. Use least-privilege access, secure authentication, authorization checks, and audit logging.
9. Do not expose device management endpoints publicly without authentication and appropriate authorization.
10. Do not make destructive database or Git-history changes without an explicit backup and approval.

## How Codex should work

1. Start with read-only inspection. Do not edit files until the audit and proposed plan are presented.
2. Inspect the actual repository tree, README, dependency files, database schema, tests, scheduler, monitoring checks, Imou integration, ESP32 firmware/agent, and web panel.
3. Distinguish verified facts from assumptions and from recommendations.
4. Run tests only after checking the project setup and installing dependencies in an isolated virtual environment if needed. Do not modify production data.
5. Report exact commands and test results. If a test cannot run, explain the blocker rather than claiming success.
6. Preserve existing functionality. Prefer small, reversible changes over a full rewrite.
7. Use a separate Git branch for NetWatch work (suggested: `netwatch-mvp`). Do not push or change remote branches without explicit approval.
8. Before each implementation phase, list files to be changed and expected behavior.
9. Add or update tests for behavior changes.
10. After changes, summarize modified files, tests run, known risks, and next steps.

## First task for Codex

Perform a read-only technical audit of the checked-out `ergo_monitor` repository.

Deliver:
- verified repository structure and component responsibilities;
- current runtime flow from agent/device checks to event storage and notifications;
- database schema and data ownership model;
- security and secrets exposure review (report secret locations/types, never reveal secret values);
- test inventory and actual test results;
- deployment/runtime assumptions;
- gaps between the current project and a multi-tenant hybrid NetWatch MVP;
- a prioritized, incremental migration plan.

Do not implement the migration yet. Wait for approval after presenting the audit.
