"""Drives Mixxx through tools/bridge.swift and checks what changes inside Mixxx.

Takes the app's place, so close the app first. Mixxx needs the matching TEST mapping
(tools/probe/build.py) and a track on each deck.

Run: uv run --no-project tools/probe/run.py {built-in|rekordbox|extended} [--only names] [--stems]
Anything the mapping binds but no check sends, any light never seen on and off, and any skipped
check fails the run.

tools/test_all.py splits a pass over several copies of Mixxx: --list names the sections, --shard
runs some of them as one part of a complete run, and --gate judges what all the parts sent and lit.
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
    sections,
    shift,
    stop,
    unexercised,
)
from mixxx import section as run_section

# Each run of tools/test_all.py builds its own test mappings, so two can run at once.
BUILT = Path(
    os.environ.get("FLXPAD_PROBE")
    or Path(__file__).resolve().parents[2] / "build" / "probe"
)
PASSES = ("", "audio", "stems", "stems-audio")  # what the decks hold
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


def planned(m: Mixxx | None, mapping: str, tracks: str) -> list[tuple[str, object]]:
    """Every section of one pass, in the order it runs: (name, function). A name can come twice,
    once for each deck. Without Mixxx (m is None) this only lists them."""
    found: list[tuple[str, object]] = []

    def section(name: str, function) -> None:
        found.append((name, function))

    if not tracks:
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

    # Sections from checks_*.py: SECTIONS = [(name, mappings, function(m, mapping))].
    # STEMS = True or AUDIO = True marks a module that needs those tracks on the decks, and both
    # together one that listens to generated stem tracks.
    for path in sorted(Path(__file__).parent.glob("checks_*.py")):
        module = importlib.import_module(path.stem)
        needs = [k for k in ("stems", "audio") if getattr(module, k.upper(), False)]
        if "-".join(needs) != tracks:
            continue
        for name, mappings, function in module.SECTIONS:
            if mapping in mappings:
                section(name, lambda f=function: f(m, mapping))
    return found


def merge_seen(m_sent: set, m_lit: dict, files: list[Path]) -> None:
    """Adds what other runs over the same mapping sent and lit."""
    for file in files:
        earlier = json.loads(file.read_text())
        m_sent |= {tuple(a) for a in earlier["sent"]}
        for *address, values in earlier["lit"]:
            m_lit.setdefault(tuple(address), set()).update(values)


def gate(mapping: str, sent: set, lit: dict) -> None:
    """Fails for every control the mapping binds that nothing sent, and every light it drives that
    was not seen both on and off."""
    source = BUILT / f"FLXPad-TEST-{FILES[mapping]}.midi.xml"
    for key, addresses in sorted(unexercised(sent, source).items()):
        check(f"UNTESTED control {key}", False, " ".join(addresses))
    for status, number in sorted(lights(source)):
        values = lit.get((status, number), set())
        check(
            f"light {status:02X}:{number:02X} is seen both on and off",
            0 in values and any(values),
            sorted(values),
        )


def report(owners: list[str]) -> None:
    """Prints every result, and writes them where tools/test_all.py asked for them."""
    for result, name, detail in results:
        print(f"{result}  {name}" + (f"  [{detail}]" if result != "PASS" else ""))
    failed = sum(r[0] == "FAIL" for r in results)
    print(f"{sum(r[0] == 'PASS' for r in results)} passed, {failed} failed")
    if path := os.environ.get("FLXPAD_RESULTS"):
        rows = [[*row, owner] for row, owner in zip(results, owners)]
        found = {"sections": sections, "results": rows, "front_wait": Front.waited}
        Path(path).write_text(json.dumps(found))
    sys.exit(1 if failed else 0)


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
    parser.add_argument(
        "--shard", default="", help="like --only, but as one part of a complete run"
    )
    parser.add_argument(
        "--list", action="store_true", help="print each pass's section names as JSON"
    )
    parser.add_argument(
        "--gate", action="store_true", help="only judge what the parts sent and lit"
    )
    args = parser.parse_args()
    mapping, only = args.mapping, [n for n in args.only.split(",") if n]
    shard = [n for n in args.shard.split(",") if n]
    os.environ["FLXPAD_DECK"] = str(args.deck)  # checks_audio*.py read it when imported
    if args.list:
        names = {p: [n for n, _ in planned(None, mapping, p)] for p in PASSES}
        print(json.dumps(names))
        return
    # FLXPAD_SEEN is this part's own file, or for --gate the folder holding every part's.
    seen_at = os.environ.get("FLXPAD_SEEN")
    if args.gate:
        sent: set = set()
        lit: dict = {}
        merge_seen(sent, lit, sorted(Path(seen_at).glob("*.json")))
        gate(mapping, sent, lit)
        report([""] * len(results))
    if recordings := os.environ.get("FLXPAD_REC"):  # one folder per Mixxx instance
        audio.REC = Path(recordings)
    if args.audio:
        os.environ.pop("FLXPAD_FAST", None)  # these time what they play and record
    m = Mixxx(int(os.environ.get("FLXPAD_BRIDGE_PORT", "51000")))
    ready = False
    limit = time.monotonic() + 75
    while (
        time.monotonic() < limit
    ):  # Mixxx may still be starting, or analysing the tracks
        ready = m.answers() and all(
            m.get(g, "track_loaded") and m.get(g, "file_bpm") for g in (CH1, CH2)
        )
        if ready:
            break
        time.sleep(0.5)
    if not m.names:
        sys.exit("Mixxx did not answer: is the TEST mapping selected and enabled?")
    if not ready:
        sys.exit("Load an analysed track on both decks first")
    if not os.environ.get("FLXPAD_MIXXX_PID"):
        # Among several copies of Mixxx, each section that needs the front takes it itself.
        board.bring_to_front()
        Front.release()
    clear_cues(m)
    for status in (0xB0, 0xB1):  # silence both decks before anything plays
        m.sweep(status, 0x13, 0.3, 0.0)
    kinds = [k for k, used in (("stems", args.stems), ("audio", args.audio)) if used]
    for name, function in planned(m, mapping, "-".join(kinds)):
        if name in (shard or only) or not (shard or only):
            run_section(name, function)
    stop(m)
    for status in (0xB0, 0xB1):
        m.sweep(status, 0x13, 0.0, 1.0)

    lit = [[*a, sorted(v)] for a, v in m.lit.items()]
    if seen_at:
        Path(seen_at).write_text(json.dumps({"sent": sorted(m.sent), "lit": lit}))
    else:  # what earlier passes over the same mapping sent and lit counts too
        seen = BUILT / f"seen-{mapping}.json"
        merge_seen(m.sent, m.lit, [seen] if seen.exists() else [])
        lit = [[*a, sorted(v)] for a, v in m.lit.items()]
        seen.write_text(json.dumps({"sent": sorted(m.sent), "lit": lit}))

    owners = [""] * len(results)
    for part in sections:
        owners[part["first"] : part["last"]] = [part["name"]] * (
            part["last"] - part["first"]
        )
    if not only:  # part of a run proves nothing about coverage
        notes = [(n, d, o) for (r, n, d), o in zip(results, owners) if r == "NOTE"]
        for name, detail, owner in notes:
            if re.search("SKIPPED|not tested|not checked", detail):
                check(f"nothing may be skipped: {name}", False, detail)
                owners.append(owner)
    if not only and not shard and not args.more:
        gate(mapping, m.sent, m.lit)
    report(owners + [""] * (len(results) - len(owners)))


if __name__ == "__main__":
    main()
