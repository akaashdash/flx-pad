# Testing

Everything is tested by a program, at several levels. All commands run from the repository's folder
on a Mac with Xcode, [XcodeGen](https://github.com/yonaskolb/XcodeGen), [uv](https://docs.astral.sh/uv/),
Node and Mixxx 2.6.

| Level | Command | Needs | Time |
| --- | --- | --- | --- |
| Mapping logic | `node --test mappings/tests/*.test.cjs` | Node | seconds |
| The mappings in Mixxx | `uv run --no-project tools/test_all.py --jobs 6` | Mixxx, the Mac unlocked and left alone | about 26 minutes |
| The app in the simulator | `uv run --no-project tools/test_all.py --app` (with the above) | an iPad simulator | adds about 15 minutes |
| The app on a real iPad | `tools/test_on_ipad.sh <team id>` | an iPad on the cable | about 10 minutes |
| The cable | `tools/test_cable.sh <team id> <device id>` | the iPad enabled in Audio MIDI Setup | 3 minutes |
| The iPad into Mixxx | `tools/test_cable_mixxx.sh <team id> <device id>` | the same | 6 minutes |

GitHub runs the first level and the app's unit tests on every push (`.github/workflows/build.yml`);
the others need a screen, Mixxx or an iPad.

## The mappings in Mixxx

`tools/test_all.py` opens several copies of Mixxx, each with a copy of your settings, sends every
control of the board to each mapping and checks what Mixxx does: its state, the lights it sends
back and the sound of its main mix. It fails if a control is never tested, a light is never lit, a
check is skipped or Mixxx shows a pop-up. Its header lists the options; the useful ones:

```sh
uv run --no-project tools/test_all.py rekordbox            # one mapping
uv run --no-project tools/test_all.py --only transport     # some sections
uv run --no-project tools/test_all.py --failed             # what failed last time
```

Some sections scroll Mixxx's library, which only works with its window in front: leave the Mac
unlocked with the lid open, and do not use it meanwhile. It plays through the speakers.

After editing `mappings/rekordbox-style` or `mappings/elhanko`, rebuild what users install:

```sh
uv run --no-project tools/build_mappings.py
```

## The app

The UI tests (`FLXPadUITests`) touch every control, with one finger and several, and compare the
exact MIDI bytes with AlphaTheta's MIDI list. They talk to a stand-in bridge inside the test, so
they need neither Mixxx nor a computer link. In the simulator alone:

```sh
xcodegen generate
xcodebuild test -project FLXPad.xcodeproj -scheme FLXPad \
  -destination 'platform=iOS Simulator,name=iPad (A16)' -parallel-testing-enabled NO
```

`BridgeTests` is the exception: the app against a running Mixxx, per mapping. `tools/test_all.py
--app` runs it in the simulator; on an iPad, after `tools/link_ipad.py <mapping>`:

```sh
env TEST_RUNNER_FLXPAD_REAL_BRIDGE=<mapping> xcodebuild test -project FLXPad.xcodeproj -scheme FLXPad \
  -destination "platform=iOS,id=<device id>" -only-testing:FLXPadUITests/BridgeTests \
  -allowProvisioningUpdates DEVELOPMENT_TEAM=<team id> CODE_SIGN_STYLE=Automatic
```

## On a real iPad

`tools/test_on_ipad.sh` lists what to prepare on the iPad. The first run asks for the Mac's login
password several times (answer Always Allow) and, now and then, for a fingerprint or password to
let Xcode automate the iPad: until that is answered the tests wait and then fail with "Timed out
while enabling automation mode".

Measured on an iPad Air (5th generation), iPadOS 26.0.1, 31 December 2026:

| What | Median | Worst |
| --- | --- | --- |
| Finger down until the app sends the message, pads | 12.7 ms | 23.9 ms |
| The same, PLAY | 13.6 ms | 20.0 ms |
| Jog movement until its message | 10.2 ms | 19.1 ms |
| Finger down until Mixxx's answer is back on the iPad, over the cable | 19.8 ms | 30.1 ms |

What iPadOS does with touches, found there:

- Two quick taps in the top 32 points of the screen shrink the app into a window (26.0.1). The
  board starts below that strip.
- Four or five fingers moving together are iPadOS's own gestures: the faders stop and the app
  shrinks away. Only Settings > Multitasking & Gestures switches that off;
  `TouchTests/testFourAndFiveFingersMovingTogetherStayInTheApp` runs with `FLXPAD_GESTURES_OFF=1`
  once it is.
- One swipe up from the bottom edge leaves the app open but raises the Dock over the bottom of the
  board, and the next touch there is the Dock's.
- Not tested with real touches: more than five fingers at once (XCTest drops some), and a resting
  palm.

## Simulator with Mixxx, by hand

The iOS Simulator cannot see the Mac's MIDI ports, so a small bridge relays MIDI for it:

```sh
swift tools/bridge.swift   # start this first, then Mixxx
```

In Mixxx, enable the **FLX-Pad Simulator** controller and choose a mapping. In the simulator, SHIFT
stays on until tapped again, because a mouse cannot hold two buttons.
