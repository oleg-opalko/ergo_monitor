# ESP32-C3 Ergo agent

Every ten minutes, the board connects to each configured Ergo Wi-Fi network in
sequence and checks whether it can reach the monitor over HTTPS. It sends the
per-network results through any network that passed the check. If no network
can reach the monitor, it retries after one minute. A network is online only
when both Wi-Fi connection and HTTPS access to the monitor succeed. Camera
status is checked separately through Imou.

## Server setup

Set these in the monitor's `.env`:

```env
AGENT_PUBLIC_URL=https://your-machine.your-tailnet.ts.net
AGENT_LISTEN_HOST=127.0.0.1
AGENT_LISTEN_PORT=8081
AGENT_INTERVAL_SECONDS=600
```

Tailscale Funnel must forward HTTPS traffic to the local agent API on port
8081. The board validates the monitor TLS certificate using `ca.pem`; install
the correct public CA certificate for the Funnel hostname before pairing, and
never disable validation.

## Flash the shared image

Install the stable MicroPython firmware for **ESP32_GENERIC_C3** from
[micropython.org](https://micropython.org/download/ESP32_GENERIC_C3/). Install
it once per board using Thonny or `esptool`. PlatformIO is not used for this
MicroPython agent.

Copy the shared `config.example.py` to the board as `config.py`, plus
`main.py` and the configured CA certificate as `/ca.pem`. These files are the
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
3. On a paired board, hold **BOOT** for five seconds and release it. If its old
   object was deleted, it opens setup automatically after the server rejects
   its saved token. For a new board, press and release **BOOT** when prompted.
   Connect a phone to `ERGO-SETUP-xxxx` and open `http://192.168.4.1`.
4. Enter the code and the SSID/password for an Ergo already configured on that
   object.
5. The board gets its object token and full Ergo list automatically, then
   checks each listed network every 10 minutes. Add another network to the
   object in the bot; the board receives it with its next successful report.

The setup access point is open and closes after ten minutes or successful
pairing. Use it only during installation. The code is single-use; pairing
issues a new object token and invalidates the previous one. Add or update
networks later in the bot; the board synchronizes them with its next successful report.
