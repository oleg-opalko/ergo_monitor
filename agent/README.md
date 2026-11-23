# ESP32-C3 Ergo agent

The board checks up to five Ergo Wi-Fi networks in sequence and reports Wi-Fi
association and HTTPS reachability to the monitor. The network list is stored
on the board and synchronized from the monitor.

## Server setup

Set these in the monitor's `.env`:

```env
AGENT_PUBLIC_URL=https://34.170.232.152
AGENT_LISTEN_HOST=127.0.0.1
AGENT_LISTEN_PORT=8081
AGENT_INTERVAL_SECONDS=600
```

The HTTPS reverse proxy must forward `/api/agent/health`, `/api/agent/config`,
`/api/agent/enroll`, and `/api/agent/report` to port 8081. The board validates
the monitor TLS certificate using `ca.pem`; keep this certificate stable and
never disable validation.

## Flash the shared image

Install the stable MicroPython firmware for **ESP32_GENERIC_C3** from
[micropython.org](https://micropython.org/download/ESP32_GENERIC_C3/). Install
it once per board using Thonny or `esptool`. PlatformIO is not used for this
MicroPython agent.

Copy the shared `config.example.py` to the board as `config.py`, plus
`main.py` and the Caddy root certificate as `/ca.pem`. These files are the
same for every site and contain no object token or Wi-Fi password. With
`mpremote`:

```sh
mpremote connect PORT fs cp agent/main.py :main.py
mpremote connect PORT fs cp agent/config.example.py :config.py
mpremote connect PORT fs cp agent/ca.pem :ca.pem
```

## Pair a board to an object

1. Add at least one Ergo Wi-Fi network to the object in the bot.
2. Open the object's card and choose **Підключити ESP32**. The bot gives a
   one-time code valid for 30 minutes.
3. Press and release **BOOT** on the board. Within ten minutes, connect a phone
   to its `ERGO-SETUP-xxxx` Wi-Fi and open `http://192.168.4.1`.
4. Enter the code and the SSID/password for an Ergo already configured on that
   object.
5. The board gets its object token and full Ergo list automatically, then
   starts reporting every 10 minutes.

The setup access point is open, starts only after pressing **BOOT**, and closes
after ten minutes or successful pairing. Use it only during installation. The
code is single-use; pairing a replacement board issues a new object token and
invalidates the previous one. Add or update Ergo networks later in the bot;
the board synchronizes them automatically when it can reach the monitor.
