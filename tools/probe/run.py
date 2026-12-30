"""Drives Mixxx through tools/bridge.swift and checks what changes inside Mixxx.

Takes the app's place, so close the app first. Mixxx needs the matching TEST mapping
(tools/probe/build.py) and a track on each deck.

Run: uv run --no-project tools/probe/run.py {built-in|rekordbox|extended} [--only names] [--stems]
Anything the mapping binds but no check sends, any light never seen on and off, and any skipped
check fails the run.
"""

import argparse
import importlib
import json
import os
import re
import sys
import time
from pathlib import Path

import audio
import board_checks as board
from deck_checks import DECK_CHECKS, keyboard
from mixxx import (
    CH1,
    CH2,
    DECKS,
    Front,
    Mixxx,
    check,
    results,
    shift,
    stop,
    unexercised,
)
from mixxx import section as run_section

BUILT = Path(__file__).resolve().parents[2] / "build" / "probe"
FILES = {"built-in": "1-built-in", "rekordbox": "2-rekordbox", "extended": "3-extended"}


def clear_cues(m: Mixxx) -> None:
    """The test tracks start with no hot cues, so no check has to skip a pad."""
    time.sleep(3)  # saved cues arrive a little after the track loads
    for d in DECKS:
        for number in range(1, 37):
            key = (d.group, f"hotcue_{number}_position")
            if key in m.index and m.values[m.index[key]] >= 0 and number <= 8:
                m.press(d.note, 0x20)
                m.press(d.note, 0x1B)
                with shift(m, d):
                    m.press(d.shift_pad, number - 1, 0.6)


def checks(m: Mixxx, mapping: str, only: list[str]) -> None:
    def section(name: str, function) -> None:
        if not only or name in only:
            run_section(name, function)

    for function in DECK_CHECKS:
        for deck in DECKS:
            section(function.__name__, lambda f=function, d=deck: f(m, d, mapping))
    for function in (board.master, board.smart_cfx, board.waveform_zoom):
        section(function.__name__, lambda f=function: f(m, mapping))
    if mapping == "extended":
        section("beat_fx", lambda: board.beat_fx_extended(m))
        for deck in DECKS:
            section("pad_fx", lambda d=deck: board.pad_fx_extended(m, d))
    else:
        section("beat_fx", lambda: board.beat_fx(m, mapping))
    if mapping == "built-in":
        section("fx_arrows", lambda: board.beat_fx_built_in_arrows(m))
    if mapping == "rekordbox":
        section("fx_arrows", lambda: board.beat_fx_rekordbox_arrows(m))
        for deck in DECKS:
            section("pad_fx", lambda d=deck: board.pad_fx_rekordbox(m, d))
            section("keyboard", lambda d=deck: keyboard(m, d, mapping))
    section("library", lambda: board.library(m, mapping))


def plugins(m: Mixxx, mapping: str, only: list[str], tracks: str) -> None:
    """Sections from checks_*.py: SECTIONS = [(name, mappings, function(m, mapping))].

    STEMS = True or AUDIO = True marks a module that needs those tracks on the decks, and both
    together one that listens to generated stem tracks.
    """
    for path in sorted(Path(__file__).parent.glob("checks_*.py")):
        module = importlib.import_module(path.stem)
        needs = [k for k in ("stems", "audio") if getattr(module, k.upper(), False)]
        if "-".join(needs) != tracks:
            continue
        for name, mappings, function in module.SECTIONS:
            if mapping in mappings and (not only or name in only):
                run_section(name, lambda f=function: f(m, mapping))


def lights(mapping: Path) -> set[tuple[int, int]]:
    """Every light the mapping's <outputs> drives from Mixxx."""
    outputs = mapping.read_text(encoding="utf-8").partition("<outputs>")[2]
    return {
        (int(status, 16), int(note, 16))
        for status, note in re.findall(
            r"<status>(0x[0-9A-Fa-f]+)</status>\s*<midino>(0x[0-9A-Fa-f]+)</midino>",
            outputs,
        )
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mapping", choices=list(FILES))
    parser.add_argument("--only", default="", help="section names, comma separated")
    parser.add_argument(
        "--stems", action="store_true", help="the decks hold stem tracks"
    )
    parser.add_argument(
        "--audio", action="store_true", help="the decks hold audio.py's test tracks"
    )
    parser.add_argument(
        "--deck", type=int, default=1, help="with --audio: the deck with the test card"
    )
    parser.add_argument(
        "--more", action="store_true", help="another pass follows, so do not gate yet"
    )
    args = parser.parse_args()
    mapping, only = args.mapping, [n for n in args.only.split(",") if n]
    if recordings := os.environ.get("FLXPAD_REC"):  # one folder per Mixxx instance
        audio.REC = Path(recordings)
    if args.audio:
        os.environ.pop("FLXPAD_FAST", None)  # these time what they play and record
    os.environ["FLXPAD_DECK"] = str(args.deck)  # checks_audio*.py read it when imported
    m = Mixxx(int(os.environ.get("FLXPAD_BRIDGE_PORT", "51000")))
    time.sleep(1)
    ready = False
    for _ in range(30):  # Mixxx may still be starting, or analysing the tracks
        m.dump()
        ready = bool(m.names) and all(
            m.get(g, "track_loaded") and m.get(g, "file_bpm") for g in (CH1, CH2)
        )
        if ready:
            break
        time.sleep(1)
    if not m.names:
        sys.exit("Mixxx did not answer: is the TEST mapping selected and enabled?")
    if not ready:
        sys.exit("Load an analysed track on both decks first")
    bring_to_front = board.bring_to_front
    bring_to_front()
    Front.release()
    clear_cues(m)
    for status in (0xB0, 0xB1):  # silence both decks before anything plays
        m.sweep(status, 0x13, 0.3, 0.0)
    kinds = [k for k, used in (("stems", args.stems), ("audio", args.audio)) if used]
    tracks = "-".join(kinds)
    if not tracks:
        checks(m, mapping, only)
    plugins(m, mapping, only, tracks)
    stop(m)
    for status in (0xB0, 0xB1):
        m.sweep(status, 0x13, 0.0, 1.0)

    # What earlier passes over the same mapping sent and lit counts too.
    seen = BUILT / f"seen-{mapping}.json"
    if seen.exists():
        earlier = json.loads(seen.read_text())
        m.sent |= {tuple(a) for a in earlier["sent"]}
        for *address, values in earlier["lit"]:
            m.lit.setdefault(tuple(address), set()).update(values)
    seen.write_text(
        json.dumps(
            {"sent": sorted(m.sent), "lit": [[*a, sorted(v)] for a, v in m.lit.items()]}
        )
    )

    if not only:  # part of a run proves nothing about coverage
        for name, detail in [(n, d) for r, n, d in results if r == "NOTE"]:
            if re.search("SKIPPED|not tested|not checked", detail):
                check(f"nothing may be skipped: {name}", False, detail)
    if not only and not args.more:
        source = BUILT / f"FLXPad-TEST-{FILES[mapping]}.midi.xml"
        for key, addresses in sorted(unexercised(m, source).items()):
            check(f"UNTESTED control {key}", False, " ".join(addresses))
        for status, number in sorted(lights(source)):
            values = m.lit.get((status, number), set())
            check(
                f"light {status:02X}:{number:02X} is seen both on and off",
                0 in values and any(values),
                sorted(values),
            )
    for result, name, detail in results:
        print(f"{result}  {name}" + (f"  [{detail}]" if result != "PASS" else ""))
    failed = sum(r[0] == "FAIL" for r in results)
    print(f"{sum(r[0] == 'PASS' for r in results)} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
