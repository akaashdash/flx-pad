# DDJ-FLX4 reference: the real board with rekordbox, and how FLX-Pad differs

What a real Pioneer DJ DDJ-FLX4 sends, lights and does with rekordbox, taken from the maker's
documents, then compared with the app (`FLXPad/`) and the rekordbox-style Mixxx mapping.

## 1. How this was made, and what was verified

- **Read in full:** the five-page FLX4 MIDI list, the 165-page FLX4 manual, the four-page rekordbox
  hardware diagram. Page 2 of the MIDI list and pages 2-4 of the diagram were also rendered to
  images and read by eye, because their text layer comes out scrambled.
- **Read in part:** the rekordbox 7.1.4 manual (PERFORMANCE mode, pages 124-140 and 150-190), the
  rekordbox Pad Editor guide (all 14 pages), the DDJ-400 MIDI list (footnotes and deck rows only).
- **Read, not run:** every "what we do" entry comes from reading the source files at the lines
  given. Nothing in this document was checked in Mixxx, in the simulator or on a real FLX4. No
  real FLX4 and no rekordbox were available.
- **Run:** only the small scripts in `build/reference/tools/` that turn the PDFs into text and
  images, and the mapping XML into rows.
- **Line numbers** are those of the working tree on 2026-12-30. Other work was going on in the
  tree at the same time, so check a line before relying on it.
- Anything the documents do not say is marked **UNKNOWN** and listed in section 10.
- Every quotation was looked up again in the extracted text with
  `build/reference/tools/checkquotes.py`, which prints the document and page each one is found on
  (`build/reference/text/quote_check.txt`). Pages whose content is a picture were rendered and
  read by eye: IM p.58, 68, 69, 70, 124, 125, 127 and RB p.128, 177, 178, 182.

### Sources

Local copies are in `build/reference/pdf/`, their text in `build/reference/text/`.

| Tag | Document | From |
| --- | --- | --- |
| ML | "DDJ-FLX4 List of MIDI messages", Ver 1.0, 5 pages, © 2022 AlphaTheta | `https://downloads.support.alphatheta.com/software_info/dj-controllers/DDJ-FLX4/DDJ-FLX4_MIDI_message_List_E1.pdf` |
| IM | "DDJ-FLX4 Instruction Manual", DRI1804-A, 165 pages | `https://downloads.support.alphatheta.com/manuals/dj-controllers/DDJ-FLX4/DDJ-FLX4_DRI1804A_manual.pdf` |
| HD | "DDJ-FLX4 Hardware Diagram for rekordbox for Mac/Windows", Ver 1.0, 4 pages | `https://downloads.support.alphatheta.com/software_info/dj-controllers/DDJ-FLX4/DDJ-FLX4_HardwareDiagram_rekordbox_E1.pdf` |
| RB | "rekordbox Instruction Manual", version 7.1.4, 258 pages | `https://cdn.rekordbox.com/files/20250718115648/rekordbox7.1.4_manual_EN.pdf` |
| PE | "rekordbox PAD EDITOR Operation Guide", version 7.2.8, 14 pages | `https://cdn.rekordbox.com/files/20251202174704/rekordbox7.2.8_pad_editor_operation_guide_EN.pdf` |
| D4 | "DDJ-400 List of MIDI messages version 1.00", 3 pages. A sibling board: used only where ML is silent, and always labelled | `https://downloads.support.alphatheta.com/software_info/dj-controllers/DDJ-400/DDJ-400_MIDI_Message_List_E1.pdf` |

IM covers three programs. In "Part names and functions" (p.12-35) each section has a part headed
"Using rekordbox for Mac/Windows or rekordbox for iOS/Android", where an entry applies to both
unless it carries a "Mac/Windows" or "iOS/Android" mark, and a part headed "Using Serato DJ
Lite". Only the first part is quoted as rekordbox behaviour, together with the chapter
"rekordbox for Mac/Windows" (p.47-80). The Serato parts describe different functions for the
same buttons and are not used, except where a difference is caused by mixing the two up. The
chapter "rekordbox for iOS/Android" (p.107-143) is quoted only where it shows something the
Mac/Windows chapter leaves out, and says so.

### Reading the MIDI columns

- ML "MIDI-IN" is what the board sends to the computer. ML "MIDI-OUT" is what the computer sends
  to the board, which is the only way a light is driven. A control with `- - -` under MIDI-OUT has
  no light the software can set.
- Buttons send `7F` when pressed and `00` when released on the same note: "OFF=0x00, ON=0x7F" (ML,
  every button row).
- Knobs and faders are 14-bit: MSB on controller `n`, LSB on `n + 0x20`, "Min ... MSB:0x00,
  LSB:0x00 - Max ... MSB:0x7F, LSB:0x7F" (ML p.2).
- Status bytes: deck 1 `90`/`B0`, deck 2 `91`/`B1`, Beat FX `94`/`95`/`B4`, mixer and browse
  `96`/`B6`, pads deck 1 `97` (SHIFT `98`), pads deck 2 `99` (SHIFT `9A`), illumination `9F`.
- The board decides the SHIFT variant itself: with SHIFT held a button sends a different note.

## 2. Deck section (ML group 1, HD group 1)

`n` is 0 for deck 1 and 1 for deck 2. "rekordbox" columns are for rekordbox for Mac/Windows.

| Fig | Control | Sends | Sends with SHIFT | Light (MIDI-OUT) | rekordbox | rekordbox with SHIFT | Source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1-1 | PLAY/PAUSE | `9n 0B` | `9n 0E` | `9n 0B` and `9n 0E`, off/on | "Plays/pauses a track." | none listed: HD shows the function spanning both columns, IM p.19 lists no SHIFT press. (Stutter is Serato only, IM p.23) | ML p.1; IM p.19; HD p.2 |
| 1-2 | CUE | `9n 0C` | `9n 48` | `9n 0C` and `9n 48` | "Sets, calls up, and plays a cue point." Paused: sets the cue. Playing: "return to the cue point and pause. (Back Cue)". Held after that: "playback will continue until you release the button. (Cue Point Sampler)" | "Returns the playback position to the beginning of the track." | ML p.1; IM p.19 |
| 1-3 | SHIFT | `9n 3F` | - | none | "Press another button while holding the [SHIFT] button to use a different feature" | - | ML p.1; IM p.19 |
| 1-4 | JOG platter, turn | Vinyl on: `Bn 22`. Vinyl off: `Bn 23`. Relative: "Turn clockwise : Increases from 0x41" / "Turn counterclockwise : Decreases from 0x3F" | `Bn 29`, same coding | none | Vinyl on: "Scratches the track." Vinyl off: pitch bend | "Search" (HD p.2). IM p.20 prints "Fast-forward or fast-reverse the track with extra speed" under an iOS/Android mark | ML p.1; IM p.19-20; HD p.2 |
| 1-4 | JOG platter, touch | `9n 36` | `9n 67` | none | (starts the scratch) | - | ML p.1 |
| 1-4 | JOG wheel side, turn | `Bn 21`, same coding | `Bn 21` (the same) | none | "Bends the pitch (Pitch Bend – slows down or speeds up the track)." | same | ML p.1; IM p.19 |
| 1-5 | IN | `9n 10` | `9n 4C` | `9n 10` and `9n 4C` | "Sets the loop in point." During a loop: "Adjusts the loop in point using the jog wheel." | "-" (nothing) | ML p.1; IM p.15; HD p.2 |
| 1-6 | OUT | `9n 11` | `9n 4E` | `9n 11` and `9n 4E` | "Sets the loop out point, and loop playback begins." During a loop: "Adjusts loop out point using the jog wheel." | "-" (nothing). (Vinyl mode on/off is Serato only, IM p.20) | ML p.1; IM p.15-16; HD p.2 |
| 1-7 | 4 BEAT/EXIT | `9n 4D` | `9n 50` | **none** (`- - -`) | "Starts Auto Beat Loop of 4 beats." During a loop: "Cancels loop playback." | "Sets/cancels the loop nearest the playback position as Active Loop. This is enabled for loops saved on the track or set in Hot Cue mode." | ML p.1; IM p.16 |
| 1-8 | CUE/LOOP CALL ◁ | `9n 51` | `9n 3E` | **none** | "Selects and calls up the cue point or loop point." During a loop: "Halves the loop playback length." | "Deletes the called-up cue point or loop points." | ML p.1; IM p.16 |
| 1-9 | CUE/LOOP CALL ▷ | `9n 53` | `9n 3D` | **none** | "Selects and calls up the cue point or loop point." During a loop: "Doubles the loop playback length." | "During cue standby, saves the cue point. During loop playback, saves the loop." | ML p.1; IM p.16-17 |
| 1-10 | BEAT SYNC | press `9n 58`; long press `9n 5C`. "*3 Only the [BEAT SYNC] button sends MIDI messages to the computer when the finger is released from the button, not when the button is pressed." | `9n 60` | `9n 58` and `9n 60`; none for `5C` | "Automatically synchronizes the tempo (BPM) and beatgrid with the deck set as the master" (the line order is broken in the PDF text; read off the page) During sync: "Cancels Beat Sync." "Press for at least a second: Sets the relevant deck as the master." | "Switch between [±6%] → [±10%] → [±16%] → [WIDE] → [±6%]." | ML p.2, p.5; IM p.17 |
| 1-11 | TEMPO | `Bn 00` MSB, `Bn 20` LSB. `Min ("-" side) MSB:0x00, LSB:0x00 - Max ("+" side) MSB:0x7F, LSB:0x7F` | the same message | none | "Adjusts the playing speed of the track." | - | ML p.2; IM p.17 |

