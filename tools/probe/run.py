"""Drives Mixxx through tools/bridge.swift and checks what changes inside Mixxx.

Takes the app's place, so close the app first. Mixxx needs the matching TEST mapping
(tools/probe/build.py) and a track on each deck.

Run: uv run --no-project tools/probe/run.py {built-in|rekordbox|extended}
"""

import re
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

CH1, CH2 = "[Channel1]", "[Channel2]"
SIZES = [1, 1, 1, 2, 2, 4, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4]
CHAINS = Path(__file__).resolve().parents[2] / "mappings" / "elhanko" / "chains"
USER_CHAINS = Path.home() / (
    "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx/effects/chains"
)


class Mixxx:
    def __init__(self, port: int = 51000):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.settimeout(None)
        self.names: dict[int, tuple[str, str]] = {}
        self.values: dict[int, float] = {}
        self.index: dict[tuple[str, str], int] = {}
        self.leds: dict[tuple[int, int], int] = {}
        self.last = time.monotonic()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        buffer, sysex = b"", []
        while data := self.sock.recv(65536):
            buffer += data
            count = len(buffer) // 4
            words = list(struct.unpack(f">{count}I", buffer[: count * 4]))
            i = 0
            while i < len(words):
                word = words[i]
                kind = word >> 28
                if i + SIZES[kind] > len(words):
                    break
                if kind == 2:
                    self.leds[(word >> 16 & 0xFF, word >> 8 & 0x7F)] = word & 0x7F
                elif kind == 3:
                    second, status, n = words[i + 1], word >> 20 & 0xF, word >> 16 & 0xF
                    chunk = [
                        word >> 8,
                        word,
                        second >> 24,
                        second >> 16,
                        second >> 8,
                        second,
                    ]
                    if status <= 1:
                        sysex = []
                    sysex += [b & 0xFF for b in chunk][:n]
                    if status in (0, 3):
                        self._message(sysex)
                i += SIZES[kind]
            buffer = buffer[i * 4 :]

    def _message(self, data: list[int]) -> None:
        if not data or data[0] != 0x7D:
            return
        key, _, value = bytes(data[1:]).decode().partition("=")
        if key.startswith("n"):
            group, _, control = value.partition("|")
            self.names[int(key[1:])] = (group, control)
            self.index[(group, control)] = int(key[1:])
        else:
            self.values[int(key)] = float(value)
            self.last = time.monotonic()

    def send(self, status: int, first: int, second: int, pause: float = 0.0) -> None:
        self.sock.sendall(
            struct.pack(">I", 0x20000000 | status << 16 | first << 8 | second)
        )
        time.sleep(pause)

    def press(self, status: int, note: int, wait: float = 0.35) -> None:
        self.send(status, note, 0x7F, 0.08)
        self.send(status, note, 0, wait)

    def cc14(self, status: int, cc: int, value: float, pause: float = 0.01) -> None:
        raw = round(min(max(value, 0), 1) * 16383)
        self.send(status, cc, raw >> 7)
        self.send(status, cc + 0x20, raw & 0x7F, pause)

    def sweep(self, status: int, cc: int, start: float, end: float) -> None:
        """Moves a control in small steps, as a hand would, so soft takeover follows."""
        for step in range(21):
            self.cc14(status, cc, start + (end - start) * step / 20, 0.015)
        time.sleep(0.35)

    def dump(self) -> None:
        self.send(0x9D, 0, 0x7F)
        time.sleep(1.5)

    def get(self, group: str, control: str) -> float:
        return self.values[self.index[(group, control)]]

    def led(self, status: int, note: int) -> int:
        return self.leds.get((status, note), 0)


results: list[tuple[str, str, str]] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append(("PASS" if ok else "FAIL", name, str(detail)))


def note(name: str, detail: object) -> None:
    results.append(("NOTE", name, str(detail)))


def section(function, m: Mixxx) -> None:
    try:
        function(m)
    except Exception as error:  # one broken area must not hide the rest
        check(function.__name__, False, f"stopped: {type(error).__name__} {error}")


