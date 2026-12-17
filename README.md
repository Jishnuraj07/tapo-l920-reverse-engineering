# Tapo L920 — Lighting-Effect Protocol (Reverse Engineering)

Static + dynamic analysis of the **TP-Link Tapo L920** RGBIC LED strip's
lighting-effect control protocol, recovered from the Tapo Android app
(`com.tplink.iot`, v3.23.114) with [REA](https://rea.tools) and Frida.

## What's here

| File | Contents |
|---|---|
| `l920-analysis.md` | How the L920 fits the RGBIC light-strip family (L900/L901/L920/L930) and where its control code lives. |
| `l920-wire-command.md` | The `set_lighting_effect` command recovered statically. |
| `l920-wire-command-CAPTURED.md` | **Confirmed runtime captures** of real effect payloads (Aurora, star, Christmas), with field decoding and a cross-check against the static model. |
| `frida/agent.js` | The Frida hook used for the live captures. |
| `agent-control.md` | How agents control the strip: TPAP vs KLAP, routes, status. |
| `l920-music-rhythm.md` | The music mode's local protocol: session calls, the encrypted UDP frame format, and what the strip is strict about (verified live). |
| `agent/tapo_l920_mcp.py` | **MCP server** exposing the strip to AI agents (power, brightness, color, presets, custom effects). Registered in `.mcp.json`. |

## Key findings

The L920 exposes **two effect systems**, each its own device method:

- **Animated / sequence & random effects** → `set_lighting_effect` / `get_lighting_effect`
  (fields: `type`, `display_colors` as `[H,S,B]`, `transition`, `direction`, `spread`,
  `segments`, `sequence`, `hue_range`/`saturation_range`/`brightness_range`,
  `backgrounds`, `init_states`, `random_seed`, `fadeoff`, …).
- **Per-segment effects** → `apply_segment_effect_rule` / `get_segment_effect_rule`
  (simpler: `display_colors` as `[H,S,B,0]`, `brightness`, `enable`, `name`, `id`).
  The 4th color value is not a segment index (an earlier guess); see the correction in
  `l920-wire-command-CAPTURED.md`. These are the app's animated segment presets (`star`
  twinkles); the strip accepts custom colors only on a built-in preset id.
- **Still color bands** → `set_lighting_effect` with `type: "static"` plus the sequence
  fields (verified by eye); see "Still color bands" in `l920-wire-command-CAPTURED.md`.

Related methods seen in the DEX: `set_dynamic_light_effect_rule_enable`,
`edit_dynamic_light_effect_rule`, `get_dynamic_light_effect_rules`,
`set_device_segment` / `get_device_segment`, `music_rhythm`.

**Music mode** streams encrypted color frames over UDP after a `get_music_rhythm_crypto`
handshake; see `l920-music-rhythm.md`.

Colors use HSB: Hue 0–360, Saturation 0–100, Brightness 0–100.

## How the runtime capture was done

1. Rooted **Android 11 (API 30) x86** emulator (ARM→x86 translation — the app ships
   only 32-bit ARM native libs).
2. `frida-server` 17.23.2 on the device; host↔device bridged with `adb forward tcp:27042`.
3. Frida hook on `com.google.gson.Gson.toJson(Object)` (`frida/agent.js`) logs the
   **plaintext JSON built in-app, before KLAP/AES encryption**.
4. Apply an effect from the app → the serialized params object is captured.

> The hook must be bundled with `frida-java-bridge` via `frida-compile` (Frida 17
> dropped the built-in `Java` global). Note `require('frida-java-bridge').default`.

## Not included

The app binaries (`.xapk`, extracted `.apk`/`.dex`), the app's own asset files
(such as `predefined_effects.json`) and analysis tools are **not** redistributed
here — see `.gitignore`. Obtain the app from official sources.

---

*Analysis for interoperability/research on a device the author owns.*
