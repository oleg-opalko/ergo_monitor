import math
import re

from aiohttp import web

from app.config import get_settings
from app.registry import (
    enroll_agent_device,
    get_agent_network_config,
    record_agent_report,
)


ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
STATUSES = {"online", "offline", "unknown"}


async def health(_: web.Request) -> web.Response:
    return web.json_response({"ok": True})


async def agent_config(request: web.Request) -> web.Response:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    networks = await get_agent_network_config(token) if token else None
    if networks is None:
        return web.json_response({"error": "unauthorized"}, status=401)
    return web.json_response({"networks": networks})


async def enroll(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
    except (ValueError, TypeError):
        return web.json_response({"error": "invalid payload"}, status=400)
    code = payload.get("code") if isinstance(payload, dict) else None
    device_id = payload.get("device_id") if isinstance(payload, dict) else None
    if (not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,32}", code)
            or not isinstance(device_id, str)
            or not re.fullmatch(r"[A-Fa-f0-9]{2,32}", device_id)):
        return web.json_response({"error": "invalid payload"}, status=400)
    result = await enroll_agent_device(code, device_id)
    if result is None:
        return web.json_response({"error": "invalid or expired code"}, status=401)
    return web.json_response({"token": result["token"], "networks": result["networks"]})


async def report(request: web.Request) -> web.Response:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token:
        return web.json_response({"error": "unauthorized"}, status=401)
    try:
        payload = await request.json()
        routers = payload.get("routers") if isinstance(payload, dict) else None
        if not isinstance(routers, list) or not 1 <= len(routers) <= 5:
            raise ValueError("routers must contain 1 to 5 checks")
        seen_ids = set()
        for router in routers:
            if not isinstance(router, dict):
                raise ValueError("invalid router check")
            router_id = router.get("id")
            if not isinstance(router_id, str) or not ID_PATTERN.fullmatch(router_id):
                raise ValueError("invalid router id")
            if router_id in seen_ids:
                raise ValueError("duplicate router id")
            seen_ids.add(router_id)
            if not isinstance(router.get("label"), str) or not router["label"].strip():
                raise ValueError("invalid router label")
            if router.get("wifi_status") not in {"online", "offline"}:
                raise ValueError("invalid wifi status")
            if router.get("internet_status") not in STATUSES:
                raise ValueError("invalid internet status")
            latency = router.get("latency_ms")
            if latency is not None and (
                isinstance(latency, bool)
                or not isinstance(latency, (int, float))
                or not math.isfinite(latency)
                or latency < 0
            ):
                raise ValueError("invalid latency")
    except (ValueError, TypeError):
        return web.json_response({"error": "invalid payload"}, status=400)

    if not await record_agent_report(token, routers):
        return web.json_response({"error": "unauthorized"}, status=401)
    return web.json_response({"ok": True})


def create_agent_app() -> web.Application:
    app = web.Application(client_max_size=4096)
    app.router.add_get("/api/agent/health", health)
    app.router.add_get("/api/agent/config", agent_config)
    app.router.add_post("/api/agent/enroll", enroll)
    app.router.add_post("/api/agent/report", report)
    return app


async def start_agent_server() -> web.AppRunner:
    settings = get_settings()
    runner = web.AppRunner(create_agent_app(), access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, settings.agent_listen_host, settings.agent_listen_port)
    await site.start()
    return runner
