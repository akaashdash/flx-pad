#!/bin/zsh
# Builds FLX-Pad and installs it on a connected iPad with your own (free) Apple ID. No tests.
#
#   tools/install_on_ipad.sh [signing team id] [device id]
#
# Needs XcodeGen (brew install xcodegen) and Xcode with your Apple ID added and a signing
# certificate made: Xcode > Settings > Accounts > your Apple ID > Manage Certificates > + > Apple
# Development. The team is read from that certificate; give its ten-character id only if this Mac
# has several. Without a device id the first connected iPad is used.
#
# With a free Apple ID the app runs for seven days: run this again to renew it. Each Apple ID
# needs an app identifier of its own, so one is made from the team id; FLXPAD_BUNDLE_ID sets
# another. docs/INSTALL.md has the steps on the iPad (Developer Mode, trusting the developer).
set -euo pipefail

export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
team=${1:-}
if [[ -z $team ]]; then
  # The team is the organisational unit of an Apple Development certificate in the keychain.
  teams=(${(u)${(f)"$(security find-certificate -a -c 'Apple Development' -p 2>/dev/null \
    | awk '/BEGIN/{c=""} {c=c $0 "\n"} /END/{printf "%s", c | "openssl x509 -noout -subject"; close("openssl x509 -noout -subject")}' \
    | grep -oE 'OU ?= ?[A-Z0-9]{10}' | grep -oE '[A-Z0-9]{10}$')"}})
  if (( $#teams == 0 )); then
    echo "No signing certificate yet. In Xcode: Settings > Accounts > your Apple ID >" >&2
    echo "Manage Certificates > + > Apple Development. Then run this again." >&2
    exit 1
  elif (( $#teams > 1 )); then
    echo "This Mac signs for several teams ($teams): run again with the one to use." >&2
    exit 1
  fi
  team=$teams[1]
fi
bundle=${FLXPAD_BUNDLE_ID:-io.github.flxpad.${team:l}}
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
  echo "No iPad is connected. Connect one by cable, unlock it and trust this Mac." >&2
  exit 1
fi

xcodegen generate
echo "Building FLX-Pad as $bundle for device $device, signed by team $team"
xcodebuild build -quiet -project FLXPad.xcodeproj -scheme FLXPad -configuration Release \
  -destination "platform=iOS,id=$device" -derivedDataPath build/install -allowProvisioningUpdates \
  DEVELOPMENT_TEAM="$team" CODE_SIGN_STYLE=Automatic PRODUCT_BUNDLE_IDENTIFIER="$bundle"
xcrun devicectl device install app --device "$device" build/install/Build/Products/Release-iphoneos/FLXPad.app
if ! xcrun devicectl device process launch --device "$device" "$bundle"; then
  echo "Installed. If it does not open: on the iPad, Settings > General > VPN & Device Management," >&2
  echo "trust your Apple ID under Developer App, then open FLX-Pad." >&2
fi
