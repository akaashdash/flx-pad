"""One command for every test.

    uv run --no-project tools/test_all.py             # mapping logic, then all three mappings in Mixxx
    uv run --no-project tools/test_all.py --app       # also the app's own tests in the simulator
    uv run --no-project tools/test_all.py rekordbox   # only one mapping in Mixxx

For the Mixxx part it closes and reopens Mixxx for each mapping, selects a throwaway TEST copy in
mixxx.cfg and loads two tracks. Afterwards it restores Mixxx's settings, removes the test files
and reopens Mixxx. Leave Mixxx in front while it runs: it only scrolls its library when focused.
"""

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = (
    Path.home()
    / "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx"
)
CONFIG, EFFECTS = SETTINGS / "mixxx.cfg", SETTINGS / "effects.xml"
CONTROLLERS = SETTINGS / "controllers"
BACKUP = ROOT / "build" / "mixxx-backup"
BUNDLED = (
    "/Applications/Mixxx.app/Contents/Resources/controllers/Pioneer-DDJ-FLX4.midi.xml"
)
MUSIC = Path.home() / "Music" / "flx-pad-test"
DEVICE = "FLX-Pad_Simulator"
TESTS = {"built-in": "1-built-in", "rekordbox": "2-rekordbox", "extended": "3-extended"}


def run(*command: str) -> int:
    print("$", " ".join(command), flush=True)
    return subprocess.run(command, cwd=ROOT).returncode


def mixxx_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Mixxx"], capture_output=True).returncode == 0


def quit_mixxx() -> None:
    if not mixxx_running():
        return
    subprocess.run(
        ["osascript", "-e", 'tell application "Mixxx" to quit'], capture_output=True
    )
    for _ in range(40):
        if not mixxx_running():
            time.sleep(1)
            return
        time.sleep(1)
    sys.exit("Mixxx did not close. Close it yourself and run this again.")


def select_mapping(path: str) -> None:
    """Points the simulator's controller at a mapping and enables it. Mixxx must be closed."""
    text = CONFIG.read_text(encoding="utf-8")
    for section, value in (("ControllerPreset", path), ("Controller", "1")):
        if f"[{section}]" not in text:
            text += f"\n[{section}]\n"
        text = (
            re.sub(rf"(?m)^{DEVICE} .*\n", "", text)
            if section == "ControllerPreset"
            else text
        )
        text = re.sub(
            rf"(?s)(\[{section}\]\n)(.*?)(?=\n\[|\Z)",
            lambda m: m[1]
            + re.sub(rf"(?m)^{DEVICE} .*\n?", "", m[2])
            + f"{DEVICE} {value}\n",
            text,
            count=1,
        )
    CONFIG.write_text(text, encoding="utf-8")


def bridge_listening() -> bool:
    return (
        subprocess.run(
            ["lsof", "-nP", "-iTCP:51000", "-sTCP:LISTEN"], capture_output=True
        ).returncode
        == 0
    )


def start_bridge() -> subprocess.Popen | None:
    if bridge_listening():
        return None
    bridge = subprocess.Popen(
        ["swift", "tools/bridge.swift"], cwd=ROOT, stdout=subprocess.DEVNULL
    )
    for _ in range(60):
        if bridge_listening():
            return bridge
        time.sleep(1)
    sys.exit("The MIDI bridge did not start")


def app_in_simulator(action: str) -> None:
    subprocess.run(
        ["xcrun", "simctl", action, "booted", "io.github.mathr81.flxpad"],
        capture_output=True,
        env={
            "DEVELOPER_DIR": "/Applications/Xcode.app/Contents/Developer",
            "PATH": "/usr/bin:/bin",
        },
    )


def app_tests() -> int:
    developer = "DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer"
    if run("xcodegen", "generate"):
        return 1
    return run(
        "env",
        developer,
        "xcodebuild",
        "test",
        "-quiet",
        "-project",
        "FLXPad.xcodeproj",
        "-scheme",
        "FLXPad",
        "-destination",
        "platform=iOS Simulator,name=iPad (A16)",
        "-parallel-testing-enabled",
        "NO",
        "-derivedDataPath",
        "build",
    )


def mixxx_tests(mappings: list[str]) -> list[str]:
    tracks = sorted(MUSIC.glob("*.mp3"))[:2]
    if len(tracks) < 2:
        sys.exit(f"Put two test tracks in {MUSIC}")
    if run("uv", "run", "--no-project", "tools/probe/build.py"):
        return ["test mapping build"]
    was_running = mixxx_running()
    quit_mixxx()
    BACKUP.mkdir(parents=True, exist_ok=True)
    for file in (CONFIG, EFFECTS):
        shutil.copy2(file, BACKUP / file.name)
    CONTROLLERS.mkdir(exist_ok=True)
    copied = [CONTROLLERS / f.name for f in (ROOT / "build" / "probe").iterdir()]
    bridge, failed = None, []
    try:
        for source in (ROOT / "build" / "probe").iterdir():
            shutil.copy(source, CONTROLLERS / source.name)
        app_in_simulator("terminate")  # the checker takes the app's place on the bridge
        bridge = start_bridge()
        for mapping in mappings:
            print(f"\n=== {mapping} mapping in Mixxx", flush=True)
            quit_mixxx()
            select_mapping(str(CONTROLLERS / f"FLXPad-TEST-{TESTS[mapping]}.midi.xml"))
            subprocess.run(
                ["open", "-a", "Mixxx", "--args", *map(str, tracks)], check=True
            )
            time.sleep(8)
            subprocess.run(
                ["osascript", "-e", 'tell application "Mixxx" to activate'],
                capture_output=True,
            )
            if run("uv", "run", "--no-project", "tools/probe/run.py", mapping):
                failed.append(mapping)
    finally:
        quit_mixxx()
        for file in (CONFIG, EFFECTS):
            shutil.copy2(BACKUP / file.name, file)
        # Never leave the controller pointing at a test file that is about to be removed.
        if "FLXPad-TEST-" in CONFIG.read_text(encoding="utf-8"):
            select_mapping(BUNDLED)
        for file in copied:
            file.unlink(missing_ok=True)
        if bridge:
            print(
                "Note: the bridge this run started is stopping; run `swift tools/bridge.swift` to use the app."
            )
            bridge.terminate()
        if was_running:
            subprocess.run(["open", "-a", "Mixxx"])
    return failed


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "mappings", nargs="*", choices=[*TESTS, []], help="default: all three"
    )
    parser.add_argument(
        "--app", action="store_true", help="also run the app's tests in the simulator"
    )
    args = parser.parse_args()

    failed = []
    if run(
        "node", "--test", *map(str, sorted((ROOT / "mappings" / "tests").glob("*.cjs")))
    ):
        failed.append("mapping logic")
    if args.app and app_tests():
        failed.append("app tests")
    failed += mixxx_tests(args.mappings or list(TESTS))
    print("\nALL TESTS PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
