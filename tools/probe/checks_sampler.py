"""SAMPLER pad mode: all 8 pads of both decks, plain and shifted, and their lights.

Built-in: a pad loads the selected track or plays from the cue point; SHIFT stops, then unloads.
rekordbox and extended (the same ElHanko handlers): a pad only plays; SHIFT stops, or else loads
the selected track, replacing whatever the slot held. They cannot unload, so their samplers stay
loaded until tools/test_all.py restores samplers.xml.
"""

import time

import board_checks as board
from mixxx import DECKS, Deck, Mixxx, check, shift, stop

# Pads 1-8 of each deck, the same in all three XMLs.


def slots(mapping: str, deck: int) -> tuple[int, ...]:
    """The samplers a deck's eight pads play. rekordbox: 1-8 and 9-16, as on the FLX4 (manual
    p.62). Mixxx's mapping and ElHanko's give each deck half of both rows."""
    if mapping == "rekordbox":
        return tuple(range(1, 9)) if deck == 1 else tuple(range(9, 17))
    return (1, 2, 3, 4, 9, 10, 11, 12) if deck == 1 else (5, 6, 7, 8, 13, 14, 15, 16)


MIXER, BROWSE_CC, BROWSE_TURN, BROWSE_PRESS = 0x96, 0xB6, 0x40, 0x41
PAD, MODE = 0x30, 0x22
UP, DOWN = 0x7F, 0x01


def sampler(number: int) -> str:
    return f"[Sampler{number}]"


def snapshot(m: Mixxx, but: str) -> tuple:
    """Everything a sampler pad must leave alone: the other 15 samplers and both decks."""
    others = [sampler(n) for n in range(1, 17) if sampler(n) != but]
    return (
        tuple((m.get(g, "track_loaded"), m.get(g, "play")) for g in others),
        tuple((d.get(m, "track_samples"), d.get(m, "play")) for d in DECKS),
    )


def wait_for(condition, seconds: float = 4.0) -> bool:
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def browse(m: Mixxx, direction: int) -> None:
    m.send(BROWSE_CC, BROWSE_TURN, direction, 0.4)


def plain_pad(m: Mixxx, d: Deck, i: int, wait: float = 0.35) -> None:
    m.press(d.pad, PAD + i, wait)


def shifted_pad(m: Mixxx, d: Deck, i: int, wait: float = 0.35) -> None:
    with shift(m, d):
        m.press(d.shift_pad, PAD + i, wait)


def load(m: Mixxx, group: str, press) -> bool:
    """Selects a track and presses until the slot holds it. The focus may be off the track list."""
    for attempt in range(3):
        browse(m, DOWN if attempt == 0 else UP)
        press()
        if wait_for(lambda: m.get(group, "track_loaded") == 1):
            time.sleep(0.5)
            return True
        m.press(MIXER, BROWSE_PRESS, 0.8)
    return False


def lights(m: Mixxx, d: Deck, i: int) -> tuple[int, int]:
    """The pad's light on the plain and on the SHIFT layer."""
    return m.led(d.pad, PAD + i), m.led(d.shift_pad, PAD + i)


def blinking(m: Mixxx, d: Deck, i: int) -> tuple[set[int], set[int]]:
    seen: tuple[set[int], set[int]] = (set(), set())
    for _ in range(16):
        for values, value in zip(seen, lights(m, d, i)):
            values.add(value)
        time.sleep(0.1)
    return seen


def empty_slot(m: Mixxx, d: Deck, i: int, group: str, mapping: str) -> None:
    """Makes sure the slot starts empty, which only Mixxx's own mapping can arrange."""
    if m.get(group, "play"):
        shifted_pad(m, d, i, 1.0)
    if mapping == "built-in" and m.get(group, "track_loaded"):
        shifted_pad(m, d, i, 1.2)
    check(
        f"{group} starts empty (samplers.xml must hold no samples)",
        m.get(group, "track_loaded") == 0,
    )


