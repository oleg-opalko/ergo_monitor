
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, CallbackQuery

from app.config import get_settings
from app.registry import (
    list_points,
    list_cameras,
    create_point,
    delete_point,
    add_camera,
    set_router_model,
    get_or_create_agent_token,
    create_agent_pairing_code,
    get_agent_status,
    add_agent_network,
    list_agent_networks,
    delete_agent_network,
)
from app.monitors.status import (
    get_point_status,
    get_status_history,
)
from app.monitors.scheduler import run_monitoring_cycle
from app.monitors.imou import ImouClient
from app.monitors.imou_api import ImouApiClient

from aiogram import F
from aiogram.fsm.context import FSMContext

from app.bot.states import AddPointStates, ImouAuthStates, AddAgentNetworkStates
from app.monitors.imou_auth import (
    ImouCredentialsMissing,
    authorize_and_save,
    get_valid_credentials,
)

from app.bot.keyboards import (
    main_menu_keyboard,
    points_keyboard,
    point_devices_keyboard,
    cameras_keyboard,
    camera_detail_keyboard,
    point_history_keyboard,
    assign_imou_keyboard,
    confirm_delete_point_keyboard,
    agent_networks_keyboard,
)
from app.monitors.status import get_device_status
from app.monitors.system_status import get_service_history, get_service_status
from html import escape


router = Router()
logger = logging.getLogger(__name__)
KYIV_TZ = ZoneInfo("Europe/Kyiv")


def format_agent_last_seen(value: str) -> str:
    timestamp = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    return timestamp.replace(tzinfo=timezone.utc).astimezone(KYIV_TZ).strftime("%d.%m %H:%M")


def format_age(value: str) -> str:
    timestamp = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    seconds = max(0, int((datetime.now(timezone.utc) - timestamp).total_seconds()))
    if seconds < 60:
        return "щойно"
    if seconds < 3600:
        return f"{seconds // 60} хв тому"
    if seconds < 86400:
        return f"{seconds // 3600} год тому"
    return f"{seconds // 86400} дн тому"


def device_status_label(event: dict | None) -> str:
    if not event:
        return "НЕМАЄ ДАНИХ"
    if event.get("stale"):
        return "НЕМАЄ СВІЖИХ ДАНИХ"
    return event["status"].upper()


async def build_imou_history_lines() -> list[str]:
    current = await get_service_status("imou_api")
    events = await get_service_history("imou_api")
    lines = ["🛰️ <b>Imou API</b>"]
    if not current:
        return lines + ["⚪ Ще не перевірявся."]

    checked_at = datetime.strptime(
        current["checked_at"], "%Y-%m-%d %H:%M:%S"
    ).replace(tzinfo=timezone.utc)
    fresh = datetime.now(timezone.utc) - checked_at <= timedelta(
        seconds=get_settings().check_interval_seconds * 3
    )
    status = current["status"] if fresh else "unknown"
    label = (
        status.upper()
        if fresh
        else "НЕМАЄ СВІЖИХ ДАНИХ"
    )
    icon = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}[status]
    lines.append(
        f"{icon} Стан: <b>{label}</b> · перевірено "
        f"{format_agent_last_seen(current['checked_at'])} · {format_age(current['checked_at'])}"
    )
    if fresh and current["details"]:
        lines.append(f"  {escape(current['details'])}")

    if events:
        lines.append("Зміни за 72 години:")
        for event in events:
            event_icon = "🟢" if event["status"] == "online" else "🔴"
            lines.append(
                f"{event_icon} {event['status'].upper()} · "
                f"{format_agent_last_seen(event['checked_at'])} · {format_age(event['checked_at'])}"
            )
            if event.get("details"):
                lines.append(f"  {escape(event['details'])}")
    return lines


