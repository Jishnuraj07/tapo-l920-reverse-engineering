# L920 / RGBIC light-strip — the "apply lighting effect" wire command

Recovered by decompiling `com.tplink.iot.apk` (Tapo 3.23.114) with JADX.
Static analysis only; no device traffic was captured. Field names are taken from
the Gson bean, so they equal the on-wire JSON keys, but exact runtime values and
the outer secure-passthrough envelope are not proven here.

## Device method

Literal method strings present in the DEX:

- `set_lighting_effect` — apply an effect to the strip
- `get_lighting_effect` — read the current effect
- also: `music_rhythm` (music-reactive mode, heavily referenced), `dynamic_light_effect`

These are Tapo SMART (klap/passthrough) device methods. The app wraps them in its
standard request envelope (`set_device_info` is the base write method in the same layer).

## Payload: the `lighting_effect` object

From `com.tplink.libtapoiotnetwork.bean.lightstrip.params.LightingEffectData`
(the whole set, with types):

| key | type | meaning (cross-referenced with predefined_effects.json) |
|---|---|---|
| `id` | String | effect id (32-char token in the predefined JSON) |
| `name` | String | display name |
| `type` | String | motion type (sequence / random / pulse …) |
| `enable` | int (0/1) | effect on/off |
| `custom` | int (0/1) | user-made vs predefined |
| `brightness` | int | overall brightness |
| `display_colors` | int[][] | foreground colors, each `[h, s, v]` |
| `backgrounds` | int[][] | background colors `[h, s, v]` |
| `sequence` | int[][] | ordered color sequence (SEQUENCE effects) |
| `init_states` | int[][] | per-segment initial colors |
| `direction` | int | scroll direction (FORWARD/REVERSE/PINGPONG/RANDOM) |
| `spread` | int | how far a color spreads across LEDs |
| `transition` | int (ms) | fade time between states |
| `transition_range` | int[] | `[min,max]` randomized transition |
| `duration` | int (ms) | effect duration/delay |
| `fadeoff` | int (ms) | background fade-off time |
| `repeat_times` | int | 0 = loop forever |
| `random_seed` | int | seed for RANDOM effects |
| `segments` | int[] | LED segment boundaries |
| `segment_length` | int | LEDs per segment |
| `expansion_strategy` | int | REPEAT vs STRETCH across strip length |
| `hue_range` | int[] | `[from,to]` hue randomization |
| `saturation_range` | int[] | `[from,to]` saturation randomization |
| `brightness_range` | int[] | `[from,to]` brightness randomization |
| `bAdjusted` | int | internal "adjusted" flag |

This is the device-side mirror of the cloud `predefined_effects.json` schema
(h/s/b, transition, fadeoff, randomSeed, direction, spread, segments,
expansionStrategy, colorSequence, background → the keys above).

## How the app builds it (`ApplyLightingEffectInteractorImpl`, de-obfuscated)

```
apply(DeviceContext ctx, AbstractLightingEffect effect, String module):   // module = "lighting_effects"
    DeviceLightingEffect dev = toDeviceLightingEffect(effect)   // P0/I0: cloud model -> device model
    IOTRequest req = buildRequest(ctx, dev)                     // L0/E0: wraps set_lighting_effect + lighting_effect{...}
    IOTResponse resp = send(req)                                // M0/F0 (suspend)
    checkError(resp); cache(ctx, dev)                           // O0/Q0 + J0
    // executeByPresetIndex(ctx, int): K0/D0 applies a stored preset by index instead of a full object
```

Two transports share this model:
- **Device**: `set_lighting_effect` / `get_lighting_effect` with the object above.
- **Cloud SDK** (`com.tplinkra.lightingeffects.impl.*`): `ListPredefinedEffectsRequest`,
  `RetrievePredefinedEffectRequest`, `Create/Update/Delete CustomizedEffectRequest`,
  etc. — used to fetch the predefined catalog and store user effects.

## Caveats

- The outer secure/passthrough envelope and auth are in the network/klap layer, not decoded here.
- Enum integer meanings (direction, type, expansion_strategy) are inferred from the
  paired cloud model enums (`Direction`, `ExpansionStrategy`), not from a device capture.
- To confirm the exact bytes, capture one effect-apply with a proxy or Frida on a real device.
