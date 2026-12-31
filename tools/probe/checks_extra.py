"""What the deck and board checks never send, or send without asserting its effect.

The messages only a real FLX4 sends, every 14-bit LSB, CUE/LOOP CALL outside a loop, holding
BEAT SYNC, the pad mode buttons, and LOAD / BROWSE with and without SHIFT.
"""

import time

from board_checks import bring_to_front, load_another
from deck_checks import hot_cue_mode, loop_length
from mixxx import (
    DECKS,
    Deck,
    Mixxx,
    check,
    forward,
    held,
    position,
    seek_middle,
    shift,
    stop,
)

WATCH = [["[Library]", "MoveRight"], ["[Library]", "MoveLeft"]] + [
    [d.group, control]
    for d in DECKS
    for control in ("hotcue_9_position", "duration")
    + tuple(f"hotcue_{n}_type" for n in range(1, 9))
]

EVERY = {"built-in", "rekordbox", "extended"}
ELHANKO = {"rekordbox", "extended"}

PLAY, CUE_START, EXIT, CALL_LEFT, CALL_RIGHT = 0x0B, 0x48, 0x4D, 0x51, 0x53
LOOP_IN, LOOP_OUT, SYNC, SYNC_LONG, TOUCH = 0x10, 0x11, 0x58, 0x5C, 0x36
MODES = (0x1E, 0x20, 0x22, 0x69, 0x6B, 0x6D, 0x6F, 0x1B)
SHIFTED_MODES = (0x69, 0x6B, 0x6D, 0x6F)  # the FLX4 sends these with SHIFT held
MIXER, MIXER_CC = 0x96, 0xB6
FX1, FX2, FX_CC1, FX_CC2 = 0x94, 0x95, 0xB4, 0xB5
SELECT, ON, SHIFT_ON, RIGHT, LEVEL, LEVEL_LSB = 0x63, 0x47, 0x43, 0x4B, 0x02, 0x22
SHIFT_FX_RIGHT = 0x6B
UNITS = [f"[EffectRack1_EffectUnit{u}]" for u in (1, 2, 3, 4)]


def slot_of(unit: str, number: int) -> str:
    return f"{unit[:-1]}_Effect{number}]"


def pair(m: Mixxx, status: int, cc: int, msb: int, lsb: int, wait: float = 0.4) -> None:
    """One 14-bit position. Never half of one: Mixxx's own pairing would slip."""
    m.send(status, cc, msb)
    m.send(status, cc + 0x20, lsb, wait)


def no_cues(m: Mixxx, d: Deck, numbers) -> bool:
    """Guards a section that deletes hot cues: after the library checks a deck may hold one of
    the user's own tracks, whose cues must survive."""
    found = [n for n in numbers if d.get(m, f"hotcue_{n}_position") >= 0]
    check(f"the loaded track has no hot cues of its own (deck {d.n})", not found, found)
    return not found


def to_hot_cue(m: Mixxx) -> None:
    for d in DECKS:
        hot_cue_mode(m, d)


def no_loop(m: Mixxx, d: Deck) -> None:
    if d.get(m, "loop_enabled"):
        m.press(d.note, EXIT, 0.6)


def lsb_moves(
    m: Mixxx,
    label: str,
    status: int,
    cc: int,
    control: tuple[str, str],
    msb: int = 64,
    sign: int = 1,
) -> None:
    got = []
    for lsb in (5, 0, 127, 0):  # the first only makes the next one a change
        pair(m, status, cc, msb, lsb)
        got.append(m.get(*control))
    _, low, high, again = got
    check(
        f"{label}: the LSB {status:02X}:{cc + 0x20:02X} alone makes the fine step",
        (high - low) * sign > 0 and abs(again - low) < 1e-4,
        (low, high, again),
    )


def tempo_fine(m: Mixxx, mapping: str) -> None:
    stop(m)
    for d in DECKS:
        for start, end in ((0.5, 0.0), (0.0, 1.0), (1.0, 0.5)):
            m.sweep(d.cc, 0x00, start, end)
        name = f"TEMPO (deck {d.n})"
        lsb_moves(m, name, d.cc, 0x00, (d.group, "rate"), sign=-1)
        before = d.get(m, "rate")
        m.send(d.cc, 0x00, 70, 0.4)
        check(
            f"{name}: the MSB waits for its LSB",
            d.get(m, "rate") == before,
            (before, d.get(m, "rate")),
        )
        pair(m, d.cc, 0x00, 64, 0)


