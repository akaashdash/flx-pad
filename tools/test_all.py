"""One command for every test.

    uv run --no-project tools/test_all.py             # mapping logic, then all three mappings in Mixxx
    uv run --no-project tools/test_all.py --app       # also the app's tests, including the live ones
    uv run --no-project tools/test_all.py rekordbox   # only one mapping in Mixxx

For the Mixxx part it closes and reopens Mixxx for each mapping, selects a throwaway TEST copy in
mixxx.cfg and loads two tracks, then again with generated test signals, recording Mixxx's main
mix to hear what each control does. Afterwards it restores Mixxx's settings, removes the test files
and reopens Mixxx. It plays through the MacBook speakers; some checks are audible. Leave Mixxx in front while it runs:
it only scrolls its library when focused.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "probe"))

import audio  # noqa: E402

SETTINGS = (
    Path.home()
    / "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx"
)
CONFIG = SETTINGS / "mixxx.cfg"
SOUND = SETTINGS / "soundconfig.xml"
SAVED = [
    CONFIG,
    SOUND,
    SETTINGS / "effects.xml",
    SETTINGS / "samplers.xml",
]  # restored afterwards
# Without an output device Mixxx stops at a dialog, so tests use the Mac's own speakers.
SPEAKERS = """<!DOCTYPE SoundManagerConfig>
<SoundManagerConfig api="Core Audio" deck_count="4"
  force_network_clock="0" latency="5" samplerate="48000" sync_buffers="2">
 <SoundDevice name="MacBook Pro Speakers" portAudioIndex="1">
  <output channel="0" channel_count="2" index="0" type="Master"/>
 </SoundDevice>
</SoundManagerConfig>
"""
CONTROLLERS = SETTINGS / "controllers"
EFFECTS = SETTINGS / "effects.xml"
CHAINS = ROOT / "mappings" / "elhanko" / "chains"
SAMPLERS = SETTINGS / "samplers.xml"
BACKUP = ROOT / "build" / "mixxx-backup"
BUNDLED = (
    "/Applications/Mixxx.app/Contents/Resources/controllers/Pioneer-DDJ-FLX4.midi.xml"
)
MUSIC = Path.home() / "Music" / "flx-pad-test"
DEVICE = "FLX-Pad_Simulator"
TESTS = {"built-in": "1-built-in", "rekordbox": "2-rekordbox", "extended": "3-extended"}
STEM_MAPPINGS = ["built-in", "extended"]  # the mappings with stem pads


def run(*command: str) -> int:
    print("$", " ".join(command), flush=True)
    return subprocess.run(command, cwd=ROOT).returncode


def mixxx_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Mixxx"], capture_output=True).returncode == 0


def quit_mixxx() -> None:
    if not mixxx_running():
        return
    for second in range(60):
        if not mixxx_running():
            time.sleep(1)
            return
        if (
            second % 8 == 0
        ):  # a request made while Mixxx is still starting is ignored, so ask again
            subprocess.run(
                ["osascript", "-e", 'tell application "Mixxx" to quit'],
                capture_output=True,
            )
        time.sleep(1)
    sys.exit(
        "Mixxx did not close. It may be asking to confirm, for example because a deck is playing."
    )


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


DEVELOPER = "/Applications/Xcode.app/Contents/Developer"
APP = "io.github.mathr81.flxpad"
SIMULATOR = "platform=iOS Simulator,name=iPad (A16)"


def stop_apps() -> None:
    """Quits the app in every booted simulator: a leftover one would take the bridge from a test."""
    env = {**os.environ, "DEVELOPER_DIR": DEVELOPER}
    listed = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "booted", "-j"],
        capture_output=True,
        text=True,
        env=env,
    )
    for devices in json.loads(listed.stdout or '{"devices": {}}')["devices"].values():
        for device in devices:
            subprocess.run(
                ["xcrun", "simctl", "terminate", device["udid"], APP],
                capture_output=True,
                env=env,
            )


def xcodebuild(*extra: str, env: tuple[str, ...] = ()) -> int:
    return run(
        "env",
        f"DEVELOPER_DIR={DEVELOPER}",
        *env,
        "xcodebuild",
        "test",
        "-quiet",
        "-project",
        "FLXPad.xcodeproj",
        "-scheme",
        "FLXPad",
        "-destination",
        SIMULATOR,
        "-parallel-testing-enabled",
        "NO",
        "-derivedDataPath",
        "build",
        *extra,
    )


def app_tests() -> int:
    if run("env", f"DEVELOPER_DIR={DEVELOPER}", "xcodegen", "generate"):
        return 1
    return xcodebuild()


def live_app_tests(mappings: list[str], tracks: list[Path]) -> list[str]:
    """The app's own taps against each mapping, through the bridge."""
    failed = []
    for mapping in mappings:
        print(f"\n=== the app against Mixxx: {mapping}", flush=True)
        stop_apps()
        quit_mixxx()
        prepare_settings()
        test_copy = CONTROLLERS / f"FLXPad-TEST-{TESTS[mapping]}.midi.xml"
        open_mixxx(BUNDLED if mapping == "built-in" else str(test_copy), tracks)
        chosen = f"TEST_RUNNER_FLXPAD_REAL_BRIDGE={mapping}"
        if xcodebuild("-only-testing:FLXPadUITests/BridgeTests", env=(chosen,)):
            failed.append(f"live app tests ({mapping})")
        stop_apps()
    return failed


