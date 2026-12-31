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
| SHIFT + BEAT JUMP pads 7 / 8 | all eight pads jump half / twice as far, from 1/8 to 128 beats (Basic: nothing) |
| HOT CUE | eight cues, no banks: pressing HOT CUE again changes nothing (Basic and Extended: four banks) |
| HOT CUE pad on a paused deck | plays on from the cue (Basic and Extended: plays while held, then returns) |
| SAMPLER | deck 1's pads play samplers 1-8 and deck 2's 9-16, lights too (Basic: 1-4 and 9-12, 5-8 and 13-16) |
| SHIFT + KEY SHIFT pads 7 / 8 | all eight pads a semitone higher / lower; the deck's key stays until a pad is pressed (Basic: nothing) |
| KEYBOARD | the first pad pressed chooses its hot cue, and a pad without one first sets it where the deck is; SHIFT + HOT CUE to choose again; SHIFT + pads 7 / 8 a semitone higher / lower (Basic: SHIFT + pad chooses) |
| IN / OUT during a loop | the jog wheel moves that end of the loop until the button is pressed again, or for 5 s (Basic: SHIFT + IN / OUT) |
| SHIFT + PLAY | play / pause, as in rekordbox (Basic and Extended: plays backwards while held) |
| SHIFT + LOAD | LOAD 2 enlarges the library and back, LOAD 1 does nothing (Basic: LOAD 1 enlarges, LOAD 2 opens a folder) |
| BROWSE press | moves between the tree and the track list; from the tree it also opens the folder there, with SHIFT closes it (Basic: only moves, SHIFT nothing) |
| BEAT arrows | halve / double the effect time; SHIFT moves between effect slots |
| CUE/LOOP CALL | resizes a running loop, otherwise jumps to the previous / next hot cue |
| SHIFT + CUE/LOOP CALL | right saves a hot cue, left deletes the one just called up (Basic: jumps 32 beats) |
| SHIFT + channel fader or crossfader | fader start: plays from the cue point, and goes back to it (Basic: nothing) |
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
- BROWSE press opens and closes folders with Mixxx's right and left arrow keys, which do more than
  rekordbox: on a folder that is already open the press goes to its first entry, and SHIFT + press on
  anything but an open folder goes to the folder it is in. The check in Mixxx sees the key go
  down, not what the tree then shows.
- Rekordbox keeps memory cues apart from hot cues; Mixxx has only hot cues. So SHIFT + CUE/LOOP
  CALL right saves into the first free hot cue of the eight: the cue point when the deck waits on
  it, or the loop while one plays, and nothing otherwise. SHIFT + CUE/LOOP CALL left deletes the
  hot cue that CUE/LOOP CALL last went to, as long as the deck still waits on it.
- Pioneer does not say how far SHIFT + pads 7 / 8 move things. Here: BEAT JUMP halves or doubles,
  KEY SHIFT and KEYBOARD move one semitone, and no pad goes below -12 or above +12. Each deck
  and each of the two pitch modes keeps its own setting, and it is not shown anywhere.
- KEYBOARD: SHIFT + pads 1-6 do nothing. Pioneer's manual says they delete the hot cue, its
  hardware diagram shows nothing there.
- Fader start plays a paused deck from its cue point when the fader leaves the bottom (or the
  crossfader leaves the other side) with SHIFT held, and sends a playing deck back to the cue point
  when it returns. rekordbox's preference that switches fader start off is not there.

## Known gaps: on the board, not in the app

None of the three mappings uses these, so the app's layout leaves them out:

- MASTER CUE (master sound in the headphones): use HEAD MIX instead.
- SMART FADER.
- MIC LEVEL, and the rear MIC ATT. and Android MONO/STEREO switch.

Fader start needs no control of its own: with SHIFT held, the channel faders and the crossfader send
the board's fader start messages after their position. Only rekordbox-style uses them.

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
- Fader start is sent with either SHIFT button held, as a short press, after the fader's position.
  Pioneer documents the messages, not which SHIFT counts or how long the note stays on.

## Tests

```sh
uv run --no-project tools/test_all.py         # mapping logic, then all three mappings in Mixxx
uv run --no-project tools/test_all.py --app   # also the app's tests in the simulator
```

Most Mixxx checks read settings; `checks_audio.py` records the main mix and measures it (not the
headphone output). The checks close and reopen Mixxx, and restore its settings.

## Shift functions that differ from rekordbox

