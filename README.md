# ergo_monitor

## Connectivity status

The monitor checks cameras through Imou Open API and checks each configured Ergo Wi-Fi network sequentially through the ESP32 agent. A network is online when the ESP32 can join it and reach the monitor over HTTPS; this tests the network path, not the Ergo router's internal health. Camera status remains independent and comes from Imou.

On the first `/start`, an admin who has not connected Imou is prompted for the Imou Open Platform App ID and App Secret. The bot requests an access token and refreshes it shortly before expiry or after an Imou `TK1002` response. Credentials and token are stored in the ignored `data/imou_credentials.json` file with owner-only permissions; keep that file private and backed up securely.

Imou API availability and its outages are recorded in the 72-hour history. The monitor creates a SQLite backup at startup and every 24 hours in `data/backups/`, retaining the latest seven days by default. Backups are owner-only because the database contains site and Wi-Fi credentials. To restore one, stop the monitor and replace `data/monitor.db` with the chosen backup before restarting.

## Web dashboard

The read-only dashboard is served from the same HTTPS address as the ESP32 API. Set `WEB_USERNAME` and a long, unique `WEB_PASSWORD` in `.env`, then restart the monitor. Open the base address (for example, `https://your-machine.tailnet.ts.net/`) in a phone or desktop browser; it refreshes every minute. Object details include camera and Ergo-network states plus the 72-hour event history.
