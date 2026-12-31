"""One command for every test.

    uv run --no-project tools/test_all.py             # mapping logic, then all three mappings in Mixxx
    uv run --no-project tools/test_all.py --app       # also the app's tests, including the live ones
    uv run --no-project tools/test_all.py rekordbox   # only one mapping in Mixxx

For the Mixxx part it closes Mixxx and runs the three mappings at the same time, each in a Mixxx of
its own, with a copy of your settings (inside Mixxx's sandbox container), a bridge and a MIDI port.
--serial runs them one after another in your own settings instead, and --slow keeps every fixed
wait. In each pass it selects a throwaway TEST copy in
mixxx.cfg and loads two tracks, then again with generated test signals (the test card on deck 1,
then on deck 2, then generated stems), recording Mixxx's main mix to hear what each control does.
Afterwards it restores Mixxx's settings, removes the test files and reopens Mixxx. It plays through
the MacBook speakers; some checks are audible. Leave the Mac
unlocked and alone while it runs: Mixxx only scrolls its library when its window is in front.
"""

import argparse
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "probe"))

import audio  # noqa: E402
import make_stems  # noqa: E402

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

# Instances run in parallel keep their settings here, where Mixxx's sandbox lets it write.
LANES = Path.home() / "Library/Containers/org.mixxx.mixxx/Data/flx-pad-test"
MIXXX = "/Applications/Mixxx.app/Contents/MacOS/Mixxx"
BRIDGE_BUILD = ROOT / "build" / "bridge"
FRONT_LOCK = ROOT / "build" / "front.lock"
STARTED: list[
    subprocess.Popen
] = []  # instances and bridges that must not outlive the run
STOPPING = threading.Event()
RECORDING_DIR = threading.Lock()


def run(*command: str) -> int:
    print("$", " ".join(command), flush=True)
    return subprocess.run(command, cwd=ROOT).returncode


def own_mixxx() -> list[int]:
    """The user's Mixxx (or the one a serial run opened): never a test copy with its own settings."""
    listed = subprocess.run(
        ["ps", "-axo", "pid=,command="], capture_output=True, text=True
    ).stdout
    found = re.findall(r"(?m)^\s*(\d+) \S*/MacOS/Mixxx\b(.*)$", listed)
    return [int(pid) for pid, arguments in found if "--settings-path" not in arguments]


def mixxx_running() -> bool:
    return bool(own_mixxx())


def apple_event(pid: int, action: str) -> None:
    """Asks one Mixxx process, by id. By name, the request could reach a test copy that is busy."""
    script = f'ObjC.import("AppKit"); $.NSRunningApplication.runningApplicationWithProcessIdentifier({pid}).{action}'
    subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True)


def quit_mixxx() -> None:
    """Closes Mixxx politely. If a deck is playing it asks "Exit Mixxx?" and waits for a click
    nobody will make, so after a short wait it is ended instead."""
    for wait, action in ((12, "terminate"), (12, "terminate"), (5, None)):
        for pid in own_mixxx():
            if action:
                apple_event(pid, action)
            else:
                print("Mixxx was waiting at a question, so it was ended.", flush=True)
                os.kill(pid, signal.SIGTERM)
        for _ in range(wait):
            if not own_mixxx():
                time.sleep(1)
                return
            time.sleep(1)
    sys.exit("Mixxx did not close.")


def select_mapping(path: str, config: Path = CONFIG, device: str = DEVICE) -> None:
    """Points the simulator's controller at a mapping and enables it. Mixxx must be closed."""
    text = config.read_text(encoding="utf-8")
    if device != DEVICE:  # an instance of its own must not open anybody else's port
        text = re.sub(r"(?m)^FLX-Pad_\S+ .*\n", "", text)
    for section, value in (("ControllerPreset", path), ("Controller", "1")):
        if f"[{section}]" not in text:
            text += f"\n[{section}]\n"
        text = (
            re.sub(rf"(?m)^{device} .*\n", "", text)
            if section == "ControllerPreset"
            else text
        )
        text = re.sub(
            rf"(?s)(\[{section}\]\n)(.*?)(?=\n\[|\Z)",
            lambda m: m[1]
            + re.sub(rf"(?m)^{device} .*\n?", "", m[2])
            + f"{device} {value}\n",
            text,
            count=1,
        )
    config.write_text(text, encoding="utf-8")


def bridge_listening(port: int = 51000) -> bool:
    return (
        subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True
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


# Simulator clones the app's own tests are spread over, a test class at a time. Three passed
# repeatedly on an 8-core Mac with 16 GB that was busy with Mixxx; other counts were not compared.
APP_TEST_WORKERS = 3


def xcodebuild(*extra: str, env: tuple[str, ...] = (), workers: int = 1) -> int:
    """Runs the app's tests; on `workers` simulator clones at once if more than one."""
    parallel = (
        ["YES", "-parallel-testing-worker-count", str(workers)]
        if workers > 1
        else ["NO"]
    )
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
        *parallel,
        "-derivedDataPath",
        "build",
        *extra,
    )