async def build_point_history_lines(point: dict) -> list[str]:
    point_id = point["point_id"]
    camera_list = await list_cameras(point_id)
    cameras = {str(camera["id"]): camera["name"] for camera in camera_list}
    networks = await list_agent_networks(point_id)
    network_names = {network["id"]: network for network in networks}
    history = await get_status_history(point_id)
    icons = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}
    lines = [
        f"📍 <b>{escape(point['point_name'])}</b>",
        "📷 <b>Камери</b>",
    ]

    if camera_list:
        for camera in camera_list:
            event = await get_device_status(point_id, "camera", camera["id"])
            status = event["status"] if event else "unknown"
            line = f"{icons.get(status, '⚪')} {escape(camera['name'])}: <b>{device_status_label(event)}</b>"
            if event:
                line += f" · {format_agent_last_seen(event['checked_at'])} · {format_age(event['checked_at'])}"
                if event.get("details"):
                    line += f" — {escape(event['details'])}"
            lines.append(line)
    else:
        lines.append("Камери не прив’язані.")

    lines.extend(["", "📶 <b>Мережі Ergo</b>"])
    if networks:
        for network in networks:
            event = await get_device_status(point_id, "router", network["id"])
            status = event["status"] if event else "unknown"
            line = (
                f"{icons.get(status, '⚪')} {escape(network['label'])} "
                f"({escape(network['model'])}): <b>{device_status_label(event)}</b>"
            )
            if event:
                line += f" · {format_agent_last_seen(event['checked_at'])} · {format_age(event['checked_at'])}"
                if event.get("details"):
                    line += f" — {escape(event['details'])}"
            lines.append(line)
    else:
        lines.append("Мережі для перевірки не додані.")

    agent = await get_agent_status(point_id)
    line = f"\n🔌 <b>Агент ESP32</b>\n{icons.get(agent['status'], '⚪')} Статус: <b>{agent['status'].upper()}</b>"
    if agent["last_seen"]:
        line += f" · звіт {format_agent_last_seen(agent['last_seen'])} · {format_age(agent['last_seen'])}"
    lines.extend([line, "", "🕘 <b>Зміни статусу за 72 години</b>"])

    if not history:
        lines.append("Змін статусу ще немає.")
    else:
        previous_status = {}
        for event in history:
            device_key = (event["device_type"], event["device_ref"])
            if previous_status.get(device_key) == event["status"]:
                continue
            previous_status[device_key] = event["status"]
            if event["device_type"] == "camera":
                device = f"Камера {cameras.get(str(event['device_ref']), '#' + str(event['device_ref']))}"
            elif event["device_ref"] == "esp32:agent":
                device = "Агент ESP32"
            else:
                network = network_names.get(event["device_ref"])
                device = (
                    f"Мережа {network['label']} ({network['model']})"
                    if network
                    else "Мережа Ergo"
                )
            entry = (
                f"{icons.get(event['status'], '⚪')} <b>{device}</b> — "
                f"{event['status'].upper()} · {format_agent_last_seen(event['checked_at'])} · {format_age(event['checked_at'])}"
            )
            if event.get("details"):
                entry += f"\n  {escape(event['details'])}"
            lines.append(entry)
    return lines


async def render_point_history(message: Message, point: dict, edit: bool = False) -> None:
    lines = [
        "📜 <b>Історія об’єкта</b>",
        "Поточні статуси та зміни за 72 години · час за Києвом:",
        "",
    ]
    lines.extend(await build_imou_history_lines())
    lines.append("")
    lines.extend(await build_point_history_lines(point))
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in lines:
        if current and size + len(line) + 1 > 3800:
            chunks.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join(current))

    if edit:
        try:
            await message.edit_text(
                chunks[0],
                reply_markup=point_history_keyboard(point["point_id"]),
                parse_mode="HTML",
            )
        except TelegramBadRequest as exc:
            if "message is not modified" not in str(exc):
                raise
    else:
        await message.answer(chunks[0], parse_mode="HTML")
    for chunk in chunks[1:]:
        await message.answer(chunk, parse_mode="HTML")


def is_admin(message: Message) -> bool:
    settings = get_settings()

    return (
        message.from_user is not None
        and message.from_user.id in settings.admin_ids
    )


async def deny_access(message: Message) -> bool:
    if not is_admin(message):
        await message.answer("⛔ У вас немає доступу до цієї команди.")
        return True

    return False


@router.message(Command("start"))
async def start_handler(message: Message, state: FSMContext):
    if await deny_access(message):
        return

    await state.clear()
    try:
        await get_valid_credentials()
    except ImouCredentialsMissing:
        if message.chat.type != "private":
            await message.answer(
                "Для безпечного введення App Secret запустіть бота в приватному чаті."
            )
            return
        await state.set_state(ImouAuthStates.app_id)
        await message.answer(
            "Щоб під’єднати Imou Life, надішліть App ID з Imou Open Platform."
        )
        return
    except Exception as exc:
        logger.warning("Imou token refresh failed: %s", type(exc).__name__)
        await message.answer(
            "Не вдалося оновити токен Imou. Перевірте інтернет-з’єднання та "
            "налаштування Imou, потім повторіть /start."
        )
        return

    await message.answer(
        "🖥 <b>ERGO MONITORING</b>\n\n"
        "Вітаю в системі моніторингу!\n\n"
        "Оберіть потрібну дію в меню нижче.",
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )


@router.message(ImouAuthStates.app_id)
async def imou_app_id_handler(message: Message, state: FSMContext):
    app_id = (message.text or "").strip()
    if not app_id or len(app_id) > 200:
        await message.answer("Надішліть коректний App ID.")
        return
    await state.update_data(app_id=app_id)
    await state.set_state(ImouAuthStates.app_secret)
    await message.answer(
        "Тепер надішліть App Secret. Повідомлення буде видалене після отримання."
    )


