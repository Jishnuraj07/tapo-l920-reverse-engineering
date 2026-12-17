# Tapo L920 — REA analysis notes

Source: `TP-Link+Tapo_3.23.114_APKPure.xapk` → base APK `com.tplink.iot.apk`
(SHA-256 `38f73555a6eb732514739ac8615ef99c02feee3875bbc4cb0d7741dc8c41702a`).
Signed by TP-Link (v2/v3/v3.1, rotation to "TP-Link Systems Inc." 2025), Play source stamp present.
Decompiled with JADX 0.8.0 (Java 21). Static analysis only — the app was never run.

## Headline finding

There is **almost no L920-only code**. The L920 is handled as one member of the
RGBIC light-strip family **L900 / L901 / L920 / L930**. The only L920-specific
artifacts are:

- Images: `iot_physical_l920.webp`, `ic_fw_l920.webp`, `l920_category_new.webp`
- Model-string entries in registries (literal `"L920"` in classes 3/6/14/17),
  e.g. a device-discovery label `getCombinedL920EntryDevices(...)` that sits
  beside the same method for every other model (L900, L930, L535, L610, P400…).

Everything that actually controls the strip — colors, effects, protocol — is the
**shared light-strip code**, so that is "the L920 part".

## The lighting-effects pipeline (what the L920 mainly does)

Effect **data model** (matches the shipped `predefined_effects.json`):
- `com.tplink.libtpnetwork.IoTNetwork.bean.lightstrip.lightingeffect.model.PredefinedEffect`
- `...lightstrip.lightingeffect.model.CustomizedEffect`
- cloud/abstract model: `com.tplinkra.lightingeffects.model.AbstractLightingEffect`

Effect **controller**: `com.tplink.hellotp.features.device.detail.light.common.KasaLightingEffectsRepository`
(method names obfuscated: `g0` = applyLightEffect, `h0`/`k0` = fetch/list,
`c0..m0` = predefined/custom effect comparators/sort keys).

**Apply flow** (decompiled `g0`, de-obfuscated reading):

```
applyLightEffect(AbstractLightingEffect effect, Continuation k):   // suspend fn
    DeviceContext ctx = getDeviceContext()
    if (ctx == null) return
    // hand the effect to the domain interactor under the module tag "lighting_effects"
    IOTResponse resp = mApplyLightingEffectInteractor.w0(ctx, effect, "lighting_effects", k)
    if (!isLocalHandled(ctx, resp)) IOTUtils.checkError(resp)
    // log "applyLightEffect: Failure: ..." on error
    mClientManager.refresh()   // a6()
```

So the UI builds a `PredefinedEffect`/`CustomizedEffect`, wraps it as an
`AbstractLightingEffect`, and the interactor sends it to the device/cloud under
the `"lighting_effects"` module. The reply is an `IOTResponse`.

## Other relevant classes

- `com.tplink.libtpnetwork.IoTNetwork.bean.colorbulb.LightEffectRuleBean`,
  `...result.LightEffectRuleResult`,
  `com.tplink.libtapoiotnetwork.bean.colorbulb.LightEffectEnableBean` — on-wire
  request/response beans for effect rules and enable/disable.
- `com.tplink.libtpnetwork.enumerate.RuleLightEffectChangeMode` — effect change modes.
- UI: `LightEffectConfigActivity`, `LightEffectViewModel`,
  `FragmentLightStripLightEffectsBinding`, `ColorLightEffectView`,
  edit dialogs (`LightEffectColorEditDialog`, `LightEffectShiftStyleDialog`,
  `LightEffectTimeDialog`).

## Built-in effects (from the app's predefined_effects.json; the file itself is not redistributed)

11 effects, each with HSB color registry, timing (transition/delay/randomSeed),
motion (direction, spread, expansionStrategy) and LED segment ranges:
Flash, Raindrop, Rainbow, Haunted Mansion, Spring, Flicker, Ocean, Icicle,
Cauldron, Romance. Preview image URLs point at `assets-staging.tplinkra.com` (staging bucket).

## Not done / limits

- The exact on-wire JSON command for "apply effect" (field names/method string)
  is inside the interactor + bean classes; not fully decompiled here.
- The `getCombinedL920EntryDevices` owning class wasn't resolved (trace-label
  string; owner not adjacent in DEX).
- Native libraries (`config.armeabi_v7a.apk`) not analyzed.
- Static only; no device traffic captured.
