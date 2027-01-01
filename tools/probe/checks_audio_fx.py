"""Checks that listen to the effects: every Beat FX effect and preset, and every PAD FX pad.

Most compare a wet stretch of the test card with a dry one sample by sample (audio.residual): two
dry stretches leave about -98 dB, so even a change of phase shows. What a check needs arranged
beforehand (which effects sit in Extended's PAD FX slots, the gains of a flat equaliser) is set
through the probe; what it is testing is only ever done with the mapping's own controls.
"""

import re
import time
from pathlib import Path

import audio
from checks_audio import (
    ALL,
    CH,
    CHANGED,
    DECK,
    FILTER,
    FX,
    HALVE,
    LOOP,
    MIXER_CC,
    OTHER_DECK,
    PADS,
    RESTORED,
    SHIFT_PADS,
    D,
    Take,
    do,
    neutral,
)
from checks_sampler import slots
from mixxx import Mixxx, check, note, shift

AUDIO = True
WATCH = [["[EffectRack1_EffectUnit1]", "loaded_chain_preset"]] + [
    [f"[QuickEffectRack1_[Channel{d}]]", "loaded_chain_preset"] for d in (1, 2)
]

AUDIBLE_DB = -40.0  # a change that leaves this much is more than 1 % of the signal
SAME_DB = -60.0  # and this little is the same sound again
KNOB, LEVEL = 0xB4, 0x02
ON, SELECT, SHIFT_SELECT, LEFT, RIGHT = 0x47, 0x63, 0x64, 0x4A, 0x4B
CHAINS = Path(__file__).parents[2] / "mappings/elhanko/chains"
# Flat equalisers: with every band at its middle they pass the sound through bit for bit, and no
# knob of theirs moves a band. Raising or cutting bands shows the loaded effect is in the path.
FLAT = {
    "parametriceq": {1: 12},
    "graphiceq": {n: -12 for n in range(1, 8)},
    "threebandbiquadeq": {1: 0.1, 2: 0.1},
}


def unit_name(number: int) -> str:
    return f"[EffectRack1_EffectUnit{number}]"


def slot_name(unit: int, number: int) -> str:
    return f"[EffectRack1_EffectUnit{unit}_Effect{number}]"


def effect_names() -> list[str]:
    """The effects in the order Mixxx numbers them, from the settings the test runs with."""
    path = (
        Path.home()
        / "Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx"
        / "effects.xml"
    )
    visible = re.search(
        r"<VisibleEffects>(.*?)</VisibleEffects>", path.read_text("utf-8"), re.S
    )[1]
    return [i.rsplit(".", 1)[-1] for i in re.findall(r"<Id>([^<]*)", visible)]


class Looped:
    """A take of the BURSTS region, measured two beats at a time.

    Every beat there is the same, so dry stretches match. The deck is held in a 2-beat loop
    where the mapping has a button for one (not Mixxx's own).
    """

    def __init__(self, m: Mixxx, take: Take, mapping: str):
        self.m, self.take = m, take
        take.at(0.3)
        if mapping != "built-in":  # there the button would re-enter an earlier loop
            m.press(DECK, LOOP, 0.1)
            m.press(DECK, HALVE, 0.1)  # 2 beats
        # A loop repeats at Mixxx's beat grid; unlooped, the card repeats at its own beat.
        looped = m.get(CH, "loop_enabled")
        self.period = 2 * (60 / m.get(CH, "bpm") if looped else audio.BEAT)
        self.prints: dict[int, list] = {}

    def mark(self, wait: float) -> int:
        """Waits, then returns the number of the next whole loop and lets it play."""
        time.sleep(wait)
        number = int(self.take.now() / self.period) + 1
        self.take.at((number + 1) * self.period + 0.1)
        return number

    def cut(self, number: int, side: int):
        start = number * self.period
        return self.take.cut(start, start + self.period, side)

    def print(self, number: int) -> list:
        if number not in self.prints:
            start, beat = number * self.period, audio.BEAT
            self.prints[number] = [
                audio.fingerprint(
                    self.take.cut(start, start + beat, side)
                    + self.take.cut(start + beat, start + 2 * beat + 0.05, side)
                )
                for side in (0, 1)
            ]
        return self.prints[number]

    def apart(self, one: int, other: int) -> float:
        """Mean dB between the fingerprints of two loops, on the side that differs more."""
        return max(
            audio.difference(a, b)
            for a, b in zip(self.print(one), self.print(other), strict=True)
        )

    def left(self, one: int, other: int) -> float:
        """What is left of the difference sample by sample, in dB, on the worse side."""
        return max(
            audio.residual(self.cut(one, side), self.cut(other, side))
            for side in (0, 1)
        )

    def peak(self) -> float:
        return max(map(abs, self.take.sound[0]))