def app_tests() -> int:
    if run("env", f"DEVELOPER_DIR={DEVELOPER}", "xcodegen", "generate"):
        return 1
    # The live tests against Mixxx (live_app_tests) share one Mixxx and stay on one simulator.
    return xcodebuild(
        env=("TEST_RUNNER_FLXPAD_BRIDGE_PORT=59999",), workers=APP_TEST_WORKERS
    )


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
    for pid in own_mixxx():
        apple_event(pid, "activateWithOptions(1 << 1)")


def prepare_settings(settings: Path = SETTINGS) -> None:
    """Each pass starts from the user's settings and effects, with Extended's Beat FX presets first
    in the order mappings/README.md asks for, and from empty samplers. Mixxx must be closed."""
    effects, samplers = settings / EFFECTS.name, settings / SAMPLERS.name
    shutil.copy2(BACKUP / CONFIG.name, settings / CONFIG.name)
    shutil.copy2(BACKUP / EFFECTS.name, effects)
    names = [
        re.search("<Name>([^<]*)</Name>", f.read_text(encoding="utf-8"))[1]
        for f in sorted(CHAINS.glob("*.xml"))
    ]
    text = effects.read_text(encoding="utf-8")
    for name in names:
        text = (
            text.replace(f"<ChainPresetName>{name}</ChainPresetName>", "")
            if name
            else text
        )
    first = "".join(f"\n  <ChainPresetName>{name}</ChainPresetName>" for name in names)
    text, count = re.subn("<ChainPresetList>", lambda m: m[0] + first, text, count=1)
    assert count == 1, "effects.xml has no ChainPresetList"
    effects.write_text(text, encoding="utf-8")
    empty = "".join(f' <sampler group="[Sampler{n}]"/>\n' for n in range(1, 17))
    samplers.write_text(
        f"<!DOCTYPE SamplerBank>\n<samplerbank>\n{empty}</samplerbank>\n",
        encoding="utf-8",
    )


def passes(mapping: str, tracks: list[Path]) -> list[tuple[list[Path], list[str]]]:
    """What each run of Mixxx has on the decks, and what it tells run.py."""
    found = [
        (tracks, []),
        (audio.tracks(), ["--audio"]),
        (audio.tracks()[::-1], ["--audio", "--deck", "2"]),
    ]
    if mapping in STEM_MAPPINGS:
        found.append((sorted((MUSIC / "stems").glob("*.stem.mp4"))[:2], ["--stems"]))
        tones = make_stems.TONES
        found.append(([tones, tones], ["--stems", "--audio"]))
    return found


def label(mapping: str, extra: list[str]) -> str:
    return (
        f"{mapping}{' (stems)' if '--stems' in extra else ''}"
        f"{' (audio)' if '--audio' in extra else ''}"
        f"{' (deck 2)' if '--deck' in extra else ''}"
    )