Deck notes:

- **Vinyl mode** is not a button. "Vinyl mode can't be changed from the unit. To make changes,
  send MIDI-OUT messages to the unit from the DJ application" (ML p.5, *2): `9n 17`, `00` off,
  `7F` on, "Default : ON". In rekordbox "it can be turned on/off using keyboard shortcut" (HD
  p.2, *1). With vinyl mode off the platter sends `Bn 23` instead of `Bn 22`.
- **Loop adjust**: "Press the [IN] button and turn the jog wheel during loop playback. The loop in
  point changes" and the same with OUT (IM p.55).
- **Manual loop**: IN, then OUT: "Loop playback starts" (IM p.54). 4 BEAT/EXIT leaves it: "The
  rest of the track continues to play without returning to the loop in point" (IM p.55).
- **CUE/LOOP CALL** works on saved (memory) cues and loops: set a cue while paused, then "Press
  the [CUE/LOOP CALL ▷] button while holding the [SHIFT] button. The cue point or loop point is
  saved" (IM p.66). rekordbox saves up to ten of each per track (RB p.156, p.158). Calling one
  "jumps to the cue point, and pauses" (RB p.156, said of the on-screen list).
- **Quantize**: "When the Quantize function is turned on, you might notice a slight delay as the
  loop synchronizes to the beat" (IM p.54). The board has no quantize button.
- **Tempo range** steps of the fader in rekordbox: "0.02% at [±6] / 0.04% at [±10] and [±16] /
  0.5% at [WIDE]" (RB p.150). WIDE reaches -100 %: "When [-100%] is set, playback stops" (RB
  p.150).
- **Lights**: the documents only say which lights exist. What rekordbox shows on PLAY, CUE, IN,
  OUT and BEAT SYNC in each state (lit, blinking, how fast) is UNKNOWN. The one deck light the
  manual describes is a fault: "The [IN] button and [OUT] button on both decks flash and don't
  work" when the power supply is too weak (IM p.151).

## 3. Effects section (ML group 2, HD group 2)

| Fig | Control | Sends | Sends with SHIFT | Light | rekordbox | rekordbox with SHIFT | Source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2-1 | FX CH SELECT (3-position slide switch) | four messages per position, see below | - | none | "[1]: Applies Beat FX to the sound of channel 1." "[2]: Applies Beat FX to the sound of channel 2." "[1&2]: Applies Beat FX to the sound of channel 1 and channel 2." | - | ML p.2; IM p.68 |
| 2-2 | FX SELECT | `94 63` | `94 64` | none | "Changes the Beat FX each time the button is pressed." | "Changes the Beat FX in the reverse order" | ML p.2; IM p.31 |
| 2-3 | BEAT ◁ | `94 4A` | `94 66` | none | "Decreases the number of beats for synchronizing the Beat FX sound each time the button is pressed." | "Sets the Beat FX Tempo mode to BPM Auto mode. The track's BPM is used as the basis for the Beat FX tempo." | ML p.2; IM p.31 |
| 2-4 | BEAT ▷ | `94 4B` | `94 6B` | none | "Increases the number of beats ..." | "Sets the Beat FX Tempo mode to BPM Tap mode. The BPM used as the basis for Beat FX is set in time with your tapping of the button." | ML p.2; IM p.32 |
| 2-5 | LEVEL/DEPTH | `B4 02` MSB, `B4 22` LSB | - | none | "Adjusts the parameter of Beat FX." In rekordbox this is the dry/wet balance: "The original sound is output when the knob is turned fully counterclockwise. The sound with the effect is output when the knob is turned fully clockwise." | - | ML p.2; IM p.32; RB p.177 |
| 2-6 | FX ON/OFF | CH1: `94 47`. CH2: `95 47`. CH1&CH2: `94 47` | CH1: `94 43`. CH2: `95 43`. CH1&CH2: `94 43` | "*4 The [FX ON/OFF] button blinks when NOTE ON is received, and the button lights up when NOTE OFF is received." | "Turns Beat FX on/off." "When Beat FX is turned on, the button flashes." | "Turns Release FX on/off." Step by step: "Press the [BEAT FX ON/OFF] button and release it while holding the [SHIFT] button. Beat FX is turned off, and Release FX is applied." | ML p.2, p.5; IM p.32, p.69 |

FX CH SELECT, exactly as listed (ML p.2):

| Position | `94 10` | `94 11` | `95 10` | `95 11` |
| --- | --- | --- | --- | --- |
| CH1 | `7F` | `00` | `00` | `00` |
| CH2 | `00` | `00` | `00` | `7F` |
| CH1&CH2 | `7F` | `00` | `00` | `7F` |

So `94 10` means "channel 1 has Beat FX" and `95 11` means "channel 2 has Beat FX"; the switch
always rests in one of the three positions, so at least one of them is on.

Beat FX notes:

- rekordbox has two Beat FX units, FX1 and FX2 (RB p.177). "For [1&2], the beat, effect type,
  etc. are synchronized between the unit 1 and unit 2 of Beat FX. ... the synchronization doesn't
  work when the effect is set to Single mode" (IM p.68). The manual tells you to "choose settings
  for Multi mode" first (IM p.68).
- Tempo mode: "The default setting is BPM Auto mode" (IM p.69).
- Release FX "is a function to apply effects, to cancel BEAT FX" (RB p.179).
- **Which effects FX SELECT steps through, and in what order, is UNKNOWN.** IM p.68 says "The
  selected Beat FX changes each time you press the button:." and then lists nothing (checked on
  the rendered page). The beat values the arrows step through are UNKNOWN too: "Set the number
  of beats (or parameters) synchronized to the effect sound" is all IM p.69 says.
- In Multi mode a unit holds three effects at once: "You can use up to three effects at the same
  time for each effect unit" (RB p.177; the picture there shows DELAY 1/1, ECHO 1/1, PITCH 0%).
  Which of the three the board's SELECT, arrows and ON/OFF act on is UNKNOWN.

## 4. Mixer section (ML group 3, HD group 3)