def judge(name: str, loop: Looped, dry: int, wet: int, after: int) -> tuple:
    """The effect changes the sound, and switching it off brings the dry sound back."""
    on, off = round(loop.left(dry, wet), 1), round(loop.left(dry, after), 1)
    check(f"{name} is heard", on > AUDIBLE_DB, f"{on} dB differs from dry")
    check(
        f"{name} stops when switched off",
        on > AUDIBLE_DB and off < SAME_DB,
        f"{on} dB on, {off} dB after",
    )
    return on, off


# PAD FX


def pad_effects(m: Mixxx, mapping: str) -> None:
    """rekordbox-style: the held effect pads, then the same pads with SHIFT."""
    pads = [0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x54, 0x55]
    for label, status in (("", PADS), ("SHIFT+", SHIFT_PADS)):
        neutral(m)
        marks_ = {}
        with Take(m, audio.BURSTS) as take:
            loop = Looped(m, take, mapping)
            dry = loop.mark(0.2)
            for pad in pads:
                mode = 0x1E if pad < 0x50 else 0x6B
                m.press(DECK, mode, 0.1)
                if label:
                    m.send(DECK, 0x3F, 0x7F, 0.1)
                do(lambda p=pad: m.send(status, p, 0x7F))
                wet = loop.mark(0.3)
                do(lambda p=pad: m.send(status, p, 0))
                if label:
                    m.send(DECK, 0x3F, 0, 0.1)
                marks_[pad] = (wet, loop.mark(1.5))
        m.press(DECK, 0x1B)
        for pad, (wet, after) in marks_.items():
            changed, left = loop.apart(dry, wet), loop.apart(dry, after)
            name = f"{label}PAD FX pad {pad:#04x} (deck {D.n})"
            check(
                f"{name} is audible while held",
                changed > CHANGED,
                f"{changed:.2f} dB",
            )
            check(
                f"{name} stops after release",
                changed > CHANGED and left < RESTORED,
                f"{changed:.2f} dB held, {left:.2f} dB after",
            )


# What Extended's three slots hold for this check: effects that are plainly audible and unlike
# each other.
EFFECT_SLOTS = ("bitcrusher", "echo", "phaser")
# Bit depth and downsampling, the echo's send, and the phaser's depth.
SETTINGS_OF = {"bitcrusher": {1: 2.2, 2: 0.035}, "echo": {4: 0.8}, "phaser": {5: 0.9}}