def position(m: Mixxx, group: str = CH1) -> float:
    return m.get(group, "playposition")


def stop(m: Mixxx) -> None:
    for status, group in ((0x90, CH1), (0x91, CH2)):
        if m.get(group, "play"):
            m.press(status, 0x0B)


def forward(m: Mixxx, distance: float) -> None:
    """Moves deck 1 on by about this fraction of the track, with BEAT JUMP pad 8."""
    target = min(position(m) + distance, 0.9)
    for _ in range(60):
        if position(m) >= target:
            break
        m.press(0x97, 0x27, 0.2)
    time.sleep(0.4)


def seek_middle(m: Mixxx) -> None:
    """Goes to the start, then well into the track."""
    m.press(0x90, 0x48)
    forward(m, 0.25)


# --- shared by all mappings -------------------------------------------------


def transport(m: Mixxx) -> None:
    for deck, status, group in ((1, 0x90, CH1), (2, 0x91, CH2)):
        m.press(status, 0x48)
        check(
            f"SHIFT+CUE goes to the start (deck {deck})",
            position(m, group) < 0.01,
            position(m, group),
        )
        m.press(status, 0x0B, 1.0)
        before = position(m, group)
        time.sleep(1.0)
        check(
            f"PLAY plays (deck {deck})",
            m.get(group, "play") == 1 and position(m, group) > before,
        )
        check(f"PLAY button lights (deck {deck})", m.led(status, 0x0B) > 0)
        m.press(status, 0x0B)
        check(f"PLAY again pauses (deck {deck})", m.get(group, "play") == 0)
    m.press(0x90, 0x48)
    m.press(0x90, 0x0B, 1.5)
    m.press(0x90, 0x0C, 0.6)
    check(
        "CUE stops and returns to the cue point",
        m.get(CH1, "play") == 0 and position(m) < 0.01,
        position(m),
    )
    m.press(0x90, 0x54)
    on = m.get(CH1, "pfl")
    m.press(0x90, 0x54)
    check("headphone CUE toggles", on != m.get(CH1, "pfl"), (on, m.get(CH1, "pfl")))


def tempo(m: Mixxx, ranges: tuple[float, ...] = (0.06, 0.1, 0.16, 0.25)) -> None:
    m.sweep(0xB0, 0x00, 0.5, 0.5)
    base = m.get(CH1, "file_bpm")
    m.sweep(0xB0, 0x00, 0.5, 0.9)
    faster = m.get(CH1, "bpm")
    m.sweep(0xB0, 0x00, 0.9, 0.1)
    slower = m.get(CH1, "bpm")
    m.sweep(0xB0, 0x00, 0.1, 0.5)
    check("TEMPO pulled down is faster", faster > base + 0.5, (base, faster))
    check("TEMPO pushed up is slower", slower < base - 0.5, (base, slower))
    check(
        "TEMPO centre is the original speed",
        abs(m.get(CH1, "bpm") - base) < 0.3,
        m.get(CH1, "bpm"),
    )
    seen = [m.get(CH1, "rateRange")]
    for _ in range(4):
        m.press(0x90, 0x60)
        seen.append(m.get(CH1, "rateRange"))
    check(
        "SHIFT+SYNC steps through tempo ranges",
        {round(v, 2) for v in seen[1:]} == set(ranges),
        seen,
    )


