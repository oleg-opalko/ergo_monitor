"""MicroPython agent for dynamically monitoring Ergo networks."""

import json
import network
import ntptime
import socket
import ssl
import time

import config


NETWORK_CACHE = "/networks.json"


def split_url(url):
    if not url.startswith("https://"):
        raise ValueError("MONITOR_URL must use HTTPS")
    value = url[8:]
    if "/" in value:
        authority, base_path = value.split("/", 1)
        base_path = "/" + base_path.rstrip("/")
    else:
        authority, base_path = value, ""
    if ":" in authority:
        host, port = authority.rsplit(":", 1)
        port = int(port)
    else:
        host, port = authority, 443
    return host, port, base_path


HOST, PORT, BASE_PATH = split_url(config.MONITOR_URL)
_clock_set = False


def https_request(method, path, body=None, authenticated=False):
    global _clock_set
    if not _clock_set:
        ntptime.settime()
        _clock_set = True

    address = socket.getaddrinfo(HOST, PORT, 0, socket.SOCK_STREAM)[0][-1]
    raw = socket.socket()
    raw.settimeout(12)
    raw.connect(address)

    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.verify_mode = ssl.CERT_REQUIRED
    tls.load_verify_locations(cafile=config.CA_FILE)
    conn = tls.wrap_socket(raw, server_hostname=HOST)

    data = b"" if body is None else body
    request_path = BASE_PATH + path
    host_header = HOST if PORT == 443 else "%s:%s" % (HOST, PORT)
    request = "%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n" % (
        method, request_path, host_header
    )
    if authenticated:
        request += "Authorization: Bearer %s\r\n" % config.SITE_TOKEN
    if body is not None:
        request += "Content-Type: application/json\r\nContent-Length: %d\r\n" % len(data)
    conn.write(request.encode())
    if body is not None:
        conn.write(data)

    response = b""
    while True:
        chunk = conn.read(512)
        if not chunk:
            break
        response += chunk
    conn.close()

    head, response_body = response.split(b"\r\n\r\n", 1)
    status = int(head.split(b" ", 2)[1])
    return status, response_body


def connect_wifi(wlan, item):
    wlan.active(True)
    try:
        wlan.disconnect()
    except Exception:
        pass
    time.sleep(1)
    wlan.connect(item["ssid"], item["password"])
    deadline = time.ticks_add(time.ticks_ms(), 20000)
    while time.ticks_diff(deadline, time.ticks_ms()) > 0:
        if wlan.isconnected():
            return True
        time.sleep(1)
    return wlan.isconnected()


def cached_networks():
    try:
        with open(NETWORK_CACHE, "r") as cache:
            return json.load(cache)
    except Exception:
        return []


def save_networks(networks):
    with open(NETWORK_CACHE, "w") as cache:
        json.dump(networks, cache)


def fetch_networks(wlan):
    cached = cached_networks()
    candidates = cached + [config.INITIAL_NETWORK]
    seen = set()
    for item in candidates:
        key = item["ssid"]
        if key in seen:
            continue
        seen.add(key)
        if not connect_wifi(wlan, item):
            continue
        try:
            status, body = https_request("GET", "/api/agent/config", authenticated=True)
            if status != 200:
                continue
            networks = json.loads(body).get("networks")
            if not isinstance(networks, list) or len(networks) > 5:
                continue
            save_networks(networks)
            print("Loaded", len(networks), "Ergo networks from monitor")
            return networks
        except Exception as exc:
            print("Could not update Ergo list:", type(exc).__name__)
    print("Using cached Ergo list")
    return cached_networks()


def check_network(wlan, item):
    result = {
        "id": item["id"],
        "label": item["label"],
        "model": item.get("model", ""),
        "wifi_status": "offline",
        "internet_status": "unknown",
        "latency_ms": None,
    }
    if not connect_wifi(wlan, item):
        print(item["label"], "Wi-Fi unavailable")
        return result

    result["wifi_status"] = "online"
    started = time.ticks_ms()
    try:
        status, body = https_request("GET", "/api/agent/health")
        if status == 200 and json.loads(body).get("ok") is True:
            result["internet_status"] = "online"
            result["latency_ms"] = time.ticks_diff(time.ticks_ms(), started)
        else:
            result["internet_status"] = "offline"
    except Exception as exc:
        result["internet_status"] = "offline"
        print(item["label"], "HTTPS probe failed:", type(exc).__name__)
    return result


def send_report(wlan, networks, results):
    payload = json.dumps({"routers": results}).encode()
    for item, state in zip(networks, results):
        if state["internet_status"] != "online" or not connect_wifi(wlan, item):
            continue
        try:
            status, _ = https_request(
                "POST", "/api/agent/report", payload, authenticated=True
            )
            if status == 200:
                print("Report sent through", item["label"])
                return True
        except Exception as exc:
            print("Report failed through", item["label"], type(exc).__name__)
    return False


def run_cycle():
    wlan = network.WLAN(network.STA_IF)
    networks = fetch_networks(wlan)
    if not networks:
        print("No Ergo networks configured; add them in the bot")
        return
    if len(networks) > 5 or len(set(item["id"] for item in networks)) != len(networks):
        raise ValueError("Monitor returned an invalid Ergo network list")
    results = [check_network(wlan, item) for item in networks]
    if not send_report(wlan, networks, results):
        print("No checked Ergo network could reach the monitor; report not sent")


while True:
    try:
        run_cycle()
    except Exception as exc:
        print("Agent cycle failed:", type(exc).__name__)
    time.sleep(config.INTERVAL_SECONDS)
