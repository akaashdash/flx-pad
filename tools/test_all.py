"""One command for every test.

    uv run --no-project tools/test_all.py             # mapping logic, then all three mappings in Mixxx
    uv run --no-project tools/test_all.py --app       # also the app's tests, including the live ones
    uv run --no-project tools/test_all.py rekordbox   # only one mapping in Mixxx
    uv run --no-project tools/test_all.py --failed    # only the sections that failed last time

For the Mixxx part it closes Mixxx and runs every mapping's sections spread over several copies of
Mixxx at once, each with a copy of your settings (inside Mixxx's sandbox container), a bridge and
a MIDI port of its own; your own settings are only read. --jobs says how many copies, --serial
runs the mappings one after another in your own settings instead, and --slow keeps every fixed
wait. A pass loads two tracks, the passes after it generated test signals (the test card on deck
1, then on deck 2, then generated stems), recording Mixxx's main mix to hear what each control
does. Each pass is cut into parts of a few minutes; what the parts sent and lit is put together
and judged once for each mapping. The failures are listed at the end and written to
build/last-failures.json, from where --failed takes what to run again. Two runs can go at the same
time. Afterwards it removes the test files and reopens Mixxx. It plays through the MacBook
speakers; some checks are audible. Leave the Mac unlocked and alone while it runs: Mixxx only
scrolls its library when its window is in front.
"""

import argparse
import fcntl
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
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
PROBE = ROOT / "build" / "probe"  # the test mappings, from tools/probe/build.py
MOST_COPIES = 8  # of Mixxx at once
FAILED_ONLY = False  # --failed
ALONE = False  # --alone
REPORT: dict = {}  # what failed, for build/last-failures.json
BUNDLED = (
    "/Applications/Mixxx.app/Contents/Resources/controllers/Pioneer-DDJ-FLX4.midi.xml"
)
MUSIC = Path.home() / "Music" / "flx-pad-test"
DEVICE = "FLX-Pad_Simulator"
TESTS = {"built-in": "1-built-in", "rekordbox": "2-rekordbox", "extended": "3-extended"}
STEM_MAPPINGS = ["built-in", "extended"]  # the mappings with stem pads

# Copies of Mixxx run at once keep their settings here, where Mixxx's sandbox lets it write: one
# folder for each run of this script, named after its process, and in it one for each copy.
LANES = Path.home() / "Library/Containers/org.mixxx.mixxx/Data/flx-pad-test-runs"
MIXXX = "/Applications/Mixxx.app/Contents/MacOS/Mixxx"
BRIDGE_BUILD = ROOT / "build" / "bridge"
# Shared by every run on this Mac, from whichever checkout: front.lock is held by the one test
# whose Mixxx is in front, start.lock by a Mixxx that is waiting for the front to start in, and
# run.lock by every run (alone, if it writes to your own settings).
LOCKS = Path(
    os.environ.get("FLXPAD_LOCKS") or Path.home() / "Library/Caches/flx-pad-test"
)
FRONT_LOCK, START_LOCK = LOCKS / "front.lock", LOCKS / "start.lock"
RUN = ROOT / "build" / f"run-{os.getpid()}"  # this run's test mappings and results
SEEN = (
    ROOT / "build" / "seen"
)  # what the last complete run of each mapping sent and lit
TIMES = ROOT / "build" / "section-times.json"  # how long each section took last time
FAILURES = ROOT / "build" / "last-failures.json"
RESULTS = ROOT / "build" / "last-results.json"
PART_SECONDS = (
    200  # a pass is cut into parts of about this long, each in a Mixxx of its own
)
UNKNOWN_SECONDS = 15  # assumed for a section that has not been timed yet
# Sections are meant to stand alone, and --alone shows which do not. This one needs the Beat FX
# focus that the section before it leaves behind, so the two are never parted.
LEANS_ON = {"fx_arrows": "beat_fx"}
STARTED: list[subprocess.Popen] = []  # bridges and checks that must not outlive the run
INSTANCES: list[subprocess.Popen] = []  # the copies of Mixxx that must not either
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


