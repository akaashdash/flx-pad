#!/bin/zsh
# Builds the app, installs it on a connected iPad and runs the app's own tests there: the same
# ones tools/test_all.py --app runs in the simulator, with real fingers replaced by XCTest's.
#
#   tools/test_on_ipad.sh <signing team id> [device id]
#
# The team id is the ten characters under Membership on developer.apple.com (a free personal team
# works). Without a device id the first connected iPad is used; `xcrun xctrace list devices`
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
# Never run so far: no iPad was connected when this was written. What is expected to differ there:
# - the app sends to the real MIDI destinations too, so quit Mixxx or expect it to move;
# - MappingTests is left out, because it reads the mapping files from this Mac's disk;
# - BridgeTests is left out, because it needs tools/bridge.swift, which is for the simulator;
# - TimingTests' limits were set for the simulator and should pass with room to spare;
# - another team may be refused the bundle ids under io.github.mathr81 (bundleIdPrefix in
#   project.yml): put your own prefix there;
# - iPadOS's own four and five finger gestures (Settings > Multitasking & Gestures) may take the
#   touches of the tests that hold many pads: switch them off, as for playing.
set -euo pipefail

team=${1:?usage: tools/test_on_ipad.sh <signing team id> [device id]}
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
cd "${0:A:h}/.."

device=${2:-}
if [[ -z $device ]]; then
  # "Name (OS version) (identifier)", real devices first, simulators after their own heading.
  device=$(xcrun xctrace list devices 2>/dev/null | sed -n '/^== Devices ==/,/^== /p' \
    | grep -i ipad | head -1 | sed -E 's/.*\(([0-9A-Fa-f-]+)\)[[:space:]]*$/\1/' || true)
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
