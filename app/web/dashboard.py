import base64
import hmac
from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

from aiohttp import web

from app.config import get_settings
from app.monitors.status import get_device_status, get_point_status, get_status_history
from app.monitors.system_status import get_service_history, get_service_status
from app.registry import (
    get_agent_status,
    list_agent_networks,
    list_cameras,
    list_points,
)


KYIV_TZ = ZoneInfo("Europe/Kyiv")

STYLE = """
:root { color-scheme: light; --ink:#172033; --muted:#65718a; --line:#e3e8f0;
  --paper:#f4f7fb; --card:#fff; --blue:#2459d3; --green:#16834a;
  --red:#c63838; --amber:#986100; }
* { box-sizing:border-box; }
body { margin:0; background:var(--paper); color:var(--ink);
  font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
a { color:var(--blue); text-decoration:none; }
a:hover { text-decoration:underline; }
header { background:#172033; color:#fff; }
.top { max-width:1280px; margin:auto; padding:18px 24px;
  display:flex; align-items:center; justify-content:space-between; gap:16px; }
.brand { color:#fff; font-size:20px; font-weight:750; letter-spacing:.2px; }
.top-note { color:#c7d0e0; font-size:13px; }
main { max-width:1280px; margin:28px auto; padding:0 24px 40px; }
h1 { font-size:clamp(25px,3vw,34px); line-height:1.2; margin:0 0 8px; }
h2 { font-size:19px; margin:0 0 14px; }
.sub { color:var(--muted); margin:0 0 22px; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr)); gap:16px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:16px;
  padding:20px; box-shadow:0 3px 12px #17203308; min-width:0; }
.point-head { display:flex; align-items:flex-start; justify-content:space-between; gap:12px; }
.summary-status { text-align:right; }
.point-name { font-weight:750; font-size:19px; overflow-wrap:anywhere; }
.location { color:var(--muted); font-size:14px; margin-top:2px; }
.section { margin-top:17px; }
.row { display:flex; justify-content:space-between; align-items:flex-start;
  gap:14px; padding:9px 0; border-top:1px solid var(--line); }
.row:first-child { border-top:0; }
.row-label { min-width:0; overflow-wrap:anywhere; }
.row-meta { color:var(--muted); font-size:13px; text-align:right; flex-shrink:0; }
.badge { display:inline-flex; align-items:center; gap:6px; border-radius:999px;
  padding:4px 10px; font-size:12px; font-weight:750; white-space:nowrap; }
.online { color:#126a3d; background:#e5f6ec; }
.offline { color:#a52626; background:#ffebeb; }
.unknown { color:#596579; background:#edf0f5; }
.button { display:inline-block; margin-top:16px; padding:9px 14px; border-radius:10px;
  background:#eaf0ff; color:#1748bb; font-weight:700; }
.service { margin-bottom:18px; }
.detail-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr)); gap:16px; }
.timeline { margin-top:20px; }
.event { display:grid; grid-template-columns:110px minmax(0,1fr); gap:12px;
  padding:12px 0; border-top:1px solid var(--line); }
.event-time { color:var(--muted); font-size:13px; }
.details { color:var(--muted); font-size:13px; margin-top:3px; overflow-wrap:anywhere; }
.back { display:inline-block; margin-bottom:18px; }
.empty { color:var(--muted); }
@media (max-width:650px) {
  .top { padding:14px 16px; }
  .top-note { display:none; }
  main { margin:20px auto; padding:0 14px 28px; }
  .card { padding:16px; border-radius:14px; }
  .row { gap:8px; }
  .row-meta { font-size:12px; }
  .event { grid-template-columns:1fr; gap:2px; }
}
"""