def mixer_fine(m: Mixxx, mapping: str) -> None:
    stop(m)
    time.sleep(2.2)  # ElHanko ignores TRIM for 2 s after any CFX message
    for d in DECKS:
        eq = f"[EqualizerRack1_{d.group}_Effect1]"
        for label, cc, control in (
            ("TRIM", 0x04, (d.group, "pregain")),
            ("EQ HI", 0x07, (eq, "parameter3")),
            ("EQ MID", 0x0B, (eq, "parameter2")),
            ("EQ LOW", 0x0F, (eq, "parameter1")),
        ):
            for start, end in ((0.5, 0.0), (0.0, 1.0), (1.0, 0.5)):
                m.sweep(d.cc, cc, start, end)
            name = f"{label} (deck {d.n})"
            lsb_moves(m, name, d.cc, cc, control)
            if mapping != "built-in":
                before = m.get(*control)
                m.send(d.cc, cc, 65, 0.4)
                check(
                    f"{name}: the MSB waits for its LSB",
                    m.get(*control) == before,
                    (before, m.get(*control)),
                )
                pair(m, d.cc, cc, 64, 0)
        m.sweep(d.cc, 0x13, 0.0, 0.5)
        lsb_moves(m, f"volume (deck {d.n})", d.cc, 0x13, (d.group, "volume"))
        m.sweep(d.cc, 0x13, 0.5, 0.0)

    for d in DECKS:
        cc, rack = 0x16 + d.n, f"[QuickEffectRack1_{d.group}]"
        m.sweep(MIXER_CC, cc, 0.5, 0.5)
        lsb_moves(m, f"CFX (deck {d.n})", MIXER_CC, cc, (rack, "super1"))
        if mapping != "built-in":
            pair(m, MIXER_CC, cc, 64, 5, 0.1)  # starts the 2 s TRIM guard
            before = d.get(m, "pregain")
            pair(m, d.cc, 0x04, 66, 0)
            guarded = d.get(m, "pregain")
            time.sleep(2.2)
            pair(m, d.cc, 0x04, 66, 0)
            check(
                f"TRIM is ignored just after CFX moves, then works (deck {d.n})",
                guarded == before < d.get(m, "pregain"),
                (before, guarded, d.get(m, "pregain")),
            )
            pair(m, d.cc, 0x04, 64, 0)
        pair(m, MIXER_CC, cc, 64, 0)

    master = "[Master]"
    knobs = [("crossfader", 0x1F, "crossfader"), ("HEAD MIX", 0x0C, "headMix")]
    levels = [("MASTER", 0x08, "gain"), ("PHONES", 0x0D, "headGain")]
    for label, cc, key in knobs + (levels if mapping == "rekordbox" else []):
        m.sweep(MIXER_CC, cc, 0.5, 0.5)
        lsb_moves(m, label, MIXER_CC, cc, (master, key))
        pair(m, MIXER_CC, cc, 64, 0)
    if mapping != "rekordbox":
        for label, cc, key in levels:
            before = m.get(master, key)
            for msb in (20, 100, 64):
                pair(m, MIXER_CC, cc, msb, 127)
                check(
                    f"the {label} knob at {msb} is left to the hardware",
                    m.get(master, key) == before,
                    (before, m.get(master, key)),
                )


def jog_other_platter(m: Mixxx, mapping: str) -> None:
    """B0:23, the platter with the controller's vinyl mode off, and B0:22 untouched."""
    stop(m)
    for d in DECKS:
        name = f"(deck {d.n})"
        no_loop(m, d)
        seek_middle(m, d)

        def turn(cc: int, value: int) -> float:
            before = position(m, d)
            for _ in range(15):
                m.send(d.cc, cc, value, 0.02)
            time.sleep(0.6)
            return position(m, d) - before

        ahead, back = turn(0x23, 66), turn(0x23, 62)
        check(
            f"jog {d.cc:02X}:23 moves forward and back when stopped {name}",
            ahead > 0 > back,
            (ahead, back),
        )
        before = position(m, d)
        with held(m, d.note, TOUCH, 0.3):
            touching = d.get(m, "scratch2_enable")
            turn(0x23, 68)
        time.sleep(0.8)
        check(
            f"jog {d.cc:02X}:23 scratches while the platter is touched {name}",
            touching == 1 and position(m, d) > before,
            (touching, position(m, d) - before),
        )
        moved = turn(0x22, 68)
        if mapping == "built-in":
            check(f"jog 22 without touch still nudges {name}", moved > 0, moved)
        else:
            check(f"jog 22 without touch is ignored {name}", abs(moved) < 1e-4, moved)
    to_hot_cue(m)


def fx_slots(m: Mixxx, units: list[str]) -> list[float]:
    return [m.get(slot_of(u, i), "enabled") for u in units for i in (1, 2, 3)]


def prepare_focused_slot(m: Mixxx, mapping: str) -> str:
    unit = UNITS[0]
    if not m.get(
        unit, "focused_effect"
    ):  # in rekordbox-style a plain arrow halves or doubles
        m.press(FX1, RIGHT if mapping == "built-in" else SHIFT_FX_RIGHT)
    slot = slot_of(unit, int(m.get(unit, "focused_effect")) or 1)
    if not m.get(slot, "loaded_effect"):
        m.press(FX1, SELECT, 0.6)
    return slot


