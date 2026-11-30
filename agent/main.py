"""MicroPython agent for Ergo routers, with first-boot phone provisioning."""

import json
import gc
import machine
import network
import ntptime
import os
import socket
import ssl
import time

import config


NETWORK_CACHE = "/networks.json"
DEVICE_FILE = "/device.json"
DEVICE_ID = machine.unique_id().hex()
RETRY_SECONDS = 60
authority, separator, base_path = config.MONITOR_URL[8:].partition("/")
BASE_PATH = "/" + base_path.rstrip("/") if separator else ""
PORT = 443
HOST = authority
if ":" in HOST:
    HOST, port = HOST.rsplit(":", 1)
    PORT = int(port)
DEVICE = None
_clock_set = False


def load_device():
    try:
        with open(DEVICE_FILE, "r") as saved:
            value = json.load(saved)
            if isinstance(value.get("token"), str):
                return value
    except Exception:
        pass
    return None


def save_device(token):
    with open(DEVICE_FILE, "w") as saved:
        json.dump({"token": token, "device_id": DEVICE_ID}, saved)


def https_request(method, path, body=None, authenticated=False):
    global _clock_set
    if not _clock_set:
        try:
            ntptime.settime()
            _clock_set = True
        except Exception as exc:
            print("NTP sync failed:", type(exc).__name__)

    print("Resolving monitor IPv4")
    address = socket.getaddrinfo(HOST, PORT, socket.AF_INET, socket.SOCK_STREAM)[0][-1]
    print("Monitor address:", address)
    raw = socket.socket()
    raw.settimeout(20)
    conn = None
    try:
        print("Connecting to monitor")
        raw.connect(address)
        gc.collect()
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.verify_mode = ssl.CERT_REQUIRED
        tls.load_verify_locations(cafile=config.CA_FILE)
        print("Starting TLS handshake")
        conn = tls.wrap_socket(raw, server_hostname=HOST)
        print("TLS handshake complete")

        data = b"" if body is None else body
        request_path = BASE_PATH + path
        host_header = HOST if PORT == 443 else "%s:%s" % (HOST, PORT)
        request = "%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n" % (
            method, request_path, host_header
        )
        token = DEVICE.get("token") if DEVICE else None
        if authenticated and token:
            request += "Authorization: Bearer %s\r\n" % token
        if body is not None:
            request += "Content-Type: application/json\r\nContent-Length: %d\r\n" % len(data)
        request += "\r\n"
        conn.write(request.encode())
        if body is not None:
            conn.write(data)

        response = b""
        while True:
            chunk = conn.read(512)
            if not chunk:
                break
            response += chunk
        head, response_body = response.split(b"\r\n\r\n", 1)
        status = int(head.split(b" ", 2)[1])
        return status, response_body
    finally:
        try:
            (conn or raw).close()
        except OSError:
            pass


def connect_wifi(wlan, ssid, password):
    wlan.active(True)
    try:
        wlan.disconnect()
    except Exception:
        pass
    wlan.connect(ssid, password)
    deadline = time.ticks_add(time.ticks_ms(), 25000)
    while time.ticks_diff(deadline, time.ticks_ms()) > 0:
        if wlan.isconnected():
            return True
        time.sleep(1)
    return wlan.isconnected()


def http_response(client, status, body):
    payload = body.encode()
    client.send(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\n"
                 "Content-Length: %d\r\nConnection: close\r\n\r\n" %
                 (status, len(payload))).encode())
    client.send(payload)


def read_http_request(client):
    request = b""
    while b"\r\n\r\n" not in request and len(request) < 4096:
        part = client.recv(512)
        if not part:
            return None, b""
        request += part
    if b"\r\n\r\n" not in request:
        return None, b""
    head, body = request.split(b"\r\n\r\n", 1)
    length = 0
    for line in head.split(b"\r\n")[1:]:
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
    if length > 2048:
        return None, b""
    while len(body) < length:
        part = client.recv(512)
        if not part:
            break
        body += part
    first = head.split(b"\r\n", 1)[0].decode()
    return first, body[:length]