def open_mixxx(mapping: str, tracks: list[Path]) -> None:
    quit_mixxx()
    select_mapping(mapping)
    SOUND.write_text(SPEAKERS, encoding="utf-8")
    subprocess.run(["open", "-a", "Mixxx", "--args", *map(str, tracks)], check=True)
    time.sleep(8)
    subprocess.run(
        ["osascript", "-e", 'tell application "Mixxx" to activate'], capture_output=True
    )


def prepare_settings() -> None:
    """Each pass starts from the user's settings and effects, with Extended's Beat FX presets first
    in the order mappings/README.md asks for, and from empty samplers. Mixxx must be closed."""
    shutil.copy2(BACKUP / CONFIG.name, CONFIG)
    shutil.copy2(BACKUP / EFFECTS.name, EFFECTS)
    names = [
        re.search("<Name>([^<]*)</Name>", f.read_text(encoding="utf-8"))[1]
        for f in sorted(CHAINS.glob("*.xml"))
    ]
    text = EFFECTS.read_text(encoding="utf-8")
    for name in names:
        text = (
            text.replace(f"<ChainPresetName>{name}</ChainPresetName>", "")
            if name
            else text
        )
    first = "".join(f"\n  <ChainPresetName>{name}</ChainPresetName>" for name in names)
    text, count = re.subn("<ChainPresetList>", lambda m: m[0] + first, text, count=1)
    assert count == 1, "effects.xml has no ChainPresetList"
    EFFECTS.write_text(text, encoding="utf-8")
    empty = "".join(f' <sampler group="[Sampler{n}]"/>\n' for n in range(1, 17))
    SAMPLERS.write_text(
        f"<!DOCTYPE SamplerBank>\n<samplerbank>\n{empty}</samplerbank>\n",
        encoding="utf-8",
    )


def mixxx_tests(mappings: list[str], app: bool, only: str = "") -> list[str]:
    tracks = sorted(MUSIC.glob("*.mp3"))[:2]
    if len(tracks) < 2:
        sys.exit(f"Put two test tracks in {MUSIC}")
    if run("uv", "run", "--no-project", "tools/probe/build.py"):
        return ["test mapping build"]
    if run("uv", "run", "--no-project", "tools/probe/make_stems.py"):
        return ["stem test tracks"]
    run("sh", "tools/install_mappings.sh", "--chains")
    audio.make_tracks()
    was_running = mixxx_running()
    quit_mixxx()
    BACKUP.mkdir(parents=True, exist_ok=True)
    for file in SAVED:
        shutil.copy2(file, BACKUP / file.name)
    CONTROLLERS.mkdir(exist_ok=True)
    copied = [CONTROLLERS / f.name for f in (ROOT / "build" / "probe").iterdir()]
    bridge, failed = None, []
    try:
        for source in (ROOT / "build" / "probe").iterdir():
            shutil.copy(source, CONTROLLERS / source.name)
        stop_apps()  # the checker takes the app's place on the bridge
        bridge = start_bridge()
        for mapping in mappings:
            stems = MUSIC / "stems"
            passes = [(tracks, []), (audio.tracks(), ["--audio"])]
            if mapping in STEM_MAPPINGS:
                passes.append((sorted(stems.glob("*.stem.mp4"))[:2], ["--stems"]))
            for index, (loaded, extra) in enumerate(passes):
                print(
                    f"\n=== {mapping} mapping in Mixxx {' '.join(extra)}",
                    flush=True,
                )
                stop_apps()
                quit_mixxx()
                prepare_settings()
                if "--audio" in extra:  # Extended's PAD FX need effects to switch
                    audio.configure(CONFIG, mapping == "extended")
                open_mixxx(
                    str(CONTROLLERS / f"FLXPad-TEST-{TESTS[mapping]}.midi.xml"), loaded
                )
                if only:
                    extra = [*extra, "--only", only]
                if index + 1 < len(passes):
                    extra = [*extra, "--more"]
                if run(
                    "uv", "run", "--no-project", "tools/probe/run.py", mapping, *extra
                ):
                    failed.append(
                        f"{mapping}{' (stems)' if '--stems' in extra else ''}"
                        f"{' (audio)' if '--audio' in extra else ''}"
                    )
        if app:
            failed += live_app_tests(mappings, tracks)
    finally:
        quit_mixxx()
        for file in SAVED:
            if file == SOUND and "<SoundDevice " not in (BACKUP / file.name).read_text(
                encoding="utf-8"
            ):
                print(
                    "Mixxx had no output configured, so it is left on the MacBook speakers."
                )
                continue
            shutil.copy2(BACKUP / file.name, file)
        # Never leave the controller pointing at a test file that is about to be removed.
        if "FLXPad-TEST-" in CONFIG.read_text(encoding="utf-8"):
            select_mapping(BUNDLED)
        for file in copied:
            file.unlink(missing_ok=True)
        if bridge:
            bridge.terminate()
            print(
                "To use the app: run `swift tools/bridge.swift`, THEN open Mixxx (it looks for MIDI at startup)."
            )
        elif was_running:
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
    parser.add_argument("--only", default="", help="run only these Mixxx sections")
    args = parser.parse_args()

    failed = []
    if run(
        "node", "--test", *map(str, sorted((ROOT / "mappings" / "tests").glob("*.cjs")))
    ):
        failed.append("mapping logic")
    if args.app and app_tests():
        failed.append("app tests")
    failed += mixxx_tests(args.mappings or list(TESTS), args.app, args.only)
    print("\nALL TESTS PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