def set_level(m: Mixxx, mix: float) -> None:
    value = round(mix * 127)
    for step in (
        0,
        0,
        127,
        value,
    ):  # crosses wherever Mixxx is, so soft takeover follows
        m.send(FX_CC1, LEVEL, step, 0.3)


def fx_on_ch2(m: Mixxx, mapping: str) -> None:
    """95:47 and 95:43: Beat FX ON with the channel switch on the other side."""
    if mapping == "extended":
        fx_on_ch2_extended(m)
        return
    unit = UNITS[0]
    slot = prepare_focused_slot(m, mapping)
    mix, enabled = m.get(unit, "mix"), m.get(slot, "enabled")
    m.press(FX2, ON)
    flipped = m.get(slot, "enabled")
    m.press(FX2, ON)
    check(
        "95:47 toggles the focused Beat FX",
        flipped != enabled == m.get(slot, "enabled"),
        (enabled, flipped, m.get(slot, "enabled")),
    )
    if not m.get(slot, "enabled"):
        m.press(FX2, ON)
    set_level(m, 1.0)
    before = (fx_slots(m, [unit]), m.get(unit, "mix"))
    with shift(m, DECKS[1]):
        m.press(FX2, SHIFT_ON, 0.8)
    after = (fx_slots(m, [unit]), m.get(unit, "mix"))
    check(
        "95:43 switches every Beat FX and the mix off",
        any(before[0]) and before[1] > 0.9 and after == ([0, 0, 0], 0),
        (before, after),
    )
    with shift(m, DECKS[1]):
        m.press(FX2, SHIFT_ON)
    check("95:43 again leaves them off", fx_slots(m, [unit]) == [0, 0, 0])
    set_level(m, mix)


def fx_on_ch2_extended(m: Mixxx) -> None:
    pair_units, others = UNITS[:2], UNITS[2:]
    m.send(FX1, 0x10, 0x7F, 0.4)
    m.send(FX2, 0x11, 0x7F, 0.4)
    with shift(m, DECKS[1]):
        m.press(FX2, SHIFT_ON, 0.6)
    untouched = fx_slots(m, others)
    m.press(FX2, ON, 0.6)
    on = fx_slots(m, pair_units)
    m.press(FX2, ON, 0.6)
    off = fx_slots(m, pair_units)
    check(
        "95:47 switches all of units 1 and 2 on, then off",
        on == [1] * 6 and off == [0] * 6 and fx_slots(m, others) == untouched,
        (on, off),
    )
    m.press(FX2, ON, 0.6)
    before = fx_slots(m, pair_units)
    with shift(m, DECKS[1]):
        m.press(FX2, SHIFT_ON, 0.6)
    after = fx_slots(m, pair_units)
    with shift(m, DECKS[1]):
        m.press(FX2, SHIFT_ON, 0.6)
    check(
        "95:43 switches units 1 and 2 off, and again leaves them off",
        any(before) and after == [0] * 6 == fx_slots(m, pair_units),
        (before, after),
    )
    m.send(FX1, 0x10, 0, 0.4)
    m.send(FX2, 0x11, 0, 0.4)


def fx_level_alternates(m: Mixxx, mapping: str) -> None:
    """B4:22, B5:02 and B5:22, which the app never sends."""
    unit = UNITS[0]
    if mapping == "extended":
        fx_level_extended(m)
        return
    slot = prepare_focused_slot(m, mapping)
    mix = m.get(unit, "mix")
    set_level(m, 0.5)

    def state() -> tuple:
        return (m.get(unit, "mix"), m.get(slot, "meta"))

    ignored = [(FX_CC1, LEVEL_LSB), (FX_CC2, LEVEL_LSB)]
    if mapping == "built-in":
        ignored.append((FX_CC2, LEVEL))
    for status, cc in ignored:
        for shifted in (False, True):
            before = state()
            if shifted:
                m.send(DECKS[1].note, 0x3F, 0x7F, 0.1)
            for value in (0, 127, 64):
                m.send(status, cc, value, 0.3)
            if shifted:
                m.send(DECKS[1].note, 0x3F, 0, 0.1)
            check(
                f"{status:02X}:{cc:02X}{' with SHIFT' if shifted else ''} changes nothing",
                state() == before,
                (before, state()),
            )
    if mapping == "rekordbox":
        values = []
        for value in (0, 40, 80, 127, 0):
            m.send(FX_CC2, LEVEL, value, 0.3)
            values.append(m.get(unit, "mix"))
        check(
            "B5:02 changes the Beat FX mix",
            max(values) > 0.9 and values[-1] < 0.1,
            values,
        )
        values = []
        with shift(m, DECKS[1]):
            # Soft takeover ignores the knob until it crosses the value, so the way back down
            # from full is what shows the whole range.
            for value in (0, 40, 80, 127, 0, 64):
                m.send(FX_CC2, LEVEL, value, 0.3)
                values.append(m.get(slot, "meta"))
        check(
            "SHIFT+B5:02 changes the effect's own knob",
            max(values) - min(values) > 0.5,
            values,
        )
    set_level(m, mix)