def decode_form_value(value):
    raw = bytearray()
    index = 0
    while index < len(value):
        if value[index] == "+":
            raw.append(32)
        elif value[index] == "%" and index + 2 < len(value):
            raw.append(int(value[index + 1:index + 3], 16))
            index += 2
        else:
            raw.extend(value[index].encode())
        index += 1
    return raw.decode()


def parse_form(body):
    fields = {}
    for item in body.decode().split("&"):
        if "=" in item:
            key, value = item.split("=", 1)
            fields[decode_form_value(key)] = decode_form_value(value)
    return fields


def setup_page(message=""):
    notice = "<p>" + message + "</p>" if message else ""
    return ("<!doctype html><html><meta name='viewport' content='width=device-width'>"
            "<title>ERGO setup</title><body><h2>Налаштування ERGO ESP32</h2>"
            + notice + "<form method='post' action='/setup'>"
            "<label>Код із Telegram:<br><input name='code' required minlength='8'></label><br><br>"
            "<label>SSID Ergo Wi-Fi:<br><input name='ssid' required maxlength='32'></label><br><br>"
            "<label>Пароль Ergo Wi-Fi:<br><input name='password' type='password' maxlength='63'></label><br><br>"
            "<button>Підключити плату</button></form></body></html>")


def provision(wlan):
    ap = network.WLAN(network.AP_IF)
    ap.active(True)
    ap.config(essid="ERGO-SETUP-" + DEVICE_ID[-4:], authmode=network.AUTH_OPEN)
    print("Connect phone to ERGO-SETUP-" + DEVICE_ID[-4:])
    print("Open http://192.168.4.1")

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", 80))
    server.listen(1)
    server.settimeout(1)
    deadline = time.ticks_add(time.ticks_ms(), 600000)
    while time.ticks_diff(deadline, time.ticks_ms()) > 0:
        try:
            client, _ = server.accept()
        except Exception:
            continue
        client.settimeout(3)
        try:
            line, body = read_http_request(client)
            if not line or not line.startswith("POST /setup "):
                http_response(client, "200 OK", setup_page())
                continue
            fields = parse_form(body)
            code = fields.get("code", "").strip()
            ssid = fields.get("ssid", "").strip()
            password = fields.get("password", "")
            if not code or not ssid or len(ssid.encode()) > 32 or len(password.encode()) > 63:
                http_response(client, "400 Bad Request", setup_page("Перевірте введені значення."))
                continue
            print("Connecting to initial Ergo Wi-Fi")
            if not connect_wifi(wlan, ssid, password):
                print("Wi-Fi connection failed; retry setup")
                http_response(client, "400 Bad Request", setup_page("Не вдалося підключитися до Wi-Fi. Перевірте SSID і пароль."))
                continue
            print("Initial Ergo Wi-Fi connected:", wlan.ifconfig())
            payload = json.dumps({"code": code, "device_id": DEVICE_ID}).encode()
            status, response = https_request("POST", "/api/agent/enroll", payload)
            if status != 200:
                print("Pairing rejected:", status)
                http_response(client, "401 Unauthorized", setup_page("Код неправильний або протермінований. Створіть новий код у боті."))
                continue
            result = json.loads(response)
            save_device(result["token"])
            with open(NETWORK_CACHE, "w") as cache:
                json.dump(result["networks"], cache)
            global DEVICE
            DEVICE = {"token": result["token"], "device_id": DEVICE_ID}
            http_response(client, "200 OK", setup_page("✅ Плату прив’язано. Можна закрити цю сторінку."))
            ap.active(False)
            server.close()
            print("ESP32 paired and configured")
            return True
        except Exception as exc:
            print("Setup request failed:", type(exc).__name__, repr(exc))
            if client:
                try:
                    http_response(client, "503 Service Unavailable", setup_page(
                        "Не вдалося зв’язатися з монітором. Перевірте інтернет і повторіть спробу."
                    ))
                except Exception:
                    pass
        finally:
            if client:
                client.close()
    server.close()
    ap.active(False)
    print("Setup window expired; hold BOOT to start it again")
    return False


