import asyncio

from app.security.permissions import ConfirmationManager, PermissionLevel


def test_only_sensitive_requires_confirmation():
    assert PermissionLevel.SENSITIVE.requires_confirmation
    assert not PermissionLevel.CONTROLLED.requires_confirmation
    assert not PermissionLevel.SAFE.requires_confirmation


def test_confirmation_approved():
    async def scenario():
        mgr = ConfirmationManager(timeout_seconds=2)
        seen = {}

        async def notify(payload):
            seen.update(payload)
            asyncio.get_running_loop().call_soon(mgr.resolve, payload["id"], True)

        ok = await mgr.request("delete_file", "Excluir x", {"path": "x"}, PermissionLevel.SENSITIVE, notify)
        return ok, seen, mgr.pending()

    ok, seen, pending = asyncio.run(scenario())
    assert ok is True
    assert seen["tool"] == "delete_file"
    assert pending == []


def test_confirmation_denied():
    async def scenario():
        mgr = ConfirmationManager(timeout_seconds=2)

        async def notify(payload):
            asyncio.get_running_loop().call_soon(mgr.resolve, payload["id"], False)

        return await mgr.request("t", "s", {}, PermissionLevel.SENSITIVE, notify)

    assert asyncio.run(scenario()) is False


def test_confirmation_timeout_is_denial():
    async def scenario():
        mgr = ConfirmationManager(timeout_seconds=0.05)

        async def notify(_payload):
            return None

        return await mgr.request("t", "s", {}, PermissionLevel.SENSITIVE, notify)

    assert asyncio.run(scenario()) is False


def test_resolve_unknown_id_returns_false():
    assert ConfirmationManager().resolve("nao-existe", True) is False
