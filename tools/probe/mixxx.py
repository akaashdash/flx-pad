"""The connection to Mixxx through tools/bridge.swift, and what every check uses."""

import fcntl
import os
import re
import socket
import struct
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

CH1, CH2 = "[Channel1]", "[Channel2]"
SHIFT = 0x3F
SIZES = [1, 1, 1, 2, 2, 4, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4]

# A wait between these lengths only lets Mixxx react, so it ends once the probe says that Mixxx
# has. Shorter ones are holds and pacing, longer ones wait for the music or a script's timer.
SHORT, LONG = 0.15, 0.5
SETTLE = 0.08  # for the engine and Mixxx's main thread to act on what the script did
# The same button is not pressed again sooner than this, or a mapping could take it for a
# double press (LOAD waits 400 ms, Mixxx's own instant double 500 ms).
REPRESS = 0.55


class Front:
    """One test at a time may have its Mixxx in front, across processes."""

    file = None
    taken = False  # whether the section that is running asked for the front
    waited = 0.0  # seconds spent waiting for another test to give it up

    @classmethod
    def take(cls) -> None:
        cls.taken = True
        path = os.environ.get("FLXPAD_FRONT_LOCK")
        if path and not cls.file:
            started = time.monotonic()
            # A Mixxx that is waiting to start holds start.lock, and so goes first: the sections
            # of one copy, one after another, would otherwise never let it in.
            with open(Path(path).with_name("start.lock"), "w") as turn:
                fcntl.flock(turn, fcntl.LOCK_EX)
            cls.file = open(path, "w")
            fcntl.flock(cls.file, fcntl.LOCK_EX)
            cls.waited += time.monotonic() - started

    @classmethod
    def release(cls) -> None:
        if cls.file:
            cls.file.close()
            cls.file = None


class Mixxx:
    def __init__(self, port: int = 51000):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.sock.settimeout(None)
        self.names: dict[int, tuple[str, str]] = {}
        self.values: dict[int, float] = {}
        self.index: dict[tuple[str, str], int] = {}
        self.leds: dict[tuple[int, int], int] = {}
        self.lit: dict[
            tuple[int, int], set[int]
        ] = {}  # every value each light was given
        self.last = time.monotonic()
        self.sent: set[tuple[int, int]] = (
            set()
        )  # every (status, note or CC) sent, for coverage
        self.fast = os.environ.get("FLXPAD_FAST") == "1"
        self.pressed: dict[tuple[int, int], float] = {}
        self.ping, self.echo = 0, 0
        self.echoed = threading.Condition()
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
                    address = (word >> 16 & 0xFF, word >> 8 & 0x7F)
                    self.leds[address] = word & 0x7F
                    self.lit.setdefault(address, set()).add(word & 0x7F)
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
        if key == "p":
            with self.echoed:
                self.echo = int(value)
                self.echoed.notify_all()
        elif key.startswith("n"):
            group, _, control = value.partition("|")
            self.names[int(key[1:])] = (group, control)
            self.index[(group, control)] = int(key[1:])
        else:
            self.values[int(key)] = float(value)
            self.last = time.monotonic()

    def barrier(self, timeout: float = 10) -> None:
        """Returns once Mixxx has handled everything sent so far and reported what it changed."""
        self.ping = self.ping % 127 + 1
        self.sock.sendall(struct.pack(">I", 0x209D7E00 | self.ping))
        with self.echoed:
            if not self.echoed.wait_for(lambda: self.echo == self.ping, timeout):
                raise RuntimeError("the probe did not answer")

    def settle(self, wait: float) -> None:
        if not self.fast or not SHORT < wait < LONG:
            time.sleep(wait)
            return
        self.barrier()
        time.sleep(SETTLE)
        self.barrier()

    def send(self, status: int, first: int, second: int, pause: float = 0.0) -> None:
        self.sent.add((status, first))
        self.sock.sendall(
            struct.pack(">I", 0x20000000 | status << 16 | first << 8 | second)
        )
        self.settle(pause)

    def press(self, status: int, note: int, wait: float = 0.35) -> None:
        if self.fast:
            time.sleep(max(0, self.pressed.get((status, note), 0) - time.monotonic()))
            due = time.monotonic() + min(0.08 + wait, REPRESS)
            self.pressed[(status, note)] = due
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
        self.settle(0.35)

    def dump(self) -> None:
        self.send(0x9D, 0, 0x7F)
        time.sleep(1.5)

    def answers(self, timeout: float = 1.0) -> bool:
        """Asks for every name and value, and says whether the probe sent them all in time."""
        self.send(0x9D, 0, 0x7F)
        try:
            self.barrier(
                timeout
            )  # MIDI keeps its order, so the echo follows the last value
        except RuntimeError:
            return False
        return bool(self.names)

    def set(self, group: str, control: str, value: float, pause: float = 0.05) -> None:
        """Sets a watched control through the probe, to arrange a test: no mapping is involved."""
        number, raw = self.index[(group, control)], round(value * 1000) + 2**27
        data = [number >> 7, number & 0x7F]
        data += [raw >> shift_by & 0x7F for shift_by in (21, 14, 7, 0)]
        for offset, byte in enumerate(data):
            self.send(0x9D, 0x70 + offset, byte)
        self.settle(pause)

    def get(self, group: str, control: str) -> float:
        return self.values[self.index[(group, control)]]

    def led(self, status: int, note: int) -> int:
        return self.leds.get((status, note), 0)