| Fig | Control | Sends | Sends with SHIFT | Light | rekordbox | rekordbox with SHIFT | Source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3-1 | MASTER LEVEL | `B6 08` / `B6 28` | - | none | "Adjusts the volume of the master output sound." | - | ML p.2; IM p.25 |
| 3-2 | MASTER CUE | `96 63` | `96 78` | **none** (`- - -`) | "Plays the master sound through your headphones." | "-" | ML p.2; IM p.25; HD p.2 |
| 3-3 | TRIM | `Bn 04` / `Bn 24` | - | none | "Adjust the volume of each channel's sound." | - | ML p.2; IM p.25 |
| 3-4 | EQ HI | `Bn 07` / `Bn 27` | - | none | "Boost or reduce the relevant frequency" | - | ML p.2; IM p.26 |
| 3-4 | EQ MID | `Bn 0B` / `Bn 2B` | - | none | as above | - | ML p.2 |
| 3-4 | EQ LOW | `Bn 0F` / `Bn 2F` | - | none | as above | - | ML p.2 |
| 3-5 | CFX | deck 1 `B6 17` / `B6 37`, deck 2 `B6 18` / `B6 38` | - | none | SMART CFX off: "Control Sound Color FX for each channel." On: "Control Smart CFX for each channel." Both: "When a knob is set to the center position, the sound is unchanged." | - | ML p.2; IM p.26 |
| 3-6 | CH CUE (headphones) | `9n 54` | `9n 68` | `9n 54` and `9n 68` | "Play the sound of the relevant channel through your headphones." | "tap the headphones [CUE] button to set the tempo of the respective deck in time with your tapping. (Tapping function)" | ML p.2; IM p.27 |
| 3-7 | CH FADER | `Bn 13` / `Bn 33`, "Min ( bottom end ) ... Max ( top end )" | fader start, see below | none | "Adjust the volume of the sound for each channel." With SMART FADER on: Smart Fader | "Triggers Fader Start." | ML p.2; IM p.28 |
| 3-8 | CROSSFADER | `B6 1F` / `B6 3F`, "Min ( left side ) ... Max ( right side )" | fader start, see below | none | "Adjusts the sound balance between the left and right channels depending on the crossfader curve setting." | "Triggers Fader Start." | ML p.2; IM p.28 |
| 3-9 | MIC LEVEL | `B6 05` / `B6 25` | - | none | "Adjusts the volume of input sound from the [MIC] input terminal." | - | ML p.2; IM p.26 |
| 3-10 | SMART CFX | `96 00` | `96 08` | `96 00` only | "Turns Smart CFX mode on/off." | "Changes the preset for Smart CFX." "The preset screen for Smart CFX is displayed to change the effect type." | ML p.2; IM p.27, p.70 |
| 3-11 | HEADPHONE MIX | `B6 0C` / `B6 2C` | - | none | "Adjusts the monitor volume balance between sounds from the channels which have the headphones [CUE] button pressed, and the master channel." | - | ML p.2; IM p.27 |
| 3-12 | HEADPHONE LEVEL | `B6 0D` / `B6 2D` | - | none | "Adjusts the level of the headphones sound." | - | ML p.2; IM p.27 |
| 3-13 | SMART FADER | `96 01` | `96 09` | `96 01` only | "Turns Smart Fader mode on/off." | "-" (the SHIFT preset is Serato only, IM p.30) | ML p.2; IM p.27; HD p.2 |
| 3-14 | Android MONO/STEREO (rear switch) | `96 6D`, "STEREO=0x00, MONO=0x7F" | - | none | for Android devices only | - | ML p.2; IM p.34 |
| 3-15 | CH LEVEL METER | sends nothing | - | deck 1 `B0 02`, deck 2 `B1 02`, value `hh` | "Indicate the volume of the sound of the respective channels before it passes through the channel faders." | - | ML p.2; IM p.26 |
| - | MIC ATT. (rear knob) | not in ML | - | - | "Adjusts the volume of input sound from the [MIC] input terminal", set once per microphone | - | IM p.35 |

**Channel level meter**: five steps, each lit from its lowest value up. "Lights up from the
bottom", "Green1: 0x26~0x40, Up to Green2: 0x41~0x56, Up to Orenge1: 0x57~0x64, Up to Orenge2:
0x65~0x76, Up to Red: 0x77~0x7F" (ML p.2). Below `0x26` nothing is lit. rekordbox can show the
master level there instead: "[Level Meter] setting ... The default setting is [Channel Level]"
(IM p.78). How to trim: "so the channel level indicator lights up orange at the loudest part of
the track" (IM p.51).

**Fader start** (ML p.2; IM p.67), sent only while SHIFT is held:

| Movement with SHIFT | Sends | Meaning |
| --- | --- | --- |
| Channel fader "From the bottom to other position" | `9n 66` | "PLAY message only for ch fader start" |
| Channel fader "From other than the bottom to the bottom" | `9n 52` | "CUE message only for ch fader start" |
| Crossfader "From the right edge to left" | `90 66` | deck 1 starts |
| Crossfader "From other than right edge to the right edge" | `90 52` | deck 1 back to cue |
| Crossfader "From the left edge to right" | `91 66` | deck 2 starts |
| Crossfader "From other than left edge to the left edge" | `91 52` | deck 2 back to cue |

"Playback starts from the cue point. ... If you move the channel fader back to the bottom while
holding the [SHIFT] button during playback, the track instantly jumps back to the cue point and
playback pauses. (Back Cue) When no cue point is set, playback starts from the beginning of the
track" (IM p.67). It is a setting that can be turned off: "[Fader Start] setting" (IM p.77).

**Smart CFX** (IM p.70): SHIFT + SMART CFX picks the preset on screen, SMART CFX turns it on,
then "Turn the [CFX] knob. The effect sound, etc. changes." "Depending on the effect type, loops
and keys are changed in addition to the effect." The preset screen is pictured with eight
entries: PHANTOM ECHO (highlighted), REFLECT ECHO, MOBIUS ECHO, VAPORIZE, NOISE CHOPPER, CYBER
JET, CYBER PITCH, TWISTER (IM p.70, picture). What each one does is UNKNOWN.

**Smart Fader** (IM p.71-74): "When Smart Fader is turned on, Beat Sync turns on. (Beat Sync
can't be canceled.)" Moving the faders then does three things: "Adjust the BPM for playback
according to fader operation", "EQ LOW is automatically adjusted according to fader operation"
and "The echo effect is automatically applied according to fader operation". Tempo: only deck 1
heard gives deck 1's BPM, only deck 2 heard gives deck 2's BPM, equal volume gives "the middle
point". Bass: "When the crossfader position is between 1/3 and 2/3 from the left, the EQ LOW
knob position changes from the center position to the minimum value" for channel 1 and the
reverse for channel 2. Echo: "Deck 1: The echo effect is applied when the crossfader is moved
all the way to the right edge" and deck 2 at the left edge. Which faders take part is a setting:
"[CROSSFADER and Channel Fader]", "[CROSSFADER]" or "[Channel Fader]" (IM p.80).

**Microphone** (IM p.75-76): MIC LEVEL always works. With rekordbox's [Microphone Input] at
[Effect Mode] the sound goes through the computer and "you can use the microphone EQ, microphone
effect, TALKOVER, FEEDBACK REDUCER"; at [Low Latency Mode] it does not. Talkover levels: "-6 dB /
-12 dB / -18 dB / -24 dB" (IM p.79).

**Headphones**: channel CUE buttons choose what is heard, MIX balances them against the master,
MASTER CUE adds the master (IM p.25, p.27, p.53).

## 5. Browse section (ML group 4, HD group 4)

| Fig | Control | Sends | Sends with SHIFT | Light | rekordbox | rekordbox with SHIFT | Source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4-1 | BROWSE, turn | `B6 40`, relative: "Turn clockwise : Increases from 0x01" / "Turn counterclockwise : Decreases from 0x7F" | `B6 64`, same coding | none | "Moves the cursor in rekordbox." | "Enlarges or shrinks the enlarged waveform in rekordbox. Turn to the right to enlarge, or the left to shrink it." | ML p.2; IM p.13 |
| 4-1 | BROWSE, press | `96 41` | `96 42` | none | "Moves the cursor between the tree view and track list each time you press the button. If the cursor is pointed to a folder, the folder opens." | "Moves the cursor between the tree view and track list each time you press the button. If the cursor is pointed to a folder, the folder closes." | ML p.2; IM p.13 |
| 4-2 | LOAD, deck 1 | `96 46` | `96 68` | none on the button | "Load the selected track to the respective deck." "Press twice: Load the track from the deck that isn't playing onto the deck that is playing. If you do this while the track is playing, it plays from the same position (Instant Doubles)." | "Deck 1: Moves the cursor into [Related Tracks] in the tree view." | ML p.2; IM p.12 |
| 4-3 | LOAD, deck 2 | `96 47` | `96 7A` | none on the button | as deck 1 | "Deck 2: Shrinks the deck display in rekordbox and enlarges the browse section. When the button is pressed again, the original state is restored." | ML p.2; IM p.12 |

