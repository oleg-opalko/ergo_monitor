import re

from aiohttp import web

from app.config import get_settings
from app.registry import (
    enroll_agent_device,
    get_agent_network_config,
    record_agent_heartbeat,
    record_agent_network_statuses,
)
from app.monitors.notifications import notify_admins
from app.web import dashboard_auth_middleware, register_dashboard_routes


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
        if not isinstance(payload, dict):
            raise ValueError("invalid payload")
        routers = payload.get("routers", [])
        if payload.get("heartbeat") is not True and "routers" not in payload:
            raise ValueError("missing heartbeat")
        if not isinstance(routers, list) or len(routers) > 5:
            raise ValueError("routers must contain at most 5 checks")
        for item in routers:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("id"), str)
                or item.get("status") not in {"online", "offline"}
                or (
                    item.get("latency_ms") is not None
                    and (
                        not isinstance(item["latency_ms"], int)
                        or item["latency_ms"] < 0
                    )
                )
            ):
                raise ValueError("invalid network status")
    except (ValueError, TypeError):
        return web.json_response({"error": "invalid payload"}, status=400)

    agent = await record_agent_heartbeat(token)
    if agent is None:
        return web.json_response({"error": "unauthorized"}, status=401)
    if agent["recovered"]:
        await notify_admins(
            request.app.get("bot"),
            f"🟢 Агент ESP32 на об’єкті «{agent['point_name']}» знову на зв’язку.",
        )
    transitions = await record_agent_network_statuses(token, routers)
    for transition in transitions:
        await notify_admins(
            request.app.get("bot"),
            f"{'🟢' if transition['status'] == 'online' else '🔴'} Мережа "
            f"«{transition['network_label']}» на об’єкті "
            f"«{transition['point_name']}»: "
            f"{transition['previous_status'].upper()} → {transition['status'].upper()}.",
        )
    networks = await get_agent_network_config(token)
    return web.json_response({"ok": True, "networks": networks})


def create_agent_app(bot=None) -> web.Application:
    app = web.Application(
        client_max_size=4096,
        middlewares=[dashboard_auth_middleware],
    )
    app["bot"] = bot
    app.router.add_get("/api/agent/health", health)
    app.router.add_get("/api/agent/config", agent_config)
    app.router.add_post("/api/agent/enroll", enroll)
    app.router.add_post("/api/agent/report", report)
    register_dashboard_routes(app)
    return app


async def start_agent_server(bot=None) -> web.AppRunner:
    settings = get_settings()
    runner = web.AppRunner(create_agent_app(bot), access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, settings.agent_listen_host, settings.agent_listen_port)
    await site.start()
    return runner
