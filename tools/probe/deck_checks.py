"""Checks that belong to a deck. Each runs once per deck."""

import time

from mixxx import (
    DECKS,
    Deck,
    Mixxx,
    check,
    forward,
    held,
    note,
    position,
    seek_middle,
    shift,
    stop,
)

SHIFT_PLAY, SHIFT_CUE, SHIFT_SYNC, SYNC, SYNC_LONG = 0x0E, 0x48, 0x60, 0x58, 0x5C
LOOP_IN, LOOP_OUT, EXIT, CALL_LEFT, CALL_RIGHT = 0x10, 0x11, 0x4D, 0x51, 0x53
SHIFT_IN, SHIFT_OUT, SHIFT_EXIT, SHIFT_LEFT, SHIFT_RIGHT = 0x4C, 0x4E, 0x50, 0x3E, 0x3D
PHONES, SHIFT_PHONES, TOUCH, SHIFT_TOUCH = 0x54, 0x68, 0x36, 0x67


def hot_cue_mode(m: Mixxx, d: Deck) -> None:
    m.press(d.note, 0x20)
    m.press(d.note, 0x1B)


def transport(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    m.press(d.note, SHIFT_CUE)
    check(f"SHIFT+CUE goes to the start {name}", position(m, d) < 0.01, position(m, d))
    m.press(d.note, 0x0B, 1.0)
    before = position(m, d)
    time.sleep(1.0)
    check(f"PLAY plays {name}", d.get(m, "play") == 1 and position(m, d) > before)
    check(f"PLAY button lights {name}", m.led(d.note, 0x0B) > 0)
    check(
        f"level meter moves while playing {name}",
        m.led(d.cc, 0x02) > 0,
        m.led(d.cc, 0x02),
    )
    if mapping == "rekordbox":  # Play/Pause with SHIFT too, as in rekordbox
        with shift(m, d):
            m.press(d.note, SHIFT_PLAY, 0.6)
            paused = d.get(m, "play")
            m.press(d.note, SHIFT_PLAY, 0.6)
        check(
            f"SHIFT+PLAY pauses and plays like PLAY {name}",
            paused == 0 and d.get(m, "play") == 1 and d.get(m, "reverseroll") == 0,
            (paused, d.get(m, "play"), d.get(m, "reverseroll")),
        )
    else:
        with shift(m, d):
            with held(m, d.note, SHIFT_PLAY, 0.6):
                reversed_ = d.get(m, "reverseroll")
        check(
            f"SHIFT+PLAY plays backwards only while held {name}",
            reversed_ == 1 and d.get(m, "reverseroll") == 0,
            (reversed_, d.get(m, "reverseroll")),
        )
    m.press(d.note, 0x0B)
    check(f"PLAY again pauses {name}", d.get(m, "play") == 0)

    m.press(d.note, SHIFT_CUE)
    m.press(d.note, 0x0B, 1.5)
    m.press(d.note, 0x0C, 0.6)
    check(
        f"CUE stops and returns to the cue point {name}",
        d.get(m, "play") == 0 and position(m, d) < 0.01,
        position(m, d),
    )

    before = d.get(m, "pfl")
    m.press(d.note, PHONES)
    on, light = d.get(m, "pfl"), m.led(d.note, PHONES)
    m.press(d.note, PHONES)
    check(
        f"headphone CUE toggles {name}", on != before == d.get(m, "pfl"), (before, on)
    )
    check(f"headphone CUE lights when on {name}", (light > 0) == (on == 1), (on, light))

    if mapping == "built-in":
        before = d.get(m, "quantize")
        with shift(m, d):
            m.press(d.note, SHIFT_PHONES)
            on = d.get(m, "quantize")
            m.press(d.note, SHIFT_PHONES)
        check(
            f"SHIFT+headphone CUE toggles quantize {name}",
            on != before == d.get(m, "quantize"),
            (before, on),
        )
    elif mapping == "rekordbox":
        with shift(m, d):
            with held(m, d.note, SHIFT_PHONES):
                tapping = d.get(m, "bpm_tap")
        check(
            f"SHIFT+headphone CUE is tap tempo {name}",
            tapping == 1 and d.get(m, "bpm_tap") == 0,
            tapping,
        )
    else:
        for control, wait, label in (
            ("quantize", 0.1, "a tap toggles quantize"),
            ("keylock", 1.2, "holding toggles key lock"),
        ):
            seen = [d.get(m, control)]
            with shift(m, d):
                for _ in range(2):
                    with held(m, d.note, SHIFT_PHONES, wait):
                        pass
                    time.sleep(0.4)
                    seen.append(d.get(m, control))
            check(
                f"SHIFT+headphone CUE: {label} {name}",
                seen[1] != seen[0] == seen[2],
                seen,
            )


def tempo(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    m.sweep(d.cc, 0x00, 0.5, 0.5)
    base = d.get(m, "file_bpm")
    m.sweep(d.cc, 0x00, 0.5, 0.9)
    faster = d.get(m, "bpm")
    m.sweep(d.cc, 0x00, 0.9, 0.1)
    slower = d.get(m, "bpm")
    m.sweep(d.cc, 0x00, 0.1, 0.5)
    check(f"TEMPO pulled down is faster {name}", faster > base + 0.5, (base, faster))
    check(f"TEMPO pushed up is slower {name}", slower < base - 0.5, (base, slower))
    check(
        f"TEMPO centre is the original speed {name}",
        abs(d.get(m, "bpm") - base) < 0.3,
        d.get(m, "bpm"),
    )
    ranges = {
        "built-in": [0.06, 0.1, 0.16, 0.25],
        "rekordbox": [0.06, 0.1, 0.16, 1.0],
        "extended": [0.08, 0.16, 0.32, 0.64, 1.0],
    }[mapping]
    seen = []
    with shift(m, d):
        for _ in ranges:
            m.press(d.note, SHIFT_SYNC)
            seen.append(round(d.get(m, "rateRange"), 2))
    check(
        f"SHIFT+SYNC steps through tempo ranges {ranges} {name}",
        set(seen) == set(ranges),
        seen,
    )


def tempo_matched(m: Mixxx, d: Deck) -> bool:
    ratio = d.get(m, "bpm") / d.other.get(m, "bpm")
    return min(abs(ratio - r) for r in (0.5, 1, 2)) < 0.01


def sync(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    for deck in DECKS:  # widest range, so the other deck's speed can be reached
        for _ in range(4):
            if round(deck.get(m, "rateRange"), 2) >= (
                1.0 if mapping == "rekordbox" else 0.25
            ):
                break
            m.press(deck.note, SHIFT_SYNC)
        m.sweep(deck.cc, 0x00, 0.5, 0.5)
    for start, end in (
        (0.5, 0.0),
        (0.0, 1.0),
        (1.0, 0.65),
    ):  # so the fader is really in control
        m.sweep(d.cc, 0x00, start, end)
    if tempo_matched(m, d):  # this fader position happens to be the other deck's tempo
        m.sweep(d.cc, 0x00, 0.65, 0.58)
    apart = not tempo_matched(m, d)
    m.press(d.note, SYNC, 0.8)
    check(
        f"BEAT SYNC matches the other deck's tempo {name}",
        apart and tempo_matched(m, d),
        (d.get(m, "bpm"), d.other.get(m, "bpm")),
    )
    if mapping == "rekordbox":
        locked = d.get(m, "sync_enabled")
        m.press(d.note, SYNC)
        check(
            f"BEAT SYNC locks, and the next press releases {name}",
            locked == 1 and d.get(m, "sync_enabled") == 0,
            locked,
        )
    else:
        check(f"a short BEAT SYNC does not lock {name}", d.get(m, "sync_enabled") == 0)

    # Held for a second, the board and the app send only the long-press note.
    m.send(d.note, SYNC_LONG, 0x7F, 0.3)
    m.send(d.note, SYNC_LONG, 0, 0.5)
    check(f"holding BEAT SYNC locks sync {name}", d.get(m, "sync_enabled") == 1)
    m.press(d.note, SYNC, 0.5)
    check(f"pressing it again releases the lock {name}", d.get(m, "sync_enabled") == 0)
    for deck in DECKS:  # end to end, so Mixxx's soft takeover follows the fader again
        for start, end in ((0.5, 0.0), (0.0, 1.0), (1.0, 0.5)):
            m.sweep(deck.cc, 0x00, start, end)
    check(
        f"TEMPO fader takes over again after sync {name}",
        all(abs(deck.get(m, "bpm") - deck.get(m, "file_bpm")) < 0.3 for deck in DECKS),
    )


def mixer(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    eq = f"[EqualizerRack1_{d.group}_Effect1]"
    bands = {
        "HI": (0x07, "parameter3"),
        "MID": (0x0B, "parameter2"),
        "LOW": (0x0F, "parameter1"),
    }
    for cc, _ in bands.values():
        m.sweep(d.cc, cc, 0.5, 0.5)
    for label, (cc, parameter) in bands.items():
        before = {p: m.get(eq, p) for _, p in bands.values()}
        m.sweep(d.cc, cc, 0.5, 0.15)
        moved = [p for p, value in before.items() if abs(m.get(eq, p) - value) > 0.05]
        check(
            f"EQ {label} turns down only its band {name}",
            moved == [parameter] and m.get(eq, parameter) < 0.9,
            moved,
        )
        m.sweep(d.cc, cc, 0.15, 0.5)
    m.sweep(d.cc, 0x04, 0.5, 0.5)
    low = d.get(m, "pregain")
    m.sweep(d.cc, 0x04, 0.5, 0.7)
    check(
        f"TRIM raises the gain {name}",
        d.get(m, "pregain") > low,
        (low, d.get(m, "pregain")),
    )
    m.sweep(d.cc, 0x04, 0.7, 0.5)
    m.sweep(d.cc, 0x13, 0.0, 0.6)
    high = d.get(m, "volume")
    m.sweep(d.cc, 0x13, 0.6, 0.0)
    check(f"volume fader works {name}", high > 0.1 and d.get(m, "volume") < 0.01, high)
    filter_cc, rack = 0x16 + d.n, f"[QuickEffectRack1_{d.group}]"
    m.sweep(0xB6, filter_cc, 0.5, 0.8)
    turned = m.get(rack, "super1")
    m.sweep(0xB6, filter_cc, 0.8, 0.5)
    check(
        f"CFX knob moves the filter {name}",
        turned > 0.6 and abs(m.get(rack, "super1") - 0.5) < 0.05,
        turned,
    )


def jog(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)

    def turn(cc: int, value: int, times: int = 15) -> float:
        before = position(m, d)
        for _ in range(times):
            m.send(d.cc, cc, value, 0.02)
        time.sleep(0.6)
        return position(m, d) - before

    ahead, back = turn(0x21, 66), turn(0x21, 62)
    check(
        f"jog edge moves forward and back when stopped {name}",
        ahead > 0 > back,
        (ahead, back),
    )
    before = position(m, d)
    with held(m, d.note, TOUCH, 0.3):
        touching = d.get(m, "scratch2_enable")
        turn(0x22, 68)
    time.sleep(0.8)
    scratched = position(m, d) - before
    check(
        f"touching the platter scratches {name}",
        touching == 1 and scratched != 0,
        (touching, scratched),
    )
    with shift(m, d):
        search = turn(0x29, 66)
    check(f"SHIFT+jog searches faster {name}", search > ahead > 0, (ahead, search))
    with shift(m, d):
        with held(m, d.note, SHIFT_TOUCH, 0.1):
            shifted = turn(0x29, 66)
            scratching = d.get(m, "scratch2_enable")
    time.sleep(0.6)
    if mapping == "built-in":
        check(f"SHIFT+platter touch scratches {name}", scratching == 1, scratching)
    else:
        check(
            f"SHIFT+platter search is faster still {name}",
            shifted > search * 1.5,
            (search, shifted),
        )


def loop_length(m: Mixxx, d: Deck) -> float:
    return d.get(m, "loop_end_position") - d.get(m, "loop_start_position")


def loops(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    m.press(d.note, 0x0B, 0.5)
    m.press(d.note, LOOP_IN, 2.0)
    m.press(d.note, LOOP_OUT, 0.6)
    full = loop_length(m, d)
    check(
        f"LOOP IN then OUT makes a loop {name}",
        d.get(m, "loop_enabled") == 1 and full > 0,
        full,
    )
    m.press(d.note, CALL_LEFT, 0.6)
    check(
        f"CALL left halves the loop {name}",
        abs(loop_length(m, d) - full / 2) < full * 0.05,
        (full, loop_length(m, d)),
    )
    m.press(d.note, CALL_RIGHT, 0.6)
    check(
        f"CALL right doubles the loop {name}",
        abs(loop_length(m, d) - full) < full * 0.05,
        (full, loop_length(m, d)),
    )
    m.press(d.note, EXIT, 0.6)
    check(f"4 BEAT/EXIT leaves the loop {name}", d.get(m, "loop_enabled") == 0)
    m.press(d.note, EXIT, 0.6)
    if mapping == "built-in":
        check(
            f"4 BEAT/EXIT again returns to the loop {name}",
            d.get(m, "loop_enabled") == 1,
        )
    else:
        check(
            f"4 BEAT/EXIT with no loop makes a 4 beat loop {name}",
            d.get(m, "loop_enabled") == 1 and d.get(m, "beatloop_size") == 4,
            d.get(m, "beatloop_size"),
        )

    stop(m)
    if not d.get(m, "loop_enabled"):
        m.press(d.note, EXIT, 0.6)
    # rekordbox adjusts with the plain button during a loop; with SHIFT it does nothing.
    plain = mapping == "rekordbox"

    def adjust(button: int, shifted: bool) -> None:
        if shifted:
            with shift(m, d):
                m.press(d.note, button)
        else:
            m.press(d.note, button)

    def ends() -> tuple[float, float]:
        return d.get(m, "loop_start_position"), d.get(m, "loop_end_position")

    for label, button, shifted_button, end, ticks in (
        ("IN", LOOP_IN, SHIFT_IN, 0, 62),
        ("OUT", LOOP_OUT, SHIFT_OUT, 1, 66),
    ):
        if plain:
            before = ends()
            adjust(shifted_button, True)
            for _ in range(8):
                m.send(d.cc, 0x21, ticks, 0.03)
            time.sleep(0.5)
            check(
                f"SHIFT+LOOP {label} in a loop does nothing: the jog moves neither end {name}",
                ends() == before and d.get(m, "loop_enabled") == 1,
                (before, ends()),
            )
        before = ends()
        adjust(button if plain else shifted_button, not plain)
        for _ in range(8):
            m.send(d.cc, 0x21, ticks, 0.03)
        time.sleep(0.5)
        now = ends()
        check(
            f"{'' if plain else 'SHIFT+'}LOOP {label} in a loop lets the jog move that end only {name}",
            now[end] != before[end]
            and now[1 - end] == before[1 - end]
            and d.get(m, "loop_enabled") == 1,
            (before, now),
        )
        adjust(button if plain else shifted_button, not plain)
        if plain:
            for _ in range(8):
                m.send(d.cc, 0x21, ticks, 0.03)
            time.sleep(0.5)
            check(
                f"LOOP {label} pressed again gives the jog back {name}",
                ends() == now and d.get(m, "loop_enabled") == 1,
                (now, ends()),
            )

    before = (d.get(m, "loop_enabled"), d.get(m, "play"))
    if mapping == "built-in":
        m.press(d.note, 0x0B, 0.4)
        with shift(m, d):
            m.press(d.note, SHIFT_EXIT, 0.6)
        check(
            f"SHIFT+EXIT restarts the loop, stopped {name}",
            d.get(m, "loop_enabled") == 1 and d.get(m, "play") == 0,
            (d.get(m, "loop_enabled"), d.get(m, "play")),
        )
    else:
        if mapping == "rekordbox":
            with shift(m, d):
                m.press(d.note, SHIFT_EXIT, 0.6)
        if (
            mapping == "extended"
        ):  # turns vinyl mode off and on again; it matters only while playing
            m.press(d.note, 0x0B, 0.5)
            seen = []
            for toggle in (False, True, True):
                if toggle:
                    with shift(m, d):
                        m.press(d.note, SHIFT_EXIT, 0.6)
                with held(m, d.note, TOUCH, 0.3):
                    seen.append(d.get(m, "scratch2_enable"))
                time.sleep(0.4)
            m.press(d.note, 0x0B)
            check(
                f"vinyl mode starts off; SHIFT+EXIT switches it on and off {name}",
                seen == [0, 1, 0],
                seen,
            )
        else:
            now = (d.get(m, "loop_enabled"), d.get(m, "play"))
            check(f"SHIFT+EXIT does nothing {name}", now == before, (before, now))
    if d.get(m, "loop_enabled"):
        m.press(d.note, EXIT, 0.6)

    # rekordbox-style saves and deletes with these: checks_extra.py, cue_call_steps.
    for label, button, sign in (
        ("back", SHIFT_LEFT, -1),
        ("forward", SHIFT_RIGHT, 1),
    ):
        if mapping == "rekordbox":
            break
        seek_middle(m, d)
        before = position(m, d)
        with shift(m, d):
            m.press(d.note, button, 0.6)
        jumped = (position(m, d) - before) * sign
        seconds = 32 * 60 / d.get(m, "file_bpm")
        check(
            f"SHIFT+CALL jumps 32 beats {label} {name}",
            jumped > 0,
            (round(jumped, 4), seconds),
        )

    m.press(d.note, 0x6D)  # beat loop mode
    seek_middle(m, d)
    m.press(d.note, 0x6D)
    m.press(d.note, 0x0B, 0.5)
    for pad, beats in enumerate([0.25, 0.5, 1, 2, 4, 8, 16, 32]):
        m.press(d.pad, 0x60 + pad, 0.4)
        check(
            f"BEAT LOOP pad {pad + 1} loops {beats} beats {name}",
            d.get(m, "loop_enabled") == 1 and d.get(m, "beatloop_size") == beats,
            (d.get(m, "loop_enabled"), d.get(m, "beatloop_size")),
        )
        m.press(d.pad, 0x60 + pad, 0.4)
        if d.get(m, "loop_enabled"):
            m.press(d.note, EXIT)
    stop(m)


def jump_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    m.press(d.note, 0x20)
    moves = []
    for pad in range(8):
        before = position(m, d)
        m.press(d.pad, 0x20 + pad, 0.5)
        moves.append(position(m, d) - before)
    check(
        f"BEAT JUMP pads go back/forward in growing steps {name}",
        all((move < 0) == (i % 2 == 0) and move != 0 for i, move in enumerate(moves))
        and abs(moves[0]) < abs(moves[2]) < abs(moves[4]) < abs(moves[6]),
        [round(move, 4) for move in moves],
    )
    if mapping == "built-in":
        with shift(m, d):
            m.press(d.shift_pad, 0x27, 0.5)
            bigger = d.get(m, "beatjump_size")
            m.press(d.shift_pad, 0x26, 0.5)
            smaller = d.get(m, "beatjump_size")
        check(
            f"SHIFT+pads 8 and 7 scale the jump sizes {name}",
            bigger == 16 and smaller == 1,
            (bigger, smaller),
        )


def free_pads(m: Mixxx, d: Deck) -> list[int]:
    return [i for i in range(8) if d.get(m, f"hotcue_{i + 1}_position") < 0]


def hot_cues(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    free = free_pads(m, d)
    if not free:
        note(f"hot cues {name}", "all eight pads already hold a cue; not tested")
        return
    for pad in free:
        control = f"hotcue_{pad + 1}_position"
        here = position(m, d)
        m.press(d.pad, pad)
        stored, light = d.get(m, control), m.led(d.pad, pad)
        check(
            f"HOT CUE pad {pad + 1} stores a cue and lights {name}",
            stored >= 0 and light > 0,
            (stored, light),
        )
        if pad == free[-1]:
            hot_cue_mode(m, d)
            forward(m, d, 0.08)
            hot_cue_mode(m, d)
            m.press(d.pad, pad, 0.6)
            check(
                f"the same pad jumps back to it {name}",
                abs(position(m, d) - here) < 0.02,
                (here, position(m, d)),
            )
            stop(m)  # rekordbox-style plays on from a hot cue
        with shift(m, d):
            m.press(d.shift_pad, pad, 0.6)
        check(
            f"SHIFT+pad {pad + 1} deletes it {name}",
            d.get(m, control) < 0,
            d.get(m, control),
        )
    stop(m)


def key_shift(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n})"
    semitones = (
        [4, 5, 6, 7, 0, 1, 2, 3]
        if mapping == "rekordbox"
        else [0, 1, 2, 3, -3, -2, -1, 0]
    )
    if mapping == "extended":
        semitones = [4, 5, 6, 7, 0, 1, 2, 3]
    m.press(d.note, 0x6F)
    got = []
    for pad in range(8):
        m.press(d.pad, 0x70 + pad, 0.4)
        got.append(round(d.get(m, "pitch")))
    check(f"KEY SHIFT pads set {semitones} {name}", got == semitones, got)
    m.press(d.pad, 0x70 + semitones.index(0), 0.4)
    steps = [1, 2, 3, 4, -4, -3, -2, -1]
    totals, got = [], []
    with shift(m, d):
        for pad, step in enumerate(steps):
            m.press(d.shift_pad, 0x70 + pad, 0.4)
            totals.append((totals[-1] if totals else 0) + step)
            got.append(round(d.get(m, "pitch_adjust")))
    if mapping == "built-in":
        check(
            f"SHIFT+KEY SHIFT pads raise and lower by steps {name}",
            got == totals,
            (got, totals),
        )
    else:
        # In rekordbox-style pads 7 and 8 move what the pads are set to, not the deck's key:
        # one up and one down again here. checks_rekordbox_pads.py has the rest.
        check(f"SHIFT+KEY SHIFT pads leave the key alone {name}", got == [0] * 8, got)
    m.press(d.pad, 0x70 + semitones.index(0), 0.4)
    check(
        f"KEY SHIFT ends at no shift {name}",
        round(d.get(m, "pitch_adjust")) == 0,
        d.get(m, "pitch_adjust"),
    )
    m.press(d.note, 0x1B)


def keyboard(m: Mixxx, d: Deck, mapping: str) -> None:
    """rekordbox's KEYBOARD mode: one hot cue played at different pitches."""
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    free = free_pads(m, d)
    if not free:
        note(f"keyboard mode {name}", "no free hot cue pad; not tested")
        return
    cue = free[0]
    here = position(m, d)
    m.press(d.pad, cue)
    m.press(d.note, 0x69)
    m.press(d.pad, 0x40 + cue)  # the first press chooses that cue for the keyboard
    semitones = [4, 5, 6, 7, 0, 1, 2, 3]
    got, landed = [], []
    for pad in [0, 1, 2, 3, 5, 6, 7, 4]:
        with held(m, d.pad, 0x40 + pad, 0.3):
            got.append(round(d.get(m, "pitch_adjust")))
        landed.append(abs(position(m, d) - here) < 0.05)
    expected = [semitones[pad] for pad in [0, 1, 2, 3, 5, 6, 7, 4]]
    check(
        f"KEYBOARD pads play the hot cue at {semitones} semitones {name}",
        got == expected and all(landed),
        (got, landed),
    )
    stop(m)
    hot_cue_mode(m, d)
    with shift(m, d):
        m.press(d.shift_pad, cue, 0.6)


def mode_buttons(m: Mixxx, d: Deck, mapping: str) -> None:
    dark = []
    for button in (0x1E, 0x20, 0x22, 0x69, 0x6B, 0x6D, 0x6F, 0x1B):
        m.press(d.note, button, 0.3)
        if not m.led(d.note, button):
            dark.append(f"{button:#04x}")
    check(f"every pad mode button is accepted and lights (deck {d.n})", not dark, dark)


DECK_CHECKS = (
    mode_buttons,
    transport,
    tempo,
    sync,
    mixer,
    jog,
    loops,
    jump_pads,
    hot_cues,
    key_shift,
)