def mixer(m: Mixxx) -> None:
    stop(m)
    eq1 = "[EqualizerRack1_[Channel1]_Effect1]"
    bands = {
        "HI": (0x07, "parameter3"),
        "MID": (0x0B, "parameter2"),
        "LOW": (0x0F, "parameter1"),
    }
    for cc, _ in bands.values():
        m.sweep(0xB0, cc, 0.5, 0.5)
    for label, (cc, parameter) in bands.items():
        before = {p: m.get(eq1, p) for _, p in bands.values()}
        m.sweep(0xB0, cc, 0.5, 0.15)
        moved = [p for p, value in before.items() if abs(m.get(eq1, p) - value) > 0.05]
        check(
            f"EQ {label} turns down only its band",
            moved == [parameter] and m.get(eq1, parameter) < 0.9,
            moved,
        )
        m.sweep(0xB0, cc, 0.15, 0.5)
    m.sweep(0xB0, 0x04, 0.5, 0.5)
    low = m.get(CH1, "pregain")
    m.sweep(0xB0, 0x04, 0.5, 0.7)
    check(
        "TRIM raises the gain",
        m.get(CH1, "pregain") > low,
        (low, m.get(CH1, "pregain")),
    )
    m.sweep(0xB0, 0x04, 0.7, 0.5)
    for status, cc, group, label in (
        (0xB0, 0x13, CH1, "deck 1"),
        (0xB1, 0x13, CH2, "deck 2"),
    ):
        m.sweep(status, cc, 0.0, 0.6)
        high = m.get(group, "volume")
        m.sweep(status, cc, 0.6, 0.0)
        check(
            f"volume fader works ({label})",
            high > 0.1 and m.get(group, "volume") < 0.01,
            high,
        )
    for cc, group in (
        (0x17, "[QuickEffectRack1_[Channel1]]"),
        (0x18, "[QuickEffectRack1_[Channel2]]"),
    ):
        m.sweep(0xB6, cc, 0.5, 0.8)
        turned = m.get(group, "super1")
        m.sweep(0xB6, cc, 0.8, 0.5)
        check(
            f"CFX knob moves the filter (deck {cc - 0x16})",
            turned > 0.6 and abs(m.get(group, "super1") - 0.5) < 0.05,
            turned,
        )
    m.sweep(0xB6, 0x1F, 0.5, 1.0)
    right = m.get("[Master]", "crossfader")
    m.sweep(0xB6, 0x1F, 1.0, 0.0)
    left = m.get("[Master]", "crossfader")
    m.sweep(0xB6, 0x1F, 0.0, 0.5)
    check("crossfader moves both ways", right > 0.9 and left < -0.9, (left, right))
    m.sweep(0xB6, 0x0C, 0.5, 0.8)
    mix = m.get("[Master]", "headMix")
    m.sweep(0xB6, 0x0C, 0.8, 0.5)
    check("HEAD MIX knob moves", mix > 0.3, mix)


def jog(m: Mixxx) -> None:
    stop(m)
    seek_middle(m)

    def turn(cc: int, value: int, times: int = 15) -> float:
        before = position(m)
        for _ in range(times):
            m.send(0xB0, cc, value, 0.02)
        time.sleep(0.5)
        return position(m) - before

    forward, back = turn(0x21, 66), turn(0x21, 62)
    check(
        "jog edge moves forward and back when stopped",
        forward > 0 > back,
        (forward, back),
    )
    search = turn(0x29, 66)
    check(
        "SHIFT+jog searches faster than the edge",
        search > forward > 0,
        (forward, search),
    )
    m.send(0x90, 0x36, 0x7F, 0.1)
    touching = m.get(CH1, "scratch2_enable")
    scratched = turn(0x22, 68)
    m.send(0x90, 0x36, 0, 0.8)
    check(
        "touching the platter scratches",
        touching == 1 and scratched != 0,
        (touching, scratched),
    )


def loops(m: Mixxx) -> None:
    stop(m)
    seek_middle(m)
    m.press(0x90, 0x0B, 0.5)

    def length() -> float:
        return m.get(CH1, "loop_end_position") - m.get(CH1, "loop_start_position")

    m.press(0x90, 0x10, 2.0)
    m.press(0x90, 0x11, 0.6)
    full = length()
    check(
        "LOOP IN then OUT makes a loop",
        m.get(CH1, "loop_enabled") == 1 and full > 0,
        full,
    )
    m.press(0x90, 0x51, 0.6)
    check(
        "CALL left halves the loop",
        abs(length() - full / 2) < full * 0.05,
        (full, length()),
    )
    m.press(0x90, 0x53, 0.6)
    check(
        "CALL right doubles the loop",
        abs(length() - full) < full * 0.05,
        (full, length()),
    )
    m.press(0x90, 0x4D, 0.6)
    check("4 BEAT/EXIT leaves the loop", m.get(CH1, "loop_enabled") == 0)
    m.press(0x90, 0x6D)  # beat loop mode
    for pad, beats in enumerate([0.25, 0.5, 1, 2, 4, 8, 16, 32]):
        m.press(0x97, 0x60 + pad, 0.4)
        check(
            f"BEAT LOOP pad {pad + 1} loops {beats} beats",
            m.get(CH1, "loop_enabled") == 1 and m.get(CH1, "beatloop_size") == beats,
            (m.get(CH1, "loop_enabled"), m.get(CH1, "beatloop_size")),
        )
        m.press(0x97, 0x60 + pad, 0.4)
        if m.get(CH1, "loop_enabled"):
            m.press(0x90, 0x4D)
    stop(m)