def cached_networks():
    try:
        with open(NETWORK_CACHE, "r") as cache:
            return json.load(cache)
    except Exception:
        return []


def save_networks(networks):
    with open(NETWORK_CACHE, "w") as cache:
        json.dump(networks, cache)


def check_network(wlan, item):
    result = {"id": item["id"], "status": "offline", "latency_ms": None}
    if not connect_wifi(wlan, item["ssid"], item["password"]):
        print(item["label"], "Wi-Fi unavailable")
        return result

    started = time.ticks_ms()
    try:
        status, body = https_request("GET", "/api/agent/health")
        if status == 200 and json.loads(body).get("ok") is True:
            result["status"] = "online"
            result["latency_ms"] = time.ticks_diff(time.ticks_ms(), started)
            print(item["label"], "online")
        else:
            print(item["label"], "monitor HTTP status:", status)
    except Exception as exc:
        print(item["label"], "monitor check failed:", repr(exc))
    return result


def send_report(wlan, networks, results):
    payload = json.dumps({"heartbeat": True, "routers": results}).encode()
    for item, result in zip(networks, results):
        if result["status"] != "online" or not connect_wifi(
                wlan, item["ssid"], item["password"]):
            continue
        try:
            status, body = https_request(
                "POST", "/api/agent/report", payload, authenticated=True
            )
            if status == 401:
                return "unauthorized"
            if status != 200:
                print("Heartbeat HTTP status:", status)
                continue
            updated = json.loads(body).get("networks")
            if isinstance(updated, list) and len(updated) <= 5:
                save_networks(updated)
            print("Network statuses reported")
            return True
        except Exception as exc:
            print("Heartbeat failed:", repr(exc))
    return False


def run_cycle():
    wlan = network.WLAN(network.STA_IF)
    networks = cached_networks()
    if not networks:
        print("No Ergo networks configured; add them in the bot")
        return
    if len(networks) > 5 or len(set(item["id"] for item in networks)) != len(networks):
        raise ValueError("Monitor returned an invalid Ergo network list")
    results = [check_network(wlan, item) for item in networks]
    result = send_report(wlan, networks, results)
    if result == "unauthorized":
        return result
    if not result:
        print("No checked network could report to the monitor")
    return result


def rebind_requested():
    button = machine.Pin(9, machine.Pin.IN, machine.Pin.PULL_UP)
    if button.value():
        return False
    started = time.ticks_ms()
    while not button.value():
        if time.ticks_diff(time.ticks_ms(), started) >= 5000:
            while not button.value():
                time.sleep(0.1)
            print("Re-pair requested")
            return True
        time.sleep(0.1)
    return False


def provision_again(wlan):
    global DEVICE
    try:
        os.remove(DEVICE_FILE)
    except OSError:
        pass
    DEVICE = None
    provision(wlan)
    DEVICE = load_device()


DEVICE = load_device()
while DEVICE is None:
    print("Hold BOOT to open the temporary setup Wi-Fi")
    button = machine.Pin(9, machine.Pin.IN, machine.Pin.PULL_UP)
    while button.value():
        time.sleep(0.25)
    while not button.value():
        time.sleep(0.05)
    provision(network.WLAN(network.STA_IF))
    DEVICE = load_device()

while True:
    try:
        if rebind_requested():
            provision_again(network.WLAN(network.STA_IF))
            continue
        result = run_cycle()
        if result == "unauthorized":
            print("Server rejected the saved token; opening setup")
            provision_again(network.WLAN(network.STA_IF))
            continue
    except Exception as exc:
        print("Agent cycle failed:", type(exc).__name__)
        result = False
    delay = config.INTERVAL_SECONDS if result is True else RETRY_SECONDS
    for _ in range(delay):
        if rebind_requested():
            provision_again(network.WLAN(network.STA_IF))
            break
        time.sleep(1)