Instant Doubles copies more than the position: "the playback status (the playback position, loop
play, etc.) and the deck setting (pads, slip mode, etc.) are copied, and playback starts" (RB
p.163).

The sampler is loaded from the browser too: "Press a Performance Pad while holding the [SHIFT]
button. The selected track is loaded into the Sampler slot" (IM p.61).

## 6. Performance pads (ML group 5, HD group 5)

### Mode buttons

| Fig | Button | Sends | Sends with SHIFT | Light | rekordbox | rekordbox with SHIFT | Source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5-1 | HOT CUE | `9n 1B` | `9n 69` | `9n 1B` and `9n 69` | "Enters Hot Cue mode." | "Enters Keyboard mode." | ML p.3; IM p.17 |
| 5-2 | PAD FX1 | `9n 1E` | `9n 6B` | `9n 1E` and `9n 6B` | "Enters Pad FX mode 1." | "Enters Pad FX mode 2." | ML p.3; IM p.18 |
| 5-3 | BEAT JUMP | `9n 20` | `9n 6D` | `9n 20` and `9n 6D` | "Enters Beat Jump mode." | "Enters Beat Loop mode." | ML p.3; IM p.18 |
| 5-4 | SAMPLER | `9n 22` | `9n 6F` | `9n 22` and `9n 6F` | "Enters Sampler mode." | "Enters Key Shift mode." | ML p.3; IM p.18 |

How a mode button shows the SHIFT mode is not in the FLX4 documents (UNKNOWN). On the DDJ-400
(D4 p.2, sibling evidence only) the plain mode note is marked "LED embedded in the button lights
up when it is pressed" and the SHIFT mode note "LED embedded in the button flashes when it is
pressed".

### Pad notes (ML p.3-5)

Pad `p` (1-8) sends `first + p - 1`. The board, not the software, changes the note with the mode.
Every pad note has a light on the same status and note, off/on only: no colours, no brightness
steps.

| Mode | First note | Deck 1 | Deck 1 SHIFT | Deck 2 | Deck 2 SHIFT |
| --- | --- | --- | --- | --- | --- |
| HOT CUE | `00` | `97` | `98` | `99` | `9A` |
| PAD FX1 | `10` | `97` | `98` | `99` | `9A` |
| BEAT JUMP | `20` | `97` | `98` | `99` | `9A` |
| SAMPLER | `30` | `97` | `98` | `99` | `9A` |
| KEYBOARD | `40` | `97` | `98` | `99` | `9A` |
| PAD FX2 | `50` | `97` | `98` | `99` | `9A` |
| BEAT LOOP | `60` | `97` | `98` | `99` | `9A` |
| KEY SHIFT | `70` | `97` | `98` | `99` | `9A` |

The pads are laid out 1 2 3 4 on the top row and 5 6 7 8 on the bottom row (IM p.56).

### The eight modes in rekordbox for Mac/Windows

| Mode | Pads 1-8 | Pads 1-8 with SHIFT | Source |
| --- | --- | --- | --- |
| HOT CUE | "1: Hot Cue A, 2: Hot Cue B, 3: Hot Cue C, 4: Hot Cue D, 5: Hot Cue E, 6: Hot Cue F, 7: Hot Cue G, 8: Hot Cue H". Empty pad: sets it, "When the track is playing or paused". Set pad: "Playback starts from the Hot Cue point." During a loop the pad stores the loop: "Press a Performance Pad to set a loop during loop playback ... Loop playback starts from the loop in point." | "You can clear Hot Cues by pressing a Performance Pad while holding the [SHIFT] button." All eight: "Hot Cue A Delete" to "Hot Cue H Delete" | IM p.56-57; HD p.3 |
| PAD FX1 | "1: Effect A, 2: Effect B, 3: Effect C, 4: Effect D, 5: Effect E, 6: Effect F, 7: Effect G, 8: Effect H" (HD: "Effect 1" to "Effect 8"). "Press and hold down a Performance Pad ... The effect turns on. ... Release the Performance Pad. The effect turns off." | "1: Effect I, 2: Effect J, 3: Effect K, 4: Effect L, 5: Effect M, 6: Effect N, 7: Effect O, 8: Effect P" (HD: "Effect 9" to "Effect 16"), also held | IM p.58-59; HD p.3 |
| BEAT JUMP | "1: 1 beat (left direction), 2: 1 beat (right direction), 3: 2 beats (left direction), 4: 2 beats (right direction), 5: 4 beats (left direction), 6: 4 beats (right direction), 7: 8 beats (left direction), 8: 8 beats (right direction)" (Default) | Pads 1-6: "-". "When pressing Performance Pad 7 while holding the [SHIFT] button, the number of beats decreases. When pressing Performance Pad 8 ..., the number of beats increases." HD: "Beat down", "Beat up" | IM p.59-60; HD p.3 |
| SAMPLER | "1: Slot 1 (slot 9), 2: Slot 2 (slot 10), 3: Slot 3 (slot 11), 4: Slot 4 (slot 12), 5: Slot 5 (slot 13), 6: Slot 6 (slot 14), 7: Slot 7 (slot 15), 8: Slot 8 (slot 16)", "The slots in brackets are for when the Pad mode of deck 2 is set to Sampler mode". "The track or sound assigned to the relevant slot is played." Pressed again while playing: "The sound plays from the beginning again." | "The sound of the slot that is currently playing stops." Otherwise loads: "The selected track is loaded into the Sampler slot." HD: each pad "Stop/Load" | IM p.61-62; HD p.3 |
| KEYBOARD (SHIFT + HOT CUE) | First press picks the hot cue: "Select the Hot Cue you want to use with Keyboard mode." "If no Hot Cue is set, the current playback position is set as a Hot Cue." Then: "1: +4 Semitones, 2: +5 Semitones, 3: +6 Semitones, 4: +7 Semitones, 5: ±0 Semitones, 6: +1 Semitone, 7: +2 Semitones, 8: +3 Semitones" (Default). "Playback starts from the Hot Cue point, with the sound pitch assigned to that pad." "To reselect a Hot Cue, press the [HOT CUE] mode button while holding the [SHIFT] button." | "Pad 7: The display changes and the pitch of the sound rises." "Pad 8: The display changes and the pitch of the sound falls." HD: pad 7 "Semitone up", pad 8 "Semitone down". Pads 1-6: IM says "1 through 6: Delete Hot Cue", HD shows "-" (the two documents disagree) | IM p.62-63; HD p.4 |
| PAD FX2 (SHIFT + PAD FX1) | "1: Effect Q, 2: Effect R, 3: Effect S, 4: Effect T, 5: Effect U, 6: Effect V, 7: Effect W, 8: Effect X" (HD: "Effect 17" to "Effect 24") | "1: Effect Y, 2: Effect Z, 3: Effect AA, 4: Effect AB, 5: Effect AC, 6: Effect AD, 7: Effect AE, 8: Effect AF" (HD: "Effect 25" to "Effect 32") | IM p.58; HD p.4 |
| BEAT LOOP (SHIFT + BEAT JUMP) | "1: Beat Loop 1/4 beat, 2: Beat Loop 1/2 beat, 3: Beat Loop 1 beat, 4: Beat Loop 2 beats, 5: Beat Loop 4 beats, 6: Beat Loop 8 beats, 7: Beat Loop 16 beats, 8: Beat Loop 32 beats". "The loop keeps playing after you remove your finger from the pad." "Press the same Performance Pad again. The loop is canceled and the rest of the track continues to play." | "-" (HD p.2: "Auto Beat Loop on/off" with no SHIFT function) | IM p.64; HD p.2, p.4 |
| KEY SHIFT (SHIFT + SAMPLER) | "1: +4 Semitones, 2: +5 Semitones, 3: +6 Semitones, 4: +7 Semitones, 5: ±0 Semitones, 6: +1 Semitone, 7: +2 Semitones, 8: +3 Semitones" (Default). "The track's key is changed to the pitch assigned to the pad." | Pads 1-6: "-". "Pad 7: The display changes and the pitch of the sound rises." "Pad 8: The display changes and the pitch of the sound falls." HD: "Semitone up", "Semitone down" | IM p.65; HD p.4 |

