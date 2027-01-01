# FLX-Pad

A multitouch DJ controller for iPad that sends **the same MIDI messages as a Pioneer DDJ-FLX4** to a Mac
over the USB cable. Mixxx's own FLX4 mapping works with it as is, stems included, and this project adds
two more mappings: one that behaves like rekordbox, and ElHanko's extended one.

It is for learning the board without owning one: the layout, the pads (blank, as on the FLX4), the SHIFT
functions and the lights follow AlphaTheta's documents ([docs/FLX4-REFERENCE.md](docs/FLX4-REFERENCE.md)).

This is a fork of [Mathr81/flx-pad](https://github.com/Mathr81/flx-pad), translated to English and extended.

## What you need

- An iPad with iPadOS 16 or later (tested on an iPad Air with iPadOS 26) and its USB cable.
- A Mac with Xcode and [Mixxx](https://mixxx.org) 2.6 or later.
- A free Apple ID. No paid developer account, and nothing from outside Apple's own tools.

## Set it up

[docs/INSTALL.md](docs/INSTALL.md) has every step. In short, with the iPad on the cable:

```sh
git clone https://github.com/akaashdash/flx-pad.git && cd flx-pad
tools/setup.sh                                        # the app onto the iPad, the mappings into Mixxx
uv run --no-project tools/link_ipad.py rekordbox      # Mixxx, with the iPad on that mapping
```

Between the two, in **Audio MIDI Setup** on the Mac: **Window → Show Audio Devices**, and **Enable** under
the iPad. The dot at the top of the app turns green once Mixxx answers. Set the switch at the top of the
app to the mapping chosen in Mixxx (Preferences → Controllers → **iPad**).

With a free Apple ID the app runs for 7 days; `tools/install_on_ipad.sh` renews it.

### Settings on the iPad worth changing

- **Settings → Multitasking & Gestures → Four & Five Finger Gestures: off.** Otherwise iPadOS takes four
  fingers moving together (four faders, say) as its own gesture and the app shrinks away.
- **Guided Access** (Settings → Accessibility) keeps the Dock from rising over the board when a hand
  slips in from the bottom edge.

### Wi-Fi

The app also offers itself as a network MIDI device (in Audio MIDI Setup: Window → Show MIDI Studio →
Network), which is why it asks for the local network on first launch. That link is not tested here.

## The three mappings

| Switch in the app | Mapping in Mixxx | What it is |
| --- | --- | --- |
| Built-in | Pioneer DDJ-FLX4 | ships with Mixxx |
| rekordbox | FLX-Pad rekordbox-style | the pads, SHIFT functions and lights behave as rekordbox does with the board |
| Extended | FLX-Pad Extended | [ElHanko's](mappings/elhanko/SOURCE.md) mapping, with more effects and stem controls |

[mappings/README.md](mappings/README.md) describes each control of each.

## Stems

In Mixxx, the **STEMS** pad mode gives: pads 1-4 = mute stems, pads 5-8 = per-stem effect, SHIFT + pad = solo.
Mixxx does not separate tracks live: it reads **`.stem.mp4`** files that you prepare in advance with a free Demucs-based tool (e.g. `stemgen`).

## rekordbox

On the **free** plan, rekordbox only accepts Pioneer "Hardware Unlock" devices in PERFORMANCE mode. FLX-Pad does not circumvent this.
On the **Core** plan or higher: Preferences → Controller → MIDI → choose the iPad → **MIDI LEARN** to assign the controls.

## Gestures

| Control | Gesture |
|---|---|
| Jog, centre | touch + turn = scratch (SHIFT = fast search) |
| Jog, edge | turn = pitch bend |
| Knobs / faders | drag (relative); **double-tap = centre** (EQ, TEMPO, crossfader…) |
| BROWSE | drag up/down = scroll, tap = PUSH; SHIFT = waveform zoom |
| Pad modes | four buttons, as on the FLX4; hold that deck's SHIFT for the mode printed underneath |
| BEAT SYNC | long press = sync lock (Mixxx) |

## Limitations

- PAD FX, SMART CFX and the MASTER and PHONES knobs do nothing in mappings that ignore them (shown dimmed).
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

## Development

```sh
brew install xcodegen && xcodegen generate && open FLXPad.xcodeproj
```

- [docs/TESTING.md](docs/TESTING.md): the tests, from mapping logic to a real iPad on the cable, and what
  was measured there.
- [docs/FLX4-REFERENCE.md](docs/FLX4-REFERENCE.md): the board's controls and MIDI, from AlphaTheta's documents.
- `tools/`: the test runners, the mapping builder and installer, the simulator bridge.

## Licence

The original project carries no licence, so neither does this fork's app code: ask before reusing it
elsewhere. ElHanko's mapping in `mappings/elhanko` has [its own](mappings/elhanko/LICENSE).
