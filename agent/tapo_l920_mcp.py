"""MCP server that lets AI agents control a Tapo L920 RGBIC light strip.

Talks to the strip over the LAN with python-kasa (KLAP login; turn on
"Third-Party Compatibility" in the Tapo app if the strip reports TPAP).

Credentials are read from the OS credential store (Windows Credential Manager
via `keyring`), never from arguments or files. Store them once with:

    .venv\\Scripts\\python.exe agent\\store_login.py

Environment:
    TAPO_HOST   IP of the strip (default 192.168.1.2)
"""

from __future__ import annotations

import asyncio
import os
import secrets
import string
from collections.abc import Awaitable, Callable
from typing import Any

import keyring
from kasa import Credentials, Device, Discover, Module
from kasa.exceptions import AuthenticationError
from kasa.smart.effects import EFFECT_MAPPING, EFFECT_NAMES
from mcp.server import MCPServer

HOST = os.environ.get("TAPO_HOST", "192.168.1.2")
KEYRING_SERVICE = "tapo-l920"

server = MCPServer(
    "tapo-l920",
    instructions=(
        "Controls one TP-Link Tapo L920 RGBIC LED strip on the local network. "
        "Colors are HSB: hue 0-360, saturation 0-100, brightness 1-100. "
        "Call light_status first if you need the current state."
    ),
)

_dev: Device | None = None
_lock = asyncio.Lock()


class SetupError(RuntimeError):
    """A problem the user has to fix (credentials, network); not worth retrying."""


def _credentials() -> Credentials:
    user = keyring.get_password(KEYRING_SERVICE, "username")
    password = keyring.get_password(KEYRING_SERVICE, "password")
    if not user or not password:
        raise SetupError(
            "No TP-Link login stored. The user must run, in their own terminal: "
            "`.venv\\Scripts\\python.exe agent\\store_login.py` (from the repo folder)."
        )
    return Credentials(user, password)


async def _connect() -> Device:
    global _dev
    if _dev is None:
        dev = await Discover.discover_single(HOST, credentials=_credentials())
        if dev is None:
            raise SetupError(f"No Tapo device answered at {HOST}.")
        _dev = dev
    await _dev.update()
    return _dev


async def _drop() -> None:
    global _dev
    if _dev is not None:
        try:
            await _dev.disconnect()
        except Exception:
            pass
    _dev = None


async def _run(action: Callable[[Device], Awaitable[Any]]) -> Any:
    """Run an action on a fresh-state device, reconnecting once on failure."""
    async with _lock:
        for attempt in (1, 2):
            try:
                dev = await _connect()
                return await action(dev)
            except SetupError:
                raise
            except AuthenticationError as e:
                # Never retry a rejected login: it can't succeed and hammers the strip.
                await _drop()
                raise SetupError(
                    "The strip rejected the stored TP-Link login. Check the email/password "
                    "(re-run agent\\store_login.py), keep Third-Party Compatibility on in the "
                    f"Tapo app, and try power-cycling the strip. Detail: {e}"
                ) from e
            except Exception:
                await _drop()
                if attempt == 2:
                    raise


def _check(name: str, value: int, lo: int, hi: int) -> int:
    if not isinstance(value, int) or not lo <= value <= hi:
        raise ValueError(f"{name} must be an integer {lo}-{hi}, got {value!r}")
    return value


def _check_color(color: list[int]) -> list[int]:
    if not isinstance(color, (list, tuple)) or len(color) != 3:
        raise ValueError(f"each color must be [hue, saturation, brightness], got {color!r}")
    h, s, b = color
    return [_check("hue", h, 0, 360), _check("saturation", s, 0, 100), _check("brightness", b, 1, 100)]


def _status(dev: Device) -> dict[str, Any]:
    light = dev.modules[Module.Light]
    out: dict[str, Any] = {
        "model": dev.model,
        "host": dev.host,
        "on": dev.is_on,
        "brightness": light.brightness,
    }
    try:
        h, s, v = light.hsv
        out["color_hsb"] = [h, s, v]
    except Exception:
        pass
    if Module.LightEffect in dev.modules:
        eff = dev.modules[Module.LightEffect]
        out["effect"] = eff.effect
    return out


@server.tool()
async def light_status() -> dict[str, Any]:
    """Return whether the strip is on, its brightness, solid color and active effect."""

    async def act(dev: Device) -> dict[str, Any]:
        return _status(dev)

    return await _run(act)


@server.tool()
async def light_power(on: bool) -> dict[str, Any]:
    """Turn the strip on (true) or off (false)."""

    async def act(dev: Device) -> dict[str, Any]:
        await (dev.turn_on() if on else dev.turn_off())
        await dev.update()
        return _status(dev)

    return await _run(act)


