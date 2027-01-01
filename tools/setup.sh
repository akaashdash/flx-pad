#!/bin/zsh
# Sets FLX-Pad up from scratch on a Mac with an iPad on the cable: checks what is needed, installs
# the app on the iPad and the mappings in Mixxx. Installs nothing else itself: it says what to
# install. Safe to run again; docs/INSTALL.md walks through it.
#
#   tools/setup.sh [signing team id] [device id]
set -uo pipefail
cd "${0:A:h}/.."
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}

missing=0
need() {  # need <what> <how to get it> <test command...>
  local what=$1 how=$2; shift 2
  if "$@" > /dev/null 2>&1; then print -- "ok       $what"; else print -- "MISSING  $what: $how"; missing=1; fi
}
need "Xcode" "install it from the App Store and open it once" test -d "$DEVELOPER_DIR"
need "XcodeGen" "brew install xcodegen" command -v xcodegen
need "uv" "brew install uv" command -v uv
need "Mixxx" "install it from mixxx.org, open it once and quit it" test -d /Applications/Mixxx.app
need "a signing certificate" "Xcode > Settings > Accounts > your Apple ID > Manage Certificates > + > Apple Development" \
  sh -c "security find-certificate -c 'Apple Development' > /dev/null"
if (( missing )); then
  print -- "\nGet what is missing, then run this again."
  exit 1
fi

print -- "\n== The app, onto the iPad =="
if ! tools/install_on_ipad.sh "$@"; then
  print -- "\nThe app was not installed: see above. On a first run, answer Always Allow to the Mac's"
  print -- "password questions, switch on Developer Mode on the iPad, and run this again."
  exit 1
fi

print -- "\n== The mappings, into Mixxx =="
if pgrep -xq Mixxx; then
  print -- "Mixxx is open. Quit it and run this again to copy the mappings."
  exit 1
fi
sh tools/install_mappings.sh || exit 1

print -- "\nDone. Now, by hand:"
print -- "1. If FLX-Pad did not open on the iPad: Settings > General > VPN & Device Management >"
print -- "   your Apple ID > Trust, then open it."
print -- "2. On this Mac, in Audio MIDI Setup (opening now): Window > Show Audio Devices, and click"
print -- "   Enable under the iPad."
print -- "3. uv run --no-project tools/link_ipad.py rekordbox   (or built-in, or extended)"
open -a "Audio MIDI Setup"
