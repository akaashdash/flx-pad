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

Most Mixxx checks read settings; `checks_audio.py` records the main mix and measures it (not the
headphone output). The checks close and reopen Mixxx, and restore its settings.

## Shift functions that differ from rekordbox

The "Here" entries were checked in Mixxx, except SHIFT + LOAD on deck 2 and in Built-in, which come from reading the mapping. Do not rely on them when moving to rekordbox.

| Control | rekordbox | Here |
| --- | --- | --- |
| SHIFT + PLAY | stutter from the temporary cue (could be added) | plays backwards while held |
| SHIFT + headphone CUE | tap tempo | rekordbox-style: tap tempo. Built-in: quantize. Extended: quantize, or key lock if held |
| SHIFT + CUE/LOOP CALL | delete or save a cue or loop | jumps 32 beats |
| SHIFT + 4 BEAT/EXIT | set the nearest loop as active | Built-in: restart the loop, stopped. Extended: vinyl mode. rekordbox-style: nothing |
| SHIFT + LOAD | sort the track list | Built-in: nothing. Others: LOAD 1 enlarges the library |
| SMART CFX | on/off; SHIFT changes the effect | Built-in: nothing. Others: as rekordbox, using Mixxx's filter effects |
| SHIFT + faders | fader start | not in the app |

## Behaviour worth knowing

- **Built-in:** Beat FX SELECT, ON and SHIFT + LEVEL do nothing until a BEAT arrow has highlighted a slot.
- **Extended and rekordbox-style:** pressing HOT CUE while already in Hot Cue mode switches to another bank of cues.
- **Extended:** vinyl mode starts off, so touching the platter does not scratch a playing track until
  SHIFT + 4 BEAT/EXIT.
- **Built-in:** the pad of a hot cue holding a saved loop is dark while that loop runs, and lights
  again when you leave it.
- **All three:** if you left a loop that ends ahead of where you are, LOOP IN moves its start and
  switches it straight back on. Extended and rekordbox-style then show LOOP IN blinking alone, as
  when adjusting the start, until you press LOOP OUT or leave the loop.