def stop_process(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(30)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def lane(mapping: str, port: int, tracks: list[Path], only: str, failed: list) -> None:
    """One mapping in its own Mixxx: its own settings, bridge, MIDI port and recordings."""
    settings, name = LANES / mapping, f"FLX-Pad Test {mapping}"
    recordings = audio.REC.parent / f"rec-{mapping}"
    test_copy = f"FLXPad-TEST-{TESTS[mapping]}.midi.xml"
    env = {
        **os.environ,
        "FLXPAD_BRIDGE_PORT": str(port),
        "FLXPAD_FRONT_LOCK": str(FRONT_LOCK),
        "FLXPAD_REC": str(recordings),
    }
    bridge = subprocess.Popen(
        [BRIDGE_BUILD],
        env={**env, "FLXPAD_BRIDGE_NAME": name},
        stdout=subprocess.DEVNULL,
    )
    STARTED.append(bridge)
    recordings.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(30):
            if bridge_listening(port) or bridge.poll() is not None:
                break
            time.sleep(0.2)
        if bridge.poll() is not None or not bridge_listening(port):
            failed.append(f"{mapping}: the MIDI bridge did not start")
            return
        todo = passes(mapping, tracks)
        for index, (loaded, extra) in enumerate(todo):
            if STOPPING.is_set():
                return
            what = label(mapping, extra)
            print(f"\n=== {what} mapping in Mixxx", flush=True)
            started = time.monotonic()
            shutil.rmtree(settings, ignore_errors=True)
            shutil.copytree(
                SETTINGS, settings, ignore=shutil.ignore_patterns("mixxx.log*")
            )
            (settings / "controllers").mkdir(exist_ok=True)
            for source in (ROOT / "build" / "probe").iterdir():
                shutil.copy(source, settings / "controllers" / source.name)
            prepare_settings(settings)
            if "--audio" in extra:
                with RECORDING_DIR:  # configure() reads where to record from here
                    usual = audio.REC_IN_MIXXX
                    audio.REC_IN_MIXXX = usual.parent / recordings.name
                    audio.configure(settings / CONFIG.name)
                    audio.REC_IN_MIXXX = usual
            select_mapping(
                str(settings / "controllers" / test_copy),
                settings / CONFIG.name,
                name.replace(" ", "_"),
            )
            (settings / SOUND.name).write_text(SPEAKERS, encoding="utf-8")
            with FRONT_LOCK.open("w") as front:  # a starting app takes the front
                fcntl.flock(front, fcntl.LOCK_EX)
                mixxx = subprocess.Popen(
                    [MIXXX, "--settings-path", str(settings), *map(str, loaded)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                STARTED.append(mixxx)
                time.sleep(8)
            if only:
                extra = [*extra, "--only", only]
            if index + 1 < len(todo):
                extra = [*extra, "--more"]
            checks = subprocess.Popen(
                ["uv", "run", "--no-project", "tools/probe/run.py", mapping, *extra],
                cwd=ROOT,
                env={**env, "FLXPAD_MIXXX_PID": str(mixxx.pid)},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            STARTED.append(checks)
            for line in checks.stdout:
                print(f"[{mapping}] {line}", end="", flush=True)
            if checks.wait():
                failed.append(what)
                log = settings / "mixxx.log"
                if log.exists():
                    shutil.copy(log, ROOT / "build" / f"mixxx-{mapping}-{index}.log")
            stop_process(mixxx)
            print(
                f"=== {what} took {time.monotonic() - started:.0f}s",
                flush=True,
            )
    except Exception as error:  # the other mappings carry on
        failed.append(f"{mapping}: {type(error).__name__} {error}")
    finally:
        stop_process(bridge)
        shutil.rmtree(recordings, ignore_errors=True)


def parallel(mappings: list[str], tracks: list[Path], only: str) -> list[str]:
    BRIDGE_BUILD.parent.mkdir(exist_ok=True)
    if run("swiftc", "-O", "tools/bridge.swift", "-o", str(BRIDGE_BUILD)):
        return ["MIDI bridge build"]
    failed: list[str] = []
    ports = [51001 + list(TESTS).index(mapping) for mapping in mappings]
    threads = [
        threading.Thread(
            target=lane, args=(mapping, port, tracks, only, failed), daemon=True
        )
        for mapping, port in zip(mappings, ports)
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        STOPPING.set()
        for process in reversed(STARTED):
            if process.poll() is None:
                stop_process(process)
        for thread in threads:
            thread.join(60)
        shutil.rmtree(LANES, ignore_errors=True)
    return failed


def mixxx_tests(
    mappings: list[str], app: bool, only: str = "", serial: bool = False
) -> list[str]:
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
    own = serial or app  # whether your own settings get written to
    try:
        for source in (ROOT / "build" / "probe").iterdir() if own else []:
            shutil.copy(source, CONTROLLERS / source.name)
        if not serial:
            failed = parallel(mappings, tracks, only)
        if serial or app:
            stop_apps()  # the checker takes the app's place on the bridge
            bridge = start_bridge()
        for mapping in mappings if serial else []:
            todo = passes(mapping, tracks)
            for index, (loaded, extra) in enumerate(todo):
                print(
                    f"\n=== {mapping} mapping in Mixxx {' '.join(extra)}",
                    flush=True,
                )
                stop_apps()
                quit_mixxx()
                prepare_settings()
                if "--audio" in extra:
                    audio.configure(CONFIG)
                open_mixxx(
                    str(CONTROLLERS / f"FLXPad-TEST-{TESTS[mapping]}.midi.xml"), loaded
                )
                if only:
                    extra = [*extra, "--only", only]
                if index + 1 < len(todo):
                    extra = [*extra, "--more"]
                if run(
                    "uv", "run", "--no-project", "tools/probe/run.py", mapping, *extra
                ):
                    failed.append(label(mapping, extra))
        if app:
            failed += live_app_tests(mappings, tracks)
    finally:
        quit_mixxx()
        for file in SAVED if own else []:
            if file == SOUND and "<SoundDevice " not in (BACKUP / file.name).read_text(
                encoding="utf-8"
            ):
                print(
                    "Mixxx had no output configured, so it is left on the MacBook speakers."
                )
                continue
            shutil.copy2(BACKUP / file.name, file)
        # Never leave the controller pointing at a test file that is about to be removed.
        if own and "FLXPad-TEST-" in CONFIG.read_text(encoding="utf-8"):
            select_mapping(BUNDLED)
        for file in copied if own else []:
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
    parser.add_argument(
        "--serial", action="store_true", help="one Mixxx, in your own settings"
    )
    parser.add_argument("--slow", action="store_true", help="keep every fixed wait")
    args = parser.parse_args()
    os.environ["FLXPAD_FAST"] = "0" if args.slow else "1"
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("Stopped"))  # still restores

    failed = []
    if run(
        "node", "--test", *map(str, sorted((ROOT / "mappings" / "tests").glob("*.cjs")))
    ):
        failed.append("mapping logic")
    if args.app and app_tests():
        failed.append("app tests")
    failed += mixxx_tests(
        args.mappings or list(TESTS), args.app, args.only, args.serial
    )
    print("\nALL TESTS PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