@router.message(ImouAuthStates.app_secret)
async def imou_app_secret_handler(message: Message, state: FSMContext):
    app_secret = (message.text or "").strip()
    try:
        await message.delete()
    except Exception:
        logger.info("Could not delete the submitted Imou secret message")
    if not app_secret or len(app_secret) > 500:
        await state.clear()
        await message.answer("Некоректний App Secret. Запустіть /start і спробуйте знову.")
        return

    data = await state.get_data()
    await state.clear()
    try:
        expires_in = await authorize_and_save(data["app_id"], app_secret)
    except Exception as exc:
        logger.warning("Imou authorization failed: %s", type(exc).__name__)
        await message.answer(
            "Не вдалося авторизуватися в Imou Life. Перевірте App ID, App Secret "
            "і центр обробки даних, потім повторіть /start."
        )
        return

    await message.answer(
        "✅ Imou Life під’єднано. Токен збережено й буде оновлюватися автоматично "
        f"(діє приблизно {max(1, expires_in // 3600)} год.).",
        reply_markup=main_menu_keyboard(),
    )


async def build_point_status_report(points: list[dict]) -> list[str]:
    icon_for = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}.get
    lines: list[str] = []
    for point in points:
        point_id = point["point_id"]
        status = await get_point_status(point_id)
        lines.append(
            f"📍 <b>{escape(point['point_name'])}</b> — "
            f"зв’язок через Imou: {icon_for(status, '⚪')} <b>{status.upper()}</b>"
        )
        cameras = await list_cameras(point_id)
        if not cameras:
            lines.append("  Камери не прив’язані.")
        else:
            for camera in cameras:
                event = await get_device_status(point_id, "camera", camera["id"])
                camera_status = event["status"] if event else "unknown"
                lines.append(
                    f"  • {escape(camera['name'])}: "
                    f"{icon_for(camera_status, '⚪')} <b>{device_status_label(event)}</b>"
                    + (f" — {escape(event['details'])}" if event and event.get("details") and not event.get("stale") else "")
                )
        agent = await get_agent_status(point_id)
        agent_line = (
            f"  🔌 Свисток ESP32: {icon_for(agent['status'], '⚪')} "
            f"<b>{agent['status'].upper()}</b>"
        )
        if agent["last_seen"]:
            agent_line += f" · звіт {format_agent_last_seen(agent['last_seen'])} за Києвом"
        lines.append(agent_line)
        for network in await list_agent_networks(point_id):
            event = await get_device_status(point_id, "router", network["id"])
            network_status = event["status"] if event else "unknown"
            lines.append(
                f"  • Мережа {escape(network['label'])}: "
                f"{icon_for(network_status, '⚪')} <b>{device_status_label(event)}</b>"
                + (f" · {format_age(event['checked_at'])}" if event else "")
            )
    return lines


@router.message(Command("status"))
@router.message(F.text == "📊 Стан системи")
async def status_handler(message: Message, imou_client: ImouClient, bot: Bot):
    if await deny_access(message):
        return

    points = await list_points()
    if not points:
        await message.answer("📭 Поки немає зареєстрованих об’єктів.")
        return

    await message.answer("🔄 Оновлюю статус камер через Imou...")
    try:
        await run_monitoring_cycle(imou_client, bot=bot)
    except Exception:
        logger.exception("System status check failed")
        await message.answer("❌ Не вдалося перевірити камери через Imou.")
        return

    online = 0
    offline = 0
    unknown = 0

    for point in points:
        status = await get_point_status(point["point_id"])

        if status == "online":
            online += 1
        elif status == "offline":
            offline += 1
        else:
            unknown += 1

    lines = [
        "📊 <b>Стан системи після перевірки Imou</b>",
        f"Об’єктів: {len(points)} | 🟢 {online} | 🔴 {offline} | ⚪ {unknown}",
        f"Інтервал автоматичної перевірки: {get_settings().check_interval_seconds // 60} хвилин",
        "",
    ]
    lines.extend(await build_point_status_report(points))
    text = "\n".join(lines)
    for start in range(0, len(text), 4000):
        await message.answer(text[start:start + 4000], parse_mode="HTML")