def fx_level_extended(m: Mixxx) -> None:
    """Extended reads 14 bits from either status; only unit 1 is targeted here."""
    unit, other = UNITS[0], UNITS[1]
    m.send(FX1, 0x10, 0x7F, 0.4)
    m.send(FX2, 0x11, 0, 0.4)
    untouched = (m.get(other, "super1"), m.get(other, "mix"))
    for status in (FX_CC1, FX_CC2):
        seen = []
        for msb, lsb in ((32, 5), (32, 0), (32, 127), (32, 0), (96, 0)):
            pair(m, status, LEVEL, msb, lsb)
            seen.append(m.get(unit, "super1"))
        _, low, fine, again, high = seen
        check(
            f"{status:02X}:02 and {status:02X}:22 set unit 1's super knob in 14 bits",
            low < fine < low + 0.02 and abs(again - low) < 1e-4 and high > 0.7,
            seen,
        )
        mixes = []
        with shift(m, DECKS[1]):
            for msb in (0, 40, 80, 127, 0, 127):
                pair(m, status, LEVEL, msb, msb)
                mixes.append(m.get(unit, "mix"))
        check(
            f"SHIFT+{status:02X}:02 and {status:02X}:22 change unit 1's mix",
            max(mixes) - min(mixes) > 0.5,
            mixes,
        )
    check(
        "the Beat FX knob leaves the unassigned unit 2 alone",
        (m.get(other, "super1"), m.get(other, "mix")) == untouched,
        untouched,
    )
    m.send(FX1, 0x10, 0, 0.4)