def test_copies() -> list[int]:
    """The copies of Mixxx that test runs have started, this one's or another's."""
    listed = subprocess.run(
        ["ps", "-axo", "pid=,command="], capture_output=True, text=True
    ).stdout
    found = re.findall(r"(?m)^\s*(\d+) \S*/MacOS/Mixxx\b(.*)$", listed)
    return [int(pid) for pid, arguments in found if "--settings-path" in arguments]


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
APP = "io.github.akaashdash.flxpad"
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


def front_pid() -> int:
    """The process whose windows are in front."""
    found = subprocess.run(
        "lsappinfo info -only pid $(lsappinfo front)",
        shell=True,
        capture_output=True,
        text=True,
    ).stdout
    return int(found.rpartition("=")[2].strip() or 0)


def start_instance(settings: Path, loaded: list[Path]) -> subprocess.Popen:
    """Starts one more copy of Mixxx. A starting app comes to the front, which a test in another
    copy may be holding, so this waits for its turn and keeps it until this copy has arrived.

    Opened in the background instead (open -g) Mixxx stays out of the way, but macOS then holds
    its timers back while it is not in front, and scratching, brake and spinback run on timers.
    """
    with START_LOCK.open("w") as turn, FRONT_LOCK.open("w") as front:
        fcntl.flock(
            turn, fcntl.LOCK_EX
        )  # the next section that wants the front waits behind
        fcntl.flock(front, fcntl.LOCK_EX)
        if STOPPING.is_set():
            raise RuntimeError("the run was stopped")
        mixxx = subprocess.Popen(
            [MIXXX, "--settings-path", str(settings), *map(str, loaded)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        INSTANCES.append(mixxx)
        limit = time.monotonic() + 8
        while time.monotonic() < limit and mixxx.poll() is None:
            if front_pid() == mixxx.pid:
                break
            time.sleep(0.2)
        time.sleep(1)  # for its window to finish coming up
    return mixxx


@dataclass
class Part:
    """Some sections of one pass over one mapping, run in a Mixxx of their own."""

    mapping: str
    key: str  # the pass: main, audio, audio-deck-2, stems or stems-audio
    what: str  # the same for people
    loaded: list[Path]
    extra: list[str]
    names: list[str]
    seconds: float  # how long the sections took last time
    front: bool  # whether they need Mixxx in front
    number: int = 0
    data: dict | None = None  # what run.py reported
    took: float = 0.0
    tail: list[str] = field(default_factory=list)  # the last lines it printed
    gone: bool = False  # whether its Mixxx stopped under it
    launch: float = 0.0  # seconds spent waiting for the front to start Mixxx in


def pass_key(extra: list[str]) -> str:
    return "-".join(word.lstrip("-") for word in extra) or "main"


def split(names: list[str], known) -> list[tuple[list[str], float, bool]]:
    """Cuts a pass's sections into parts of about PART_SECONDS, each in the order they were in.

    The sections that need Mixxx in front go into a part of their own: only one Mixxx can be in
    front, so spread out they would keep several copies waiting for each other.
    """
    units: list[list[str]] = []  # a section that leans on another stays right behind it
    for name in names:
        leader = next((u for u in units if LEANS_ON.get(name) in u), None)
        units.append([name]) if leader is None else leader.append(name)

    def seconds(unit: list[str]) -> float:
        return sum(known(n).get("seconds", UNKNOWN_SECONDS) for n in unit)

    def front(unit: list[str]) -> bool:
        return any(known(n).get("front") for n in unit)

    if ALONE:
        return [(unit, seconds(unit), front(unit)) for unit in units]
    first = [n for unit in units if front(unit) for n in unit]
    rest = [unit for unit in units if not front(unit)]
    count = min(len(rest), max(1, math.ceil(sum(map(seconds, rest)) / PART_SECONDS)))
    groups: list[list[list[str]]] = [[] for _ in range(count)]
    for unit in sorted(
        rest, key=lambda u: -seconds(u)
    ):  # longest first, into the emptiest
        min(groups, key=lambda g: sum(map(seconds, g))).append(unit)
    parts = [sorted((n for unit in g for n in unit), key=names.index) for g in groups]
    found = [(first, seconds(first), True)] if first else []
    return found + [(part, seconds(part), False) for part in parts if part]


def plan(
    mappings: list[str],
    tracks: list[Path],
    only: list[str],
    wanted: dict | None,
    times: dict,
) -> list[Part]:
    """The parts to run. wanted, from --failed, names the sections to keep for each pass."""
    parts = []
    for mapping in mappings:
        listed = subprocess.run(
            ["uv", "run", "--no-project", "tools/probe/run.py", mapping, "--list"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        sections = json.loads(listed.stdout)
        for loaded, extra in passes(mapping, tracks):
            key = pass_key(extra)
            kind = "-".join(k for k in ("stems", "audio") if f"--{k}" in extra)
            names = list(
                dict.fromkeys(sections[kind])
            )  # a name comes once for each deck
            if only:
                names = [n for n in names if n in only]
            if wanted is not None:
                keep = set(wanted.get(mapping, {}).get(key, []))
                keep |= {LEANS_ON[n] for n in keep if n in LEANS_ON}
                names = [n for n in names if n in keep]
            for group, seconds, front in split(
                names, lambda n: times.get(f"{mapping}/{key}/{n}", {})
            ):
                what = label(mapping, extra)
                parts.append(
                    Part(mapping, key, what, loaded, extra, group, seconds, front)
                )
    # The front is the scarce thing, so its parts go first, then the longest.
    parts.sort(key=lambda part: (not part.front, -part.seconds))
    for number, part in enumerate(parts, 1):
        part.number = number
    return parts


def run_part(part: Part, whole: bool, total: int) -> None:
    """One part in its own Mixxx: its own settings, bridge, MIDI port and recordings."""
    mine = f"{os.getpid()}-{part.number}"
    settings, name = LANES / str(os.getpid()) / str(part.number), f"FLX-Pad Test {mine}"
    recordings = audio.REC.parent / f"rec-{mine}"
    test_copy = f"FLXPad-TEST-{TESTS[part.mapping]}.midi.xml"
    tag = f"[{part.what} {part.number}/{total}]"
    started = time.monotonic()
    quiet = {"FLXPAD_BRIDGE_NAME": name, "FLXPAD_BRIDGE_PORT": "0"}
    bridge = subprocess.Popen(
        [BRIDGE_BUILD],
        env={**os.environ, **quiet, "FLXPAD_BRIDGE_QUIET": "1"},
        stdout=subprocess.PIPE,
        text=True,
    )
    STARTED.append(bridge)
    mixxx = None
    try:
        ready = re.search(r"bridge ready on port (\d+)", bridge.stdout.readline())
        if not ready:
            part.tail = ["the MIDI bridge did not start"]
            return
        recordings.mkdir(parents=True, exist_ok=True)
        settings.parent.mkdir(parents=True, exist_ok=True)
        # Under load a read of the settings folder is now and then interrupted.
        for attempt in range(3):
            shutil.rmtree(settings, ignore_errors=True)
            try:
                shutil.copytree(
                    SETTINGS, settings, ignore=shutil.ignore_patterns("mixxx.log*")
                )
                break
            except shutil.Error:
                if attempt == 2:
                    raise
                time.sleep(1)
        (settings / "controllers").mkdir(exist_ok=True)
        for source in PROBE.iterdir():
            shutil.copy(source, settings / "controllers" / source.name)
        chains = settings / "effects" / "chains"  # the presets Extended's Beat FX needs
        chains.mkdir(parents=True, exist_ok=True)
        for chain in CHAINS.glob("*.xml"):
            if not (chains / chain.name).exists():
                shutil.copy(chain, chains / chain.name)
        prepare_settings(settings)
        if "--audio" in part.extra:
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
        asked = time.monotonic()
        mixxx = start_instance(settings, part.loaded)
        part.launch = time.monotonic() - asked
        if STOPPING.is_set():
            return
        seen = RUN / "seen" / part.mapping / f"{part.key}-{mine}.json"
        results = RUN / "results" / f"{part.number}.json"
        env = {
            **os.environ,
            "FLXPAD_BRIDGE_PORT": ready[1],
            "FLXPAD_FRONT_LOCK": str(FRONT_LOCK),
            "FLXPAD_REC": str(recordings),
            "FLXPAD_MIXXX_PID": str(mixxx.pid),
            "FLXPAD_SEEN": str(seen),
            "FLXPAD_RESULTS": str(results),
        }
        chosen = ["--shard" if whole else "--only", ",".join(part.names)]
        checks = subprocess.Popen(
            ["uv", "run", "--no-project", "tools/probe/run.py", part.mapping]
            + [*part.extra, *chosen],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        STARTED.append(checks)
        # A Mixxx that stopped answering, or was closed, must not hold up the run.
        limit = time.monotonic() + 600 + 3 * part.seconds

        def watch() -> None:
            while checks.poll() is None:
                part.gone = part.gone or mixxx.poll() is not None
                if part.gone or time.monotonic() > limit:
                    checks.kill()
                time.sleep(1)

        threading.Thread(target=watch, daemon=True).start()
        for line in checks.stdout:
            part.tail = [*part.tail[-4:], line.strip()]
            print(f"{tag} {line}", end="", flush=True)
        checks.wait()
        if part.gone:
            part.tail.append("Mixxx stopped while the checks ran")
        elif results.exists():
            part.data = json.loads(results.read_text())
        log = settings / "mixxx.log"
        if (checks.returncode or not part.data) and log.exists():
            kept = f"mixxx-{part.mapping}-{part.key}-{part.number}.log"
            shutil.copy(log, ROOT / "build" / kept)
    except Exception as error:  # the other parts carry on
        part.tail.append(f"{type(error).__name__} {error}")
    finally:
        if mixxx:
            stop_process(mixxx)
        stop_process(bridge)
        shutil.rmtree(recordings, ignore_errors=True)
        shutil.rmtree(settings, ignore_errors=True)
        part.took = time.monotonic() - started
        waited = (part.data or {}).get("front_wait", 0)
        print(
            f"=== {tag} took {part.took:.0f}s: {part.launch:.0f}s to start Mixxx in front"
            + (f", {waited:.0f}s waiting for the front" if waited >= 1 else ""),
            flush=True,
        )


def copies_at_once() -> int:
    """How many copies of Mixxx to run at once: one for each core, 2 GB for each, and no more
    than MOST_COPIES on the Mac, counting the copies of another run. A copy takes about a third
    of a core and up to 1 GB; eight at once is the most that has been tried."""
    memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
    most = min(os.cpu_count() or 4, int(memory // 2), MOST_COPIES)
    return max(2, most - len(test_copies()))


def parallel(parts: list[Part], whole: bool, copies: int) -> None:
    """Runs the parts, `copies` at a time, and only one at a time of those that need the front."""
    BRIDGE_BUILD.parent.mkdir(exist_ok=True)
    source = ROOT / "tools" / "bridge.swift"
    if (
        not BRIDGE_BUILD.exists()
        or BRIDGE_BUILD.stat().st_mtime < source.stat().st_mtime
    ):
        fresh = RUN / "bridge"  # built aside: another run may be using the old one
        if run("swiftc", "-O", "tools/bridge.swift", "-o", str(fresh)):
            return
        os.replace(fresh, BRIDGE_BUILD)
    (RUN / "results").mkdir(parents=True, exist_ok=True)
    for stale in LANES.glob("*"):  # what a run that was killed left behind
        listed = subprocess.run(["ps", "-p", stale.name], capture_output=True)
        if stale.name.isdigit() and listed.returncode:
            shutil.rmtree(stale, ignore_errors=True)
    waiting, choosing, total = list(parts), threading.Lock(), len(parts)
    front_busy = False

    def worker() -> None:
        nonlocal front_busy
        while not STOPPING.is_set():
            with choosing:
                if not waiting:
                    return
                part = next((p for p in waiting if not (p.front and front_busy)), None)
                if part:
                    waiting.remove(part)
                    front_busy = front_busy or part.front
            if (
                not part
            ):  # only parts for the front are left, and one of them is running
                time.sleep(1)
                continue
            run_part(part, whole, total)
            if part.front:
                front_busy = False

    print(f"\n=== {total} parts in {copies} copies of Mixxx at a time", flush=True)
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(copies)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        STOPPING.set()
        for _ in range(60):  # a part that was just starting may still start something
            for process in [*reversed(STARTED), *INSTANCES]:
                if process.poll() is None:
                    stop_process(process)
            if not any(thread.is_alive() for thread in threads):
                break
            time.sleep(1)
        shutil.rmtree(LANES / str(os.getpid()), ignore_errors=True)
        if LANES.exists() and not any(LANES.iterdir()):
            LANES.rmdir()


def judge(mapping: str) -> list[list[str]]:
    """What the parts of every pass over a mapping sent and lit, judged together."""
    results = RUN / "results" / f"gate-{mapping}.json"
    env = {**os.environ, "FLXPAD_RESULTS": str(results)}
    env["FLXPAD_SEEN"] = str(RUN / "seen" / mapping)
    gate = subprocess.run(
        ["uv", "run", "--no-project", "tools/probe/run.py", mapping, "--gate"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    for line in gate.stdout.splitlines():
        print(f"[{mapping} coverage] {line}", flush=True)
    if not results.exists():
        return [
            ["FAIL", f"{mapping}: coverage could not be judged", gate.stderr[-300:]]
        ]
    return [row[:3] for row in json.loads(results.read_text())["results"]]


def shared_tests(
    mappings: list[str], tracks: list[Path], only: list[str], copies: int
) -> list[str]:
    """The Mixxx part in copies of Mixxx. Returns the passes that failed."""
    earlier = json.loads(FAILURES.read_text()) if FAILURES.exists() else {}
    wanted = earlier.get("sections", {}) if FAILED_ONLY else None
    times = json.loads(TIMES.read_text()) if TIMES.exists() else {}
    parts = plan(mappings, tracks, only, wanted, times)
    missing = [n for n in only if not any(n in part.names for part in parts)]
    whole = not only
    for mapping in (
        mappings if FAILED_ONLY else []
    ):  # add to what the last whole run saw
        if (SEEN / mapping / "complete").exists():
            shutil.copytree(SEEN / mapping, RUN / "seen" / mapping)
    for mapping in mappings:
        (RUN / "seen" / mapping).mkdir(parents=True, exist_ok=True)
    if parts:
        parallel(parts, whole, copies or copies_at_once())
    elif FAILED_ONLY:
        print("No section failed last time.")

    rows = []  # every result: mapping, pass, section, PASS/FAIL/NOTE, name, detail
    failing: dict = {}  # mapping -> pass -> sections to run again
    for part in parts:
        again = failing.setdefault(part.mapping, {}).setdefault(part.key, set())
        if not part.data:  # it never reported: all of it again
            again.update(part.names)
            detail = " | ".join(part.tail[-3:])
            name = f"the checks did not finish ({', '.join(part.names)})"
            rows.append([part.mapping, part.key, "", "FAIL", name, detail])
            continue
        timed: dict = {}
        for section in part.data["sections"]:  # a section runs once for each deck
            entry = timed.setdefault(
                f"{part.mapping}/{part.key}/{section['name']}",
                {"seconds": 0, "front": False},
            )
            entry["seconds"] = round(entry["seconds"] + section["seconds"], 1)
            entry["front"] = entry["front"] or section["front"]
        times.update(timed)
        for result, name, detail, section in part.data["results"]:
            rows.append([part.mapping, part.key, section, result, name, detail])
            if result == "FAIL":
                again.update([section] if section else part.names)
    # Coverage that failed before stays failed until it is judged again.
    gates = set(earlier.get("coverage", []))
    for mapping in mappings if whole else []:
        complete = (RUN / "seen" / mapping / "complete").exists()
        if FAILED_ONLY and not complete:
            if mapping in failing or mapping in gates:
                print(f"{mapping}: coverage is only judged after a whole run")
            continue
        if FAILED_ONLY and mapping not in failing and mapping not in gates:
            continue
        found = judge(mapping)
        rows += [[mapping, "coverage", "", *row] for row in found]
        gates.discard(mapping)
        if any(row[0] == "FAIL" for row in found):
            gates.add(mapping)
        if all(part.data for part in parts if part.mapping == mapping):
            (RUN / "seen" / mapping / "complete").touch()
            shutil.rmtree(SEEN / mapping, ignore_errors=True)
            shutil.copytree(RUN / "seen" / mapping, SEEN / mapping)

    TIMES.write_text(json.dumps(times, indent=1, sort_keys=True))
    RESULTS.write_text(json.dumps(rows, indent=1))
    # What failed before and was not run again now is still failing.
    kept = earlier.get("sections", {})
    for part in parts:
        left = set(kept.get(part.mapping, {}).get(part.key, [])) - set(part.names)
        kept.setdefault(part.mapping, {})[part.key] = sorted(left)
    for mapping, by_pass in failing.items():
        for key, names in by_pass.items():
            both = set(kept.setdefault(mapping, {}).get(key, [])) | names
            kept[mapping][key] = sorted(both)
    REPORT["sections"] = {
        mapping: {key: names for key, names in by_pass.items() if names}
        for mapping, by_pass in kept.items()
        if any(by_pass.values())
    }
    REPORT["coverage"] = sorted(gates)
    REPORT["checks"] = [
        {"mapping": m, "pass": k, "section": s, "name": n, "detail": d}
        for m, k, s, r, n, d in sorted(rows, key=lambda row: row[:3])
        if r == "FAIL"
    ]
    failed = [f"no section named {name}" for name in missing]
    for part in parts:
        if part.what not in failed and failing[part.mapping][part.key]:
            failed.append(part.what)
    judged = [m for m in sorted(gates) if m in mappings and (whole or FAILED_ONLY)]
    return failed + [f"{mapping} (coverage)" for mapping in judged]


def summary() -> None:
    """The failed checks again, together: by mapping, pass and section."""
    place = None
    for found in REPORT.get("checks", []):
        here = (found["mapping"], found["pass"], found["section"])
        if here != place:
            print(f"\n{here[0]}, {here[1]}" + (f", {here[2]}" if here[2] else ""))
            place = here
        print(f"  FAIL  {found['name']}  [{found['detail']}]")


def stems_ready(tracks: list[Path]) -> bool:
    """Whether the stem test tracks are there and newer than what they are made from."""
    made = [MUSIC / "stems" / f"{t.stem}.stem.mp4" for t in tracks] + [make_stems.TONES]
    sources = [*tracks, ROOT / "tools" / "probe" / "make_stems.py"]
    newest = max(source.stat().st_mtime for source in sources)
    if not all(f.exists() and f.stat().st_mtime >= newest for f in made):
        return False
    for file in made:  # the same look at them that making them ends with
        make_stems.verify(file)
    return True


def screen_locked() -> bool:
    """Behind the lock screen no Mixxx can come to the front, and macOS holds back the timers
    that scratching, brake and the blinking lights run on: nearly every check would fail."""
    session = subprocess.run(
        ["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, text=True
    ).stdout
    return bool(re.search(r"<key>CGSSessionScreenIsLocked</key>\s*<true/>", session))


def take_run_lock(alone: bool):
    """Runs share the Mac, but one that writes to your own settings has it alone."""
    LOCKS.mkdir(parents=True, exist_ok=True)
    handle = (LOCKS / "run.lock").open("w")
    mode = fcntl.LOCK_EX if alone else fcntl.LOCK_SH
    try:
        fcntl.flock(handle, mode | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Waiting for another test run to finish", flush=True)
        fcntl.flock(handle, mode)
    return handle


POPUP_SECONDS = 5  # an extra window this long is a question waiting for an answer


def watch_windows() -> subprocess.Popen | None:
    """Starts tools/windows.swift, which lists the extra windows of every Mixxx on screen."""
    binary, source = ROOT / "build" / "windows", ROOT / "tools" / "windows.swift"
    binary.parent.mkdir(exist_ok=True)
    if not binary.exists() or binary.stat().st_mtime < source.stat().st_mtime:
        if run("swiftc", "-O", str(source), "-o", str(binary)):
            return None
    return subprocess.Popen([str(binary)], stdout=subprocess.PIPE, text=True)


def popups(watcher: subprocess.Popen | None) -> list[str]:
    """The pop-ups a Mixxx showed for a while during the run: each one fails it."""
    if watcher is None:
        return ["the window watcher did not build"]
    watcher.terminate()
    seen: dict[tuple[str, str], list[int]] = {}
    for line in watcher.stdout.read().splitlines():
        second, pid, size = line.split()
        seen.setdefault((pid, size), []).append(int(second))
    found = []
    for (pid, size), seconds in seen.items():
        longest = run_length = 1
        for before, after in zip(seconds, seconds[1:]):
            run_length = run_length + 1 if after - before <= 2 else 1
            longest = max(longest, run_length)
        if longest >= POPUP_SECONDS:
            start = time.strftime("%H:%M:%S", time.localtime(seconds[0]))
            found.append(
                f"a Mixxx showed a pop-up ({size}, process {pid}, from {start}, {longest}s)"
            )
    return found


def mixxx_tests(
    mappings: list[str],
    app: bool,
    only: str = "",
    serial: bool = False,
    copies: int = 0,
) -> list[str]:
    global BACKUP, PROBE
    tracks = sorted(MUSIC.glob("*.mp3"))[:2]
    if len(tracks) < 2:
        sys.exit(f"Put two test tracks in {MUSIC}")
    if screen_locked() and not os.environ.get("FLXPAD_LOCKED_OK"):
        return ["Mixxx (the screen is locked: unlock the Mac and run this again)"]
    own = serial or app  # whether your own settings get written to
    lock = take_run_lock(alone=own)
    # Mixxx keeps the display on while it runs. Between two copies nothing would, and a display
    # that sleeps locks the screen.
    awake = subprocess.Popen(["caffeinate", "-d", "-i", "-w", str(os.getpid())])
    if not own:  # then nothing is shared with a run going at the same time
        BACKUP, PROBE = RUN / "mixxx-backup", RUN / "probe"
        os.environ["FLXPAD_PROBE"] = str(PROBE)
    RUN.mkdir(parents=True, exist_ok=True)
    try:
        if run("uv", "run", "--no-project", "tools/probe/build.py"):
            return ["test mapping build"]
        if not stems_ready(tracks) and run(
            "uv", "run", "--no-project", "tools/probe/make_stems.py"
        ):
            return ["stem test tracks"]
        if own:
            quit_mixxx()  # the installer refuses while Mixxx is open
            if run("sh", "tools/install_mappings.sh", "--chains"):
                return ["mapping install"]
        audio.make_tracks()
        watcher = watch_windows()
        failed = mixxx_runs(mappings, tracks, app, only, serial, copies)
        failed += popups(watcher)
        if screen_locked():
            failed.append("the screen was locked during the run, which fails checks")
        return failed
    finally:
        awake.terminate()
        shutil.rmtree(RUN, ignore_errors=True)
        lock.close()


def mixxx_runs(
    mappings: list[str],
    tracks: list[Path],
    app: bool,
    only: str,
    serial: bool,
    copies: int,
) -> list[str]:
    own = serial or app
    was_running = mixxx_running()
    quit_mixxx()
    BACKUP.mkdir(parents=True, exist_ok=True)
    for file in SAVED:
        shutil.copy2(file, BACKUP / file.name)
    CONTROLLERS.mkdir(exist_ok=True)
    copied = [CONTROLLERS / f.name for f in PROBE.iterdir()]
    bridge, failed = None, []
    try:
        for source in PROBE.iterdir() if own else []:
            shutil.copy(source, CONTROLLERS / source.name)
        if not serial:
            chosen = [name for name in only.split(",") if name]
            failed = shared_tests(mappings, tracks, chosen, copies)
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
        if own:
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
        elif was_running and test_copies():
            print("Mixxx is not reopened: another test run is still going.")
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
    parser.add_argument(
        "--failed",
        action="store_true",
        help="run only the sections that failed last time",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=0,
        help="copies of Mixxx at once (default: automatic)",
    )
    parser.add_argument(
        "--alone",
        action="store_true",
        help="every section in a Mixxx of its own: shows that none leans on another",
    )
    args = parser.parse_args()
    global FAILED_ONLY, ALONE
    FAILED_ONLY, ALONE = args.failed, args.alone
    if args.failed and (args.serial or args.only):
        parser.error("--failed goes with neither --serial nor --only")
    if args.failed and not FAILURES.exists():
        sys.exit("--failed needs build/last-failures.json: run without it first")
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
        args.mappings or list(TESTS), args.app, args.only, args.serial, args.jobs
    )
    if (
        "sections" in REPORT
    ):  # the copies of Mixxx ran: a serial run keeps no such record
        summary()
        FAILURES.write_text(json.dumps({**REPORT, "failed": failed}, indent=1))
    print("\nALL TESTS PASSED" if not failed else f"\nFAILED: {', '.join(failed)}")
    if args.failed and not failed:
        print("Only what failed last time was run: run it all before trusting this.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