def pads(m: Mixxx) -> None:
    stop(m)
    seek_middle(m)
    m.press(0x90, 0x20)  # beat jump mode
    moves = []
    for pad in range(8):
        before = position(m)
        m.press(0x97, 0x20 + pad, 0.5)
        moves.append(position(m) - before)
    check(
        "BEAT JUMP pads go back/forward in growing steps",
        all((d < 0) == (i % 2 == 0) and d != 0 for i, d in enumerate(moves))
        and abs(moves[0]) < abs(moves[2]) < abs(moves[4]) < abs(moves[6]),
        [round(d, 4) for d in moves],
    )
    m.press(0x90, 0x1B)  # hot cue mode
    free = [i for i in range(8) if m.get(CH1, f"hotcue_{i + 1}_position") < 0]
    if not free:
        note("hot cues", "all eight pads already hold a cue; not tested")
    else:
        pad = free[-1]
        control = f"hotcue_{pad + 1}_position"
        here = position(m)
        m.press(0x97, pad)
        check("HOT CUE pad stores a cue", m.get(CH1, control) >= 0, m.get(CH1, control))
        m.press(0x97, pad)
        forward(m, 0.08)
        m.press(0x97, pad, 0.6)
        check(
            "the same pad jumps back to it",
            abs(position(m) - here) < 0.02,
            (here, position(m)),
        )
        m.press(0x98, pad, 0.6)
        check("SHIFT+pad deletes it", m.get(CH1, control) < 0, m.get(CH1, control))
    stop(m)


def key_shift(m: Mixxx, semitones: list[int]) -> None:
    m.press(0x90, 0x6F)
    got = []
    for pad in range(8):
        m.press(0x97, 0x70 + pad, 0.4)
        got.append(round(m.get(CH1, "pitch")))
    check(f"KEY SHIFT pads set {semitones}", got == semitones, got)
    m.press(0x97, 0x70 + semitones.index(0), 0.4)
    m.press(0x90, 0x1B)