def cue_call_steps(m: Mixxx, mapping: str) -> None:
    """rekordbox: with no loop running, CUE/LOOP CALL goes to the previous or next cue."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)
        m.press(d.note, CUE_START, 0.6)
        hot_cue_mode(m, d)
        controls = [f"hotcue_{n}_position" for n in range(1, 9)]
        free = all(d.get(m, c) < 0 for c in controls)
        check(f"no hot cues before stepping through them {name}", free)
        if not free:  # pressing a set pad would preview it, not store a new cue
            continue
        for pad in range(3):
            forward(m, d, 0.1)
            hot_cue_mode(m, d)
            m.press(d.pad, pad, 0.5)
        samples = d.get(m, "track_samples")
        cues = [d.get(m, c) / samples for c in controls[:3]]
        check(f"three hot cues in order {name}", 0 < cues[0] < cues[1] < cues[2], cues)

        m.press(d.note, CUE_START, 0.6)  # before the first cue, however it was snapped
        for button, label, target in (
            (CALL_RIGHT, "right goes to the first cue", 0),
            (CALL_RIGHT, "right goes to the next cue", 1),
            (CALL_RIGHT, "right goes on one more", 2),
            (CALL_RIGHT, "right after the last cue stays", 2),
            (CALL_LEFT, "left goes to the previous cue", 1),
            (CALL_LEFT, "left goes back one more", 0),
            (CALL_LEFT, "left before the first cue stays", 0),
        ):
            m.press(d.note, button, 0.7)
            state = (position(m, d), d.get(m, "play"), d.get(m, "loop_enabled"))
            check(
                f"CALL {label}, still stopped {name}",
                abs(state[0] - cues[target]) < 0.003 and state[1:] == (0, 0),
                (state, cues[target]),
            )

        m.press(d.note, PLAY, 0.5)
        m.press(d.note, CALL_RIGHT, 0.5)
        here, playing = position(m, d), d.get(m, "play")
        check(
            f"CALL right while playing jumps to the next cue and plays on {name}",
            playing == 1 and -0.003 < here - cues[1] < 0.03,
            (here, cues[1], playing),
        )
        stop(m)
        try:
            save_and_delete(m, d, controls)
        finally:
            stop(m)
            no_loop(m, d)
            hot_cue_mode(m, d)
            with shift(m, d):
                for pad in range(8):
                    if d.get(m, controls[pad]) >= 0:
                        m.press(d.shift_pad, pad, 0.6)
        check(
            f"the stepping cues are deleted again {name}",
            all(d.get(m, c) < 0 for c in controls),
        )
    to_hot_cue(m)


def save_and_delete(m: Mixxx, d: Deck, controls: list[str]) -> None:
    """rekordbox: SHIFT + CUE/LOOP CALL right saves the cue point or the running loop, here into
    the first free hot cue, and SHIFT + CUE/LOOP CALL left deletes the cue just called up.
    Hot cues 1 to 3 are set, and the deck is stopped."""
    name = f"(deck {d.n})"
    samples = d.get(m, "track_samples")

    def cues() -> list[float]:
        return [d.get(m, c) for c in controls]

    def shifted(note: int) -> None:
        with shift(m, d):
            m.press(d.note, note, 0.6)

    def types() -> list[float]:
        return [d.get(m, f"hotcue_{n}_type") for n in range(1, 9)]

    forward(m, d, 0.05)  # paused, away from the cue point and from every hot cue
    before = cues()
    shifted(0x3D)
    check(
        f"SHIFT+CALL right saves nothing on a deck paused away from its cue point {name}",
        cues() == before,
        (before, cues()),
    )
    m.press(d.note, 0x0C, 0.6)  # CUE on a paused deck sets the cue point: cue standby
    here = position(m, d)
    standby = abs(d.get(m, "cue_point") / samples - here) < 0.0005
    shifted(0x3D)
    after = cues()
    check(
        f"SHIFT+CALL right in cue standby saves the cue point as the first free hot cue {name}",
        standby
        and after[:3] == before[:3]
        and abs(after[3] / samples - here) < 0.0005
        and after[4:] == before[4:]
        and d.get(m, "play") == 0,
        (here, d.get(m, "cue_point") / samples, before, after),
    )
    m.press(d.note, PLAY, 0.6)
    shifted(0x3D)
    check(
        f"SHIFT+CALL right saves nothing while playing without a loop {name}",
        cues() == after and d.get(m, "play") == 1,
        (after, cues()),
    )
    m.press(d.note, EXIT, 0.6)  # a 4 beat loop
    shifted(0x3D)
    looped = cues()
    check(
        f"SHIFT+CALL right during a loop saves the loop as the next free hot cue {name}",
        d.get(m, "loop_enabled") == 1
        and looped[:4] == after[:4]
        and looped[4] == d.get(m, "loop_start_position")
        and types()[3:5] == [1, 4]
        and looped[5:] == after[5:],
        (after, looped, types(), d.get(m, "loop_start_position")),
    )
    no_loop(m, d)
    stop(m)

    # Hot cue 2 was called up last, but the deck has played on since.
    shifted(0x3E)
    check(
        f"SHIFT+CALL left deletes nothing once the deck has left the cue called up {name}",
        cues() == looped,
        (looped, cues()),
    )
    m.press(d.note, CUE_START, 0.6)
    m.press(d.note, CALL_RIGHT, 0.7)  # calls up hot cue 1, the first after the start
    called = abs(position(m, d) - looped[0] / samples) < 0.003
    shifted(0x3E)
    left = cues()
    check(
        f"SHIFT+CALL left deletes the hot cue just called up, and only that {name}",
        called and left[0] < 0 and left[1:] == looped[1:] and d.get(m, "play") == 0,
        (looped, left),
    )
    shifted(0x3E)
    check(
        f"and pressed again deletes nothing more {name}", cues() == left, (left, cues())
    )

    m.press(d.note, CUE_START, 0.6)
    m.press(d.note, CALL_RIGHT, 0.7)  # calls up hot cue 2
    forward(m, d, 0.02)
    moved = position(m, d)
    shifted(0x3E)
    check(
        f"SHIFT+CALL left keeps a hot cue the deck has moved away from {name}",
        abs(moved - left[1] / samples) > 0.01 and cues() == left,
        (left, moved, cues()),
    )


def fader_start(m: Mixxx, mapping: str) -> None:
    """rekordbox: what the board sends when a channel fader or the crossfader moves with SHIFT
    held. 9n 66 plays a paused deck from its cue point, 9n 52 sends a playing one back to it."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)
        seek_middle(m, d)
        m.press(d.note, 0x0C, 0.6)  # the cue point, here
        cue = d.get(m, "cue_point") / d.get(m, "track_samples")
        forward(m, d, 0.05)
        hot_cue_mode(m, d)
        away = position(m, d)

        def fader(note: int) -> tuple[float, float]:
            with shift(m, d):
                m.press(d.note, note, 0.5)
            return d.get(m, "play"), position(m, d)

        check(
            f"the cue point is set, and the deck waits somewhere else {name}",
            abs(cue - position(m, d)) > 0.02 and d.get(m, "play") == 0,
            (cue, away),
        )
        got = fader(0x52)
        check(
            f"fader back (9n 52) on a paused deck does nothing {name}",
            got == (0, away),
            (got, away),
        )
        got = fader(0x66)
        check(
            f"fader start (9n 66) plays from the cue point {name}",
            got[0] == 1 and cue < got[1] < cue + 0.01,
            (got, cue),
        )
        time.sleep(1.0)
        before = position(m, d)
        got = fader(0x66)
        check(
            f"fader start on a playing deck lets it play on {name}",
            got[0] == 1 and before < got[1] < before + 0.01,
            (got, before),
        )
        got = fader(0x52)
        check(
            f"fader back (9n 52) returns a playing deck to the cue point and pauses it {name}",
            got[0] == 0 and abs(got[1] - cue) < 0.0005,
            (got, cue),
        )
        other = (d.other.get(m, "play"), position(m, d.other))
        check(f"the other deck is left alone {name}", other[0] == 0, other)
    to_hot_cue(m)


