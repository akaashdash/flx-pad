# Mixxx mappings

The app always sends the same MIDI; the mapping chosen in Mixxx decides what it does.
Set the app's switch to match.

| App | Mapping in Mixxx | Status |
| --- | --- | --- |
| Built-in | Pioneer DDJ-FLX4 (ships with Mixxx) | play, headphone cue, beat loop and hot cues checked in Mixxx |
| Extended | FLX-Pad Extended | [ElHanko's](elhanko/SOURCE.md), not yet tried with this app |
| rekordbox | FLX-Pad rekordbox-style | logic tested with a stand-in, not yet tried in Mixxx |

## Install

```sh
tools/install_mappings.sh            # add --chains for Extended's Beat FX
```

Then restart Mixxx and pick the mapping under Preferences > Controllers.

## rekordbox-style, compared with ElHanko's Basic

| Control | What it does |
| --- | --- |
| PAD FX 1 | held: echo 1/4, 1/2, 1, reverb, flanger, phaser, low-pass, crush |
| PAD FX 2 | held: loop roll 1/16, 1/8, 1/4, 1/2, trans 1/4, 1/2, brake, spinback |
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
node --test mappings/tests/*.cjs
```