def extended_pads(m: Mixxx, mapping: str) -> None:
    """Every Extended PAD FX pad of both banks. Pads 1-6 and 8 switch this deck's two units; pad 6
    of the other deck's same bank sends that deck's unit here. Pad 7 does nothing."""
    names = effect_names()
    neutral(m)
    for mode, base, own, other in (
        (0x1E, 0x10, D.n, D.other.n),
        (0x6B, 0x50, D.n + 2, D.other.n + 2),
    ):
        for unit in (1, 2, 3, 4):
            for control in (
                "enabled",
                "group_[Channel1]_enable",
                "group_[Channel2]_enable",
            ):
                m.set(unit_name(unit), control, 0)
            for number, effect in enumerate(EFFECT_SLOTS, 1):
                m.set(slot_name(unit, number), "enabled", 0)
                # Emptied first: what a Beat FX preset left in units 1 and 2 goes with it.
                m.set(slot_name(unit, number), "loaded_effect", 0)
                m.set(slot_name(unit, number), "loaded_effect", names.index(effect) + 1)
        # A freshly loaded echo sends nothing and a bitcrusher crushes nothing. Their settings are
        # set themselves, once loading is over: the mapping's soft takeover on a slot's knob
        # would swallow a jump of that.
        time.sleep(1)
        for unit in (1, 2, 3, 4):
            for number, effect in enumerate(EFFECT_SLOTS, 1):
                for parameter, value in SETTINGS_OF[effect].items():
                    m.set(slot_name(unit, number), f"parameter{parameter}", value)
        for unit in (own, other):
            m.set(unit_name(unit), "mix", 1)
        time.sleep(0.3)
        m.press(DECK, mode, 0.1)
        m.press(OTHER_DECK, mode, 0.1)
        bank = f"PAD FX {base:#04x} (deck {D.n})"
        marks_: dict[str, int] = {}
        with Take(m, audio.BURSTS) as take:
            loop = Looped(m, take, mapping)
            marks_["dry"] = loop.mark(0.2)

            def press(pad: int, status: int = PADS) -> None:
                do(lambda: m.press(status, base + pad - 1, 0.1))

            def heard(name: str, wait: float = 0.3) -> None:
                marks_[name] = loop.mark(wait)

            for pad in (1, 2, 3):
                press(pad)
                heard(f"on {pad}")
                press(pad)
                heard(f"off {pad}", 2.5)  # echo tails
            press(1)
            heard("held")
            press(4)
            heard("unit off", 1.0)
            press(4)
            heard("unit on")
            press(5)
            heard("unrouted", 1.0)
            press(5)
            heard("routed")
            press(7)
            heard("pad 7")
            press(1)
            heard("all off", 1.0)
            # The other deck's unit, running but routed nowhere, until its pad 6 sends it here.
            m.set(unit_name(other), "enabled", 1)
            m.set(slot_name(other, 1), "enabled", 1)
            heard("before 6")
            do(lambda: m.press(D.other.pad, base + 5, 0.1))
            heard("on 6")
            do(lambda: m.press(D.other.pad, base + 5, 0.1))
            heard("off 6", 1.0)
            press(8)
            heard("on 8")
            press(8)
            heard("off 8", 2.5)
            with shift(m, D):
                press(8, SHIFT_PADS)
            heard("on shift 8")
            with shift(m, D):
                press(8, SHIFT_PADS)
            heard("off shift 8", 2.5)
        m.press(DECK, 0x1B)
        m.press(OTHER_DECK, 0x1B)
        dry = marks_.pop("dry")
        left = {name: round(loop.left(dry, at), 1) for name, at in marks_.items()}
        note(f"{bank}, dB differing from dry", left)

        def wet(name: str) -> bool:
            return left[name] > AUDIBLE_DB

        def clean(name: str) -> bool:
            return left[name] < SAME_DB

        for pad in (1, 2, 3):
            check(f"{bank} pad {pad} makes its effect heard", wet(f"on {pad}"), left)
            check(
                f"{bank} pad {pad} again stops it",
                wet(f"on {pad}") and clean(f"off {pad}"),
                left,
            )
        apart = [
            loop.left(marks_[f"on {a}"], marks_[f"on {b}"])
            for a, b in ((1, 2), (1, 3), (2, 3))
        ]
        check(
            f"{bank} pads 1-3 are heard as three different effects",
            min(apart) > AUDIBLE_DB,
            [round(v, 1) for v in apart],
        )
        check(
            f"{bank} pad 4 silences the unit and brings it back",
            wet("held") and clean("unit off") and wet("unit on"),
            left,
        )
        check(
            f"{bank} pad 5 takes the unit off this deck and back",
            wet("unit on") and clean("unrouted") and wet("routed"),
            left,
        )
        check(f"{bank} pad 7 leaves the sound as it is", wet("pad 7"), left)
        check(
            f"{bank} other deck's pad 6 brings its unit onto this deck, and takes it off",
            clean("before 6") and wet("on 6") and clean("off 6"),
            left,
        )
        for which in ("8", "shift 8"):
            label = "SHIFT+pad 8" if which == "shift 8" else "pad 8"
            check(f"{bank} {label} switches the effects on", wet(f"on {which}"), left)
            check(
                f"{bank} {label} again switches them off",
                wet(f"on {which}") and clean(f"off {which}"),
                left,
            )
        for unit in (own, other):
            m.set(unit_name(unit), "enabled", 0)
            for channel in (1, 2):
                m.set(unit_name(unit), f"group_[Channel{channel}]_enable", 0)
            for number in (1, 2, 3):
                m.set(slot_name(unit, number), "enabled", 0)