@router.message(Command("devices"))
@router.message(F.text == "📡 Пристрої")
async def devices_handler(message: Message):
    if await deny_access(message):
        return

    points = await list_points()

    if not points:
        await message.answer("📭 Пристроїв поки немає.")
        return

    lines = ["📡 <b>Реєстр пристроїв</b>\n"]

    for point in points:
        status = await get_point_status(point["point_id"])

        status_icon = {
            "online": "🟢",
            "offline": "🔴",
            "unknown": "⚪",
        }.get(status, "⚪")

        lines.append(
            f"\n📍 <b>{point['point_name']}</b>\n"
            f"ID точки: {point['point_id']}\n"
            f"Місце: {point['location'] or 'Не вказано'}\n"
            f"Стан: {status_icon} {status.upper()}"
        )

        if point["router_id"]:
            lines.append(
                f"📶 Роутер: {point['router_name']}"
                f" ({point['router_model']})"
            )
        else:
            lines.append("📶 Роутер: не зареєстрований")

        cameras = await list_cameras(point["point_id"])

        lines.append(f"📷 Камер: {len(cameras)}")

        for camera in cameras:
            lines.append(
                f"  • {camera['name']} — "
                f"{camera['model'] or 'модель не вказана'}"
            )

    # Telegram обмежує довжину одного повідомлення.
    text = "\n".join(lines)

    for start in range(0, len(text), 4000):
        await message.answer(
            text[start:start + 4000],
            parse_mode="HTML",
        )


async def load_imou_devices():
    client = ImouApiClient()
    return await client.list_devices()


@router.message(Command("check"))
@router.message(F.text == "🔄 Перевірити зараз")
async def check_handler(
    message: Message,
    imou_client: ImouClient,
    bot: Bot,
):
    if await deny_access(message):
        return

    await message.answer("🔄 Перевіряю прив’язані камери через Imou...")

    try:
        await run_monitoring_cycle(imou_client, bot=bot)
        points = await list_points()
        lines = ["✅ <b>Перевірку завершено</b>", ""]
        lines.extend(await build_point_status_report(points))
        text = "\n".join(lines)
        for start in range(0, len(text), 4000):
            await message.answer(text[start:start + 4000], parse_mode="HTML")
    except Exception:
        logger.exception("Manual monitoring failed")
        await message.answer("❌ Під час перевірки виникла помилка.")


@router.message(Command("history"))
@router.message(F.text == "📜 Історія подій")
async def history_handler(
    message: Message,
    command: CommandObject | None = None,
):
    if await deny_access(message):
        return

    points = await list_points()

    if not points:
        await message.answer("📭 Історія поки порожня.")
        return

    if command and command.args:
        try:
            point_id = int(command.args.strip())
        except ValueError:
            await message.answer(
                "Використання: /history або /history 1"
            )
            return

        selected = [
            point for point in points
            if point["point_id"] == point_id
        ]

        if not selected:
            await message.answer("❌ Точку з таким ID не знайдено.")
            return

        points = selected

    lines = [
        "📜 <b>Історія подій</b>",
        "Поточні статуси та зміни за 72 години · час за Києвом:",
        "",
    ]
    lines.extend(await build_imou_history_lines())
    lines.append("")
    for index, point in enumerate(points):
        if index:
            lines.append("")
        lines.extend(await build_point_history_lines(point))

    text = "\n".join(lines)

    for start in range(0, len(text), 4000):
        await message.answer(
            text[start:start + 4000],
            parse_mode="HTML",
        )


@router.message(Command("points"))
@router.message(F.text == "📍 Мої об'єкти")
async def points_handler(message: Message):
    if await deny_access(message):
        return

    points = await list_points()

    if not points:
        await message.answer(
            "📭 Зареєстрованих об'єктів поки немає.\n"
            "Створи перший об'єкт командою /addpoint."
        )
        return

    await message.answer(
        "📍 <b>Мої об'єкти</b>\n\n"
        "Оберіть об'єкт для перегляду інформації:",
        reply_markup=points_keyboard(points),
        parse_mode="HTML",
    )

@router.callback_query(F.data == "points:list")
async def points_list_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return

    points = await list_points()

    if not points:
        await callback.answer("Об'єктів поки немає.")
        return

    await callback.message.edit_text(
        "📍 <b>Мої об'єкти</b>\n\n"
        "Оберіть об'єкт для перегляду інформації:",
        reply_markup=points_keyboard(points),
        parse_mode="HTML",
    )

    await callback.answer()


@router.callback_query(F.data.startswith("point_delete:"))
async def point_delete_prompt_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)
        return
    point = next((p for p in await list_points() if p["point_id"] == point_id), None)
    if not point:
        await callback.answer("Об’єкт уже видалений.", show_alert=True)
        return
    await callback.message.edit_text(
        f"Видалити об’єкт <b>{escape(point['point_name'])}</b>?\n\n"
        "Разом із ним буде видалено прив’язані камери та історію статусів. "
        "Цю дію не можна скасувати.",
        reply_markup=confirm_delete_point_keyboard(point_id),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("point_delete_confirm:"))
async def point_delete_confirm_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)
        return
    if not await delete_point(point_id):
        await callback.answer("Об’єкт уже видалений.", show_alert=True)
        return
    await callback.message.edit_text("✅ Об’єкт і всі прив’язані пристрої видалено.")
    await callback.answer()


