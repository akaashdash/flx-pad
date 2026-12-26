# Mixxx mappings

The app always sends the same MIDI; the mapping chosen in Mixxx decides what it does.
Set the app's switch to match.

| App | Mapping in Mixxx | Status |
| --- | --- | --- |
| Built-in | Pioneer DDJ-FLX4 (ships with Mixxx) | checked in Mixxx by `tools/test_all.py` |
| Extended | FLX-Pad Extended | [ElHanko's](elhanko/SOURCE.md); checked in Mixxx, except its Beat FX and stems |
| rekordbox | FLX-Pad rekordbox-style | checked in Mixxx by `tools/test_all.py` |

## Install

Quit Mixxx first, so it cannot overwrite the copied files when it closes.

```sh
tools/install_mappings.sh            # add --chains for Extended's Beat FX
```

Then open Mixxx and pick the mapping under Preferences > Controllers.

Extended's Beat FX picks presets by position: after `--chains`, open Preferences > Effects and drag
`01_` to `14_` to the top of the chain preset list, in order.

## rekordbox-style, compared with ElHanko's Basic

| Control | What it does |
| --- | --- |
| PAD FX 1 | held: echo 1/4, 1/2, 1, reverb, flanger, phaser, low-pass, crush |
| PAD FX 2 | held: loop roll 1/16, 1/8, 1/4, 1/2, trans 1/4, 1/2, brake, spinback |
| BEAT JUMP pads 7 / 8 | back / forward 32 beats (Mixxx's own mapping: 8), as in Extended |
| BEAT arrows | halve / double the effect time; SHIFT moves between effect slots |
| CUE/LOOP CALL | resizes a running loop, otherwise jumps to the previous / next hot cue |
| BEAT SYNC | press to lock, press again to release |
| SHIFT + BEAT SYNC | tempo range 6, 10, 16 %, wide |
| MASTER / PHONES | main and headphone volume |

Change the Pad FX in `rekordbox-style/`, then run `uv run --no-project tools/build_mappings.py`.

Known limits:

- Pad FX load effects by their position in Preferences > Effects. Reordering or hiding effects
  there changes what the pads do; the numbers are at the top of the script.
- Pad FX use effect units 2 (deck 1) and 3 (deck 2).
- Effect sounds differ from rekordbox. There is no Smart Fader and no live stem splitting.

## Tests

```sh
uv run --no-project tools/test_all.py         # mapping logic, then all three mappings in Mixxx
uv run --no-project tools/test_all.py --app   # also the app's tests in the simulator
```

The Mixxx checks read settings, not sound. They close and reopen Mixxx, and restore its settings.

## Shift functions that differ from rekordbox

Skipped on purpose. Do not rely on the app's behaviour for these when moving to rekordbox.

| Control | rekordbox | Here |
| --- | --- | --- |
| SHIFT + PLAY | stutter from the temporary cue (could be added) | nothing |
| SHIFT + headphone CUE | tap tempo (could be added) | quantize (Built-in); the other mappings have their own action |
| SHIFT + CUE/LOOP CALL | delete or save a cue or loop | jumps 32 beats |
| SHIFT + 4 BEAT/EXIT | set the nearest loop as active | the mapping's own loop action |
| SHIFT + LOAD | sort the track list | differs |
| SMART CFX, with or without SHIFT | on/off, change effect | nothing |
| SHIFT + faders | fader start | not in the app |