def loading(m: Mixxx) -> None:
    front = subprocess.run(
        [
            "osascript",
            "-e",
            "name of application (path to frontmost application as text)",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if front != "Mixxx":
        note(
            "browse + LOAD",
            "skipped: Mixxx only scrolls its list while its window is in front",
        )
        return
    stop(m)
    before = m.get(CH2, "track_samples")
    # BROWSE moves whatever has focus, so try again after each press of it.
    for focus in range(4):
        for direction in (0x01, 0x01, 0x7F, 0x7F, 0x7F):
            m.send(0xB6, 0x40, direction, 0.3)
            m.press(0x96, 0x47, 1.2)
            if m.get(CH2, "track_samples") != before:
                check("browse + LOAD 2 loads another track", True)
                if focus:
                    note(
                        "browsing",
                        f"needed {focus} press(es) of BROWSE to reach the track list",
                    )
                return
        m.press(0x96, 0x41)
    check("browse + LOAD 2 loads another track", False, before)


# --- effects ----------------------------------------------------------------


def chain_defaults() -> dict[str, list[float]]:
    """Default parameter values per effect id, from chain preset files."""
    found: dict[str, list[float]] = {}
    for folder in (USER_CHAINS, CHAINS):
        for file in folder.glob("*.xml"):
            for effect in re.findall(
                r"<Effect>(.*?)</Effect>", file.read_text(errors="ignore"), re.S
            ):
                name = re.search(r"<Id>org\.mixxx\.effects\.([^<]+)</Id>", effect)
                if name and name[1] not in found:
                    found[name[1]] = [
                        float(v) for v in re.findall(r"<Value>([^<]+)</Value>", effect)
                    ]
    return found


def identify_effects(m: Mixxx) -> None:
    """Which effect each `loaded_effect` number is, by stepping Beat FX SELECT through all of them."""
    unit = "[EffectRack1_EffectUnit1]"
    slot = f"[EffectRack1_EffectUnit1_Effect{int(m.get(unit, 'focused_effect')) or 1}]"
    first = m.get(slot, "loaded_effect")
    seen: dict[int, list[float]] = {}
    for _ in range(90):
        m.press(0x94, 0x63, 0.45)
        number = int(m.get(slot, "loaded_effect"))
        if number in seen:
            break
        count = int(m.get(slot, "num_parameters"))
        seen[number] = [m.get(slot, f"parameter{i + 1}") for i in range(min(count, 7))]
    defaults = chain_defaults()
    for number, values in sorted(seen.items()):
        names = [
            name
            for name, known in defaults.items()
            if values
            and len(known) >= len(values)
            and all(abs(a - b) < 0.01 for a, b in zip(values, known))
        ]
        note(
            f"effect number {number}",
            f"{', '.join(names) or '?'} {[round(v, 2) for v in values]}",
        )
    check("Beat FX SELECT steps through effects", len(seen) > 3, len(seen))
    for _ in range(90):
        if m.get(slot, "loaded_effect") == first:
            break
        m.press(0x94, 0x63, 0.3)


def beat_fx(m: Mixxx) -> None:
    unit = "[EffectRack1_EffectUnit1]"
    m.send(0x94, 0x10, 0x7F, 0.4)
    check(
        "CH1 switch routes Beat FX to deck 1",
        m.get(unit, "group_[Channel1]_enable") == 1,
    )
    m.send(0x94, 0x10, 0, 0.4)
    focus = m.get(unit, "focused_effect")
    m.press(0x94, 0x4B)
    moved = m.get(unit, "focused_effect")
    m.press(0x94, 0x4A)
    check("Beat FX arrows move between slots", moved != focus, (focus, moved))
    slot = f"[EffectRack1_EffectUnit1_Effect{int(m.get(unit, 'focused_effect')) or 1}]"
    state = m.get(slot, "enabled")
    m.press(0x94, 0x47)
    flipped = m.get(slot, "enabled")
    m.press(0x94, 0x47)
    check("Beat FX ON toggles the effect", flipped != state)
    values = []
    for value in (0, 64, 127, 0):
        m.send(0xB4, 0x02, value, 0.3)
        values.append(m.get(unit, "mix"))
    check(
        "Beat FX LEVEL changes the mix", max(values) > 0.9 and values[-1] < 0.1, values
    )


def built_in(m: Mixxx) -> None:
    for function in (transport, tempo, mixer, jog, loops, pads):
        section(function, m)
    section(lambda mm: key_shift(mm, [0, 1, 2, 3, -3, -2, -1, 0]), m)
    section(beat_fx, m)
    section(identify_effects, m)
    section(loading, m)


# --- rekordbox-style ---------------------------------------------------------

# Effect each held PAD FX pad should load, and its first parameter.
PAD_FX = {
    0x10: ("echo", 0.25),
    0x11: ("echo", 0.5),
    0x12: ("echo", 1),
    0x13: ("reverb", 0.75),
    0x14: ("flanger", 4),
    0x15: ("phaser", 2),
    0x16: ("filter", 800),
    0x17: ("bitcrusher", 6),
    0x54: ("tremolo", 1),
    0x55: ("tremolo", 1),
}
# (number of knobs, default of the second knob): enough to tell these effects apart.
SHAPE = {
    "echo": 4,
    "reverb": 4,
    "flanger": 4,
    "phaser": 5,
    "filter": 3,
    "bitcrusher": 2,
    "tremolo": 5,
}


def pad_fx(m: Mixxx) -> None:
    unit, slot = "[EffectRack1_EffectUnit2]", "[EffectRack1_EffectUnit2_Effect1]"
    stop(m)
    seek_middle(m)
    m.press(0x90, 0x0B, 0.5)
    m.press(0x90, 0x1E)
    loaded = {}
    for pad, (effect, first) in PAD_FX.items():
        if pad == 0x54:
            m.press(0x90, 0x6B)
        m.send(0x97, pad, 0x7F, 0.6)
        number, value = m.get(slot, "loaded_effect"), m.get(slot, "parameter1")
        on = (
            m.get(slot, "enabled"),
            m.get(unit, "group_[Channel1]_enable"),
            m.get(unit, "group_[Channel2]_enable"),
        )
        knobs = int(m.get(slot, "num_parameters"))
        m.send(0x97, pad, 0, 0.5)
        loaded.setdefault(effect, number)
        name = f"PAD FX pad {pad:#04x} ({effect})"
        check(
            f"{name}: right effect and setting",
            abs(value - first) < 0.02 * first and knobs >= 2,
            {"number": number, "knobs": knobs, "parameter1": value},
        )
        check(
            f"{name}: on for deck 1 only while held",
            on == (1, 1, 0)
            and m.get(slot, "enabled") == 0
            and m.get(unit, "group_[Channel1]_enable") == 0,
            on,
        )
    note("effect numbers loaded by pads", loaded)
    check(
        "each effect has its own number",
        len(set(loaded.values())) == len(loaded),
        loaded,
    )
    m.press(0x90, 0x6B)
    for pad, beats in zip(range(0x50, 0x54), ["1/16", "1/8", "1/4", "1/2"]):
        m.send(0x97, pad, 0x7F, 0.5)
        held = m.get(CH1, "loop_enabled")
        m.send(0x97, pad, 0, 0.5)
        check(
            f"loop roll {beats} loops only while held",
            held == 1 and m.get(CH1, "loop_enabled") == 0,
            held,
        )

    def travel(seconds: float) -> float:
        before = position(m)
        time.sleep(seconds)
        return position(m) - before

    normal = travel(1.0)
    for pad, name in ((0x56, "brake"), (0x57, "spinback")):
        m.send(0x97, pad, 0x7F, 1.5)
        held = travel(1.0)
        m.send(0x97, pad, 0, 1.5)
        after = travel(1.0)
        ok = held < normal * 0.3 if name == "brake" else held < normal * 0.5
        check(f"{name} stops the music while held", ok, (normal, held))
        check(
            f"releasing {name} carries on playing",
            after > normal * 0.6,
            (normal, after),
        )
        if not m.get(CH1, "play"):
            m.press(0x90, 0x0B)
    stop(m)
    m.press(0x90, 0x1B)


def rekordbox_extras(m: Mixxx) -> None:
    stop(m)
    seek_middle(m)
    seen = [m.get(CH1, "rateRange")]
    for _ in range(4):
        m.press(0x90, 0x60)
        seen.append(round(m.get(CH1, "rateRange"), 2))
    check(
        "tempo ranges are 6, 10, 16 %, wide",
        set(seen[1:]) == {0.06, 0.1, 0.16, 1.0},
        seen,
    )
    m.press(0x90, 0x58)
    on = m.get(CH1, "sync_enabled")
    m.press(0x90, 0x58)
    check(
        "BEAT SYNC press locks, press again releases",
        on == 1 and m.get(CH1, "sync_enabled") == 0,
        on,
    )

    m.press(0x90, 0x1B)
    free = [i for i in range(8) if m.get(CH1, f"hotcue_{i + 1}_position") < 0]
    if len(free) < 2:
        note("cue/loop call", "fewer than two free hot cue pads; not tested")
    else:
        first, second = free[-2], free[-1]
        m.press(0x90, 0x48)
        forward(m, 0.08)
        early = position(m)
        m.press(0x97, first)
        forward(m, 0.2)
        late = position(m)
        m.press(0x97, second)
        m.press(0x90, 0x51, 0.6)
        back = position(m)
        m.press(0x90, 0x53, 0.6)
        ahead = position(m)
        check(
            "CALL left jumps to the previous cue",
            abs(back - early) < 0.02,
            (early, late, back),
        )
        check(
            "CALL right jumps to the next cue",
            abs(ahead - late) < 0.02,
            (early, late, ahead),
        )
        m.press(0x98, first)
        m.press(0x98, second)

    unit = "[EffectRack1_EffectUnit1]"
    slot = f"[EffectRack1_EffectUnit1_Effect{int(m.get(unit, 'focused_effect')) or 1}]"
    for _ in range(40):  # find an effect with a time setting
        if int(m.get(slot, "loaded_effect")) == 15:  # echo
            break
        m.press(0x94, 0x63, 0.45)
    before = m.get(slot, "parameter1")
    m.press(0x94, 0x4B)
    doubled = m.get(slot, "parameter1")
    m.press(0x94, 0x4A)
    check(
        "BEAT arrows double and halve the effect time",
        abs(doubled - before * 2) < 0.01
        and abs(m.get(slot, "parameter1") - before) < 0.01,
        (before, doubled, m.get(slot, "parameter1")),
    )
    focus = m.get(unit, "focused_effect")
    m.press(0x94, 0x6B)
    moved = m.get(unit, "focused_effect")
    m.press(0x94, 0x66)
    check(
        "SHIFT+BEAT arrows move between slots",
        moved != focus and m.get(unit, "focused_effect") == focus,
        (focus, moved),
    )

    for cc, key, label in ((0x08, "gain", "MASTER"), (0x0D, "headGain", "PHONES")):
        m.sweep(0xB6, cc, 0.5, 0.4)
        low = m.get("[Master]", key)
        m.sweep(0xB6, cc, 0.4, 0.5)
        check(
            f"{label} knob changes its level",
            low < m.get("[Master]", key),
            (low, m.get("[Master]", key)),
        )


def rekordbox(m: Mixxx) -> None:
    section(transport, m)
    section(lambda mm: tempo(mm, (0.06, 0.1, 0.16, 1.0)), m)
    for function in (mixer, jog, loops, pads):
        section(function, m)
    section(lambda mm: key_shift(mm, [4, 5, 6, 7, 0, 1, 2, 3]), m)
    for function in (rekordbox_extras, pad_fx, identify_effects, loading):
        section(function, m)


# --- Extended ----------------------------------------------------------------


def extended_extras(m: Mixxx) -> None:
    unit, slot = "[EffectRack1_EffectUnit1]", "[EffectRack1_EffectUnit1_Effect1]"
    m.press(0x90, 0x1E)
    before = m.get(slot, "enabled")
    m.press(0x97, 0x10)
    after = m.get(slot, "enabled")
    m.press(0x97, 0x10)
    check("PAD FX 1 pad 1 toggles effect slot 1", before != after, (before, after))
    note(
        "unit 1 after Pad FX",
        (m.get(unit, "enabled"), m.get(unit, "group_[Channel1]_enable")),
    )
    m.press(0x90, 0x1B)
    seen = [m.get(CH1, "rateRange")]
    for _ in range(5):
        m.press(0x90, 0x60)
        seen.append(round(m.get(CH1, "rateRange"), 2))
    check(
        "tempo ranges are 8, 16, 32, 64, 100 %",
        set(seen[1:]) == {0.08, 0.16, 0.32, 0.64, 1.0},
        seen,
    )


def extended(m: Mixxx) -> None:
    note("Extended Beat FX", "not tested: its effect presets are not installed")
    for function in (transport, mixer, loops, pads, extended_extras):
        section(function, m)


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
    suites = {"built-in": built_in, "rekordbox": rekordbox, "extended": extended}
    suites[mapping](m)
    stop(m)
    for status in (0xB0, 0xB1):
        m.sweep(status, 0x13, 0.0, 1.0)
    for result, name, detail in results:
        print(f"{result}  {name}" + (f"  [{detail}]" if result != "PASS" else ""))
    failed = sum(r[0] == "FAIL" for r in results)
    print(f"{sum(r[0] == 'PASS' for r in results)} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