The "Here" entries were checked in Mixxx by `tools/probe`. Do not rely on them when moving to
rekordbox.

| Control | rekordbox | Here |
| --- | --- | --- |
| SHIFT + PLAY | play / pause, like PLAY | rekordbox-style: the same. Built-in and Extended: plays backwards while held |
| SHIFT + headphone CUE | tap tempo | rekordbox-style: tap tempo. Built-in: quantize. Extended: quantize, or key lock if held |
| SHIFT + CUE/LOOP CALL | delete or save a cue or loop | rekordbox-style: right saves a hot cue, left deletes the one just called up. Built-in and Extended: jumps 32 beats |
| SHIFT + 4 BEAT/EXIT | set the nearest loop as active | Built-in: restart the loop, stopped. Extended: vinyl mode. rekordbox-style: nothing |
| SHIFT + LOAD | LOAD 1: Related Tracks. LOAD 2: enlarges the browser | Built-in: nothing. Extended: LOAD 1 enlarges the library, LOAD 2 opens a folder. rekordbox-style: LOAD 2 enlarges the library, LOAD 1 nothing |
| SHIFT + BEAT arrows | BPM Auto / BPM Tap for Beat FX | Built-in and Extended: nothing. rekordbox-style: previous / next effect slot |
| SHIFT + FX ON/OFF | Beat FX off, with Release FX | all three: effects off, no Release FX |
| SHIFT + BEAT JUMP pads 7 / 8 | fewer / more beats per pad | Built-in: changes the jump size. rekordbox-style: halves / doubles all eight pads. Extended: nothing |
| SHIFT + KEY SHIFT or KEYBOARD pads 7 / 8 | pitch range up / down | rekordbox-style: all eight pads a semitone up / down. Built-in: SHIFT + KEY SHIFT pads raise or lower the key by 1 to 4 semitones. Extended: nothing |
| SMART CFX | on/off; SHIFT changes the effect | Built-in: nothing. Others: as rekordbox, using Mixxx's filter effects |
| SHIFT + faders | fader start | rekordbox-style: plays from the cue point, and back to it. Built-in and Extended: nothing |
| SHIFT + BROWSE press | to the tree or the track list, and closes a folder | rekordbox-style: the same, with Mixxx's left arrow key. Built-in: moves the focus. Extended: nothing |
| Hot cue pad on a paused deck | plays on from the cue (unless rekordbox's GATE preference is set) | rekordbox-style: plays on. Extended: plays while held, then returns |
| Sampler pads | deck 1: slots 1-8, deck 2: slots 9-16 | rekordbox-style: the same. Built-in and Extended: deck 1 samplers 1-4 and 9-12, deck 2 samplers 5-8 and 13-16 |
| IN / OUT during a loop | the jog wheel moves that end | rekordbox-style: the same. Extended: with SHIFT held |

## Behaviour worth knowing

- **Built-in:** Beat FX SELECT, ON and SHIFT + LEVEL do nothing until a BEAT arrow has highlighted a slot.
- **rekordbox-style:** the spinback pad runs back about four seconds of music in just under a second
  and then stands still. The brake pad takes about three seconds to stop. Both only act while held:
  letting go plays on, also after a standstill. (Mixxx 2.6.1's own spinback speeds up for as long
  as it is held, so the mapping does not use it. The four seconds are a choice, not Pioneer's.)
- **rekordbox-style and Extended:** on starting up, the mapping touches and lets go of each platter
  once inside Mixxx. Without that, Mixxx 2.6.1's brake reads a value it has not set yet, and a brake
  pressed before the first scratch could stop at once or freeze both decks.
- **Extended:** pressing HOT CUE while already in Hot Cue mode switches to another bank of cues.
- **Extended:** vinyl mode starts off, so touching the platter does not scratch a playing track until
  SHIFT + 4 BEAT/EXIT.
- **Built-in:** the pad of a hot cue holding a saved loop is dark while that loop runs, and lights
  again when you leave it.
- **All three:** if you left a loop that ends ahead of where you are, IN moves its start and
  switches it straight back on. Extended and rekordbox-style then show IN blinking alone, as
  when adjusting the start, until you press OUT or leave the loop.
- **Extended:** during a loop, SHIFT + IN or OUT (not the plain button, as in rekordbox and
  rekordbox-style) lets the jog wheel move that end of the loop.
- **rekordbox-style:** IN during a loop no longer moves the loop's start to where you are; it hands
  the start to the jog wheel. SHIFT + IN and OUT do nothing.
