# ergo_monitor

## Connectivity status

The monitor checks attached cameras through Imou Open API. An object is shown as reachable when at least one attached camera is online in Imou; it is offline when every attached camera is offline, and unknown when there are no usable camera statuses. This is an indirect site connectivity signal, not a direct Ergo router health check.

On the first `/start`, an admin who has not connected Imou is prompted for the Imou Open Platform App ID and App Secret. The bot requests an access token and refreshes it shortly before expiry or after an Imou `TK1002` response. Credentials and token are stored in the ignored `data/imou_credentials.json` file with owner-only permissions; keep that file private and backed up securely.
