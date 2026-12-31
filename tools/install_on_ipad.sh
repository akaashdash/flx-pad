#!/bin/zsh
# Builds FLX-Pad and installs it on a connected iPad with your own (free) Apple ID. No tests.
#
#   tools/install_on_ipad.sh <signing team id> [device id]
#
# Needs Xcode with your Apple ID added (Xcode > Settings > Accounts) and XcodeGen
# (brew install xcodegen). The team id is the ten characters Xcode shows for your Personal Team
# (Accounts > your Apple ID > Personal Team), or under Membership on developer.apple.com.
# Without a device id the first connected iPad is used.
#
# With a free Apple ID the app runs for seven days: run this again to renew it. Each Apple ID
# needs an app identifier of its own, so one is made from the team id; FLXPAD_BUNDLE_ID sets
# another. docs/INSTALL.md has the steps on the iPad (Developer Mode, trusting the developer).
set -euo pipefail

team=${1:?usage: tools/install_on_ipad.sh <signing team id> [device id]}
bundle=${FLXPAD_BUNDLE_ID:-io.github.flxpad.${team:l}}
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
cd "${0:A:h}/.."

device=${2:-}
if [[ -z $device ]]; then
  # "Name (OS version) (identifier)", real devices first, simulators after their own heading.
  device=$(xcrun xctrace list devices 2>/dev/null | sed -n '/^== Devices ==/,/^== /p' \
    | grep -i ipad | head -1 | sed -E 's/.*\(([0-9A-Fa-f-]+)\)[[:space:]]*$/\1/' || true)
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