Pad mode notes:

- **Hot cues**: "Up to 16 Hot Cues can be set and saved for each track in rekordbox for
  Mac/Windows. On the unit, up to 8 Hot Cues can be set and saved per track" (IM p.56). A pad
  that already holds a cue cannot be overwritten: "You cannot save a Hot Cue at a performance pad
  which has already had one saved" (RB p.160). There is no second bank on the board.
- **Hot cue while paused**: playback starts. A preference changes that: "[During Pause, GATE
  playback is applied.]: Playback starts from the Hot Cue position while pressing and holding Hot
  Cue on the DJ controller. When Hot Cue is released, the playback position returns to the Hot
  Cue position, and then playback pauses" (RB p.234, the Controller preferences). Whether that
  preference is on by default is UNKNOWN.
- **Pad FX**: rekordbox has two banks of 16 effects: "PAD FX has 2 banks, and 16 preset effects
  can be set to each bank" (RB p.182). Several pads at once: "When you press more than one
  performance pad (different effects), all the effects are turned on at the same time. If an
  effect has different beats, only the last performance pad you pressed turns on" (RB p.183). The
  pad is lit while held: "Press and hold a performance pad of the DJ controller to light it up.
  The effect is applied while lit" (RB p.183). The BEAT arrows work on a held pad: "Press [<]/[>]
  while pressing the performance pad. The beats of PAD FX changes" (RB p.183). Release FX pads
  turn the others off (IM p.59; RB p.183).
- **Which effect is on which pad in rekordbox for Mac/Windows is UNKNOWN**: IM p.58 (checked on
  the rendered page) and HD p.3-4 only letter or number them. The rekordbox manual pictures a
  Pad FX panel with SWEEP 50, SLIP LOOP 1/4, SLIP LOOP 1/2, BACKSPIN 1/1 (release) in one column
  and ECHO 1/1, DELAY 1/1, FILTER LFO 4/1, ECHO 1/8 (release) in the other (RB p.128, picture);
  it is not tied to the FLX4 and does not say which pad is which. The manual does picture the defaults of rekordbox for **iOS/Android** (IM
  p.124), which has no SHIFT layer for Pad FX. Top row is pads 1-4, as on the Keyboard picture of
  IM p.127 next to the text of IM p.63:

  | | Pad 1 | Pad 2 | Pad 3 | Pad 4 | Pad 5 | Pad 6 | Pad 7 | Pad 8 |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | Pad FX mode 1 | ROLL 1/2 | SWEEP 80 | FLANGER 16/1 | V.BRAKE 3/4 | ECHO 1/4 | ECHO 1/2 | REVERB 60 | R.ECHO 1/2 |
  | Pad FX mode 2 | SLIP LOOP 1/4 | SLIP LOOP 1/2 | SLIP LOOP 1/1 | R.ECHO 3/4 | TRANS 1/8 | TRANS 1/4 | TRANS 1/2 | R.ECHO 1/2 |

- **Beat jump**: the SHIFT pads change the size of all pads together; the sizes rekordbox offers
  are "[FINE] (= 5 ms), [1/8] beat, [1/4] beat, [1/2] beat, [1] beat, [2] beats, [4] beats, [8]
  beats, [16] beats, [32] beats, [64] beats, and [128] beats" (RB p.164). How far one SHIFT press
  moves the set is UNKNOWN. "During the loop play, the loop position moves" (RB p.130). The
  iOS/Android default differs: 1, 1, 4, 4 on top and 8, 8, 16, 16 below (IM p.125).
- **Sampler**: "the sampler has 4 banks, and each bank has 16 slots", the bank is changed on
  screen (IM p.61). Loading over a used slot "may not be possible depending on the [Preferences]
  settings" (IM p.61).
- **Key shift range**: values run from "[-12] to [+12]" (RB p.165), so the SHIFT pads move the
  eight-semitone window inside that. The step per press is UNKNOWN.
- **Pad lights in each mode** (which pads are lit, which blink) are UNKNOWN apart from Pad FX
  ("applied while lit").

## 7. Lights and settings without a control (ML p.5)

| Message from the software | Meaning | Source |
| --- | --- | --- |
| `9F 00 7F` | "Track Load Illumination", deck 1 | ML p.5 |
| `9F 01 7F` | "Track Load Illumination", deck 2 | ML p.5 |
| `90 17 hh`, `91 17 hh` | "Vinyl mode on/off", "OFF=0x00, ON=0x7F (Default : ON)" | ML p.5 |

What the load illumination looks like is UNKNOWN. A level-meter choice message and a back-spin
length message exist on the DDJ-400 (D4 p.3: `9F 4B`, `BF 45`); the FLX4 list has neither, though
rekordbox offers both settings for the FLX4 (IM p.77-78), so how rekordbox sets them is UNKNOWN.

Kept in the board and set in "Utilities mode" (hold SHIFT and PLAY/PAUSE of the left deck while
plugging in, IM p.144-147): back spin length, fader start on/off, crossfader reverse, crossfader
cut lag, demo mode.

## 8. Places where the documents disagree or look wrong

Quoted as printed; none of them was resolved by guessing.

| Where | What |
| --- | --- |
| ML p.2, LEVEL/DEPTH | The "MIDI Channel (Dec)" column says 6, the status column says `B4` (channel 5). The other effect rows say channel 5 with `94`. |
| ML p.2, crossfader start | The channel column says 7, the status column says `90` / `91` (channels 1 and 2). |
| ML p.2, CH LEVEL METER | The row is typed "NOTE 2 D-1" but the MIDI-OUT status is `B0` / `B1`, a control change. |
| ML p.2, FX ON/OFF | The table shows no MIDI-OUT (`- - -`), yet footnote *4 describes how the button reacts to received notes. Which note drives it is therefore not stated; the DDJ-400 list has the same footnote. |
| IM p.63 against HD p.4 | Keyboard mode, SHIFT + pads 1-6: IM says "Delete Hot Cue", HD shows "-". |
| IM p.20 against HD p.2 | SHIFT + platter: IM prints it under an iOS/Android mark only, HD lists "Search" for Mac/Windows. |
| IM p.59 against IM p.60 | The pads' beat-jump sizes are called "(Default)" and the SHIFT function says the number "set to the Performance Pad" changes, without saying whether all pads change. |

## 9. Differences

The tables below are as they were found. Since then these were changed as recommended, so their
"what we do" no longer holds: A1-A9, A15, A16, B1-B6, B13-B17, B19-B22. `mappings/README.md`
says what the mapping does now.

Layout stays as it is in every recommendation: same controls, same places. "Limit" means the
difference cannot be removed without a new control, so it should be written down for the user
instead.

File names: `Layout` = `FLXPad/Layout.swift`, `Controls` = `FLXPad/Controls.swift`, `FLX4` =
`FLXPad/FLX4.swift`, `Basic` = `mappings/elhanko/Pioneer-DDJ-FLX4-2.0.script.js`, `RBS` =
`mappings/rekordbox-style/Pioneer-DDJ-FLX4-rekordbox-scripts.js`, `XML` =
`mappings/dist/Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml` (built by `tools/build_mappings.py`
from `mappings/elhanko/Pioneer-DDJ-FLX4-2.0.midi.xml`), `README` = `mappings/README.md`.

### 9a. The app against the real board