def one_pad(m: Mixxx, d: Deck, i: int, mapping: str) -> None:
    number = slots(mapping, d.n)[i]
    group = sampler(number)
    name = f"(deck {d.n} pad {i + 1}, {group})"
    builtin = mapping == "built-in"
    empty_slot(m, d, i, group, mapping)

    def state() -> tuple:
        return m.get(group, "track_loaded"), m.get(group, "play")

    others = snapshot(m, group)
    browse(m, DOWN)
    idle = shifted_pad if builtin else plain_pad
    label = "SHIFT+pad" if builtin else "the pad"
    idle(m, d, i, 1.2)
    check(
        f"{label} on an empty slot does nothing {name}",
        state() == (0, 0) and snapshot(m, group) == others,
        state(),
    )

    loader = plain_pad if builtin else shifted_pad
    label = "the pad" if builtin else "SHIFT+pad"
    loaded = load(m, group, lambda: loader(m, d, i))
    check(
        f"{label} loads the selected track into an empty slot {name}",
        loaded and m.get(group, "play") == 0 and snapshot(m, group) == others,
        state(),
    )
    check(
        f"a loaded slot lights the pad on both layers {name}",
        all(lights(m, d, i)),
        lights(m, d, i),
    )

    plain_pad(m, d, i, 0.6)
    check(
        f"the pad plays its sample, also after release {name}",
        state() == (1, 1) and snapshot(m, group) == others,
        state(),
    )
    seen = blinking(m, d, i)
    check(
        f"the pad blinks on both layers while playing {name}",
        all(0 in values and any(values) for values in seen),
        seen,
    )
    before = m.get(group, "playposition")
    plain_pad(m, d, i, 0.3)
    after = m.get(group, "playposition")
    check(
        f"pressing a playing pad starts the sample again {name}",
        state() == (1, 1) and after < before and snapshot(m, group) == others,
        (before, after),
    )

    time.sleep(1.2)
    before = m.get(group, "playposition")
    shifted_pad(m, d, i, 1.0)
    after = m.get(group, "playposition")
    check(
        f"SHIFT+pad stops the sample and keeps it loaded {name}",
        state() == (1, 0) and snapshot(m, group) == others,
        state(),
    )
    if builtin:
        check(
            f"SHIFT+pad goes back to the cue point {name}",
            after < before,
            (before, after),
        )
    check(
        f"a stopped sample leaves the pad lit on both layers {name}",
        all(lights(m, d, i)),
        lights(m, d, i),
    )

    if builtin:
        shifted_pad(m, d, i, 1.2)
        check(
            f"SHIFT+pad on a stopped sample unloads it {name}",
            state() == (0, 0) and snapshot(m, group) == others,
            state(),
        )
        check(
            f"unloading turns the pad light off on both layers {name}",
            lights(m, d, i) == (0, 0),
            lights(m, d, i),
        )
        return

    old = m.get(group, "track_samples")
    for direction in (DOWN, DOWN, UP, UP, UP):
        browse(m, direction)
        shifted_pad(m, d, i)
        if wait_for(lambda: m.get(group, "track_samples") not in (old, 0), 3.0):
            break
    time.sleep(0.5)
    new = m.get(group, "track_samples")
    check(
        f"SHIFT+pad on a stopped sample loads the selected track over it {name}",
        new not in (old, 0) and state() == (1, 0) and snapshot(m, group) == others,
        (old, new, state()),
    )
    check(
        f"the replaced sample keeps the pad lit on both layers {name}",
        all(lights(m, d, i)),
        lights(m, d, i),
    )


def pads(m: Mixxx, d: Deck, mapping: str) -> None:
    board.bring_to_front()  # Mixxx only scrolls its list while its window is in front
    stop(m)
    m.press(d.note, MODE, 0.6)
    check(
        f"the SAMPLER mode button lights (deck {d.n})",
        m.led(d.note, MODE) > 0,
        m.led(d.note, MODE),
    )
    try:
        for i in range(8):
            one_pad(m, d, i, mapping)
    finally:
        for i, number in enumerate(slots(mapping, d.n)):
            if m.get(sampler(number), "play"):
                shifted_pad(m, d, i, 1.0)
        m.press(d.note, 0x20)
        m.press(d.note, 0x1B, 0.6)
    if mapping != "built-in":  # the FLX4 itself turns off the built-in one
        check(
            f"leaving SAMPLER mode turns its light off (deck {d.n})",
            m.led(d.note, MODE) == 0,
            m.led(d.note, MODE),
        )


SECTIONS = [
    (
        f"sampler_pads_{deck.n}",
        {"built-in", "rekordbox", "extended"},
        lambda m, mapping, d=deck: pads(m, d, mapping),
    )
    for deck in DECKS
]

WATCH = [
    [sampler(n), control]
    for n in range(1, 17)
    for control in ("track_loaded", "play", "track_samples", "playposition")
]
