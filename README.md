# FLX-Pad

A multitouch DJ controller for iPad that sends **the same MIDI messages as a Pioneer DDJ-FLX4** over Wi-Fi (RTP-MIDI).
The MIDI table comes from Mixxx's official mapping (`res/controllers/Pioneer-DDJ-FLX4.midi.xml`), so Mixxx's FLX4 mapping works as is, stems included.

This is a fork of [Mathr81/flx-pad](https://github.com/Mathr81/flx-pad), translated to English and extended.

## Install the app (SideStore)

**Recommended: the source**, which delivers updates directly in SideStore. In SideStore → Sources → **+**, paste:

```
https://github.com/akaashdash/flx-pad/releases/latest/download/source.json
```

Otherwise, download `FLXPad.ipa` from the latest [release](https://github.com/akaashdash/flx-pad/releases/latest) and open it with SideStore.

Each push to `main` publishes a `v0.1.<n>` release with the IPA and `source.json`.

On first launch, allow access to the **local network** (otherwise no MIDI gets through).

## Connect the iPad to a Windows PC

1. Install **rtpMIDI** (Tobias Erichsen, free) on the PC. The iPad and the PC must be on the same Wi-Fi (preferably 5 GHz).
2. In rtpMIDI: "My Sessions" → **+** → tick the session (its name is the MIDI port name that software sees, e.g. `FLX-Pad`).
3. Start FLX-Pad: the iPad appears under "Directory" → select it → **Connect**. The dot at the top of the app turns green.

## Connect the iPad to a Mac

- **USB cable (preferred, tested on an iPad Air with iPadOS 26):** plug in the iPad, open FLX-Pad on it, then on the Mac
  open **Audio MIDI Setup**, choose **Window → Show Audio Devices** and click **Enable** under the iPad.
  Mixxx then lists the controller as `iPad`; `tools/link_ipad.py` selects a mapping for it and opens Mixxx.
- **Wi-Fi:** in Audio MIDI Setup, open **Window → Show MIDI Studio → Network**, then connect to the iPad.
- **Bluetooth:** tap the status line at the top of FLX-Pad and switch on **Advertise MIDI Service**, then in
  Audio MIDI Setup open **Window → Show MIDI Studio → Bluetooth** and click **Connect** next to the iPad.

## Mix with Mixxx (free)

1. Mixxx **2.6** or later (stems), otherwise 2.4+ for everything else.
2. Preferences → Controllers → the iPad's MIDI port → **Enable** → mapping **Pioneer DDJ-FLX4**.
3. Preferences → Sound Hardware: choose your audio output.

## Stems

In Mixxx, the **STEMS** pad mode gives: pads 1-4 = mute stems, pads 5-8 = per-stem effect, SHIFT + pad = solo.
Mixxx does not separate tracks live: it reads **`.stem.mp4`** files that you prepare in advance with a free Demucs-based tool (e.g. `stemgen`).

## rekordbox

On the **free** plan, rekordbox only accepts Pioneer "Hardware Unlock" devices in PERFORMANCE mode. FLX-Pad does not circumvent this.
On the **Core** plan or higher: Preferences → Controller → MIDI → choose the rtpMIDI port → **MIDI LEARN** to assign the controls.

## Gestures

| Control | Gesture |
|---|---|
| Jog, centre | touch + turn = scratch (SHIFT = fast search) |
| Jog, edge | turn = pitch bend |
| Knobs / faders | drag (relative); **double-tap = centre** (EQ, TEMPO, crossfader…) |
| BROWSE | drag up/down = scroll, tap = PUSH; SHIFT = waveform zoom |
| Pad modes | bottom row = SHIFT + top row on the real FLX4; each pad shows its function |
| BEAT SYNC | long press = sync lock (Mixxx) |

## Limitations

- PAD FX, SMART CFX and the MASTER and PHONES knobs do nothing in mappings that ignore them (shown dimmed).
- In BEAT JUMP, SHIFT + pads 7/8 changes the jump sizes: the pad labels do not follow.
- No separate headphone preview without a 4-output USB sound card (the FLX4 has its own).
- Fader positions are sent when Mixxx asks for them at startup, otherwise on first movement.

Extra mappings (Extended and rekordbox-style) are in [mappings/](mappings/README.md).

## What the pads do (built-in mapping)

The pads are blank, as on the FLX4. Pads are numbered 1-4 on the top row and 5-8 below.
There are four mode buttons, as on the FLX4; holding that deck's SHIFT selects the mode printed underneath.
The button's light stays on for its own mode and blinks for the SHIFT mode. (Pioneer's manual does not
describe these lights, so this has not been checked against the hardware.)

| Mode | Pads 1-8 |
| --- | --- |
| HOT CUE | hot cues 1-8 (SHIFT deletes) |
| BEAT JUMP | back 1, forward 1, back 2, forward 2, back 4, forward 4, back 8, forward 8 beats |
| BEAT LOOP | 1/4, 1/2, 1, 2, 4, 8, 16, 32 beats |
| SAMPLER | samplers 1-4 and 9-12 (deck 2: 5-8 and 13-16) |
| STEMS | 1-4 mute a stem, 5-8 effect on that stem |
| KEY SHIFT | 0, +1, +2, +3, -3, -2, -1, 0 semitones |

## Simulator with Mixxx

The iOS Simulator cannot see the Mac's MIDI ports, so a small bridge relays MIDI for it:

```sh
swift tools/bridge.swift   # start this first, then Mixxx
```

In Mixxx, enable the **FLX-Pad Simulator** controller and choose the **Pioneer DDJ-FLX4** mapping.
In the simulator, SHIFT stays on until tapped again, because a mouse cannot hold two buttons.

## Tests

```sh
xcodegen generate
xcodebuild test -project FLXPad.xcodeproj -scheme FLXPad \
  -destination 'platform=iOS Simulator,name=iPad (A16)' -parallel-testing-enabled NO
```

The UI tests tap and drag most controls and compare the MIDI bytes with Mixxx's FLX4 mapping.
They do not need Mixxx or the bridge.

`BridgeTests` is an end-to-end check, skipped by default. With `swift tools/bridge.swift` and Mixxx
running, and a track loaded on deck 1, run it with:

```sh
TEST_RUNNER_FLXPAD_REAL_BRIDGE=1 xcodebuild test -project FLXPad.xcodeproj -scheme FLXPad \
  -destination 'platform=iOS Simulator,name=iPad (A16)' -only-testing:FLXPadUITests/BridgeTests
```

## Local build (macOS)

```sh
brew install xcodegen && xcodegen generate && open FLXPad.xcodeproj
```
