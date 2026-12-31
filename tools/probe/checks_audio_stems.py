"""Stem pads and stem levels, by sound: each stem of make_stems.TONES is a tone of its own.

The same tones track is on both decks. Every second of it is the same, so two whole-second
stretches of one recording can be compared sample by sample.
"""

import math
import time

import audio
from checks_audio import do, wait_for
from make_stems import TONE_HZ
from mixxx import DECKS, Deck, Mixxx, check, note, shift

AUDIO = STEMS = True
MUTE_PAD, FIFTH_PAD, PLAY = 0x40, 0x44, 0x0B


def rack(d: Deck, number: int) -> str:
    return f"[QuickEffectRack1_[Channel{d.n}_Stem{number}]]"


WATCH = [
    [rack(d, n), control]
    for d in DECKS
    for n in (1, 2, 3, 4)
    for control in ("super1", "loaded_chain_preset", "enabled")
] + [[f"[QuickEffectRack1_{d.group}]", "loaded_chain_preset"] for d in DECKS]


class Heard:
    """One recording of a deck playing; `mark` returns a whole second to read afterwards."""

    def __init__(self, m: Mixxx, d: Deck):
        self.m, self.d = m, d

    def __enter__(self) -> "Heard":
        m, d = self.m, self.d
        for deck in DECKS:
            if deck.get(m, "play"):
                m.press(deck.note, PLAY)
            level = 1.0 if deck == d else 0.0
            m.sweep(deck.cc, 0x13, 1.0 - level, level)
        m.press(d.note, 0x48)
        m.press(d.note, 0x69)  # KEYBOARD mode
        self.before = audio.recordings()
        m.send(0x9D, 0, 1)
        wait_for(m, "[Recording]", "status", 2)
        self.start = time.monotonic()
        self.played = time.monotonic() - self.start
        m.press(d.note, PLAY, 0.1)
        return self

    def mark(self) -> int:
        second = math.ceil(time.monotonic() - self.start + 0.3)
        time.sleep(second + 1.15 - (time.monotonic() - self.start))
        return second

    def __exit__(self, failed, *_) -> None:
        m = self.m
        if self.d.get(m, "play"):
            m.press(self.d.note, PLAY, 0.2)
        m.send(0x9D, 0, 1)
        wait_for(m, "[Recording]", "status", 0)
        self.sound = audio.take(self.before)[0]
        # The recording begins a while before the clock here does: line them up at PLAY.
        first = next((i for i, s in enumerate(self.sound) if abs(s) > 0.003), 0)
        self.late = first / audio.RATE - self.played
        m.press(self.d.note, 0x20)
        m.press(self.d.note, 0x1B)

    def cut(self, second: int):
        return audio.cut(self.sound, self.late + second, self.late + second + 1)

    def tones(self, second: int) -> list[float]:
        """The level of each stem's tone, in dB."""
        return [
            round(audio.db(audio.amplitude(self.cut(second), f)), 1) for f in TONE_HZ
        ]


def only_these(got: list[float], full: list[float], there: list[int]) -> bool:
    """The tones of the stems listed are at their full level and the others are gone."""
    return all(
        abs(g - f) < 1 if number in there else g < f - 30
        for number, (g, f) in enumerate(zip(got, full), 1)
    )