# Beat FX


def route(m: Mixxx, on: bool) -> None:
    """The Beat FX channel switch, at this deck only."""
    m.send(0x94, 0x10, 0x7F if on and D.n == 1 else 0, 0.2)
    m.send(0x95, 0x11, 0x7F if on and D.n == 2 else 0, 0.5)


def switched(m: Mixxx, loop: Looped, tails: float) -> tuple[int, int]:
    """Beat FX ON, listen, ON again, then listen once the effect's tail is over."""
    do(lambda: m.press(FX, ON, 0.1))
    wet = loop.mark(0.4)
    do(lambda: m.press(FX, ON, 0.1))
    return wet, loop.mark(tails)


def knob(m: Mixxx) -> None:
    """The effect's own knob to 100 of 127, swept so that soft takeover follows."""
    with shift(m, D):
        for value in (0, 25, 50, 75, 100, 127, 100):
            m.send(KNOB, LEVEL, value, 0.05)


def parameters(m: Mixxx, slot: str) -> list[float]:
    return [m.get(slot, f"parameter{n}") for n in range(1, 8)]


def beat_effects(m: Mixxx, mapping: str) -> None:
    """Mixxx's mapping and rekordbox-style: every effect that FX SELECT reaches."""
    neutral(m)
    names = effect_names()
    unit = unit_name(1)
    route(m, True)
    if not m.get(unit, "focused_effect"):
        m.press(FX, RIGHT)
    number = int(m.get(unit, "focused_effect")) or 1
    slot = slot_name(1, number)
    for value in (127, 100, 100):  # the unit's mix
        m.send(KNOB, LEVEL, value, 0.2)
    for _ in range(len(names) + 1):  # round to the first
        if m.get(slot, "loaded_effect") == 1:
            break
        m.press(FX, SELECT, 0.45)
    heard: list[int] = []
    changes: dict[str, tuple] = {}
    peak = 0.0
    done = False
    while not done:
        chunk = []
        with Take(m, audio.BURSTS) as take:
            loop = Looped(m, take, mapping)
            dry = loop.mark(0.2)
            # The card's BURSTS region lasts 40 s, and without a loop the deck runs through it.
            while take.now() < 26 and not done:
                effect = int(m.get(slot, "loaded_effect"))
                name = names[effect - 1]
                before = parameters(m, slot)
                knob(m)
                if name in FLAT:
                    unmoved = parameters(m, slot) == before
                    do(lambda: m.press(FX, ON, 0.1))
                    flat = loop.mark(0.3)
                    for parameter, value in FLAT[name].items():
                        m.set(slot, f"parameter{parameter}", value)
                    raised = loop.mark(0.3)
                    do(lambda: m.press(FX, ON, 0.1))
                    for parameter, value in enumerate(before, 1):
                        if parameter in FLAT[name]:
                            m.set(slot, f"parameter{parameter}", value)
                    chunk.append((name, (flat, raised, unmoved), loop.mark(1.0)))
                else:
                    wet, after = switched(m, loop, 1.5 if name != "echo" else 4)
                    chunk.append((name, wet, after))
                heard.append(effect)
                m.press(FX, SELECT, 0.45)
                done = int(m.get(slot, "loaded_effect")) in heard or len(heard) > 40
        peak = max(peak, loop.peak())
        for name, wet, after in chunk:
            label = f"Beat FX {name} (deck {D.n})"
            if name in FLAT:
                flat, raised, unmoved = wet
                values = [round(loop.left(dry, at), 1) for at in (flat, raised, after)]
                changes[name] = values
                check(
                    f"{label} is flat whatever its knob does, and ON puts it in the path",
                    unmoved
                    and values[0] < SAME_DB
                    and values[1] > AUDIBLE_DB
                    and values[2] < SAME_DB,
                    (unmoved, "flat, bands moved, off", values),
                )
            else:
                changes[name] = judge(label, loop, dry, wet, after)
    route(m, False)
    check(
        f"SELECT reaches every effect Mixxx offers (deck {D.n})",
        sorted(heard) == list(range(1, len(names) + 1)),
        (heard, len(names)),
    )
    note(f"Beat FX (deck {D.n}), dB differing from dry (on, after off)", changes)
    loud = [name for name, values in changes.items() if max(values[:2]) > AUDIBLE_DB]
    check(
        f"with every effect heard in turn, none clips the main mix (deck {D.n})",
        len(loud) == len(names) and peak < 0.999,
        (peak, len(loud), len(names)),
    )


