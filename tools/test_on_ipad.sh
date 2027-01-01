#!/bin/zsh
# Builds the app, installs it on a connected iPad and runs the app's own tests there: the same
# ones tools/test_all.py --app runs in the simulator, with real fingers replaced by XCTest's.
#
#   tools/test_on_ipad.sh <signing team id> [device id]
#
# The team id is the ten characters under Membership on developer.apple.com (a free personal team
# works). Without a device id the first connected iPad is used; `xcrun devicectl list devices`
# lists them.
#
# Before the first run:
# - connect the iPad by cable, unlock it, trust this Mac, and switch on Developer Mode
#   (Settings > Privacy & Security);
# - with a free team, trust the developer after the first install (Settings > General > VPN &
#   Device Management), then run again;
# - start the app once by hand and allow the local network, or that question covers the controls;
# - lay the iPad flat in landscape, home button or USB port to the right, and keep hands off.
#
# First run on a real iPad (iPad Air, iPadOS 26.0.1): 31 December 2026. What differs there:
# - the app sends to the real MIDI destinations too, so quit Mixxx or expect it to move;
# - MappingTests is left out, because it reads the mapping files from this Mac's disk;
# - BridgeTests is left out, because it needs Mixxx: run it over the cable after
#   tools/link_ipad.py <mapping>, with TEST_RUNNER_FLXPAD_REAL_BRIDGE=<mapping> and
#   -only-testing:FLXPadUITests/BridgeTests;
# - the cable itself has tests of its own: tools/test_cable.sh (every message and light, both
#   ways) and tools/test_cable_mixxx.sh (Mixxx receives every control under each mapping);
# - one swipe up from the bottom edge rises the Dock over the bottom of the board, and the next
#   touch there is the Dock's; Guided Access (Settings > Accessibility) stops that;
# - the first run asks for the Mac's login password several times, once per signed part: answer
#   Always Allow;
# - iPadOS's own four and five finger gestures (Settings > Multitasking & Gestures) may take the
#   touches of the tests that hold many pads: switch them off, as for playing.
set -euo pipefail

team=${1:?usage: tools/test_on_ipad.sh <signing team id> [device id]}
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
cd "${0:A:h}/.."

device=${2:-}
if [[ -z $device ]]; then
  # The first paired iPad that Xcode's device service can reach, by cable or network.
  list=$(mktemp)
  xcrun devicectl list devices --json-output "$list" > /dev/null 2>&1 || true
  device=$(plutil -extract result.devices json -o - "$list" 2>/dev/null | python3 -c '
import json, sys
for d in json.load(sys.stdin):
    c, h = d.get("connectionProperties", {}), d.get("hardwareProperties", {})
    if h.get("deviceType") == "iPad" and c.get("pairingState") == "paired" and c.get("tunnelState") != "unavailable":
        print(h["udid"]); break
' 2>/dev/null || true)
  rm -f "$list"
fi
if [[ -z $device ]]; then
  echo "No iPad is connected. Connect one, unlock it and trust this Mac." >&2
  exit 1
fi
echo "Testing on device $device, signed by team $team"

xcodegen generate

# FLXPAD_BRIDGE_PORT for the unit tests' copy of the app: a port nothing listens on. The UI tests
# give the app the port of their own stand-in bridge, which runs on the iPad beside it.
env TEST_RUNNER_FLXPAD_BRIDGE_PORT=59999 xcodebuild test \
  -project FLXPad.xcodeproj -scheme FLXPad \
  -destination "platform=iOS,id=$device" \
  -derivedDataPath build/device \
  -parallel-testing-enabled NO \
  -allowProvisioningUpdates \
  -skip-testing:FLXPadTests/MappingTests \
  -skip-testing:FLXPadUITests/BridgeTests \
  DEVELOPMENT_TEAM="$team" CODE_SIGN_STYLE=Automatic