def cue_call_stored_loop(m: Mixxx, mapping: str) -> None:
    """With a loop stored but not running: Mixxx resizes it, ElHanko turns it back on."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)
        seek_middle(m, d)
        m.press(d.note, PLAY, 0.5)
        m.press(d.note, LOOP_IN, 2.0)
        m.press(d.note, LOOP_OUT, 0.6)
        length = loop_length(m, d)
        m.press(d.note, EXIT, 0.6)
        stop(m)
        check(
            f"a stored loop that is not running {name}",
            length > 0 and d.get(m, "loop_enabled") == 0,
            (length, d.get(m, "loop_enabled")),
        )
        for button, side, factor in (
            (CALL_LEFT, "left", 0.5),
            (CALL_RIGHT, "right", 1),
        ):
            before = position(m, d)
            m.press(d.note, button, 0.6)
            now = (d.get(m, "loop_enabled"), loop_length(m, d))
            if mapping == "built-in":
                check(
                    f"CALL {side} resizes the stored loop without starting it {name}",
                    now[0] == 0
                    and abs(now[1] - length * factor) < length * 0.05
                    and position(m, d) == before,
                    (length, now),
                )
            else:
                check(
                    f"CALL {side} turns the stored loop back on {name}",
                    now[0] == 1 and abs(now[1] - length) < length * 0.05,
                    (length, now),
                )
                no_loop(m, d)
        no_loop(m, d)
    to_hot_cue(m)


def sync_leader(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)

        def state() -> tuple:
            return (
                d.get(m, "sync_enabled"),
                d.get(m, "sync_leader"),
                d.other.get(m, "sync_leader"),
            )

        # Held for a second: only the long-press note is sent.
        m.send(d.note, SYNC_LONG, 0x7F, 0.5)
        m.send(d.note, SYNC_LONG, 0, 0.6)
        held_state = state()
        check(
            f"holding BEAT SYNC makes the deck the sync leader {name}",
            held_state[0] == 1 and held_state[1] > 0 and held_state[2] == 0,
            held_state,
        )
        m.press(d.note, SYNC, 0.6)
        check(
            f"the next BEAT SYNC gives up lock and lead {name}",
            state() == (0, 0, 0),
            state(),
        )
    for d in DECKS:  # end to end, so soft takeover follows the fader again
        for start, end in ((0.5, 0.0), (0.0, 1.0), (1.0, 0.5)):
            m.sweep(d.cc, 0x00, start, end)


def mode_effects(m: Mixxx, mapping: str) -> None:
    controls = ("play", "playposition", "loop_enabled", "pitch_adjust", "sync_enabled")
    stop(m)
    to_hot_cue(m)
    for d in DECKS:
        name = f"(deck {d.n})"

        def state() -> list[float]:
            return [deck.get(m, c) for deck in DECKS for c in controls]

        for button in MODES:
            before = state()
            others = [m.led(d.other.note, b) for b in MODES]
            if button in SHIFTED_MODES:
                with shift(m, d):
                    m.press(d.note, button, 0.5)
            else:
                m.press(d.note, button, 0.5)
            lit = [b for b in MODES if m.led(d.note, b)]
            if mapping == "built-in":  # the FLX4 itself darkens the other buttons
                ok = button in lit
            else:
                ok = lit == [button]
            check(
                f"mode {d.note:02X}:{button:02X} lights its button and only changes the pads {name}",
                ok
                and state() == before
                and [m.led(d.other.note, b) for b in MODES] == others,
                ([f"{b:#04x}" for b in lit], before, state()),
            )
    to_hot_cue(m)


def hot_cue_one_bank(m: Mixxx, mapping: str) -> None:
    """rekordbox-style: the board has no banks, so HOT CUE again leaves the pads on cues 1-8."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)
        seek_middle(m, d)
        hot_cue_mode(m, d)

        def cues() -> tuple[float, float]:
            return d.get(m, "hotcue_1_position"), d.get(m, "hotcue_9_position")

        free = cues() == (-1, -1)
        check(f"pad 1 is empty, and so is cue 9 {name}", free, cues())
        if not free:  # never delete a cue this check did not make
            continue
        for presses in (1, 2):
            m.press(d.note, 0x1B, 0.8)
            m.press(d.pad, 0, 0.5)
            got = cues()
            check(
                f"HOT CUE pressed again ({presses}) still stores cue 1 {name}",
                got[0] >= 0 and got[1] < 0,
                got,
            )
            with shift(m, d):
                m.press(d.shift_pad, 0, 0.6)
            check(f"and SHIFT+pad 1 deletes it {name}", cues() == (-1, -1), cues())
    to_hot_cue(m)