results: list[tuple[str, str, str]] = []
# One entry for each section that ran: its name, how long it took, which results are its own
# (results[first:last]), and whether it needed Mixxx in front.
sections: list[dict] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append(("PASS" if ok else "FAIL", name, str(detail)))


def note(name: str, detail: object) -> None:
    results.append(("NOTE", name, str(detail)))


def section(name: str, function) -> None:
    started, first, waited = time.monotonic(), len(results), Front.waited
    Front.taken = False
    try:
        function()
    except Exception as error:  # one broken area must not hide the rest
        check(name, False, f"stopped: {type(error).__name__} {error}")
    finally:
        Front.release()
    seconds = time.monotonic() - started
    sections.append(
        {
            "name": name,
            # Time spent waiting for the front is another test's, not this section's.
            "seconds": round(seconds - (Front.waited - waited), 1),
            "first": first,
            "last": len(results),
            "front": Front.taken,
        }
    )
    print(f"... {name} {seconds:.0f}s", flush=True)


@dataclass(frozen=True)
class Deck:
    n: int

    @property
    def group(self) -> str:
        return f"[Channel{self.n}]"

    @property
    def note(self) -> int:
        return 0x8F + self.n

    @property
    def cc(self) -> int:
        return 0xAF + self.n

    @property
    def pad(self) -> int:
        return 0x95 + 2 * self.n

    @property
    def shift_pad(self) -> int:
        return 0x96 + 2 * self.n

    @property
    def other(self) -> "Deck":
        return Deck(3 - self.n)

    def get(self, m: Mixxx, control: str) -> float:
        return m.get(self.group, control)


DECKS = (Deck(1), Deck(2))


@contextmanager
def shift(m: Mixxx, deck: Deck = DECKS[0]):
    """Holds SHIFT, as the app does around every shifted button."""
    m.send(deck.note, SHIFT, 0x7F, 0.1)
    try:
        yield
    finally:
        m.send(deck.note, SHIFT, 0, 0.1)


@contextmanager
def held(m: Mixxx, status: int, note: int, wait: float = 0.4):
    m.send(status, note, 0x7F)
    time.sleep(wait)  # a hold is a hold: what is checked may be the music moving
    try:
        yield
    finally:
        m.send(status, note, 0, wait)


def position(m: Mixxx, deck: Deck) -> float:
    return deck.get(m, "playposition")


def stop(m: Mixxx) -> None:
    for deck in DECKS:
        if deck.get(m, "play"):
            m.press(deck.note, 0x0B)


def forward(m: Mixxx, deck: Deck, distance: float) -> None:
    """Moves a deck on by about this fraction of the track, with BEAT JUMP pad 8."""
    target = min(position(m, deck) + distance, 0.9)
    m.press(deck.note, 0x20, 0.2)
    for _ in range(60):
        if position(m, deck) >= target:
            break
        m.press(deck.pad, 0x27, 0.2)
    m.settle(0.4)


def seek_middle(m: Mixxx, deck: Deck) -> None:
    """Goes to the start, then well into the track."""
    m.press(deck.note, 0x48)
    forward(m, deck, 0.25)


def unexercised(sent: set, mapping: Path) -> dict[str, list[str]]:
    """Bindings in the mapping that no check has sent, grouped by the function they call."""
    xml = mapping.read_text(encoding="utf-8").split("<outputs>")[0]
    missing: dict[str, list[str]] = {}
    for block in re.findall(r"<control>(.*?)</control>", xml, re.S):

        def tag(name: str) -> str:
            found = re.search(f"<{name}>([^<]*)", block)
            return found[1] if found else ""

        address = (int(tag("status"), 16), int(tag("midino"), 16))
        if address not in sent and "FLXPadProbe" not in tag("key"):
            key = tag("key").replace("PioneerDDJFLX4.", "")
            missing.setdefault(key, []).append(f"{address[0]:02X}:{address[1]:02X}")
    return missing
