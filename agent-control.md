# Controlling the L920 from AI agents — feasibility check

Checked 2026-12-17 on the live network. Goal: let an agent (Claude Code, Claude
desktop, any MCP client) drive the strip using the protocol we reverse-engineered.

## Status (update)

- **Route A worked.** After turning on *Third-Party Compatibility* in the Tapo app,
  discovery shows `Encrypt Type: KLAP` (was `TPAP`), and python-kasa now treats the
  strip as supported. Without credentials it stops at "Authentication failed", as expected.
- **MCP server built:** `agent/tapo_l920_mcp.py`, registered in the project
  `.mcp.json` as `tapo-l920`. It passes a stdio handshake and exposes 9 tools:
  `light_status`, `light_power`, `light_brightness`, `light_color`,
  `light_effect_list`, `light_effect`, `light_effect_off`, `light_custom_effect`,
  `light_segment_rules`.
- Not yet tested against the strip itself, because that needs your TP-Link login,
  stored in Windows Credential Manager by running `agent/store_login.py`.
- Segment effects: read-only in this server (`get_segment_effect_rule`). A later live
  test found that `apply_segment_effect_rule` accepts custom colors only on a built-in
  preset id (`star`), and rejects new ids with `PARAMS_ERROR`. See the correction in
  `l920-wire-command-CAPTURED.md`, which also covers how segment rules interact with
  colors, effects and power. Segment rules turned out to be animated presets (`star`
  twinkles), not fixed colors. Still color bands come from a `static` lighting effect
  instead, implemented and checked by eye in the follow-up project
  [tapo-kasa-mcp](https://github.com/Jishnuraj07/tapo-kasa-mcp) (`segment_colors`).
- Keep Third-Party Compatibility **on**. Turning it off likely brings TPAP back.

## What was verified

| Check | Result |
|---|---|
| Strip on the LAN | **Found:** `L920-5(EU)` at `192.168.1.2` (private LAN address), HTTP port 80 |
| Local auth scheme | **`TPAP`**, login version 2 (newer firmware; replaces KLAP) |
| python-kasa 0.13.0 (latest on PyPI) | Lists the strip as **"Unsupported device"**: it has no TPAP transport |
| python-kasa effect presets vs. our captures | **Identical**, field for field, for Aurora and Christmas, IDs included |

That last row matters two ways:

1. python-kasa already sends `set_lighting_effect` with **flat params** and the same
   17 preset bodies we captured (Aurora, Bubbling Cauldron, Candy Cane, Christmas,
   Flicker, Grandma's Christmas Lights, Hanukkah, Haunted Mansion, Icicle, Lightning,
   Ocean, Rainbow, Raindrop, Spring, Sunrise, Sunset, Valentines). Our capture
   independently confirms that model is right.
2. **Correction:** the `TapoStrip_…` IDs are TP-Link's **global preset IDs**, shipped
   in the app and in python-kasa, not identifiers tied to this strip or account.

What our reverse engineering adds on top of python-kasa:
- **Segment effects** (`apply_segment_effect_rule` / `get_segment_effect_rule`), which
  python-kasa does not implement.
- The full `LightingEffectData` field model for **custom** effects
  (`sequence` and `random` types: ranges, backgrounds, seeds, fadeoff, direction, spread).

## The blocker: TPAP

TPAP is TP-Link's newer local login: a SPAKE2+ (P-256) key exchange with an AEAD
session on top. Firmware 1.4+ strips use it, and the mainstream open-source stacks
(python-kasa releases, the `tapo` crate / `tapo-mcp`) can't log in to it yet.

## Routes, cheapest first

**A. Turn on "Third-Party Compatibility" in the Tapo app** (you do this on your phone).
Several users report the device then accepts the older KLAP login again, and stock
python-kasa works. Costs one toggle, plus a re-run of discovery to see whether
`Encrypt Type` changes. It's a community workaround, not documented by TP-Link.

**B. Use a community TPAP implementation.**
- python-kasa issue #1590 tracks TPAP. PR #1706 is incomplete, but ZeliardM's fork
  has a working `feature/tpap` branch. It's unreleased and third-party.
- `raymondlo84/tapo-tpap-client` is a standalone reference client that names the
  L920/L930.
- Risk: this code receives your TP-Link credentials, so I'd read it fully before
  running it, and pin a reviewed commit.

**C. Implement TPAP ourselves** from the decompiled Tapo app (we already have JADX
and a working Frida rig). No third-party code touches your credentials, but it's the
most work.

**D. Cloud (device shadow `state.desired.lighting_effect`).** This is how the
emulator reached the strip. It's undocumented, needs cloud login and is fragile, so
I don't recommend it.

## Agent layer (same for A–C)

A small **MCP server** (Python, `mcp` SDK) wrapping the device session, registered
with Claude Code. Planned tools:

| Tool | Device call |
|---|---|
| `light_status()` | `get_device_info` + `get_lighting_effect` |
| `light_power(on)` | `set_device_info {device_on}` |
| `light_brightness(level)` | `set_device_info {brightness}` |
| `light_color(hue, sat, bri)` | `set_device_info {hue, saturation, brightness}` |
| `light_effect(name)` | `set_lighting_effect` with one of the 17 preset bodies |
| `light_custom_effect(type, colors, …)` | `set_lighting_effect` built from the decoded `LightingEffectData` fields |
| `light_segment_effect(colors, …)` | `apply_segment_effect_rule` (from our RE) |
| `light_effect_off()` | `set_lighting_effect {enable: 0}` |

Credentials: you put your TP-Link email and password in the MCP server's environment
yourself (e.g. `TAPO_USERNAME` / `TAPO_PASSWORD`). The agent never types or sees them.
The device IP is pinned (`192.168.1.2`) or found by discovery.

Then requests like "slow ocean blues at 40%" or "red and green twinkle for the party"
become `light_custom_effect` / `light_effect` calls.

## Sources

- python-kasa releases: https://github.com/python-kasa/python-kasa/releases
- Missing TPAP support, issue #1590: https://github.com/python-kasa/python-kasa/issues/1590
- TPAP encrypt-type PR #1706: https://github.com/python-kasa/python-kasa/pull/1706
- Home Assistant TPAP issue #154300: https://github.com/home-assistant/core/issues/154300
- HA community TPAP workaround thread: https://community.home-assistant.io/t/tapo-unsupported-device-encrypt-scheme-tpap-found-a-workaround-custom-integration/1026982
- tapo-tpap-client (SPAKE2+ reference, L920/L930): https://github.com/raymondlo84/tapo-tpap-client
- Gladys Tapo docs (Third-Party Compatibility toggle): https://gladysassistant.com/docs/integrations/external/tapo/
- Kasa MQTT Bridge on TPAP firmware: https://community.home-assistant.io/t/kasa-mqtt-bridge-2-0-0-local-control-for-kasa-tapo-devices-on-tpap-firmware-keeping-your-entity-ids/1039353
