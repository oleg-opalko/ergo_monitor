# AGENTS.md — NetWatch project instructions

## Mission
Help evolve this repository from `ergo_monitor` toward the NetWatch infrastructure-monitoring product. Preserve working behavior and validate assumptions against the checked-out source.

## Mandatory workflow
- Begin with read-only inspection and an audit. Do not make code changes until the user approves the audit and implementation plan.
- Treat prior conversation summaries as context, not as proof. Verify paths, dependencies, behavior, and test commands in the repository.
- Separate verified facts, assumptions, and recommendations.
- Prefer incremental, reversible changes. Do not perform a wholesale rewrite unless explicitly approved.
- Use a dedicated branch such as `netwatch-mvp`; do not push or alter remote branches without approval.
- Before each implementation task, state the intended files and behavior changes.
- Add/update tests for behavior changes and report exact test commands/results.
- Never claim tests passed if they were not run successfully.

## Security
- Never reveal secret values in output, logs, commits, or generated documentation.
- Do not commit live credentials, `.env` files, private databases, Wi-Fi passwords, API tokens, or provisioning secrets.
- Use placeholders in example configuration.
- Flag possible credential exposure and recommend rotation; do not rotate credentials or affect live equipment without explicit approval.
- Do not delete databases, rewrite Git history, or perform other destructive actions without a verified backup and explicit approval.
- Design tenant isolation and authorization checks server-side for every organization-owned resource.

## Architecture direction
The intended product direction is a hybrid monitoring platform: central cloud application plus local/remote agents and vendor integrations. Django/DRF and PostgreSQL are candidate technologies for the central SaaS layer, not a mandate to rewrite the existing monitoring core. Retain existing working ESP32, Imou, and monitoring functionality where practical.

## Product semantics
- Distinguish device availability, camera-cloud availability, local network reachability, and internet connectivity.
- A failed camera check alone must not be reported as proof that a router or internet connection is down.
- Label checks by their actual source and meaning.

## First task
Conduct a read-only technical audit of the repository and provide:
1. repository structure and module responsibilities;
2. end-to-end monitoring/event/notification flow;
3. database schema and current ownership model;
4. security and secrets review without exposing secret values;
5. test inventory and actual test results;
6. deployment assumptions;
7. gaps to a multi-tenant hybrid NetWatch MVP;
8. prioritized incremental migration plan.

Do not implement changes until the user approves the audit.
