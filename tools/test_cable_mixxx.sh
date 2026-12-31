#!/bin/zsh
# Checks that Mixxx itself receives every message of every control of a real iPad on the cable,
# under each of the three mappings, and that no mapping script fails on any of them.
#
#   tools/test_cable_mixxx.sh <signing team id> <device id> [mapping ...]
#
# For each mapping it opens Mixxx on the iPad with its controller log on, has the app's test
# touch every control (FLXPadUITests/CableTests), and compares Mixxx's log with what the app sent.
set -uo pipefail
team=${1:?usage: tools/test_cable_mixxx.sh <signing team id> <device id> [mapping ...]}
device=${2:?usage: tools/test_cable_mixxx.sh <signing team id> <device id> [mapping ...]}
shift 2
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
cd "${0:A:h}/.."
mkdir -p build
result=0
(( $# )) || set -- built-in rekordbox extended
for mapping in "$@"; do
  uv run --no-project tools/link_ipad.py $mapping debug > /dev/null || exit 1
  sleep 12
  env TEST_RUNNER_FLXPAD_CABLE=1 xcodebuild test \
    -project FLXPad.xcodeproj -scheme FLXPad -destination "platform=iOS,id=$device" \
    -derivedDataPath build/device -parallel-testing-enabled NO -allowProvisioningUpdates \
    -only-testing:FLXPadUITests/CableTests/testEveryControlsMessagesCrossTheCable \
    DEVELOPMENT_TEAM="$team" CODE_SIGN_STYLE=Automatic > build/cable-mixxx-$mapping.log 2>&1 || result=1
  sleep 2
  uv run --no-project python -I - $mapping <<'PY' || result=1
import re, sys
from pathlib import Path
mapping = sys.argv[1]
log = (Path.home() / "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx/mixxx.log").read_text(errors="replace")
sent = re.findall(r"CABLE-SENT ([0-9A-F ]{8})", Path(f"build/cable-mixxx-{mapping}.log").read_text(errors="replace"))
got = [" ".join(m) for m in re.findall(r'"incoming: " "iPad: t:\d+ ms status 0x(..) \(.*?\), ctrl 0x(..), val 0x(..)"', log)]
bad = [l for l in log.splitlines() if re.search(r"Critical|Uncaught|ReferenceError|TypeError|SyntaxError|unhandled", l)]
print(f"{mapping}: the app sent {len(sent)}, Mixxx logged {len(got)} from the iPad, {len(bad)} script errors")
for line in bad[:5]:
    print("  ", line[:200])
ok = bool(sent) and not bad and any(got[s:s + len(sent)] == sent for s in range(len(got) - len(sent) + 1))
print(f"{mapping}: " + ("Mixxx received every one, unchanged and in order" if ok else "FAILED"))
sys.exit(0 if ok else 1)
PY
done
exit $result