@router.callback_query(F.data.startswith("point:"))
async def point_detail_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return

    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об'єкта.", show_alert=True)
        return

    points = await list_points()

    point = next(
        (p for p in points if p["point_id"] == point_id),
        None,
    )

    if not point:
        await callback.answer("Об'єкт не знайдено.", show_alert=True)
        return

    cameras = await list_cameras(point_id)
    point_status = await get_point_status(point_id)
    agent = await get_agent_status(point_id)
    icon_for = {"online": "🟢", "offline": "🔴", "unknown": "⚪"}.get

    lines = [
        f"📍 <b>{escape(point['point_name'])}</b>",
        "",
        f"🆔 ID: <code>{point_id}</code>",
        f"🌍 Місце: {escape(point['location'] or 'Не вказано')}",
        f"🏢 Опис: {escape(point.get('notes') or 'Не вказано')}",
        "",
        f"🌐 Зв’язок через Imou: {icon_for(point_status, '⚪')} <b>{point_status.upper()}</b>",
        "Статус об’єкта визначено за доступністю прив’язаних камер.",
        f"📶 Модель Ergo: {escape(point.get('router_model') or 'Не вказана')}",
    ]

    lines.extend([
        "",
        f"📷 <b>Камери ({len(cameras)})</b>",
    ])

    lines.append(
        f"\n🔌 <b>Свисток ESP32:</b> "
        f"{icon_for(agent['status'], '⚪')} <b>{agent['status'].upper()}</b>"
    )
    if agent["last_seen"]:
        lines.append(f"Останній звіт: {format_agent_last_seen(agent['last_seen'])} за Києвом")

    if cameras:
        for camera in cameras:
            camera_check = await get_device_status(point_id, "camera", camera["id"])
            camera_status = camera_check["status"] if camera_check else "unknown"
            lines.append(
                f"\n• <b>{escape(camera['name'])}</b>\n"
                f"  Imou: {icon_for(camera_status, '⚪')} <b>{device_status_label(camera_check)}</b>"
            )
    else:
        lines.append("Камери не зареєстровані.")

    networks = await list_agent_networks(point_id)
    lines.extend(["", f"📶 <b>Мережі Ergo ({len(networks)})</b>"])
    if networks:
        for network in networks:
            network_check = await get_device_status(point_id, "router", network["id"])
            network_status = network_check["status"] if network_check else "unknown"
            lines.append(
                f"• <b>{escape(network['label'])}</b>: "
                f"{icon_for(network_status, '⚪')} "
                f"<b>{device_status_label(network_check)}</b>"
            )
    else:
        lines.append("Мережі для перевірки не додані.")

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=point_devices_keyboard(
            point_id=point_id,
            has_cameras=bool(cameras),
        ),
        parse_mode="HTML",
    )

    await callback.answer()


@router.callback_query(F.data.startswith("agent_setup:"))
async def agent_setup_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    settings = get_settings()
    if not settings.agent_public_url.startswith("https://"):
        await callback.answer(
            "Задайте публічний HTTPS URL агента в AGENT_PUBLIC_URL.", show_alert=True
        )
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
        point = next((p for p in await list_points() if p["point_id"] == point_id), None)
        if not point:
            await callback.answer("Об’єкт не знайдено.", show_alert=True)
            return
        code = await create_agent_pairing_code(point_id)
        await callback.message.answer(
            f"Підключення або переприв’язка ESP32 до об’єкта «{escape(point['point_name'])}»\n\n"
            "Код дійсний 30 хвилин і використовується один раз. Якщо плата вже "
            "працює, утримуйте BOOT 5 секунд і відпустіть. Якщо старий об’єкт "
            "видалений, плата сама відкриє налаштування після відхилення старого токена. "
            "Для нової плати натисніть і відпустіть BOOT, коли вона попросить налаштування. "
            "Під’єднайтесь до Wi-Fi, що починається з "
            "<code>ERGO-SETUP-</code>, відкрийте "
            "<code>http://192.168.4.1</code>, введіть цей код та SSID і пароль "
            "однієї з Ergo-мереж, уже доданих до цього об’єкта. Плата отримає "
            "постійний токен і решту налаштувань автоматично.\n\n"
            f"Код: <code>{escape(code)}</code>\n"
            f"Адреса моніторингу: <code>{escape(settings.agent_public_url.rstrip('/'))}</code>",
            parse_mode="HTML",
        )
        await callback.answer()
    except ValueError as exc:
        message = str(exc)
        if not message.startswith("Спочатку додайте"):
            message = "Некоректний ID об’єкта."
        await callback.answer(message, show_alert=True)
    except TypeError:
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)


