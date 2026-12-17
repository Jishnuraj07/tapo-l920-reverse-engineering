# L920 music mode ("music rhythm"): the local protocol

The Tapo app's music mode listens on the phone's microphone and streams what it hears
to the strip. The strip doesn't do any audio work itself: the phone decides each frame's
color and brightness, then sends it to the strip over a small encrypted UDP channel.
This was recovered statically from the Android app (v3.23.114). It was then confirmed
by driving a real L920 (firmware 1.4.4) from a PC, which the strip accepted and
rendered. Everything below is written in my own words. No app code or assets are
included.

## Where it lives in the app

- Package `com.tplink.iot.musicphonerhythm`: the music-mode screen and its plumbing.
- One class holds the device calls; a capture thread reads the microphone. A native
  library (`MusicRhythmJni`) turns audio into a beat/volume result.
- A frame builder, an AES helper and a UDP sender sit beside them.
- The DEX also mentions `music_rhythm_spotify_receive`, which suggests TP-Link has its own
  Spotify hook. It wasn't explored.

## Control calls (ordinary device API, over the normal KLAP session)

| Method | Use |
|---|---|
| `get_music_rhythm_crypto` | Returns a fresh session: a base64 AES `key` and `iv` (16 bytes each), the UDP `port` (56700 here) and a `timeout` (1440). |
| `start_music_rhythm` / `stop_music_rhythm` | Enter and leave music mode. |
| `get_music_rhythm_mode` | e.g. `{"mode": "single_lamp"}` |
| `get_music_rhythm_global_config` | Base brightness, a default hue/saturation, single-color on/off. |
| `get_support_music_rhythm_modes`, `enter_music_rhythm_page` | Used by the app's screen. |

The component list advertises `music_rhythm` with a version (3 on this L920), and that
version selects the frame format below.

## Frames (UDP to the strip, port from the crypto call)

Each frame is one JSON request, encrypted, behind a 16-byte header.

**Payload:**
- `{"method":"play_music_rhythm","params":{...}}`, encrypted with AES-CBC and PKCS7
  padding using the session key and iv.
- The ciphertext is base64-encoded the way Android's `Base64.DEFAULT` does it: lines of
  76 characters, each ending in a newline. Python's `base64.encodebytes` gives exactly this.

**Header**, all big-endian:

| Bytes | Value |
|---|---|
| 0 | 1 |
| 1 | 0 |
| 2-3 | payload length |
| 4 | 1 |
| 5 | 0 |
| 6-7 | 0 |
| 8-11 | sequence number, counting up from 1 |
| 12-15 | CRC32 |

To fill in bytes 12-15: write the fixed placeholder `0xAE39D045` there first, take a
CRC32 of the whole packet (header plus payload), then overwrite those bytes with the result.

**Params:**
- Version 3: `{"color_state": [hue, saturation, brightness, 0], "delta_db": 100}`
- Version 4 and up: `{"type": "energy", "volume": 0-100, "color_state": [h, s, b, 0]}`.
  The v3 strip accepted this format too.

What the strip turned out to be strict about (each found by trying it on the strip):
- Field names must be snake_case. `colorState` / `deltaDb` were ignored.
- The fourth color value must be a number. With `null`, the strip stayed on its old look.
- Each frame is a fade target, not an instant set. At about 5 frames per second the
  strip breathes smoothly. At 20 per second it flickers.

## How the app drives it

The app sends a frame only when it hears a beat. It steps the color each beat, and
brightness scales with the configured base brightness. Its effect list (energy,
separate, dynamic_rhythm, soft_rhythm, rolling, jump, breathe) is app-side styling of
those frames. The session is refreshed well before its timeout.

## A PC version

[tapo-kasa-mcp](https://github.com/Jishnuraj07/tapo-kasa-mcp) implements this as the
`music_sync` tool and `tapo-kasa-mcp music` command. It records the PC's own speaker
output instead of a microphone and tracks the tempo, so flashes stay on the beat. A
loudness glow fills the gaps between beats. Checked by eye with Spotify on a Bluetooth
speaker.
