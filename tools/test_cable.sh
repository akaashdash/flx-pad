#!/bin/zsh
# Checks the cable between a real iPad and this Mac: every message the app sends arrives here
# unchanged and in order, and every light set from here lights on the iPad.
#
#   tools/test_cable.sh <signing team id> <device id>
#
# The iPad must be enabled in Audio MIDI Setup (Window > Show Audio Devices). Closes Mixxx,
# because the app sends to it too.
set -uo pipefail
team=${1:?usage: tools/test_cable.sh <signing team id> <device id>}
device=${2:?usage: tools/test_cable.sh <signing team id> <device id>}
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
cd "${0:A:h}/.."
mkdir -p build
uv run --no-project python -c 'import sys; sys.path.insert(0, "tools"); import test_all; test_all.quit_mixxx()'
swiftc -O tools/cable.swift -o build/cable || exit 1
build/cable 900 > build/cable-mac.log &
listener=$!
sleep 2
xcodegen generate > /dev/null
env TEST_RUNNER_FLXPAD_CABLE=1 TEST_RUNNER_FLXPAD_BRIDGE_PORT=59999 xcodebuild test \
  -project FLXPad.xcodeproj -scheme FLXPad -destination "platform=iOS,id=$device" \
  -derivedDataPath build/device -parallel-testing-enabled NO -allowProvisioningUpdates \
  -only-testing:FLXPadUITests/CableTests DEVELOPMENT_TEAM="$team" CODE_SIGN_STYLE=Automatic > build/cable-ipad.log 2>&1
result=$?
sleep 2
kill $listener 2> /dev/null
grep -E "Test Case.*(passed|failed)|error: -|CABLE-LIT|CABLE-COUNT" build/cable-ipad.log | sed -E 's#/Users/[^ ]*/##' | cut -c1-300
uv run --no-project python -I - <<'PY' || result=1
import re, sys
sent = re.findall(r"CABLE-SENT ([0-9A-F ]{8})", open("build/cable-ipad.log", errors="replace").read())
got = re.findall(r"(?m)^RX ([0-9A-F ]{8})$", open("build/cable-mac.log").read())
print(f"the app sent {len(sent)} messages in the first test; the Mac received {len(got)} in all")
if not sent:
    sys.exit("no CABLE-SENT lines: the first test did not finish")
for start in range(len(got) - len(sent) + 1):
    if got[start] == sent[0] and got[start:start + len(sent)] == sent:
        print("every one arrived over the cable, unchanged and in order")
        break
else:
    best = max(range(max(1, len(got) - len(sent) + 1)), key=lambda s: sum(a == b for a, b in zip(got[s:], sent)))
    first = next((i for i, (a, b) in enumerate(zip(got[best:], sent)) if a != b), min(len(sent), len(got) - best))
    print(f"MISMATCH at message {first}: sent {sent[first:first + 4]}, received {got[best + first:best + first + 4]}")
    sys.exit(1)
PY
exit $result
