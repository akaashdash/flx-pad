# Mixxx mappings

The app always sends the same MIDI; the mapping chosen in Mixxx decides what it does.
Set the app's switch to match.

The MIDI is the real DDJ-FLX4's, taken from AlphaTheta's MIDI list: see
[docs/FLX4-REFERENCE.md](../docs/FLX4-REFERENCE.md), and "Where the app differs from the board" below.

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
| BEAT JUMP pads 7 / 8 | back / forward 8 beats, as in rekordbox (Basic and Extended: 32) |
| HOT CUE | eight cues, no banks: pressing HOT CUE again changes nothing (Basic and Extended: four banks) |
| SHIFT + PLAY | play / pause, as in rekordbox (Basic and Extended: plays backwards while held) |
| SHIFT + LOAD | LOAD 2 enlarges the library and back, LOAD 1 does nothing (Basic: LOAD 1 enlarges, LOAD 2 opens a folder) |
| SHIFT + BROWSE press | moves between the tree and the track list, like the plain press (Basic: nothing) |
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
- Effect sounds differ from rekordbox, and there is no live stem splitting.
- Pad FX: one effect per deck at a time, the newest pad wins (rekordbox runs several at once), and
  the SHIFT pads repeat the plain ones (rekordbox has 16 effects per mode). rekordbox's own default
  effects are not documented, so the pads are this project's choice.
- Beat FX: FX SELECT steps through Mixxx's effects, not rekordbox's list. SHIFT + FX ON/OFF switches
  the effects off without rekordbox's Release FX. SHIFT + BEAT arrows move between Mixxx's three
  effect slots; in rekordbox they choose BPM Auto and BPM Tap.
- A single LOAD waits 0.4 s for a second press (Instant Doubles) before it loads.
- BROWSE press does not open or close folders.

## Known gaps: on the board, not in the app

None of the three mappings uses these, so the app's layout leaves them out:

- MASTER CUE (master sound in the headphones): use HEAD MIX instead.
- SMART FADER.
- MIC LEVEL, and the rear MIC ATT. and Android MONO/STEREO switch.

Fader start (SHIFT + channel fader or crossfader) needs no new control, but is not done yet: the
app does not send it and no mapping binds it.

## Where the app differs from the board

- FX CH SELECT is two buttons, CH1 and CH2, instead of one switch. Lit together they are the
  CH1&CH2 position; the last lit one cannot be switched off. The messages are the switch's.
- BEAT SYNC sends nothing until it is let go, as on the board. Held for a second it sends the
  long-press note at that moment; when the board sends it is not documented.
- The app answers Mixxx's position query with the FX CH SELECT position as well as the knobs and
  faders. What the board answers is not documented.
- 4 BEAT/EXIT, CUE/LOOP CALL, LOAD, FX SELECT and the BEAT arrows stay dark: the software cannot
  light them. Whether the board lights any of them by itself is not documented.
- While SHIFT is held the buttons and pads keep showing their plain lights; the board also has
  lights on the SHIFT notes, and how it shows them is not documented.
- A mode button blinks while its SHIFT mode is on, as on the DDJ-400; not documented for the FLX4.

## Tests

```sh
uv run --no-project tools/test_all.py         # mapping logic, then all three mappings in Mixxx
uv run --no-project tools/test_all.py --app   # also the app's tests in the simulator
```

Most Mixxx checks read settings; `checks_audio.py` records the main mix and measures it (not the
headphone output). The checks close and reopen Mixxx, and restore its settings.

## Shift functions that differ from rekordbox

The "Here" entries were checked in Mixxx, except SHIFT + LOAD on deck 2 and in Built-in, which come
from reading the mapping, and rekordbox-style's SHIFT + PLAY and SHIFT + LOAD, whose checks in
`tools/probe` were written with the change and have to be run. Do not rely on them when moving to
rekordbox.

| Control | rekordbox | Here |
| --- | --- | --- |
| SHIFT + PLAY | play / pause, like PLAY | rekordbox-style: the same. Built-in and Extended: plays backwards while held |
| SHIFT + headphone CUE | tap tempo | rekordbox-style: tap tempo. Built-in: quantize. Extended: quantize, or key lock if held |
| SHIFT + CUE/LOOP CALL | delete or save a cue or loop | jumps 32 beats |
| SHIFT + 4 BEAT/EXIT | set the nearest loop as active | Built-in: restart the loop, stopped. Extended: vinyl mode. rekordbox-style: nothing |
| SHIFT + LOAD | LOAD 1: Related Tracks. LOAD 2: enlarges the browser | Built-in: nothing. Extended: LOAD 1 enlarges the library, LOAD 2 opens a folder. rekordbox-style: LOAD 2 enlarges the library, LOAD 1 nothing |
| SHIFT + BEAT arrows | BPM Auto / BPM Tap for Beat FX | Built-in and Extended: nothing. rekordbox-style: previous / next effect slot |
| SHIFT + FX ON/OFF | Beat FX off, with Release FX | all three: effects off, no Release FX |
| SHIFT + BEAT JUMP pads 7 / 8 | fewer / more beats per pad | Built-in: changes the jump size. Others: nothing |
| SHIFT + KEY SHIFT or KEYBOARD pads 7 / 8 | pitch range up / down | not done |
| SMART CFX | on/off; SHIFT changes the effect | Built-in: nothing. Others: as rekordbox, using Mixxx's filter effects |
| SHIFT + faders | fader start | not in the app |
| Hot cue pad on a paused deck | plays on from the cue (unless rekordbox's GATE preference is set) | Extended and rekordbox-style: plays while held, then returns |

## Behaviour worth knowing

- **Built-in:** Beat FX SELECT, ON and SHIFT + LEVEL do nothing until a BEAT arrow has highlighted a slot.
- **Extended:** pressing HOT CUE while already in Hot Cue mode switches to another bank of cues.
- **Extended:** vinyl mode starts off, so touching the platter does not scratch a playing track until
  SHIFT + 4 BEAT/EXIT.
- **Built-in:** the pad of a hot cue holding a saved loop is dark while that loop runs, and lights
  again when you leave it.
- **All three:** if you left a loop that ends ahead of where you are, IN moves its start and
  switches it straight back on. Extended and rekordbox-style then show IN blinking alone, as
  when adjusting the start, until you press OUT or leave the loop.
- **Extended and rekordbox-style:** during a loop, SHIFT + IN or OUT (not the plain button, as in
  rekordbox) lets the jog wheel move that end of the loop.
