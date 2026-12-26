"""Drives Mixxx through tools/bridge.swift and checks what changes inside Mixxx.

Takes the app's place, so close the app first. Mixxx needs the matching TEST mapping
(tools/probe/build.py) and a track on each deck.

Run: uv run --no-project tools/probe/run.py {built-in|rekordbox|extended}
"""

import sys
import time
from pathlib import Path

import board_checks as board
from deck_checks import DECK_CHECKS, keyboard
from mixxx import (
    CH1,
    CH2,
    DECKS,
    Mixxx,
    note,
    results,
    section,
    stop,
    unexercised,
)

BUILT = Path(__file__).resolve().parents[2] / "build" / "probe"
FILES = {"built-in": "1-built-in", "rekordbox": "2-rekordbox", "extended": "3-extended"}


def checks(m: Mixxx, mapping: str) -> None:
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
    else:
        note("stem pads", "not tested: there is no stem file")
    section("library", lambda: board.library(m, mapping))
    for deck in DECKS:
        section("sampler", lambda d=deck: board.sampler(m, d, mapping))


def main() -> None:
    mapping = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 51000
    m = Mixxx(port)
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
    for status in (0xB0, 0xB1):  # silence both decks before anything plays
        m.sweep(status, 0x13, 0.3, 0.0)
    checks(m, mapping)
    stop(m)
    for status in (0xB0, 0xB1):
        m.sweep(status, 0x13, 0.0, 1.0)
    for result, name, detail in results:
        print(f"{result}  {name}" + (f"  [{detail}]" if result != "PASS" else ""))
    missing = unexercised(m, BUILT / f"FLXPad-TEST-{FILES[mapping]}.midi.xml")
    for key, addresses in sorted(missing.items()):
        print(f"UNTESTED  {key}  [{' '.join(addresses)}]")
    failed = sum(r[0] == "FAIL" for r in results)
    print(f"{sum(r[0] == 'PASS' for r in results)} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