@router.callback_query(F.data.startswith("agent_networks:"))
async def agent_networks_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
        networks = await list_agent_networks(point_id)
        text = "📶 <b>Мережі, через які ESP32 надсилає heartbeat</b>"
        if networks:
            text += "\n\n" + "\n".join(
                f"• {escape(item['label'])} — {escape(item['model'])} "
                f"(SSID: {escape(item['ssid'])})"
                for item in networks
            )
        else:
            text += "\n\nЩе не додано жодного Ergo."
        await callback.message.edit_text(
            text,
            reply_markup=agent_networks_keyboard(point_id, networks),
            parse_mode="HTML",
        )
        await callback.answer()
    except (ValueError, TypeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)


@router.callback_query(F.data.startswith("agent_network_add:"))
async def agent_network_add_callback(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
        point = next((p for p in await list_points() if p["point_id"] == point_id), None)
        if not point:
            await callback.answer("Об’єкт не знайдено.", show_alert=True)
            return
        if len(await list_agent_networks(point_id)) >= 5:
            await callback.answer("Можна додати максимум 5 Ergo на об’єкт.", show_alert=True)
            return
        await state.clear()
        await state.update_data(point_id=point_id)
        await state.set_state(AddAgentNetworkStates.label)
        await callback.message.answer("Вкажіть назву цього Ergo (наприклад, «Основний»).")
        await callback.answer()
    except (ValueError, TypeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)


@router.callback_query(F.data.startswith("agent_network_delete:"))
async def agent_network_delete_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        _, point_id_raw, network_id = callback.data.split(":", 2)
        point_id = int(point_id_raw)
        await delete_agent_network(point_id, network_id)
        networks = await list_agent_networks(point_id)
        text = "📶 <b>Мережі, через які ESP32 надсилає heartbeat</b>"
        if networks:
            text += "\n\n" + "\n".join(
                f"• {escape(item['label'])} — {escape(item['model'])} "
                f"(SSID: {escape(item['ssid'])})"
                for item in networks
            )
        else:
            text += "\n\nЩе не додано жодного Ergo."
        await callback.message.edit_text(
            text,
            reply_markup=agent_networks_keyboard(point_id, networks),
            parse_mode="HTML",
        )
        await callback.answer("Ergo видалено. Плата отримає зміни під час наступного зв’язку.")
    except (ValueError, TypeError):
        await callback.answer("Некоректні дані.", show_alert=True)


@router.callback_query(F.data.startswith("point_history:"))
async def point_history_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)
        return

    point = next((p for p in await list_points() if p["point_id"] == point_id), None)
    if not point:
        await callback.answer("Об’єкт не знайдено.", show_alert=True)
        return

    await render_point_history(callback.message, point, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("point_history_check:"))
async def point_history_check_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)
        return

    point = next((p for p in await list_points() if p["point_id"] == point_id), None)
    if not point:
        await callback.answer("Об’єкт не знайдено.", show_alert=True)
        return

    await callback.answer("Перевіряю камери через Imou…")
    try:
        await run_monitoring_cycle(ImouApiClient(), point_id=point_id, bot=callback.bot)
    except Exception:
        logger.exception("Manual camera check failed for point %s", point_id)
        await callback.message.answer("❌ Не вдалося перевірити камери. Показую останні збережені статуси.")
    await render_point_history(callback.message, point, edit=True)


@router.callback_query(F.data.startswith("point_cameras:add:"))
async def point_add_camera_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    point_id = int(callback.data.rsplit(":", 1)[1])
    try:
        devices = await load_imou_devices()
        linked = {camera["imou_device_id"] for camera in await list_cameras(point_id)}
        devices = [d for d in devices if d.get("deviceId") not in linked]
        await callback.message.edit_text(
            "Оберіть камеру з Imou Cloud для прив’язки до об’єкта:",
            reply_markup=assign_imou_keyboard(point_id, devices),
        )
        await callback.answer()
    except Exception as exc:
        logger.exception("Could not load Imou cameras for assignment")
        await callback.answer(f"Не вдалося завантажити камери: {type(exc).__name__}", show_alert=True)


@router.callback_query(F.data.startswith("assign_camera:"))
async def assign_camera_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        _, point_id_raw, device_id = callback.data.split(":", 2)
        point_id = int(point_id_raw)
        device = next(
            (item for item in await load_imou_devices() if item.get("deviceId") == device_id),
            None,
        )
        if not device:
            await callback.answer("Камеру не знайдено в Imou Cloud.", show_alert=True)
            return
        await add_camera(
            point_id=point_id,
            name=device.get("deviceName") or device_id,
            model=device.get("deviceModel"),
            imou_device_id=device_id,
        )
        await point_detail_callback(callback.model_copy(update={"data": f"point:{point_id}"}))
    except Exception as exc:
        logger.exception("Could not assign Imou camera")
        await callback.answer(f"Не вдалося прив’язати камеру: {type(exc).__name__}", show_alert=True)