# Extended's Beat FX presets by position (0 is 01_), and the type each belongs to.
GROUPS = ([0, 1, 2, 3, 4], [5, 6], [7, 8, 9, 10, 11], [12], [13])


def chain_names() -> list[str]:
    return [path.stem for path in sorted(CHAINS.glob("*.xml"))]


def goto(m: Mixxx, preset: int) -> None:
    """With SELECT and the BEAT arrows, as a hand would."""

    def at() -> int:
        return int(m.get(unit_name(1), "loaded_chain_preset")) - 1

    group = next(g for g in GROUPS if preset in g)
    for _ in range(len(GROUPS)):
        if at() in group:
            break
        m.press(FX, SELECT, 0.6)
    for _ in range(len(group)):
        if at() == preset:
            break
        m.press(FX, RIGHT if at() < preset else LEFT, 0.6)
    if at() != preset:
        raise RuntimeError(f"Beat FX would not go to preset {preset + 1}")


def mix_full(m: Mixxx) -> None:
    with shift(m, D):
        m.sweep(KNOB, LEVEL, 0.0, 1.0)


def beat_presets(m: Mixxx, mapping: str) -> None:
    """Extended: every chain preset SELECT and the arrows reach, then the two colour chains, which
    no Beat FX button reaches: the probe loads those, and LEVEL turns their knob."""
    neutral(m)
    names = chain_names()
    number = D.n  # unit 1 carries deck 1, unit 2 deck 2
    unit = unit_name(number)
    changes = {}
    route(m, True)
    mix_full(m)
    reached = [p for group in GROUPS for p in group]
    others = [p for p in range(len(names)) if p not in reached]
    todo = reached + others
    for first in range(0, len(todo), 5):
        chunk = []
        with Take(m, audio.BURSTS) as take:
            loop = Looped(m, take, mapping)
            dry = loop.mark(0.2)
            for preset in todo[first : first + 5]:
                name = names[preset]
                if preset in reached:
                    goto(m, preset)
                else:
                    m.set(unit, "loaded_chain_preset", preset + 1, 0.3)
                    m.sweep(KNOB, LEVEL, 0.0, 1.0)
                    m.sweep(KNOB, LEVEL, 1.0, 0.85)
                mix_full(m)
                wet, after = switched(m, loop, 4 if "ECHO" in name else 1.5)
                chunk.append((name, wet, after))
        for name, wet, after in chunk:
            label = f"Beat FX preset {name} (deck {D.n})"
            changes[name] = judge(label, loop, dry, wet, after)
    goto(m, 2)  # the one the mapping starts on
    route(m, False)
    check(
        f"every chain preset in mappings/elhanko/chains was judged (deck {D.n})",
        len(changes) == len(names),
        sorted(changes),
    )
    note(
        f"Beat FX presets (deck {D.n}), dB differing from dry (on, after off)", changes
    )


# SMART CFX and the samplers


def smart_cfx_sound(m: Mixxx, mapping: str) -> None:
    """With the CFX knob turned right, SMART CFX lets the lows back, and SHIFT+SMART CFX changes
    what the knob does."""
    desk = neutral(m)
    rack = f"[QuickEffectRack1_{CH}]"
    preset = m.get(rack, "loaded_chain_preset")
    times = []
    with Take(m, audio.BANDS) as take:

        def listen() -> None:
            time.sleep(1.2)
            times.append(int(take.now()) + 1)
            take.at(times[-1] + 1.05)

        listen()
        desk.set(MIXER_CC, FILTER, 0.9)
        listen()
        do(lambda: m.press(0x96, 0x00, 0.3))
        listen()
        do(lambda: m.press(0x96, 0x00, 0.3))
        listen()

        def next_effect() -> None:
            with shift(m, D):
                m.press(0x96, 0x08, 0.8)

        do(next_effect)
        listen()
    after = m.get(rack, "loaded_chain_preset")
    m.set(rack, "loaded_chain_preset", preset, 0.3)
    m.set(f"[QuickEffectRack1_{D.other.group}]", "loaded_chain_preset", preset, 0.3)
    desk.set(MIXER_CC, FILTER, 0.5)
    flat, filtered, off, on, changed = [take.cut(t, t + 1.0) for t in times]
    low = [
        round(audio.db(audio.amplitude(s, audio.BAND_HZ[0])), 1)
        for s in (flat, filtered, off, on)
    ]
    check(
        f"SMART CFX switches the CFX sound off and on again (deck {D.n})",
        low[1] < low[0] - 20 and abs(low[2] - low[0]) < 1 and low[3] < low[0] - 20,
        ("80 Hz: flat, CFX, off, on", low),
    )
    other = round(audio.residual(on, changed), 1)
    check(
        f"SHIFT+SMART CFX changes what is heard (deck {D.n})",
        other > AUDIBLE_DB,
        (preset, after, other),
    )


