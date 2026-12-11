from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import handlers
from app.monitors.imou_auth import ImouCredentialsMissing


def configure_admins(monkeypatch, admin_ids):
    monkeypatch.setattr(
        handlers,
        "get_settings",
        lambda: SimpleNamespace(admin_ids=admin_ids),
    )


def test_admin_is_allowed(monkeypatch):
    configure_admins(monkeypatch, [123, 456])

    assert handlers.is_admin(SimpleNamespace(from_user=SimpleNamespace(id=456)))


@pytest.mark.asyncio
async def test_non_admin_is_denied(monkeypatch):
    configure_admins(monkeypatch, [123])
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=456),
        answer=AsyncMock(),
    )

    assert await handlers.deny_access(message) is True
    message.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_admin_start_stops_before_state_or_imou(monkeypatch):
    configure_admins(monkeypatch, [123])
    credentials = AsyncMock()
    monkeypatch.setattr(handlers, "get_valid_credentials", credentials)
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=456),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock())

    await handlers.start_handler(message, state)

    message.answer.assert_awaited_once()
    state.clear.assert_not_awaited()
    credentials.assert_not_awaited()


@pytest.mark.asyncio
async def test_authorized_private_start_requests_imou_app_id(monkeypatch):
    configure_admins(monkeypatch, [123])
    monkeypatch.setattr(
        handlers,
        "get_valid_credentials",
        AsyncMock(side_effect=ImouCredentialsMissing),
    )
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=123),
        chat=SimpleNamespace(type="private"),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock())

    await handlers.start_handler(message, state)

    state.clear.assert_awaited_once()
    state.set_state.assert_awaited_once_with(handlers.ImouAuthStates.app_id)
    message.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_authorized_group_start_does_not_request_imou_credentials(monkeypatch):
    configure_admins(monkeypatch, [123])
    monkeypatch.setattr(
        handlers,
        "get_valid_credentials",
        AsyncMock(side_effect=ImouCredentialsMissing),
    )
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=123),
        chat=SimpleNamespace(type="group"),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock())

    await handlers.start_handler(message, state)

    state.clear.assert_awaited_once()
    state.set_state.assert_not_awaited()
    message.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_imou_secret_message_is_deleted_and_state_cleared_on_auth_failure(
    monkeypatch,
):
    authorize = AsyncMock(side_effect=RuntimeError("simulated failure"))
    monkeypatch.setattr(handlers, "authorize_and_save", authorize)
    message = SimpleNamespace(
        text="test-secret",
        delete=AsyncMock(),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"app_id": "test-app"}),
        clear=AsyncMock(),
    )

    await handlers.imou_app_secret_handler(message, state)

    message.delete.assert_awaited_once()
    state.get_data.assert_awaited_once()
    state.clear.assert_awaited_once()
    authorize.assert_awaited_once_with("test-app", "test-secret")
    message.answer.assert_awaited_once()


def test_missing_user_is_not_admin(monkeypatch):
    configure_admins(monkeypatch, [123])

    assert handlers.is_admin(SimpleNamespace(from_user=None)) is False