def mutes(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        with Heard(m, d) as heard:
            marks = {"full": heard.mark()}
            for i in range(4):
                for what in ("muted", "back"):
                    do(lambda i=i: m.press(d.pad, MUTE_PAD + i, 0.1))
                    marks[f"{what} {i + 1}"] = heard.mark()
            for i in range(4):
                with shift(m, d):
                    do(lambda i=i: m.press(d.shift_pad, MUTE_PAD + i, 0.1))
                marks[f"only {i + 1}"] = heard.mark()
            for i in range(3):  # SHIFT left stem 4 alone
                do(lambda i=i: m.press(d.pad, MUTE_PAD + i, 0.1))
        got = {name: heard.tones(at) for name, at in marks.items()}
        full = got["full"]
        for n in range(1, 5):
            others = [x for x in range(1, 5) if x != n]
            name = f"stem pad {n} (deck {d.n})"
            check(
                f"{name} silences only stem {n}",
                min(full) > -30 and only_these(got[f"muted {n}"], full, others),
                (full, got[f"muted {n}"]),
            )
            check(
                f"{name} again brings it back",
                only_these(got[f"muted {n}"], full, others)
                and only_these(got[f"back {n}"], full, [1, 2, 3, 4]),
                got[f"back {n}"],
            )
            check(
                f"SHIFT+{name} leaves only stem {n}",
                only_these(got[f"only {n}"], full, [n]),
                got[f"only {n}"],
            )


def solos(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        with Heard(m, d) as heard:
            marks = {"full": heard.mark()}
            for i in range(4):
                for label, status, shifted in (
                    ("solo", d.pad, False),
                    ("mute", d.shift_pad, True),
                ):
                    if shifted:
                        m.send(d.note, 0x3F, 0x7F, 0.1)
                    do(lambda s=status, i=i: m.send(s, FIFTH_PAD + i, 0x7F))
                    marks[f"{label} {i + 1}"] = heard.mark()
                    do(lambda s=status, i=i: m.send(s, FIFTH_PAD + i, 0))
                    if shifted:
                        m.send(d.note, 0x3F, 0, 0.1)
                    marks[f"after {label} {i + 1}"] = heard.mark()
        got = {name: heard.tones(at) for name, at in marks.items()}
        full = got["full"]
        for n in range(1, 5):
            others = [x for x in range(1, 5) if x != n]
            for label, there, pad in (
                ("solo", [n], f"pad {n + 4}"),
                ("mute", others, f"SHIFT+pad {n + 4}"),
            ):
                held = only_these(got[f"{label} {n}"], full, there)
                check(
                    f"{pad} held makes stem {n}'s {label} heard (deck {d.n})",
                    held,
                    got[f"{label} {n}"],
                )
                check(
                    f"letting go of {pad} brings every stem back (deck {d.n})",
                    held and only_these(got[f"after {label} {n}"], full, [1, 2, 3, 4]),
                    got[f"after {label} {n}"],
                )


def effects(m: Mixxx, mapping: str) -> None:
    """built-in pads 5-8. The knob of a stem's effect has no control in the app, so the probe turns
    it, to where the channel's Filter preset takes much of the tone away."""
    for d in DECKS:
        preset = m.get(f"[QuickEffectRack1_{d.group}]", "loaded_chain_preset")
        for n in (1, 2, 3, 4):
            m.set(rack(d, n), "loaded_chain_preset", preset, 0.3)
            m.set(rack(d, n), "enabled", 0)
        with Heard(m, d) as heard:
            marks = {"full": heard.mark()}
            for i in range(4):
                stem = rack(d, i + 1)

                def toggle(i=i) -> None:
                    do(lambda: m.press(d.pad, FIFTH_PAD + i, 0.1))

                def turn(stem=stem) -> None:
                    m.set(stem, "super1", 0.9)

                turn()
                toggle()
                marks[f"wet {i + 1}"] = heard.mark()
                toggle()
                marks[f"off {i + 1}"] = heard.mark()
                with shift(m, d):
                    do(lambda i=i: m.press(d.shift_pad, FIFTH_PAD + i, 0.3))
                turn()
                toggle()
                marks[f"next {i + 1}"] = heard.mark()
                toggle()
                m.set(stem, "loaded_chain_preset", preset, 0.3)
                m.set(stem, "enabled", 0)
                m.set(stem, "super1", 0.5, 0.5)
        got = {name: heard.tones(at) for name, at in marks.items()}
        full = got["full"]
        for n in range(1, 5):
            dry = heard.cut(marks["full"])
            left = {
                name: round(audio.residual(dry, heard.cut(marks[f"{name} {n}"])), 1)
                for name in ("wet", "off", "next")
            }
            apart = round(
                audio.residual(
                    heard.cut(marks[f"wet {n}"]), heard.cut(marks[f"next {n}"])
                ),
                1,
            )
            others = [got[f"wet {n}"][x] - full[x] for x in range(4) if x != n - 1]
            name = f"pad {n + 4} (deck {d.n})"
            check(
                f"{name} puts stem {n}'s effect on its tone only",
                abs(got[f"wet {n}"][n - 1] - full[n - 1]) > 3
                and max(map(abs, others)) < 1,
                (full, got[f"wet {n}"]),
            )
            check(
                f"{name} again takes the effect off",
                left["wet"] > -40 and left["off"] < -40,
                left,
            )
            check(
                f"SHIFT+{name} changes which effect is heard",
                left["next"] > -40 and apart > -40,
                (left, apart),
            )
        note(f"stem effects (deck {d.n}), tone levels", got)


def levels(m: Mixxx, mapping: str) -> None:
    """extended: SHIFT+EQ sets the level of the stems of that band."""
    for d in DECKS:
        bands = (("LOW", 0x0F, (1, 2)), ("MID", 0x0B, (3,)), ("HI", 0x07, (4,)))
        for _, cc, _ in bands:
            m.sweep(d.cc, cc, 0.5, 0.5)
        with Heard(m, d) as heard:
            marks = {"full": heard.mark()}
            for label, cc, _ in bands:
                with shift(m, d):
                    do(lambda cc=cc: m.sweep(d.cc, cc, 0.5, 1.0))
                    do(lambda cc=cc: m.sweep(d.cc, cc, 1.0, 0.0))
                marks[f"down {label}"] = heard.mark()
                with shift(m, d):
                    do(lambda cc=cc: m.sweep(d.cc, cc, 0.0, 1.0))
                marks[f"up {label}"] = heard.mark()
                m.sweep(d.cc, cc, 0.5, 0.5)
        got = {name: heard.tones(at) for name, at in marks.items()}
        full = got["full"]
        for label, _, stems in bands:
            there = [n for n in range(1, 5) if n not in stems]
            silenced = only_these(got[f"down {label}"], full, there)
            check(
                f"SHIFT+{label} turned down silences stems {stems} (deck {d.n})",
                silenced,
                got[f"down {label}"],
            )
            check(
                f"SHIFT+{label} turned up brings them back (deck {d.n})",
                silenced and only_these(got[f"up {label}"], full, [1, 2, 3, 4]),
                got[f"up {label}"],
            )


SECTIONS = [
    ("audio_stem_mutes", {"built-in", "extended"}, mutes),
    ("audio_stem_effects", {"built-in"}, effects),
    ("audio_stem_solos", {"extended"}, solos),
    ("audio_stem_levels", {"extended"}, levels),
]