@router.callback_query(F.data.startswith("router_model:"))
async def router_model_callback(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return
    try:
        point_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Некоректний ID об’єкта.", show_alert=True)
        return
    point = next((p for p in await list_points() if p["point_id"] == point_id), None)
    if not point:
        await callback.answer("Об’єкт не знайдено.", show_alert=True)
        return
    await state.clear()
    await state.update_data(point_id=point_id)
    await state.set_state(AddPointStates.ergo_model)
    await callback.message.answer(
        f"Вкажіть модель Ergo для об’єкта «{escape(point['point_name'])}». "
        "Якщо модель невідома, надішліть дефіс (-).",
        parse_mode="HTML",
    )
    await callback.answer()

@router.callback_query(F.data.startswith("cameras:"))
async def cameras_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return

    point_id = int(callback.data.split(":")[1])

    cameras = await list_cameras(point_id)

    if not cameras:
        await callback.answer("Камер немає.")
        return

    await callback.message.edit_text(
        "📷 <b>Камери об'єкта</b>\n\n"
        "Оберіть камеру:",
        reply_markup=cameras_keyboard(point_id, cameras),
        parse_mode="HTML",
    )

    await callback.answer()


@router.callback_query(F.data.startswith("camera:"))
async def camera_detail_callback(callback: CallbackQuery):
    if callback.from_user.id not in get_settings().admin_ids:
        await callback.answer("⛔ Немає доступу.", show_alert=True)
        return

    try:
        _, point_id_raw, camera_id_raw = callback.data.split(":")
        point_id = int(point_id_raw)
        camera_id = int(camera_id_raw)
    except (ValueError, AttributeError):
        await callback.answer("Некоректні дані.", show_alert=True)
        return

    cameras = await list_cameras(point_id)

    camera = next(
        (item for item in cameras if item["id"] == camera_id),
        None,
    )

    if not camera:
        await callback.answer("Камеру не знайдено.", show_alert=True)
        return

    device_status = await get_device_status(
        point_id,
        "camera",
        camera["id"],
    )

    status = device_status["status"] if device_status else "unknown"

    icon = {
        "online": "🟢",
        "offline": "🔴",
        "unknown": "⚪",
    }.get(status, "⚪")

    checked_at = (
        f"{format_agent_last_seen(device_status['checked_at'])} за Києвом · {format_age(device_status['checked_at'])}"
        if device_status
        else "Перевірок ще не було"
    )

    await callback.message.edit_text(
        "📷 <b>Інформація про камеру</b>\n\n"
        f"Назва: <b>{escape(camera['name'])}</b>\n"
        f"Модель: {escape(camera['model'] or 'Не вказана')}\n"
        f"Imou ID: <code>{escape(camera['imou_device_id'] or 'Не вказано')}</code>\n\n"
        f"Стан: {icon} <b>{device_status_label(device_status)}</b>\n"
        f"Остання перевірка: {escape(checked_at)}",
        reply_markup=camera_detail_keyboard(point_id),
        parse_mode="HTML",
    )

    await callback.answer()

@router.message(Command("addpoint"))
@router.message(F.text == "➕ Додати об'єкт")
async def addpoint_start(
    message: Message,
    state: FSMContext,
):
    if await deny_access(message):
        return

    await state.clear()
    await state.set_state(AddPointStates.name)

    await message.answer(
        "📍 <b>Створення нової точки</b>\n\n"
        "Введи назву об'єкта:",
        parse_mode="HTML",
    )


@router.message(AddPointStates.name)
async def addpoint_name(
    message: Message,
    state: FSMContext,
):
    name = (message.text or "").strip()

    if not name or len(name) > 100:
        await message.answer(
            "Введи назву від 1 до 100 символів."
        )
        return

    await state.update_data(name=name)
    await state.set_state(AddPointStates.location)

    await message.answer(
        "🌍 Вкажи населений пункт:"
    )


@router.message(AddAgentNetworkStates.label)
async def agent_network_label_handler(message: Message, state: FSMContext):
    if message.from_user.id not in get_settings().admin_ids:
        await state.clear()
        return
    label = (message.text or "").strip()
    if not label or len(label) > 50:
        await message.answer("Вкажіть назву довжиною до 50 символів.")
        return
    await state.update_data(label=label)
    await state.set_state(AddAgentNetworkStates.model)
    await message.answer("Вкажіть модель Ergo (або дефіс, якщо невідома).")


@router.message(AddAgentNetworkStates.model)
async def agent_network_model_handler(message: Message, state: FSMContext):
    if message.from_user.id not in get_settings().admin_ids:
        await state.clear()
        return
    model = (message.text or "").strip()
    if not model or len(model) > 100:
        await message.answer("Вкажіть модель довжиною до 100 символів або дефіс.")
        return
    await state.update_data(model="Не вказана" if model == "-" else model)
    await state.set_state(AddAgentNetworkStates.ssid)
    await message.answer("Вкажіть назву Wi-Fi мережі (SSID).")


@router.message(AddAgentNetworkStates.ssid)
async def agent_network_ssid_handler(message: Message, state: FSMContext):
    if message.from_user.id not in get_settings().admin_ids:
        await state.clear()
        return
    ssid = (message.text or "").strip()
    if not ssid or len(ssid.encode("utf-8")) > 32:
        await message.answer("SSID має містити від 1 до 32 байтів.")
        return
    await state.update_data(ssid=ssid)
    await state.set_state(AddAgentNetworkStates.password)
    await message.answer("Надішліть пароль Wi-Fi. Повідомлення буде видалене після отримання.")


@router.message(AddAgentNetworkStates.password)
async def agent_network_password_handler(message: Message, state: FSMContext):
    password = message.text or ""
    try:
        await message.delete()
    except Exception:
        logger.info("Could not delete submitted Ergo Wi-Fi password")
    if message.from_user.id not in get_settings().admin_ids:
        await state.clear()
        return
    if not 8 <= len(password.encode("utf-8")) <= 63:
        await message.answer("Пароль Wi-Fi має містити від 8 до 63 байтів. Надішліть його ще раз.")
        return

    data = await state.get_data()
    try:
        await add_agent_network(
            data["point_id"], data["label"], data["model"], data["ssid"], password
        )
        await get_or_create_agent_token(data["point_id"])
        await state.clear()
        await message.answer(
            f"✅ Ergo «{escape(data['label'])}» додано. ESP32 завантажить його "
            "налаштування під час наступного зв’язку із сервером. Перепрошивати "
            "плату не потрібно."
        )
    except Exception:
        await state.clear()
        logger.exception("Failed to save Ergo network")
        await message.answer("❌ Не вдалося зберегти Ergo. Перевірте журнал програми.")


@router.message(AddPointStates.location)
async def addpoint_location(
    message: Message,
    state: FSMContext,
):
    location = (message.text or "").strip()

    if not location or len(location) > 100:
        await message.answer(
            "Введи населений пункт від 1 до 100 символів."
        )
        return

    await state.update_data(location=location)
    await state.set_state(AddPointStates.notes)

    await message.answer(
        "🏢 Вкажи опис приміщення або об'єкта.\n"
        "Якщо опис не потрібен, введи дефіс (-)."
    )


@router.message(AddPointStates.notes)
async def addpoint_notes(
    message: Message,
    state: FSMContext,
):
    notes = (message.text or "").strip()

    if len(notes) > 500:
        await message.answer(
            "Опис не повинен перевищувати 500 символів."
        )
        return

    data = await state.get_data()

    if notes == "-":
        notes = ""

    await state.update_data(notes=notes)
    await state.set_state(AddPointStates.ergo_model)
    await message.answer(
        "📶 Вкажіть модель роутера Ergo для цього об’єкта.\n"
        "Якщо модель невідома, введіть дефіс (-)."
    )


@router.message(AddPointStates.ergo_model)
async def ergo_model_handler(message: Message, state: FSMContext):
    model = (message.text or "").strip()
    if not model or len(model) > 100:
        await message.answer("Вкажіть модель до 100 символів або дефіс (-).")
        return
    if model == "-":
        model = "Не вказана"

    data = await state.get_data()

    try:
        point_id = data.get("point_id")
        if point_id:
            await set_router_model(point_id, model)
            message_text = f"✅ Модель Ergo оновлено: <b>{escape(model)}</b>."
        else:
            point_id = await create_point(
                name=data["name"],
                location=data["location"],
                notes=data.get("notes"),
            )
            await set_router_model(point_id, model)
            message_text = (
                "✅ <b>Об’єкт створено!</b>\n\n"
                f"📍 Назва: {escape(data['name'])}\n"
                f"📶 Модель Ergo: {escape(model)}\n"
                f"🆔 ID: <code>{point_id}</code>\n\n"
                "Камери Imou можна прив’язати з картки об’єкта."
            )
        await state.clear()
        await message.answer(
            message_text,
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
    except Exception:
        await state.clear()
        logger.exception("Failed to save ERGO model or create object")
        await message.answer("❌ Не вдалося зберегти об’єкт або модель Ergo.")

@router.message(Command("cancel"))
@router.message(F.text == "❌ Скасувати")
async def cancel_handler(
    message: Message,
    state: FSMContext,
):
    if await deny_access(message):
        return

    await state.clear()
    await message.answer("❌ Створення точки скасовано.")