def _layout(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="uk"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>{escape(title)} · ERGO Monitor</title>
<style>{STYLE}</style>
</head><body><header><div class="top">
<a class="brand" href="/">ERGO Monitor</a>
<span class="top-note">Стан оновлюється автоматично кожні 60 секунд</span>
</div></header><main>{body}</main></body></html>"""


def _badge(status: str, stale: bool = False, missing: bool = False) -> str:
    if missing:
        status, label = "unknown", "НЕМАЄ ДАНИХ"
    elif stale:
        status, label = "unknown", "НЕМАЄ СВІЖИХ ДАНИХ"
    else:
        label = {"online": "ONLINE", "offline": "OFFLINE", "unknown": "НЕВІДОМО"}.get(
            status, "НЕВІДОМО"
        )
        status = status if status in {"online", "offline"} else "unknown"
    icon = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}[status]
    return f'<span class="badge {status}">{icon} {label}</span>'


def _time(value: str | None) -> str:
    if not value:
        return "ще не перевіряли"
    stamp = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    local = stamp.astimezone(KYIV_TZ).strftime("%d.%m %H:%M")
    seconds = max(0, int((datetime.now(timezone.utc) - stamp).total_seconds()))
    if seconds < 60:
        age = "щойно"
    elif seconds < 3600:
        age = f"{seconds // 60} хв тому"
    elif seconds < 86400:
        age = f"{seconds // 3600} год тому"
    else:
        age = f"{seconds // 86400} дн тому"
    return f"{local} · {age}"


def _device_row(name: str, status: str, checked_at: str | None, stale: bool = False) -> str:
    return (
        f'<div class="row"><span class="row-label">{escape(name)}</span>'
        f'<span class="row-meta">{_badge(status, stale=stale, missing=checked_at is None)}'
        f'<br>{escape(_time(checked_at))}</span></div>'
    )


async def _point_card(point: dict) -> str:
    point_id = point["point_id"]
    cameras = await list_cameras(point_id)
    networks = await list_agent_networks(point_id)
    agent = await get_agent_status(point_id)
    camera_status = await get_point_status(point_id)
    parts = [
        f'<article class="card"><div class="point-head"><div>'
        f'<a class="point-name" href="/points/{point_id}">{escape(point["point_name"])}</a>'
        f'<div class="location">{escape(point.get("location") or "Місце не вказане")}</div>'
        f'</div><div class="summary-status"><div class="row-meta">Стан камер</div>'
        f'{_badge(camera_status)}</div></div>',
        '<div class="section"><h2>Камери</h2>',
    ]
    if cameras:
        for camera in cameras:
            event = await get_device_status(point_id, "camera", camera["id"])
            parts.append(
                _device_row(
                    camera["name"],
                    event["status"] if event else "unknown",
                    event["checked_at"] if event else None,
                    bool(event and event.get("stale")),
                )
            )
    else:
        parts.append('<p class="empty">Камери не прив’язані.</p>')

    parts.append('</div><div class="section"><h2>Мережі Ergo</h2>')
    if networks:
        for network in networks:
            event = await get_device_status(point_id, "router", network["id"])
            name = f"{network['label']} · {network['model']}"
            parts.append(
                _device_row(
                    name,
                    event["status"] if event else "unknown",
                    event["checked_at"] if event else None,
                    bool(event and event.get("stale")),
                )
            )
    else:
        parts.append('<p class="empty">Мережі не додані.</p>')

    parts.append('</div><div class="section"><h2>Агент ESP32</h2>')
    parts.append(
        f'<div class="row"><span class="row-label">Зв’язок із монітором</span>'
        f'<span class="row-meta">{_badge(agent["status"])}<br>'
        f'{escape(_time(agent["last_seen"]))}</span></div></div>'
        f'<a class="button" href="/points/{point_id}">Деталі та історія →</a></article>'
    )
    return "".join(parts)


async def dashboard_home(_: web.Request) -> web.Response:
    points = await list_points()
    service = await get_service_status("imou_api")
    if service:
        checked = datetime.strptime(
            service["checked_at"], "%Y-%m-%d %H:%M:%S"
        ).replace(tzinfo=timezone.utc)
        stale = datetime.now(timezone.utc) - checked > timedelta(
            seconds=get_settings().check_interval_seconds * 3
        )
        service_badge = _badge(service["status"], stale=stale)
        service_time = _time(service["checked_at"])
    else:
        service_badge = _badge("unknown", missing=True)
        service_time = "ще не перевіряли"

    point_cards = []
    for point in points:
        point_cards.append(await _point_card(point))
    cards = "".join(point_cards)
    if not cards:
        cards = '<article class="card empty">Об’єктів поки немає.</article>'
    body = (
        '<h1>Об’єкти</h1><p class="sub">Огляд камер, Ergo-мереж і ESP32</p>'
        f'<section class="card service"><div class="point-head">'
        f'<strong>Доступність Imou API</strong><span>{service_badge}</span></div>'
        f'<div class="location">Остання перевірка: {escape(service_time)}</div></section>'
        f'<section class="cards">{cards}</section>'
    )
    return web.Response(text=_layout("Об’єкти", body), content_type="text/html")


async def point_detail(request: web.Request) -> web.Response:
    try:
        point_id = int(request.match_info["point_id"])
    except ValueError:
        raise web.HTTPNotFound()

    point = next(
        (item for item in await list_points() if item["point_id"] == point_id),
        None,
    )
    if not point:
        raise web.HTTPNotFound()

    cameras = {str(camera["id"]): camera for camera in await list_cameras(point_id)}
    networks = {network["id"]: network for network in await list_agent_networks(point_id)}
    events = await get_status_history(point_id)
    timeline = []
    previous_status = {}
    for event in events:
        key = (event["device_type"], event["device_ref"])
        if previous_status.get(key) == event["status"]:
            continue
        previous_status[key] = event["status"]
        if event["device_type"] == "camera":
            device = cameras.get(str(event["device_ref"]))
            name = f"Камера · {device['name']}" if device else "Камера"
        elif event["device_ref"] == "esp32:agent":
            name = "Агент ESP32"
        else:
            network = networks.get(event["device_ref"])
            name = f"Мережа · {network['label']}" if network else "Мережа Ergo"
        timeline.append((event["checked_at"], name, event["status"], event.get("details")))

    for event in await get_service_history("imou_api"):
        timeline.append((event["checked_at"], "Imou API", event["status"], event.get("details")))
    timeline.sort(key=lambda event: event[0], reverse=True)

    rows = []
    for checked_at, name, status, event_details in timeline:
        icon = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}.get(
            status, "⚪"
        )
        details = (
            f'<div class="details">{escape(event_details)}</div>'
            if event_details
            else ""
        )
        rows.append(
            f'<div class="event"><span class="event-time">{escape(_time(checked_at))}</span>'
            f'<div>{icon} <strong>{escape(name)}</strong> · {escape(status.upper())}'
            f'{details}</div></div>'
        )

    history_rows = "".join(rows)
    if not history_rows:
        history_rows = '<p class="empty">Подій поки немає.</p>'
    point_card = await _point_card(point)
    body = (
        '<a class="back" href="/">← Усі об’єкти</a>'
        f'<h1>{escape(point["point_name"])}</h1>'
        f'<p class="sub">{escape(point.get("location") or "Місце не вказане")}</p>'
        f'<section class="detail-grid">{point_card}</section>'
        '<section class="card timeline"><h2>Історія за 72 години</h2>'
        f'{history_rows}</section>'
    )
    return web.Response(text=_layout(point["point_name"], body), content_type="text/html")


@web.middleware
async def dashboard_auth_middleware(request: web.Request, handler):
    if request.path.startswith("/api/agent/"):
        return await handler(request)

    settings = get_settings()
    password = settings.web_password.get_secret_value()
    if not settings.web_username or not password:
        return web.Response(
            status=503,
            text="Web dashboard is disabled. Configure WEB_USERNAME and WEB_PASSWORD.",
        )

    header = request.headers.get("Authorization", "")
    try:
        scheme, encoded = header.split(" ", 1)
        credentials = base64.b64decode(encoded, validate=True).decode("utf-8")
        username, supplied_password = credentials.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        username = supplied_password = ""
        scheme = ""

    if (
        scheme.lower() != "basic"
        or not hmac.compare_digest(username.encode(), settings.web_username.encode())
        or not hmac.compare_digest(supplied_password.encode(), password.encode())
    ):
        return web.Response(
            status=401,
            headers={"WWW-Authenticate": 'Basic realm="ERGO Monitor"'},
            text="Authentication required",
        )

    response = await handler(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def register_dashboard_routes(app: web.Application) -> None:
    app.router.add_get("/", dashboard_home)
    app.router.add_get("/points/{point_id}", point_detail)