def hot_cue_banks(m: Mixxx, mapping: str) -> None:
    """Extended: HOT CUE again moves to the next of four banks of cues."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)
        seek_middle(m, d)
        hot_cue_mode(m, d)

        def cues() -> tuple[float, float]:
            return d.get(m, "hotcue_1_position"), d.get(m, "hotcue_9_position")

        def store_and_check(label: str, index: int) -> None:
            m.press(d.pad, 0, 0.5)
            got = cues()
            check(
                f"{label} {name}",
                got[index] >= 0 and got[1 - index] < 0,
                got,
            )
            with shift(m, d):
                m.press(d.shift_pad, 0, 0.6)

        free = cues() == (-1, -1)
        check(f"both banks' first pads are empty {name}", free, cues())
        if not free:  # never delete a cue this check did not make
            continue
        m.press(d.note, 0x1B, 0.8)
        store_and_check("HOT CUE again puts the pads on bank 2", 1)
        for _ in range(3):
            m.press(d.note, 0x1B, 0.8)
        store_and_check("three more presses come back to bank 1", 0)
    to_hot_cue(m)


def beat_jump_sizes(m: Mixxx, mapping: str) -> None:
    """Each BEAT JUMP pad, and SHIFT+CUE/LOOP CALL, moves by exactly its number of beats."""
    longest = (
        32 if mapping == "extended" else 8
    )  # rekordbox's pads 7 and 8 jump 8 beats
    pads = [sign * beats for beats in (1, 2, 4, longest) for sign in (-1, 1)]
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        no_loop(m, d)

        def jumped(status: int, note: int) -> float:
            before = position(m, d)
            m.press(status, note, 0.6)
            seconds = (position(m, d) - before) * d.get(m, "duration")
            return seconds * d.get(m, "file_bpm") / 60

        seek_middle(m, d)
        m.press(d.note, 0x20)
        for pad, beats in enumerate(pads):
            got = jumped(d.pad, 0x20 + pad)
            check(
                f"BEAT JUMP pad {pad + 1} moves {beats:+} beats {name}",
                abs(got - beats) < 0.1,
                got,
            )
        for note, beats in ((0x3E, -32), (0x3D, 32)):
            if mapping == "rekordbox":  # there they delete and save: cue_call_steps
                break
            seek_middle(m, d)
            with shift(m, d):
                got = jumped(d.note, note)
            check(
                f"SHIFT+CUE/LOOP CALL {d.note:02X}:{note:02X} moves {beats:+} beats {name}",
                abs(got - beats) < 0.5,
                got,
            )
    to_hot_cue(m)


def library_state(m: Mixxx) -> tuple:
    return (
        tuple(d.get(m, "track_samples") for d in DECKS),
        m.get("[Master]", "maximize_library"),
        m.get("[Library]", "focused_widget"),
    )


def focus_library(m: Mixxx) -> None:
    bring_to_front()
    if m.get("[Library]", "focused_widget") not in (2, 3):
        m.press(MIXER, 0x41, 0.8)


def shift_load_2(m: Mixxx, mapping: str) -> None:
    stop(m)
    focus_library(m)
    before = library_state(m)
    peaks = []
    with shift(m, DECKS[1]):
        for value in (0x7F, 0):  # the press, then the release
            m.send(MIXER, 0x7A, value)
            peak, end = 0.0, time.monotonic() + 0.8
            while time.monotonic() < end:
                peak = max(peak, m.get("[Library]", "MoveRight"))
                time.sleep(0.02)
            peaks.append(peak)
    check(
        "SHIFT+LOAD 2 presses the library's MoveRight, once",
        peaks == [1, 0] and m.get("[Library]", "MoveRight") == 0,
        peaks,
    )
    check(
        "SHIFT+LOAD 2 loads nothing and keeps the layout and focus",
        library_state(m) == before,
        (before, library_state(m)),
    )


def shift_browse_press(m: Mixxx, mapping: str) -> None:
    stop(m)
    focus_library(m)
    if mapping == "rekordbox":
        browse_press_rekordbox(m)
        return
    before = library_state(m)
    with shift(m):
        m.press(MIXER, 0x42, 0.8)
        after = library_state(m)
    check("SHIFT+BROWSE press changes nothing", after == before, (before, after))


def browse_press_rekordbox(m: Mixxx) -> None:
    """rekordbox: the press moves between the track list and the tree; from the tree it also
    opens the folder there, or with SHIFT closes it, which in Mixxx are the right and left keys.
    What the tree then shows cannot be read from here, only that the key was pressed."""
    if m.get("[Library]", "focused_widget") != 3:
        m.press(MIXER, 0x41, 0.8)
    before = library_state(m)

    def press(note: int) -> tuple[float, tuple[float, float]]:
        """The focus afterwards, and whether the right and the left key went down meanwhile."""
        keys = [0.0, 0.0]
        for value in (0x7F, 0):
            m.send(MIXER, note, value)
            end = time.monotonic() + 0.5
            while time.monotonic() < end:
                for i, key in enumerate(("MoveRight", "MoveLeft")):
                    keys[i] = max(keys[i], m.get("[Library]", key))
                time.sleep(0.02)
        return m.get("[Library]", "focused_widget"), (keys[0], keys[1])

    got = [press(0x41), press(0x41)]
    with shift(m):
        got += [press(0x42), press(0x42)]
    check(
        "BROWSE press goes from the track list to the tree, and opens no folder on the way",
        before[2] == 3 and got[0] == (2, (0, 0)),
        (before, got),
    )
    check(
        "BROWSE press in the tree opens the folder there (the right key) and goes to the track list",
        got[1] == (3, (1, 0)),
        got,
    )
    check(
        "SHIFT+BROWSE press goes from the track list to the tree, and closes no folder on the way",
        got[2] == (2, (0, 0)),
        got,
    )
    check(
        "SHIFT+BROWSE press in the tree closes the folder there (the left key) and goes to the track list",
        got[3] == (3, (0, 1)),
        got,
    )
    after = library_state(m)
    check(
        "the presses load nothing, keep the layout and release both keys",
        after == before
        and m.get("[Library]", "MoveRight") == m.get("[Library]", "MoveLeft") == 0,
        (before, after),
    )


def shift_load_1_rekordbox(m: Mixxx, mapping: str) -> None:
    """rekordbox's Related Tracks has no counterpart in Mixxx."""
    stop(m)
    focus_library(m)
    before = library_state(m)
    with shift(m):
        m.press(MIXER, 0x68, 0.8)
    check(
        "SHIFT+LOAD 1 does nothing in rekordbox-style",
        library_state(m) == before,
        (before, library_state(m)),
    )


