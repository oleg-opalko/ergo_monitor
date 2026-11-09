# Copy this file to config.py on the ESP32 and edit it once for this site.
MONITOR_URL = "https://monitor.example.com"
SITE_TOKEN = "paste-the-token-from-the-object-card"
CA_FILE = "/ca.pem"  # Trusted root CA for the monitor's HTTPS certificate.
INTERVAL_SECONDS = 600

# Used only until the board downloads its network list for the first time.
# After that, it tries Ergo networks in the order configured in the bot.
INITIAL_NETWORK = {
    "ssid": "ERGO_WIFI_1",
    "password": "replace-me",
}