def sampler_sound(m: Mixxx, mapping: str) -> None:
    """Every sampler pad plays its sampler into the main mix, holding the card's first bursts."""
    neutral(m)
    mine = slots(mapping, D.n)  # the samplers this deck's pads play
    for number in mine:
        m.send(
            0x9D, 0, 20 + 20 * D.n + number, 0.3
        )  # the probe copies this deck into it
    loaded = [n for n in range(1, 17) if m.get(f"[Sampler{n}]", "track_loaded")]
    check(
        f"the probe loaded this deck's samplers and no other (deck {D.n})",
        loaded == sorted(mine),
        (loaded, mine),
    )
    lit = [
        m.led(status, 0x30 + pad) for status in (PADS, SHIFT_PADS) for pad in range(8)
    ]
    check(
        f"the pads of the loaded samplers are lit, plain and with SHIFT (deck {D.n})",
        all(lit),
        lit,
    )
    time.sleep(1.5)
    m.press(DECK, 0x22)
    before = audio.recordings()
    m.send(0x9D, 0, 1)
    deadline = time.monotonic() + 3
    while m.get("[Recording]", "status") != 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    start = time.monotonic()
    presses, playing = [], []
    for pad in range(8):
        time.sleep(0.4)
        presses.append(time.monotonic() - start)
        do(lambda p=pad: m.send(PADS, 0x30 + p, 0x7F, 0.05))
        do(lambda p=pad: m.send(PADS, 0x30 + p, 0, 0.0))
        time.sleep(0.5)
        playing.append([n for n in range(1, 17) if m.get(f"[Sampler{n}]", "play")])
        time.sleep(0.2)
        with shift(m, D):
            do(lambda p=pad: m.press(SHIFT_PADS, 0x30 + p, 0.1))
    time.sleep(0.4)
    m.send(0x9D, 0, 1)
    deadline = time.monotonic() + 3
    while m.get("[Recording]", "status") != 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    sound = audio.take(before)[0]
    m.press(DECK, 0x1B)
    # The recording begins a while before the clock here does, so the pads are found by their
    # sound: each must start as long after the first as it was pressed, and end at its stop.
    spans: list[list[float]] = []
    for i in range(len(sound) // 480):
        at = i * 0.01
        if audio.db(audio.rms(audio.cut(sound, at, at + 0.01))) > -60:
            if spans and at - spans[-1][1] < 0.25:
                spans[-1][1] = at + 0.01
            else:
                spans.append([at, at + 0.01])
    for pad, at in enumerate(presses):
        due = spans[0][0] + at - presses[0] if spans else 0.0
        span = next((s for s in spans if abs(s[0] - due) < 0.25), None)
        length = round(span[1] - span[0], 2) if span else None
        check(
            f"sampler pad {pad + 1} (deck {D.n}) plays sampler {mine[pad]}, and SHIFT+pad stops it",
            length is not None and 0.3 < length < 1.2 and playing[pad] == [mine[pad]],
            (length, len(spans), playing[pad]),
        )


SECTIONS = [
    ("audio_pad_fx", {"rekordbox"}, pad_effects),
    ("audio_extended_pads", {"extended"}, extended_pads),
    ("audio_beat_fx", {"built-in", "rekordbox"}, beat_effects),
    ("audio_beat_presets", {"extended"}, beat_presets),
    ("audio_smart_cfx", {"rekordbox", "extended"}, smart_cfx_sound),
    ("audio_sampler", ALL, sampler_sound),
]
