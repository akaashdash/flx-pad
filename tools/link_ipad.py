"""Points Mixxx at a real iPad on the cable and opens it with two test tracks.

    uv run --no-project tools/link_ipad.py [built-in|rekordbox|extended] [debug] [device=<name>]

First plug the iPad in, open FLX-Pad on it and click Enable under the iPad in Audio MIDI Setup
(Window > Show Audio Devices). Mixxx then lists it as the controller "iPad". Closes Mixxx if open.
Over Wi-Fi or Bluetooth the iPad has another name in Mixxx (as "Network Session 1"): give it
with device=, and the cable's "iPad" is switched off so that only that link is used.
With "debug", Mixxx writes every message it receives into its log (see tools/test_cable_mixxx.sh).
To check the link from end to end, run the one test that needs it on the iPad:

    env TEST_RUNNER_FLXPAD_DEVICE_LINK=1 xcodebuild test -project FLXPad.xcodeproj -scheme FLXPad \
      -destination "platform=iOS,id=<device>" -only-testing:FLXPadUITests/DeviceLinkTests \
      -allowProvisioningUpdates DEVELOPMENT_TEAM=<team> CODE_SIGN_STYLE=Automatic
"""

import re
import sys

sys.path.insert(0, "tools")
import test_all as t

MAPPINGS = {
    "built-in": t.BUNDLED,
    "rekordbox": str(t.CONTROLLERS / "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml"),
    "extended": str(t.CONTROLLERS / "Pioneer-DDJ-FLX4-flxpad-extended.midi.xml"),
}
mapping = MAPPINGS[sys.argv[1] if len(sys.argv) > 1 else "rekordbox"]
t.quit_mixxx()
text = t.CONFIG.read_text(encoding="utf-8")
device = next((a[7:] for a in sys.argv[2:] if a.startswith("device=")), "iPad").replace(
    " ", "_"
)
for section, value in (("ControllerPreset", mapping), ("Controller", "1")):
    text = re.sub(
        rf"(?s)(\[{section}\]\n)(.*?)(?=\n\[|\Z)",
        lambda m: m[1]
        + re.sub(rf"(?m)^({re.escape(device)}|iPad) .*\n?", "", m[2])
        + f"{device} {value}\n"
        + (
            ""
            if device == "iPad"
            else f"iPad {mapping if section == 'ControllerPreset' else 0}\n"
        ),
        text,
        count=1,
    )
t.CONFIG.write_text(text, encoding="utf-8")
tracks = sorted(t.MUSIC.glob("*.mp3"))[:2]
t.open_mixxx(
    mapping, (["--controller-debug"] if "debug" in sys.argv[2:] else []) + tracks
)
print("opened")
