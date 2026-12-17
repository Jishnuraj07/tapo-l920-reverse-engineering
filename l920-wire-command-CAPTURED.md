# L920 `set_lighting_effect` — confirmed on-device capture

**How captured:** Tapo 3.23.114 running on a rooted Android 11 x86 emulator (ARM→x86
translation), frida-server 17.23.2, Frida hook on `com.google.gson.Gson.toJson(Object)`.
Payloads are the **plaintext JSON built in-app, before KLAP/AES encryption**. Effect
applied from the app UI: **"Aurora"**.

Device: L920 RGBIC strip, controlled over the TP-Link cloud (emulator not on the LAN).

---

## 1. The lighting-effect params object (the exact bytes)

This is the serialized `LightingEffectData` bean — the `params` payload of the
`set_lighting_effect` device method. Captured verbatim (field order as sent):

```json
{
  "custom": 0,
  "expansion_strategy": 1,
  "type": "sequence",
  "repeat_times": 0,
  "transition": 1500,
  "display_colors": [[120,100,100],[240,100,100],[260,100,100],[280,100,100]],
  "segments": [0],
  "spread": 7,
  "duration": 0,
  "sequence": [[120,100,100],[240,100,100],[260,100,100],[280,100,100]],
  "brightness": 100,
  "enable": 1,
  "name": "Aurora",
  "id": "TapoStrip_1MClvV18i15Jq3bvJVf0eP",
  "direction": 4
}
```

## 2. Full device SMART command (envelope from static analysis + captured params)

The method name `set_lighting_effect` comes from static analysis (DEX string, 7 hits);
the `params` object above is the captured runtime value:

```json
{
  "method": "set_lighting_effect",
  "params": { ...the object in section 1... }
}
```

## 3. Cloud device-shadow form (the path actually used here)

Because the emulator reaches the L920 through the TP-Link cloud, the app wrote the
effect into the cloud IoT **device shadow** as a *desired* state. Captured verbatim:

```json
{
  "reportedChanged": false,
  "reportedChangedPropList": [],
  "state": {
    "desired": {
      "lighting_effect": { ...same fields as section 1... }
    }
  },
  "version": 177
}
```

The cloud then relays `set_lighting_effect` to the device and the device reports back
(`state.reported.lighting_effect`, with `on:true`, `hue:184`, `brightness:50`, etc.).

---

## Field decoding (Aurora)

| Field | Value | Meaning |
|---|---|---|
| `type` | `"sequence"` | colors play as an ordered sequence across segments |
| `display_colors` / `sequence` | 4 × `[H,S,B]` | `[120,100,100]`=green, `[240,100,100]`=blue, `[260,100,100]`=blue-violet, `[280,100,100]`=violet |
| `transition` | `1500` | 1.5 s crossfade between colors |
| `spread` | `7` | how far the color spreads along the strip |
| `direction` | `4` | animation direction |
| `expansion_strategy` | `1` | how colors expand across the segment array |
| `segments` | `[0]` | 0 = apply across the whole strip |
| `brightness` | `100` | effect brightness % |
| `enable` | `1` | effect on |
| `repeat_times` / `duration` | `0` / `0` | loop forever, no fixed duration |
| `id` | `TapoStrip_…` | per-effect identifier |

HSB = Hue 0–360, Saturation 0–100, Brightness 0–100 — matches the static
`predefined_effects.json` color model exactly.

## Cross-check vs. static model

Every field name, type, and the HSB color encoding match the decompiled
`LightingEffectData` bean and `predefined_effects.json`. The capture resolves what
static analysis could not: the **method name is confirmed in use**, the params are
sent **flat** (not wrapped in an inner `lighting_effect` key for the device SMART
call), and the field **order** is as shown.

> Note: a second object, `segment_effect` (name `"universe"`, `enable:0`), was also
> serialized — a separate, disabled per-segment effect, not the Aurora apply.

---

# Second capture — "star" (a *segment* effect, different method)

Applying **"star"** produced a different, simpler object than Aurora. Captured verbatim:

