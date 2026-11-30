from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📊 Стан системи"),
                KeyboardButton(text="📍 Мої об'єкти"),
            ],
            [
                KeyboardButton(text="➕ Додати об'єкт"),
                KeyboardButton(text="📡 Пристрої"),
            ],
            [
                KeyboardButton(text="🔄 Перевірити зараз"),
                KeyboardButton(text="📜 Історія подій"),
            ],
        ],
        resize_keyboard=True,
        input_field_placeholder="Оберіть дію...",
    )


def points_keyboard(points: list[dict]) -> InlineKeyboardMarkup:
    keyboard = []

    for point in points:
        keyboard.append([
            InlineKeyboardButton(
                text=f"📍 {point['point_name']}",
                callback_data=f"point:{point['point_id']}",
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def point_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ До списку об'єктів",
                    callback_data="points:list",
                )
            ]
        ]
    )

def point_devices_keyboard(
    point_id: int,
    has_cameras: bool,
) -> InlineKeyboardMarkup:
    keyboard = [[InlineKeyboardButton(
        text="📜 Історія об'єкта",
        callback_data=f"point_history:{point_id}",
    )]]
    if has_cameras:
        keyboard.append([
            InlineKeyboardButton(
                text="📷 Камери",
                callback_data=f"cameras:{point_id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            text="➕ Додати камеру з Imou",
            callback_data=f"point_cameras:add:{point_id}",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="📶 Модель Ergo",
            callback_data=f"router_model:{point_id}",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="🔌 Підключити / переприв’язати ESP32",
            callback_data=f"agent_setup:{point_id}",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="📶 Мережі ESP32",
            callback_data=f"agent_networks:{point_id}",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="➕ Додати мережу для ESP32",
            callback_data=f"agent_network_add:{point_id}",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="⬅️ До списку об'єктів",
            callback_data="points:list",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            text="🗑 Видалити об’єкт",
            callback_data=f"point_delete:{point_id}",
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def agent_networks_keyboard(
    point_id: int, networks: list[dict]
) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(
            text=f"🗑 {item['label']}",
            callback_data=f"agent_network_delete:{point_id}:{item['id']}",
        )]
        for item in networks
    ]
    keyboard.append([InlineKeyboardButton(
        text="➕ Додати мережу",
        callback_data=f"agent_network_add:{point_id}",
    )])
    keyboard.append([InlineKeyboardButton(
        text="⬅️ До об’єкта", callback_data=f"point:{point_id}"
    )])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def cameras_keyboard(
    point_id: int,
    cameras: list[dict],
) -> InlineKeyboardMarkup:
    keyboard = []

    for camera in cameras:
        keyboard.append([
            InlineKeyboardButton(
                text=f"📷 {camera['name']}",
                callback_data=f"camera:{point_id}:{camera['id']}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            text="⬅️ До об'єкта",
            callback_data=f"point:{point_id}",
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def confirm_delete_point_keyboard(point_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="Так, видалити об’єкт і всі пристрої",
            callback_data=f"point_delete_confirm:{point_id}",
        )],
        [InlineKeyboardButton(
            text="Скасувати",
            callback_data=f"point:{point_id}",
        )],
    ])


def camera_detail_keyboard(point_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ До камер",
                    callback_data=f"cameras:{point_id}",
                )
            ]
        ]
    )

def point_history_keyboard(point_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🔄 Перевірити камери зараз",
            callback_data=f"point_history_check:{point_id}",
        )],
        [InlineKeyboardButton(
            text="⬅️ До об’єкта", callback_data=f"point:{point_id}"
        )]
    ])


def assign_imou_keyboard(point_id: int, devices: list[dict]) -> InlineKeyboardMarkup:
    keyboard = []
    for device in devices:
        device_id = device.get("deviceId")
        if device_id:
            name = device.get("deviceName") or device_id
            keyboard.append([InlineKeyboardButton(
                text=f"📷 {name}"[:64],
                callback_data=f"assign_camera:{point_id}:{device_id}",
            )])
    keyboard.append([InlineKeyboardButton(
        text="⬅️ До об'єкта", callback_data=f"point:{point_id}"
    )])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
