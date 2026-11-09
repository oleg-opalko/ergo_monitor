# ESP32-C3 Ergo agent

The board checks up to five Ergo Wi-Fi networks in sequence. It cannot stay connected to several access points at once. For each network it records Wi-Fi association and HTTPS reachability of the monitor. It uploads all results through any Ergo that can reach the monitor. The current Ergo list is downloaded from the monitor and cached on the board. If every route is down, the server sees the report stop arriving; no remote agent can report over a link that is completely unavailable.

## Server setup

Set these in the monitor's `.env`:

```env
AGENT_PUBLIC_URL=https://monitor.example.com
AGENT_LISTEN_HOST=127.0.0.1
AGENT_LISTEN_PORT=8081
AGENT_INTERVAL_SECONDS=600
```

The HTTPS reverse proxy must forward `/api/agent/health`, `/api/agent/config`, and `/api/agent/report` to the monitor on port 8081. The board's HTTPS client verifies the server certificate; do not disable certificate verification. Wi-Fi passwords entered in the bot are stored in the monitor database so the authenticated board can download them; restrict access to that database and its backups.

In the bot, open an object's card and choose **Налаштувати ESP32 агент**. This creates a private token for that object. The endpoint and token are needed in the board's `config.py` once.

## Flash MicroPython

Use **Thonny**: install the official MicroPython firmware for **ESP32_GENERIC_C3** from [micropython.org](https://micropython.org/download/ESP32_GENERIC_C3/), then select the ESP32-C3 interpreter and its serial port. The firmware is installed once; `main.py` is the agent program that runs on each boot.

Alternatively, from macOS/Linux:

```sh
python3 -m pip install esptool mpremote
python3 -m esptool --chip esp32c3 --port PORT erase-flash
python3 -m esptool --chip esp32c3 --port PORT write-flash 0x0 ESP32_GENERIC_C3-firmware.bin
```

Replace `PORT` with the board's serial device and use the firmware file you downloaded. If flashing cannot connect, hold **BOOT**, press and release **RESET**, then release **BOOT**.

## Configure and copy the agent

1. Copy `config.example.py` to `config.py`.
2. Set `MONITOR_URL`, `SITE_TOKEN`, and one `INITIAL_NETWORK` SSID/password. It is used only for the first connection so the board can download its configuration.
3. Add that same first Ergo to the object in the bot. After the first sync, the board tries Ergo in the order they were added in the bot. Additions, removals, and updated credentials are fetched automatically whenever a saved network can reach the monitor.
4. Put the PEM root CA that issued the monitor's HTTPS certificate on the board as `/ca.pem`.
5. Copy `main.py`, `config.py`, and `ca.pem` to the ESP32 filesystem with Thonny, or:

   ```sh
   mpremote connect PORT fs cp agent/main.py :main.py
   mpremote connect PORT fs cp agent/config.py :config.py
   mpremote connect PORT fs cp agent/ca.pem :ca.pem
   ```

The agent checks up to five configured Ergos once per `INTERVAL_SECONDS`. Adding more Ergo networks in the bot does not require editing `config.py` or reflashing. If the only configured Ergo changes its SSID/password while the board is disconnected, the board cannot learn the new credentials until it gets another way to reach the monitor. The initial Wi-Fi and per-site token remain local secrets; `config.py` and `ca.pem` are ignored by Git. Use a separate, stable power supply for the ESP32.