```json
{
  "brightness": 50,
  "custom": 0,
  "enable": 1,
  "display_colors": [[0, 0, 100, 0]],
  "id": "TapoStrip_3yT4igiBxSouTdlEOi3XpK",
  "name": "star"
}
```

## Two distinct effect families on the L920 (RGBIC)

The capture + a DEX string check show the strip has **two separate effect systems
with two different device methods**:

| | Sequence / animated effect | Segment effect |
|---|---|---|
| Example | Aurora | star, universe |
| Device method | `set_lighting_effect` / `get_lighting_effect` | `apply_segment_effect_rule` / `get_segment_effect_rule` |
| Color tuple | `[H,S,B]` (3) | `[H,S,B,0]` (4 — meaning of the 4th value unverified; see below) |
| Fields | type, transition, direction, spread, segments, sequence, repeat_times, duration, … | brightness, custom, enable, display_colors, id, name (no animation params) |
| Reported-state prop | `lighting_effect` | `segment_effect` |

`star` = a single white color (`[0,0,100]` = H0 S0 B100) applied as a segment rule.

### Correction: the 4th color value is not a segment index

Earlier versions of this note said the trailing `0` in each segment color was the
segment index. That was a guess, and a live test on the strip (L920, firmware 1.4.4)
argues against it:

| Payload sent with `apply_segment_effect_rule` | Strip's answer |
|---|---|
| New id `TapoStrip_…`, `custom: 1`, one color | **Rejected**: `PARAMS_ERROR (-1008)` |
| Built-in `star` id, `custom: 0`, three colors `[[0,100,100,0],[0,0,100,0],[240,100,100,0]]` | **Accepted** |
| `star` exactly as captured above | **Accepted** |

After the three-color rule, `get_segment_effect_rule` reported all three colors back
unchanged, each still ending in `0`. If the 4th value were a segment index, three
different colors all at index 0 would conflict. Every segment color observed so far,
from the app and from the strip, ends in `0`.

What the value actually means is **still unverified**. The most likely reading is a
color-temperature slot, where `0` means "use hue/saturation", the same convention as
the `color_temp` field in `set_device_info`. That is an inference, not an observation.

The test also shows that the strip only accepts segment rules on its **built-in
presets**: custom colors are accepted on the `star` preset id, but a newly generated
id is rejected.

**Correction: `star` is a twinkling effect, not static bands.** An earlier version of
this note said red/green/blue on the `star` preset showed as three bands. A closer
look disproved that: with green, red and blue sent, the strip showed **twinkling white
and blue**, not the colors as bands. Segment rules are the app's animated segment
effects. The app's resources name their types: none, stacking, flicker, circulating,
chasing, breathe, bloom. They are not a way to paint fixed colors.

### How segment rules interact with the rest of the strip

Observed on the same L920. "Enabled" is the rule's `enable` field, read back from the
strip after each step.

| Action | Segment rule afterwards |
|---|---|
| `apply_segment_effect_rule` with `enable: 1` | Enabled; also **turns the strip on** and stops a running `lighting_effect` |
| `set_device_info` with hue/saturation | Disabled |
| `set_device_info` with **only brightness** | Disabled |
| `set_lighting_effect` (e.g. Aurora) | Disabled |
| Power off, then on | Still enabled |
| `apply_segment_effect_rule` with `enable: 0` | Disabled; the colors and brightness in that request are **ignored**, so the stored rule keeps its previous colors |

`get_device_info` includes the current rule as `segment_effect`, so the state can be
read without calling `get_segment_effect_rule`. While a rule is enabled, the plain
`hue`/`saturation` in the device info are not what the strip displays.

Related methods also present in the DEX: `set_dynamic_light_effect_rule_enable`,
`edit_dynamic_light_effect_rule`, `get_dynamic_light_effect_rules`,
`set_device_segment` / `get_device_segment`, `music_rhythm`.

---

# Still color bands: the `static` lighting effect

The app's lighting-effect type enum
(`com.tplink.libtpnetwork.IoTNetwork.bean.lightstrip.lightingeffect.model.Type`) has
four values: `RANDOM`, `SEQUENCE`, **`STATIC`**, `PULSE`. Its expansion enum
(`ExpansionStrategy`) has `REPEAT` and `STRETCH`.