@server.tool()
async def light_brightness(level: int) -> dict[str, Any]:
    """Set brightness, 1-100 percent."""
    _check("level", level, 1, 100)

    async def act(dev: Device) -> dict[str, Any]:
        await dev.modules[Module.Light].set_brightness(level)
        await dev.update()
        return _status(dev)

    return await _run(act)


@server.tool()
async def light_color(hue: int, saturation: int, brightness: int | None = None) -> dict[str, Any]:
    """Set one solid color across the whole strip (stops any effect).

    hue 0-360, saturation 0-100, brightness 1-100 (optional, keeps current if omitted).
    """
    _check("hue", hue, 0, 360)
    _check("saturation", saturation, 0, 100)
    if brightness is not None:
        _check("brightness", brightness, 1, 100)

    async def act(dev: Device) -> dict[str, Any]:
        await dev.modules[Module.Light].set_hsv(hue, saturation, brightness)
        await dev.update()
        return _status(dev)

    return await _run(act)


@server.tool()
async def light_effect_list() -> list[str]:
    """List the built-in effect names accepted by light_effect."""
    return list(EFFECT_NAMES)


@server.tool()
async def light_effect(name: str, brightness: int | None = None) -> dict[str, Any]:
    """Start a built-in animated effect by name (see light_effect_list), e.g. 'Aurora'."""
    match = next((n for n in EFFECT_NAMES if n.lower() == name.strip().lower()), None)
    if match is None:
        raise ValueError(f"Unknown effect {name!r}. Choose one of: {', '.join(EFFECT_NAMES)}")
    if brightness is not None:
        _check("brightness", brightness, 1, 100)

    async def act(dev: Device) -> dict[str, Any]:
        await dev.modules[Module.LightEffect].set_effect(match, brightness=brightness)
        await dev.update()
        return _status(dev)

    return await _run(act)


@server.tool()
async def light_effect_off() -> dict[str, Any]:
    """Stop the running effect (the strip returns to its plain light state)."""

    async def act(dev: Device) -> dict[str, Any]:
        eff = dev.modules[Module.LightEffect]
        await eff.set_effect(eff.LIGHT_EFFECTS_OFF)
        await dev.update()
        return _status(dev)

    return await _run(act)


def _effect_id() -> str:
    alphabet = string.ascii_letters + string.digits
    return "TapoStrip_" + "".join(secrets.choice(alphabet) for _ in range(22))


@server.tool()
async def light_custom_effect(
    colors: list[list[int]],
    brightness: int = 100,
    transition_ms: int = 1500,
    direction: int = 4,
    spread: int = 7,
    name: str = "Agent effect",
) -> dict[str, Any]:
    """Play a custom flowing color sequence along the strip.

    colors: 1-16 colors, each [hue 0-360, saturation 0-100, brightness 1-100],
            e.g. [[0,100,100],[30,100,100]] for red to orange.
    transition_ms: crossfade time between colors (0-60000).
    direction: animation direction code (1-4, 4 is what Aurora uses).
    spread: how far each color spreads along the strip (1-16).

    Built from the same `set_lighting_effect` "sequence" shape the Tapo app sends.
    """
    if not isinstance(colors, list) or not 1 <= len(colors) <= 16:
        raise ValueError("colors must be a list of 1-16 [hue, saturation, brightness] entries")
    palette = [_check_color(c) for c in colors]
    _check("brightness", brightness, 1, 100)
    _check("transition_ms", transition_ms, 0, 60000)
    _check("direction", direction, 1, 4)
    _check("spread", spread, 1, 16)

    effect = {
        "custom": 1,
        "id": _effect_id(),
        "brightness": brightness,
        "name": name[:32],
        "enable": 1,
        "segments": [0],
        "expansion_strategy": 1,
        "display_colors": palette,
        "type": "sequence",
        "duration": 0,
        "transition": transition_ms,
        "direction": direction,
        "spread": spread,
        "repeat_times": 0,
        "sequence": palette,
    }

    async def act(dev: Device) -> dict[str, Any]:
        await dev.modules[Module.LightEffect].set_custom_effect(effect)
        await dev.update()
        return {"sent": effect, "status": _status(dev)}

    return await _run(act)


@server.tool()
async def light_segment_rules() -> dict[str, Any]:
    """Read the strip's per-segment effect rules (get_segment_effect_rule). Read-only."""
    return await _run(lambda dev: dev._query_helper("get_segment_effect_rule"))


if __name__ == "__main__":
    server.run()