def built_in_shift_load(m: Mixxx, mapping: str) -> None:
    stop(m)
    before = library_state(m)
    for note in (0x68, 0x7A):
        with shift(m):
            m.press(MIXER, note, 0.8)
        check(
            f"SHIFT+LOAD 96:{note:02X} does nothing in Mixxx's own mapping",
            library_state(m) == before,
            (before, library_state(m)),
        )


def load_1_twice(m: Mixxx, mapping: str) -> None:
    first, second = DECKS
    stop(m)
    bring_to_front()

    def tracks() -> tuple[float, float]:
        return first.get(m, "track_samples"), second.get(m, "track_samples")

    def double_press() -> None:
        m.press(MIXER, 0x46, 0.1)
        m.press(MIXER, 0x46, 2.0)

    if tracks()[0] == tracks()[1]:
        load_another(m, second)
    before = tracks()
    check("the decks hold different tracks to copy", before[0] != before[1], before)
    m.press(first.note, PLAY, 0.6)
    double_press()
    check(
        "LOAD 1 twice does nothing while deck 1 plays",
        tracks() == before and first.get(m, "play") == 1,
        (before, tracks()),
    )
    stop(m)
    double_press()
    check(
        "LOAD 1 twice quickly copies deck 2 onto deck 1",
        tracks() == (before[1], before[1]),
        (before, tracks()),
    )
    check("deck 1 gets its own track back", load_another(m, first), tracks())


SECTIONS = [
    ("extra_tempo_lsb", EVERY, tempo_fine),
    ("extra_mixer_lsb", EVERY, mixer_fine),
    ("extra_jog_platter", EVERY, jog_other_platter),
    ("extra_fx_on_ch2", EVERY, fx_on_ch2),
    ("extra_fx_level", EVERY, fx_level_alternates),
    ("extra_cue_call_steps", {"rekordbox"}, cue_call_steps),
    ("extra_cue_call_loop", {"built-in", "extended"}, cue_call_stored_loop),
    ("extra_sync_leader", {"rekordbox"}, sync_leader),
    ("extra_fader_start", {"rekordbox"}, fader_start),
    ("extra_mode_buttons", EVERY, mode_effects),
    ("extra_hot_cue_banks", {"extended"}, hot_cue_banks),
    ("extra_hot_cue_one_bank", {"rekordbox"}, hot_cue_one_bank),
    ("extra_beat_jump_sizes", EVERY, beat_jump_sizes),
    ("extra_shift_load_2", {"extended"}, shift_load_2),
    ("extra_shift_load_1", {"rekordbox"}, shift_load_1_rekordbox),
    ("extra_shift_browse", ELHANKO, shift_browse_press),
    ("extra_built_in_shift_load", {"built-in"}, built_in_shift_load),
    ("extra_load_1_twice", ELHANKO, load_1_twice),
]