Tested on the L920 (firmware 1.4.4) with `set_lighting_effect`, checking the read-back
`lighting_effect.name` and then looking at the strip:

| Payload | Strip |
|---|---|
| `type: "static"` with `display_colors`, `segments: [0]`, `expansion_strategy` 1 or 2, or all 50 segments listed | Replies OK but **keeps its previous effect** (ignored) |
| `type: "sequence"` with `transition: 0`, `duration: 0`, `spread: 1` | Shows **one color at a time** over the whole strip |
| `type: "static"` **plus the sequence fields** (below) | **Adopted; shows still red, white and blue bands** (checked by eye) |

The body that works (`TapoStrip_` + 22 random alphanumerics as `id`):

```json
{
  "custom": 1, "id": "TapoStrip_…", "name": "Agent bands", "enable": 1, "brightness": 100,
  "type": "static", "segments": [0], "expansion_strategy": 1,
  "display_colors": [[0, 100, 100], [0, 0, 100], [240, 100, 100]],
  "sequence":       [[0, 100, 100], [0, 0, 100], [240, 100, 100]],
  "transition": 0, "duration": 0, "direction": 1, "spread": 1, "repeat_times": 0
}
```

**Dimming a running effect.** A plain `set_device_info {brightness}` drops a running
lighting effect. `set_lighting_effect {"brightness": 40, "bAdjusted": 1}` dims the bands
and keeps them, with `bAdjusted` as an **integer**. python-kasa 0.13.0 sends
`"bAdjusted": true` here, and with that the bands were dropped. While an effect runs,
`get_device_info` reports its brightness under `lighting_effect.brightness`. The
top-level `brightness` is the plain light's.

> Method names are confirmed as string literals in the app's DEX; the params objects
> above are confirmed runtime captures. The hook sees the serialized params object,
> not the `{"method":…,"params":…}` envelope (assembled/encrypted separately).

---

# Third capture — "Christmas" (`set_lighting_effect`, `type:"random"`)

Same device method as Aurora (`set_lighting_effect`), but `type:"random"` exercises
the full `LightingEffectData` bean — the range/background/seed fields that `"sequence"`
leaves out. Captured verbatim:

```json
{
  "type": "random",
  "display_colors": [[136,98,100],[350,97,100]],
  "backgrounds": [[136,98,75],[136,0,0],[350,0,100],[350,97,94]],
  "hue_range": [136,146],
  "saturation_range": [90,100],
  "brightness_range": [50,100],
  "init_states": [[136,0,100]],
  "random_seed": 100,
  "fadeoff": 2000,
  "duration": 5000,
  "transition": 0,
  "expansion_strategy": 1,
  "segments": [0],
  "brightness": 100,
  "enable": 1,
  "name": "Christmas",
  "id": "TapoStrip_5zkiG6avJ1IbhjiZbRlWvh"
}
```

Colors: `[136,…]` = green, `[350,…]` = red (Christmas). A `"random"` effect samples
each twinkle's Hue from `hue_range`, Saturation from `saturation_range`, Brightness
from `brightness_range`, seeded by `random_seed`, with `fadeoff`/`duration` timing
and `backgrounds` behind the sparkle.

## `set_lighting_effect` field use by `type` (observed)

| Field | `sequence` (Aurora) | `random` (Christmas) |
|---|---|---|
| `display_colors` | ✓ ordered palette | ✓ palette to draw from |
| `sequence` | ✓ (= display_colors) | — |
| `direction`, `spread` | ✓ | — |
| `hue_range`, `saturation_range`, `brightness_range` | — | ✓ |
| `backgrounds`, `init_states`, `random_seed`, `fadeoff` | — | ✓ |
| `transition` | 1500 | 0 |
| `duration`, `repeat_times` | 0 / 0 | 5000 / — |
| `expansion_strategy`, `segments`, `brightness`, `enable`, `custom`, `name`, `id` | ✓ | ✓ |

This matches the full `LightingEffectData` bean field list recovered statically — now
with observed values for both effect `type`s.