| # | The real thing | What we do | Recommended change |
| --- | --- | --- | --- |
| A1 | FX ON/OFF sends on the selected channel: "CH1 ... 94 47", "CH2 ... 95 47", "CH1&CH2 ... 94 47"; SHIFT `94 43` / `95 43` / `94 43` (ML p.2) | Always `94`: `Layout:275` sends through `globalKey` with `status: FLX4.fxNote` (`FLX4:12`, `FLX4:46`) | Send on `95` when only CH2 is selected. The mapping already binds `95 47` and `95 43` (`XML:1132`, `XML:1152`) |
| A2 | "*4 The [FX ON/OFF] button blinks when NOTE ON is received, and the button lights up when NOTE OFF is received" (ML p.5); "When Beat FX is turned on, the button flashes" (IM p.69) | Lit for on, dark for off: `globalKey` sets only `v.led` (`Layout:72`), `PadView` draws `ledOn` (`Controls:114`) | Blink `fx.on` while the stored value of `94 47` is above 0, and show it lit, not dark, once a note-off has been received |
| A3 | FX CH SELECT is one switch with three positions; every move sends all four of `94 10`, `94 11`, `95 10`, `95 11`, and one of CH1, CH2, CH1&CH2 is always selected (ML p.2) | Two independent latching buttons, each sending one note (`Layout:273-274`, `Layout:321-324`, `FLX4:49`). Both start off and both can be off, a state the board cannot be in | Keep the two buttons but make them the switch: never let both be off, start with one lit, and send the four messages of the new position on each change |
| A4 | LEVEL/DEPTH is 14-bit: `B4 02` MSB and `B4 22` LSB (ML p.2) | 7-bit, MSB only: `MIDI.shared.send(FLX4.fxCC, FLX4.fxLevel, ...)` (`Layout:261-265`, `FLX4:47`) | Send it with `cc14` like the other knobs. All three mappings accept that by reading: `Basic:1259` drops `22` (bound at `XML:1091`), Extended combines both bytes (`mappings/elhanko/Pioneer-DDJ-FLX4-extended-scripts.js:749-763`), and Mixxx's own mapping binds only `B4 02` |
| A5 | "Only the [BEAT SYNC] button sends MIDI messages to the computer when the finger is released from the button, not when the button is pressed" (ML p.5, *3) | `58 7F` on touch down and `58 00` on touch up; `5C 7F` after one second, `5C 00` on release (`Layout:77-101`) | Send `58 7F` then `58 00` on release of a short press, and only `5C` for a long one. The exact order on the board is UNKNOWN (section 10), so keep the present behaviour until it is measured; the end state in the mapping is the same either way |
| A6 | "Press for at least a second: Sets the relevant deck as the master" (IM p.17) | One second, but the comment calls it a guess: "the 1 s delay is a guess" (`Layout:77`) | Keep the second; replace the comment with the source |
| A7 | Level meter: five steps at `0x26`, `0x41`, `0x57`, `0x65`, `0x77`, two green, two orange, one red, nothing below `0x26` (ML p.2) | Twelve even steps of `value / 127`, eight green, two yellow, two red (`Controls:397-409`) | Draw five segments in the same frame, lit at those five thresholds, coloured green, green, orange, orange, red |
| A8 | 4 BEAT/EXIT has no light: MIDI-OUT `- - -` (ML p.1) | The button lights from `9n 4D` (`Layout:117` through `deckKey`, `Layout:59`), which the mapping sends while a loop runs (`Basic:1558-1561`, `Basic:1608`) | Do not light it from MIDI. Whether the board lights it by itself is UNKNOWN (section 10, item 10), so leave it dark. (The DDJ-400 does take that light from the software, D4 p.1, which is where the mapping's habit comes from) |
| A9 | The buttons are printed [IN], [OUT], [4 BEAT/EXIT] (IM p.15-16) | "LOOP IN", "LOOP OUT", "RELOOP EXIT" (`Layout:115-117`), the DDJ-400 names | Rename the three labels to "IN", "OUT", "4 BEAT\nEXIT" |
| A10 | Every pad has a second light address for SHIFT: `98` and `9A` with the same note (ML p.3-5) | Pads read only the plain status: `v.led = { ledKey(FLX4.padStatus(deck, shift: false), ...) }` (`Layout:200`) | While that deck's SHIFT is held, read `padStatus(deck, shift: true)`, and repaint the pads when SHIFT changes. The mapping sends different SHIFT lights in Keyboard mode (`Basic:2380-2381`). Do it together with a mapping change: the Pad FX light is sent on the plain status only (`RBS:120`), so a Pad FX pad held with SHIFT would otherwise go dark |
| A11 | Deck buttons with a SHIFT note also have a SHIFT light: `0E`, `48`, `4C`, `4E`, `60`, `68` (ML p.1-2) | `deckKey` and `syncKey` read only the plain note (`Layout:59`, `Layout:98`) | Same as A10 for these buttons. What the board shows while SHIFT is held is not stated outright (section 10), so this is the likely reading, not a proven one |
| A12 | MASTER CUE button, `96 63`, SHIFT `96 78` (ML p.2): "Plays the master sound through your headphones" (IM p.25) | No such control (`Layout:214-291` has none) | Limit. The master can only be heard in the headphones through HEAD MIX |
| A13 | SMART FADER button, `96 01`, SHIFT `96 09`, with a light (ML p.2; IM p.71) | No such control. README already says "There is no Smart Fader" (`README:45`) | Limit |
| A14 | MIC LEVEL knob, `B6 05` / `B6 25` (ML p.2) | No such control | Limit |
| A15 | SHIFT + channel fader and SHIFT + crossfader send fader start: `9n 66`, `9n 52` (ML p.2) | Faders send only their position (`Layout:349`, `Layout:284-288`). README: "not in the app" (`README:69`) | Can be added without touching the layout: while SHIFT is held, send `9n 66` when a channel fader leaves the bottom and `9n 52` when it reaches it, and the crossfader equivalents. Needs bindings in the mapping (B14) |
| A16 | With vinyl mode off the platter sends `Bn 23` (ML p.1); the software switches the mode with `9n 17` (ML p.5) | The platter always sends `22` (`Controls:289`, `FLX4:29`); `9n 17` is stored but nothing reads it | Send `23` instead of `22` while the last value received on `9n 17` is 0. The mapping already binds `23` (`XML`, `0xB0 0x23`). Default on, as on the board |
| A17 | Mode button with the SHIFT mode active: UNKNOWN for the FLX4; the DDJ-400 "flashes" (D4 p.2) | Blinks, half a second on and half off (`Layout:184`, `Controls:64`) and ignores the mode lights the software sends (`Layout:174`) | None. Agrees with the sibling; mark as unproven |
| A18 | "Track Load Illumination" `9F 00 7F`, `9F 01 7F` (ML p.5) | Received and stored, shown nowhere | None needed; what it looks like is UNKNOWN |
| A19 | Mixer and effect buttons have one SHIFT note; which SHIFT button triggers it is not stated | Either deck's SHIFT (`anyShift`, `Layout:69`, `MIDI.swift:20`); deck buttons and pads follow their own deck's SHIFT (`Layout:56`, `Layout:196`) | None until measured (section 10) |
| A20 | The eight modes are HOT CUE, PAD FX1, BEAT JUMP, SAMPLER, KEYBOARD, PAD FX2, BEAT LOOP, KEY SHIFT (ML p.3) | The fifth mode is called `stems` and labelled "STEMS" except in the rekordbox profile (`FLX4:59`, `FLX4:66-69`) | None for behaviour: the notes are the board's (`FLX4:72-74`). The name is a Mixxx convenience |

Checked and found the same as the board (by reading, against ML): every note and controller
number in `FLX4.swift` lines 15-49 and 72-74, the pad status bytes (`FLX4:10`), the tempo fader
direction (`FLX4:79`), the jog coding centred on `0x40` (`FLX4:88-96`), the browse coding
(`Layout:237`), SHIFT + platter sending `29` with touch `67` (`Controls:286-290`), the wheel side
sending `21` with and without SHIFT (`Controls:292`), 14-bit MSB then LSB (`MIDI.swift:155-159`).

### 9b. The rekordbox-style mapping against rekordbox

| # | rekordbox | What we do | Recommended change |
| --- | --- | --- | --- |
| B1 | Sampler: deck 1 pads are slots 1-8, deck 2 pads slots 9-16: "1: Slot 1 (slot 9) ... 8: Slot 8 (slot 16)" (IM p.62; HD p.3) | Deck 1 pads 1-4 are Sampler1-4 and pads 5-8 Sampler9-12; deck 2 pads are Sampler5-8 and 13-16 (`XML:2314`, `XML:2394`, `XML:2474`, `XML:2554`; lights `Basic:2187-2195`) | Rebind deck 1 to Sampler1-8 and deck 2 to Sampler9-16, inputs, outputs and `samplerLedUpdate` together |
| B2 | Beat jump pads 7 and 8: "7: 8 beats (left direction), 8: 8 beats (right direction)" (IM p.60) | 32 beats (`XML:2211`, `XML:2221`); README says so on purpose (`README:31`) | Bind `beatjump_8_backward` / `beatjump_8_forward` in the rekordbox-style build |
| B3 | Beat jump, SHIFT + pad 7 / 8: "the number of beats decreases" / "increases" (IM p.60) | Not bound: there is no `98 2x` or `9A 2x` input; only the lights of `98 26`, `98 27`, `9A 26`, `9A 27` are driven | Bind SHIFT + pad 7 / 8 to halve and double the size used by the eight pads. The step is UNKNOWN; rekordbox's sizes are powers of two from 1/8 to 128 (RB p.164) |
| B4 | Key Shift, SHIFT + pad 7 / 8: "the pitch of the sound rises" / "falls" (IM p.65) | Nothing: "Shift layer is reserved and performs no action" (`Basic:2470-2473`) | Shift the pads' semitone window up or down by one, within -12 to +12 (RB p.165) |
| B5 | Keyboard, SHIFT + pad 7 / 8: the same pitch shift (IM p.63; HD p.4). To pick another hot cue: "press the [HOT CUE] mode button while holding the [SHIFT] button" (IM p.62) | SHIFT + any pad selects that pad's hot cue (`Basic:2385-2399`). SHIFT + HOT CUE does reset the choice (`Basic:2241-2246`, `Basic:2361-2364`) | Make SHIFT + pad 7 / 8 move the window as in B4; leave reselecting to SHIFT + HOT CUE |
| B6 | Keyboard with no hot cue: "the current playback position is set as a Hot Cue" (IM p.62) | A pad without a hot cue does nothing: only an existing cue is taken (`Basic:2393-2397`) | Set the hot cue on that pad first, then select it |
| B7 | SHIFT + BEAT ◁: "BPM Auto mode". SHIFT + BEAT ▷: "BPM Tap mode ... set in time with your tapping of the button" (IM p.31-32) | They move between the three effect slots (`RBS:144-146`, `XML:3534`, `XML:3543`) | No Mixxx equivalent was found in the code read. Keep, and say so in README, or drop the bindings so SHIFT + arrow does nothing unexpected |
| B8 | SHIFT + FX ON/OFF: "Beat FX is turned off, and Release FX is applied" (IM p.69) | Turns all three slots off and sets mix to 0, no release effect (`Basic:1318-1329`) | Keep the "off" half; README should say there is no Release FX |
| B9 | FX SELECT steps through Beat FX, one effect at a time; the BEAT arrows change its beats (IM p.31) | SELECT steps the effect of the focused slot (`Basic:1287-1291`); arrows scale the time of echo, flanger, phaser and tremolo only (`RBS:125-154`) | None for the buttons. The list and order of effects cannot be matched: UNKNOWN |
| B10 | FX ON/OFF light flashes while on (IM p.69) | The mapping sends `7F` for on and `00` for off on `94 47` and `94 43` (`Basic:1347-1351`), which on a real board is exactly "blinks" / "lit" | None in the mapping; the app is what shows it wrongly (A2) |
| B11 | 4 BEAT/EXIT with SHIFT: "Sets/cancels the loop nearest the playback position as Active Loop" (IM p.16) | Nothing (`Basic:1514-1515`, `XML:493`); README says so (`README:66`) | Limit, as the comment says Mixxx has no such control |
| B12 | CUE/LOOP CALL outside a loop calls saved memory cues and loops and pauses there (IM p.16; RB p.156) | Steps to the previous or next hot cue, pausing only if the deck was paused (`RBS:158-193`) | Keep; README already says hot cues stand in (`README:33`). Note that rekordbox pauses on the called point |
| B13 | SHIFT + CUE/LOOP CALL ◁ deletes the called point, ▷ saves the cue or loop (IM p.16-17, p.66) | Jumps 32 beats back or forward (`XML:563`, `XML:603`, `Basic:2339-2349`, `Basic:108`); README says so (`README:65`) | For practice, bind ▷ to "store in the first free hot cue" and ◁ to "clear the hot cue just called", or unbind both so the wrong habit is not learned |
| B14 | SHIFT + fader: fader start, `9n 66` plays from the cue, `9n 52` returns to it (ML p.2; IM p.67) | `9n 66` and `9n 52` are not bound in `XML` | Bind them (play from cue, back to cue) once the app sends them (A15) |
| B15 | SHIFT + BROWSE press: moves between tree and list and closes a folder (IM p.13) | Nothing: "SHIFT+BROWSE currently unused" (`Basic:475-476`) | Toggle the focus as the plain press does, and send `MoveLeft` to close a folder in the tree |
| B16 | BROWSE press on a folder: "the folder opens" (IM p.13) | Only toggles between tree and list (`Basic:479-497`) | Open the folder when the tree has the focus |
| B17 | SHIFT + LOAD 1: "Moves the cursor into [Related Tracks]". SHIFT + LOAD 2: "Shrinks the deck display ... and enlarges the browse section" (IM p.12) | The other way round in effect: SHIFT + LOAD 1 enlarges the library, SHIFT + LOAD 2 moves right in the tree (`Basic:700-713`) | Put "enlarge the library" on SHIFT + LOAD 2. Related Tracks has no Mixxx equivalent: leave SHIFT + LOAD 1 empty |
| B18 | LOAD pressed twice: copies the playing deck, with its loop and pad state, and plays (IM p.12; RB p.163) | Copies track and position and plays if the source plays, but refuses when the target deck is playing; a single press waits 400 ms before loading (`Basic:610`, `Basic:631-686`) | Acceptable. Say in README that a single LOAD is delayed by 0.4 s |
| B19 | PLAY with SHIFT: nothing listed for rekordbox (IM p.19; HD p.2) | `reverseroll` while held (`XML:140`) | Unbind `9n 0E` in the rekordbox-style build, or keep and document; README's rekordbox column is wrong (C1) |
| B20 | IN and OUT with SHIFT: "-" (HD p.2). Loop adjust is the plain IN / OUT during a loop (IM p.55) | Plain IN during a loop sets a new loop in point (`Basic:1868-1883`); SHIFT + IN / OUT during a loop is what switches jog adjustment on (`Basic:1770-1857`, `XML:513`, `XML:533`) | During a loop, make the plain IN / OUT toggle jog adjustment as the SHIFT versions do now |
| B21 | Hot cues: eight per track on the board, no bank (IM p.56) | HOT CUE pressed again cycles four banks, 32 cues (`Basic:953`, `Basic:2251-2259`); README warns (`README:74`) | Set `hotcueBankCount = 1` in the rekordbox-style script |
| B22 | A set hot cue pressed while paused: "Playback starts from the Hot Cue point" (IM p.56), unless the GATE preference is set (RB p.234) | Plays only while the pad is held, then returns and stops: `HOTCUE_STOPPED_MODE = "preview"` (`Basic:961`, `Basic:1219-1227`) | Set it to `"play"` in the rekordbox-style script, since the default of the GATE option is UNKNOWN and IM describes plain playing |
| B23 | Tempo range order "[±6%] → [±10%] → [±16%] → [WIDE]" (IM p.17) | `[0.06, 0.10, 0.16, 1.0]` (`RBS:208`) | None. Matches, taking WIDE as ±100 % (RB p.150) |
| B24 | BEAT SYNC: press on, press again off, hold a second for master (IM p.17) | The same (`RBS:196-205`) | None |
| B25 | SHIFT + channel CUE: tap tempo (IM p.27) | `bpm_tap` (`Basic:1521-1523`, `XML:695`) | None |
| B26 | SHIFT + CUE: "Returns the playback position to the beginning of the track" (IM p.19) | `start_stop` (`XML:180`) | None, if `start_stop` leaves the deck stopped at the start as its name says (not run here) |
| B27 | CUE: set when paused, back cue when playing, plays while held (IM p.19) | `cue_default` (`XML`, `0x90 0x0C`), which follows the cue mode chosen in Mixxx's preferences | Document that Mixxx's cue mode must be "Pioneer" for this to match (not checked here) |
| B28 | Beat loop pads 1/4 to 32, press again to cancel (IM p.64) | `beatloop_0.25_toggle` to `beatloop_32_toggle` (`XML`, `0x97 0x60`-`0x67`) | None |
| B29 | Key Shift and Keyboard pads: +4 +5 +6 +7 / 0 +1 +2 +3 (IM p.63, p.65) | The same table (`Basic:2434-2438`) | None |
| B30 | Pad FX: 16 effects per mode with SHIFT (IM p.58) | The SHIFT pads repeat the plain ones: `padFxPadPressed` is bound on all four statuses and looks only at the note (`tools/build_mappings.py:38-49`, `RBS:14-31`, `RBS:104-121`) | Acceptable while the real defaults are UNKNOWN; say so in README |
| B31 | Pad FX content: UNKNOWN for Mac/Windows; iOS/Android has ROLL, SWEEP, FLANGER, V.BRAKE, ECHO, ECHO, REVERB, R.ECHO and SLIP LOOP ×3, R.ECHO, TRANS ×3, R.ECHO (IM p.124) | Echo 1/4, 1/2, 1, reverb, flanger, phaser, filter, crusher and roll ×4, tremolo ×2, brake, spinback (`RBS:14-31`) | Optional: reorder to the iOS/Android table, the only documented default |
| B32 | Several Pad FX pads held: "all the effects are turned on at the same time" (RB p.183) | One at a time, the newest pad wins (`RBS:103-119`) | Limit of one effect unit per deck; say so in README |
| B33 | Pad lights in Beat Jump and Beat Loop: UNKNOWN | All eight pads lit while the mode is active (`Basic:2156-2172`); in Beat Loop the XML outputs also follow the running loop | None possible |
| B34 | IN / OUT lights: UNKNOWN in rekordbox | Lit with a track loaded, blinking during a loop (`Basic:1586-1610`) | None possible |
| B35 | SMART CFX: on/off, SHIFT opens the preset choice; the CFX knob then drives the preset (IM p.70) | On/off of both decks' quick effect, SHIFT steps to the next quick-effect preset (`Basic:1369-1396`) | None; rekordbox's eight presets (IM p.70) have no counterpart in Mixxx |
| B36 | SHIFT + BROWSE turn: zoom the enlarged waveform, "Turn to the right to enlarge" (IM p.13) | `waveformZoom` on both decks (`Basic:507-520`, `XML:32`) | None, if the direction agrees (not run here) |
| B37 | SHIFT + platter: "Search" (HD p.2) | Moves the play position directly (`Basic:2108-2127`) | None |
| B38 | Level meter values `0x26`-`0x7F` (ML p.2) | Scaled into `0x26`-`0x7F`, `0` when silent, red held on a peak (`Basic:574-606`) | None |
| B39 | MASTER CUE, MIC LEVEL, SMART FADER | Not bound in `XML` (`96 63`, `B6 05`, `96 01` are absent) | Limit, with A12-A14 |

### 9c. `mappings/README.md` against the documents

| # | The documents | What README says | Recommended change |
| --- | --- | --- | --- |
| C1 | SHIFT + PLAY has no rekordbox function (IM p.19; HD p.2). Stutter is Serato: "Returns to the temporary cue point and playback starts (Stutter)" (IM p.23, Serato pages) | "SHIFT + PLAY: stutter from the temporary cue (could be added)" in the rekordbox column (`README:63`) | Change the rekordbox column to "nothing" |
| C2 | SHIFT + LOAD in rekordbox: Related Tracks (deck 1), enlarge the browse section (deck 2) (IM p.12). Sorting is Serato: "Deck 1: Sorts by BPM. Deck 2: Sorts by artist name" (IM p.14) | "SHIFT + LOAD: sort the track list" in the rekordbox column (`README:67`) | Change it to "LOAD 1: Related Tracks. LOAD 2: enlarges the browser" |
| C3 | The app does not always send what the board sends (A1, A3, A4, A5, A16) | "The app always sends the same MIDI" (`README:3`) is about profiles, but nothing lists where the app's MIDI differs from the board's | Add a short "differs from the board" list, or point here |
| C4 | Beat jump pads 7 / 8 are 8 beats in rekordbox (IM p.60) | "back / forward 32 beats (Mixxx's own mapping: 8), as in Extended" (`README:31`), under a mapping called rekordbox-style | Follow B2, then drop the row |

## 10. UNKNOWN: not in any document read

Each of these needs a real FLX4 with rekordbox, or a MIDI capture of one, to settle.

1. The list and order of Beat FX that FX SELECT steps through (IM p.68 prints an empty list).
2. The beat values the BEAT ◁ / ▷ buttons step through, and the default.
3. The default Pad FX of rekordbox for Mac/Windows, all 32, pad by pad (IM p.58 only letters
   them). Only the 16 iOS/Android defaults are pictured (IM p.124), and a generic rekordbox panel
   (RB p.128).
4. What each of the eight Smart CFX presets pictured on IM p.70 does, and whether the list is
   complete. Also which of a Beat FX unit's three Multi-mode effects the board's SELECT, BEAT
   arrows and ON/OFF act on (RB p.177).
5. What rekordbox shows on each deck light in each state: PLAY and CUE (paused, playing, cueing),
   IN and OUT (no loop, loop, adjusting), BEAT SYNC (synced, master), channel CUE, SMART CFX,
   SMART FADER. The documents only say the lights exist.
6. Which pads rekordbox lights or blinks in each of the eight modes, apart from Pad FX pads being
   lit while held (RB p.183).
7. How a mode button shows that its SHIFT mode is active (blinking on the DDJ-400, D4 p.2).
8. What the board shows on a button while SHIFT is held: the plain note's light, the SHIFT
   note's light, or both.
9. Which note lights FX ON/OFF: the table has no MIDI-OUT for it, only footnote *4.
10. Whether 4 BEAT/EXIT, CUE/LOOP CALL and MASTER CUE have a lamp driven by the board itself; the
    software cannot set one (ML p.1-2).
11. The exact BEAT SYNC sequence: whether `58 7F` and `58 00` both go out on release, when `5C`
    is sent, and whether a long press also sends `58`.
12. Whether either SHIFT button shifts the mixer, effect and browse controls, and whether one
    deck's SHIFT shifts the other deck's buttons and pads.
13. Jog resolution: how many counts one turn of the platter or the wheel side sends.
14. How far one press of SHIFT + pad 7 / 8 moves the beat-jump size and the key-shift window, and
    whether the change is shared by both decks.
15. Whether rekordbox's "[During Pause, GATE playback is applied.]" hot-cue preference is on by
    default (RB p.234).
16. What the track load illumination `9F 00` / `9F 01` looks like.
17. How rekordbox sets the level-meter choice and back-spin length on the FLX4: the DDJ-400 has
    messages for both (D4 p.3), the FLX4 list has none.
18. The exact width of the WIDE tempo range as a figure; only "-100%" being reachable is stated
    (RB p.150).
19. Keyboard mode, SHIFT + pads 1-6: "Delete Hot Cue" (IM p.63) or nothing (HD p.4).
20. Whether SHIFT + platter search exists in rekordbox for Mac/Windows as HD p.2 says, given IM
    p.20 marks it iOS/Android.
