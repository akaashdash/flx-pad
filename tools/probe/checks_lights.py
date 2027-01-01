"""The lights: each follows the state in Mixxx that it shows, on both decks.

Covers the XML <outputs> and what the scripts send themselves. The sampler pads' lights are in
checks_sampler.py. Two kinds of light cannot be reached here, because no mapping can unload a
deck or a stem-less track has no stems: the deck's "track loaded" lights (98/9A 26-27) and the
stem mute pads switching on.

Mixxx sends an <output> light only when its value changes, so every "off" here is asserted
after the same light was seen on.
"""

import time

import board_checks as board
from checks_extra import no_cues
from deck_checks import hot_cue_mode
from mixxx import (
    DECKS,
    Deck,
    Mixxx,
    check,
    held,
    seek_middle,
    shift,
    stop,
)

ALL = {"built-in", "rekordbox", "extended"}
ELHANKO = {"rekordbox", "extended"}  # mappings built on ElHanko's Basic script
ON = 0x7F

PLAY, CUE, CUE_SHIFTED, SYNC, SYNC_LONG, PHONES = 0x0B, 0x0C, 0x48, 0x58, 0x5C, 0x54
LOOP_IN, LOOP_OUT, SHIFT_IN, SHIFT_OUT = 0x10, 0x11, 0x4C, 0x4E
EXIT, SHIFT_EXIT = 0x4D, 0x50
IN_LIGHTS, OUT_LIGHTS, EXIT_LIGHTS = (
    (LOOP_IN, SHIFT_IN),
    (LOOP_OUT, SHIFT_OUT),
    (EXIT, SHIFT_EXIT),
)

HOT_CUE, KEYBOARD, PAD_FX1, PAD_FX2 = 0x1B, 0x69, 0x1E, 0x6B
BEAT_JUMP, BEAT_LOOP, SAMPLER, KEY_SHIFT = 0x20, 0x6D, 0x22, 0x6F
MODES = (
    KEYBOARD,
    PAD_FX1,
    PAD_FX2,
    BEAT_JUMP,
    BEAT_LOOP,
    SAMPLER,
    KEY_SHIFT,
    HOT_CUE,
)

FX, FX_CC, MIXER = 0x94, 0xB4, 0x96
UNIT1 = "[EffectRack1_EffectUnit1]"
BEATS = ["0.25", "0.5", "1", "2", "4", "8", "16", "32"]


def sample(m: Mixxx, addresses, seconds: float = 1.4) -> dict:
    """Every value each light shows over a while, which covers a full blink."""
    seen = {address: set() for address in addresses}
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for address, values in seen.items():
            values.add(m.led(*address))
        time.sleep(0.04)
    return seen


def all_are(seen: dict, addresses, values: set) -> bool:
    return all(seen[address] == values for address in addresses)


def on_deck(d: Deck, notes) -> list[tuple[int, int]]:
    return [(d.note, n) for n in notes]


def wait_for(condition, seconds: float = 4.0) -> bool:
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def row(m: Mixxx, status: int, base: int, count: int = 8) -> list[int]:
    return [m.led(status, base + i) for i in range(count)]


def shifted_press(m: Mixxx, d: Deck, status: int, note: int, wait: float = 0.4):
    with shift(m, d):
        m.press(status, note, wait)


def loop_off(m: Mixxx, d: Deck) -> None:
    if d.get(m, "loop_enabled"):
        m.press(d.note, EXIT, 0.6)


def clear_pads(m: Mixxx, d: Deck, first: int = 1) -> None:
    """Deletes the hot cues of the bank that is showing; `first` is its first cue number."""
    for pad in range(8):
        if d.get(m, f"hotcue_{first + pad}_position") >= 0:
            shifted_press(m, d, d.shift_pad, pad, 0.6)


def transport(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    built_in = mapping == "built-in"
    play_shift = 0x47 if built_in else 0x0E
    cue_shift = 0x47 if built_in else CUE_SHIFTED
    notes = [PLAY, CUE, play_shift, cue_shift, CUE_SHIFTED, 0x47]
    lights = on_deck(d, notes)
    play, cue = (d.note, PLAY), (d.note, CUE)
    other = on_deck(d.other, [PLAY, CUE])
    stop(m)
    loop_off(m, d)
    m.press(d.note, CUE_SHIFTED, 0.6)
    before_other = sample(m, other)  # a full blink, so its phase does not matter

    m.press(d.note, PLAY, 1.0)
    seen = sample(m, lights)
    check(
        f"PLAY light is steadily on while playing {name}",
        d.get(m, "play") == 1 and seen[play] == {ON},
        seen[play],
    )
    check(f"CUE light is off while playing {name}", seen[cue] == {0}, seen[cue])
    after_other = sample(m, other)
    check(
        f"the other deck's PLAY and CUE lights do not change {name}",
        after_other == before_other,
        (before_other, after_other),
    )
    if built_in:
        check(
            f"built-in 0x47 (one note for two outputs) shows PLAY or CUE {name}",
            seen[(d.note, 0x47)] in (seen[play], seen[cue]),
            seen[(d.note, 0x47)],
        )
        check(
            f"built-in never drives the SHIFT+CUE light 0x48 {name}",
            seen[(d.note, CUE_SHIFTED)] == {0},
            seen[(d.note, CUE_SHIFTED)],
        )
    else:
        check(
            f"the SHIFT+PLAY light follows PLAY {name}",
            seen[(d.note, play_shift)] == {ON},
            seen[(d.note, play_shift)],
        )
        check(
            f"the SHIFT+CUE light follows CUE, off {name}",
            seen[(d.note, cue_shift)] == {0},
            seen[(d.note, cue_shift)],
        )

    m.press(d.note, PLAY, 0.6)
    seen = sample(m, lights)
    check(
        f"PLAY light stops being steady when paused {name}",
        d.get(m, "play") == 0 and 0 in seen[play],
        seen[play],
    )

    m.press(d.note, PLAY, 0.6)
    m.press(d.note, CUE, 0.8)
    seen = sample(m, lights)
    check(
        f"CUE light is steadily on, stopped at the cue point {name}",
        d.get(m, "play") == 0 and seen[cue] == {ON},
        (d.get(m, "play"), seen[cue]),
    )
    check(f"PLAY light is not steady at the cue {name}", 0 in seen[play], seen[play])
    if not built_in:
        check(
            f"the SHIFT+CUE and SHIFT+PLAY lights mirror the plain ones at the cue {name}",
            seen[(d.note, cue_shift)] == {ON} and 0 in seen[(d.note, play_shift)],
            seen,
        )

    m.press(d.note, PLAY, 0.8)
    seen = sample(m, lights, 0.6)
    check(
        f"CUE light goes off again on PLAY {name}",
        seen[cue] == {0} and seen[play] == {ON},
        (seen[play], seen[cue]),
    )
    m.press(d.note, CUE, 0.6)
    stop(m)


def sync_and_phones(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    other_pfl = m.led(d.other.note, PHONES)
    states = [d.get(m, "pfl")]
    for _ in range(2):
        m.press(d.note, PHONES, 0.5)
        states.append(d.get(m, "pfl"))
        check(
            f"headphone CUE light follows pfl={states[-1]:.0f} {name}",
            m.led(d.note, PHONES) == (ON if states[-1] else 0),
            m.led(d.note, PHONES),
        )
    check(
        f"headphone CUE light was seen both ways, this deck only {name}",
        states[1] != states[0] == states[2]
        and m.led(d.other.note, PHONES) == other_pfl,
        states,
    )

    def sync_light(label: str, wanted: int) -> None:
        check(
            f"BEAT SYNC light {label} {name}",
            d.get(m, "sync_enabled") == wanted
            and m.led(d.note, SYNC) == (ON if wanted else 0),
            (d.get(m, "sync_enabled"), m.led(d.note, SYNC)),
        )
        check(
            f"the other deck's BEAT SYNC light follows its own sync, {label} {name}",
            m.led(d.other.note, SYNC) == (ON if d.other.get(m, "sync_enabled") else 0),
            (d.other.get(m, "sync_enabled"), m.led(d.other.note, SYNC)),
        )

    m.send(d.note, SYNC_LONG, 0x7F, 0.3)  # held: only the long-press note is sent
    m.send(d.note, SYNC_LONG, 0, 0.5)
    sync_light("turns on when sync locks", 1)
    m.press(d.note, SYNC, 0.6)
    sync_light("turns off when sync is released", 0)
    for deck in DECKS:  # end to end, so soft takeover follows the fader again
        for start, end in ((0.5, 0.0), (0.0, 1.0), (1.0, 0.5)):
            m.sweep(deck.cc, 0x00, start, end)


def vu_meters(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        name = f"(deck {d.n}, {mapping})"
        meter, other = (d.cc, 0x02), (d.other.cc, 0x02)
        stop(m)
        loop_off(m, d)
        seek_middle(m, d)
        m.press(d.note, PLAY, 0.6)
        seen = sample(m, [meter, other], 2.5)
        check(
            f"level meter lights while the deck plays, faders down {name}",
            max(seen[meter]) > 0,
            sorted(seen[meter]),
        )
        check(
            f"level meter of the stopped deck stays dark {name}",
            seen[other] == {0},
            sorted(seen[other]),
        )
        m.press(d.note, PLAY, 0.3)
        dark = wait_for(lambda m=m, meter=meter: m.led(*meter) == 0, 5.0)
        check(f"level meter goes dark after the deck stops {name}", dark, m.led(*meter))
        hot_cue_mode(m, d)


def loop_buttons(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    built_in = mapping == "built-in"
    ins, outs, exits = (on_deck(d, n) for n in (IN_LIGHTS, OUT_LIGHTS, EXIT_LIGHTS))
    lights = ins + outs + exits
    other = on_deck(d.other, IN_LIGHTS + OUT_LIGHTS + EXIT_LIGHTS)
    both, dark = {0, ON}, {0}
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    # A loop remembered from an earlier check, or with the track, may end ahead of the playhead,
    # and LOOP IN would then switch it on.
    m.send(0x9D, 0, 20 + d.n, 0.3)
    check(
        f"no loop is remembered before LOOP IN {name}",
        d.get(m, "loop_end_position") < 0 and d.get(m, "loop_enabled") == 0,
        (d.get(m, "loop_start_position"), d.get(m, "loop_end_position")),
    )
    m.press(d.note, PLAY, 0.6)
    other_before = sample(m, other, 0.3)

    before = sample(m, lights, 0.3)
    m.press(d.note, LOOP_IN, 0.6)
    seen = sample(m, lights)
    if built_in:
        check(
            f"LOOP IN alone changes no loop light {name}",
            seen == before,
            (before, seen),
        )
    else:
        check(
            f"LOOP IN blinks while waiting for LOOP OUT {name}",
            all_are(seen, ins, both),
            seen,
        )
        check(
            f"LOOP OUT and EXIT are dark while waiting for LOOP OUT {name}",
            all_are(seen, outs + exits, dark),
            seen,
        )
    m.press(d.note, LOOP_OUT, 0.8)

    def looping(label: str) -> None:
        seen = sample(m, lights)
        check(
            f"{label}: LOOP IN and OUT blink, plain and shifted {name}",
            d.get(m, "loop_enabled") == 1 and all_are(seen, ins + outs, both),
            (d.get(m, "loop_enabled"), seen),
        )
        check(
            f"{label}: 4 BEAT/EXIT is steadily lit, plain and shifted {name}",
            all_are(seen, exits, {ON}),
            seen,
        )

    looping("in a loop")
    # rekordbox adjusts a running loop with the plain buttons, and SHIFT + IN or OUT do nothing.
    plain = mapping == "rekordbox"
    if mapping == "extended":
        m.press(d.note, LOOP_OUT, 0.8)  # moves the end of the running loop
        looping("LOOP OUT again in the loop")
    if plain:
        shifted_press(m, d, d.note, SHIFT_IN, 0.7)
        shifted_press(m, d, d.note, SHIFT_OUT, 0.7)
        looping("after SHIFT+LOOP IN and OUT, which do nothing")

    def adjust(button: int, wait: float) -> None:
        if plain:
            m.press(d.note, button, wait)
        else:
            shifted_press(m, d, d.note, button, wait)

    for label, button, blink, off in (
        ("IN", LOOP_IN if plain else SHIFT_IN, ins, outs),
        ("OUT", LOOP_OUT if plain else SHIFT_OUT, outs, ins),
    ):
        adjust(button, 0.7)
        seen = sample(m, lights)
        check(
            f"adjusting loop {label}: its lights blink, the other end's are dark {name}",
            all_are(seen, blink, both) and all_are(seen, off, dark),
            seen,
        )
        check(
            f"adjusting loop {label}: 4 BEAT/EXIT stays lit {name}",
            all_are(seen, exits, {ON}),
            seen,
        )
        adjust(button, 0.7)
        looping(f"after leaving loop {label} adjust")

    adjust(LOOP_IN if plain else SHIFT_IN, 0.3)
    time.sleep(5.5)
    seen = sample(m, lights)
    if built_in:
        check(
            f"loop adjust does not time out in Mixxx's mapping {name}",
            all_are(seen, outs, dark),
            seen,
        )
        shifted_press(m, d, d.note, SHIFT_IN, 0.7)
    else:
        check(
            f"loop adjust times out after 5 s and both ends blink again {name}",
            all_are(seen, ins + outs, both),
            seen,
        )

    def left(label: str) -> None:
        seen = sample(m, lights)
        check(
            f"{label}: LOOP IN and OUT are steadily lit {name}",
            d.get(m, "loop_enabled") == 0 and all_are(seen, ins + outs, {ON}),
            (d.get(m, "loop_enabled"), seen),
        )
        check(
            f"{label}: 4 BEAT/EXIT is dark {name}",
            all_are(seen, exits, dark),
            seen,
        )

    m.press(d.note, EXIT, 0.8)
    left("loop left")
    m.press(d.note, EXIT, 0.8)  # reloop (built-in), or a new 4 beat loop
    looping("4 BEAT/EXIT again")
    m.press(d.note, EXIT, 0.8)
    left("loop left again")
    check(
        f"the other deck's loop lights do not change {name}",
        sample(m, other, 0.3) == other_before,
        other_before,
    )
    stop(m)
    hot_cue_mode(m, d)


def beat_loop_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    m.press(d.note, BEAT_LOOP, 0.5)
    for i, beats in enumerate(BEATS):
        label = f"BEAT LOOP pad {i + 1} ({beats} beats) {name}"
        control = f"beatloop_{beats}_enabled"
        m.press(d.pad, 0x60 + i, 0.6)
        shifted = row(m, d.shift_pad, 0x60)
        check(
            f"{label}: lit on both layers while its loop runs",
            d.get(m, control) == 1
            and m.led(d.pad, 0x60 + i) == ON
            and shifted[i] == ON,
            (d.get(m, control), m.led(d.pad, 0x60 + i), shifted),
        )
        check(
            f"{label}: no other pad lights on the SHIFT layer",
            shifted == [ON if j == i else 0 for j in range(8)],
            shifted,
        )
        check(
            f"{label}: the other deck's pad stays dark",
            m.led(d.other.pad, 0x60 + i) == 0
            and m.led(d.other.shift_pad, 0x60 + i) == 0,
        )
        m.press(d.pad, 0x60 + i, 0.6)
        # In rekordbox-style and Extended this also darkens the mode's own static light.
        check(
            f"{label}: dark on both layers once the loop is off",
            d.get(m, control) == 0
            and m.led(d.pad, 0x60 + i) == 0
            and m.led(d.shift_pad, 0x60 + i) == 0,
            (d.get(m, control), m.led(d.pad, 0x60 + i), m.led(d.shift_pad, 0x60 + i)),
        )
        loop_off(m, d)
    hot_cue_mode(m, d)


def hot_cue_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    if not no_cues(m, d, range(1, 17)):
        return
    other = (row(m, d.other.pad, 0), row(m, d.other.shift_pad, 0))
    for i in range(8):
        control = f"hotcue_{i + 1}_position"
        only = [ON if j == i else 0 for j in range(8)]
        m.press(d.pad, i, 0.6)
        lit = (row(m, d.pad, 0), row(m, d.shift_pad, 0))
        check(
            f"HOT CUE pad {i + 1} lights on both layers, alone, when set {name}",
            d.get(m, control) >= 0 and lit == (only, only),
            lit,
        )
        shifted_press(m, d, d.shift_pad, i, 0.6)
        lit = (row(m, d.pad, 0), row(m, d.shift_pad, 0))
        check(
            f"HOT CUE pad {i + 1} goes dark when its cue is deleted {name}",
            d.get(m, control) < 0 and lit == ([0] * 8, [0] * 8),
            lit,
        )
    check(
        f"the other deck's hot cue pads do not change {name}",
        (row(m, d.other.pad, 0), row(m, d.other.shift_pad, 0)) == other,
    )

    # A hot cue saved from a loop.
    m.press(d.note, BEAT_LOOP, 0.5)
    m.press(d.pad, 0x64, 0.6)
    m.press(d.note, HOT_CUE, 0.6)
    m.press(d.pad, 0, 0.8)
    pad = [(d.pad, 0), (d.shift_pad, 0)]
    seen = sample(m, pad, 1.6)
    # Mixxx's mapping lights a pad only up to hotcue status 1, and a running loop has status 2.
    wanted = {0} if mapping == "built-in" else {0, ON}
    what = "is dark while it runs" if mapping == "built-in" else "blinks"
    check(
        f"a hot cue holding a saved loop {what} on both layers {name}",
        d.get(m, "hotcue_1_type") == 4
        and d.get(m, "hotcue_1_status") == 2
        and d.get(m, "loop_enabled") == 1
        and all_are(seen, pad, wanted),
        (d.get(m, "hotcue_1_type"), d.get(m, "hotcue_1_status"), seen),
    )
    m.press(d.note, EXIT, 0.6)
    if mapping == "built-in":
        seen = sample(m, pad)
        check(
            f"a saved loop's pad is lit on both layers once the loop is left {name}",
            d.get(m, "loop_enabled") == 0 and all_are(seen, pad, {ON}),
            seen,
        )
    shifted_press(m, d, d.shift_pad, 0, 0.8)
    seen = sample(m, pad)
    check(
        f"deleting the saved loop leaves the pad dark {name}",
        all_are(seen, pad, {0}),
        seen,
    )
    loop_off(m, d)


def hot_cue_banks(m: Mixxx, d: Deck, mapping: str) -> None:
    """Pressing HOT CUE again changes bank: a flash shows which, then that bank's cues."""
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    if not no_cues(m, d, range(1, 17)):
        return
    pads = [(d.pad, i) for i in range(8)] + [(d.shift_pad, i) for i in range(8)]

    def lit() -> list[int]:
        rows = (row(m, d.pad, 0), row(m, d.shift_pad, 0))
        return (
            [i for i in range(8) if rows[0][i]] if rows[0] == rows[1] else [-1, *rows]
        )

    def next_bank(number: int) -> None:
        m.send(d.note, HOT_CUE, 0x7F, 0.06)  # the flash lasts 0.22 s
        seen = sample(m, pads, 0.1)
        m.send(d.note, HOT_CUE, 0, 0.6)
        count = 8 if number == 1 else number
        flashed = [i for i in range(8) if ON in seen[(d.pad, i)]]
        check(
            f"changing to cue bank {number} flashes {count} pads {name}",
            flashed == list(range(count))
            and all(ON in seen[(d.shift_pad, i)] for i in range(count)),
            seen,
        )

    m.press(d.pad, 0, 0.6)
    check(f"bank 1 cue lights pad 1 {name}", lit() == [0], lit())
    next_bank(2)
    check(f"bank 2 does not show bank 1's cue {name}", lit() == [], lit())
    m.press(d.pad, 3, 0.6)
    check(f"a bank 2 cue lights its pad {name}", lit() == [3], lit())
    for number in (3, 4):
        next_bank(number)
        check(f"empty bank {number} is dark {name}", lit() == [], lit())
    next_bank(1)
    check(f"bank 1 shows its own cue again {name}", lit() == [0], lit())
    shifted_press(m, d, d.shift_pad, 0, 0.6)
    next_bank(2)
    check(f"bank 2 shows its own cue again {name}", lit() == [3], lit())
    shifted_press(m, d, d.shift_pad, 3, 0.6)
    check(f"deleting it leaves bank 2 dark {name}", lit() == [], lit())
    for number in (3, 4, 1):
        next_bank(number)
    check(f"all banks are left empty {name}", lit() == [], lit())


def mode_buttons(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    built_in = mapping == "built-in"
    stop(m)
    loop_off(m, d)
    hot_cue_mode(m, d)

    def modes(deck: Deck) -> dict[int, int]:
        return {n: m.led(deck.note, n) for n in MODES}

    other = modes(d.other)
    for mode in MODES:
        before = modes(d)
        m.press(d.note, mode, 0.5)
        after = modes(d)
        if built_in:
            # The FLX4 switches the others off itself; the mapping only ever lights one.
            check(
                f"mode button {mode:#04x} lights and no other changes {name}",
                after == {**before, mode: ON},
                (before, after),
            )
        else:
            check(
                f"mode button {mode:#04x} is the only one lit {name}",
                after == {n: ON if n == mode else 0 for n in MODES},
                after,
            )
    check(
        f"the other deck's mode lights do not change {name}",
        modes(d.other) == other,
        (other, modes(d.other)),
    )

    for mode, base, label in (
        (BEAT_JUMP, 0x20, "BEAT JUMP"),
        (BEAT_LOOP, 0x60, "BEAT LOOP"),
    ):
        # Pads 7 and 8 shifted of BEAT JUMP are XML outputs showing "track loaded".
        count = 6 if mode == BEAT_JUMP else 8
        other = row(m, d.other.pad, base)
        shifted = row(m, d.shift_pad, base, count)
        m.press(d.note, mode, 0.6)
        lit = row(m, d.pad, base)
        wanted = [0 if built_in else ON] * 8
        what = "no pad is lit" if built_in else "all eight pads are lit"
        check(f"in {label} mode {what} {name}", lit == wanted, lit)
        check(
            f"{label} mode leaves the SHIFT layer and the other deck alone {name}",
            row(m, d.shift_pad, base, count) == shifted
            and row(m, d.other.pad, base) == other,
        )
        m.press(d.note, HOT_CUE, 0.6)
        check(
            f"leaving {label} mode leaves its pads dark {name}",
            row(m, d.pad, base) == [0] * 8,
            row(m, d.pad, base),
        )
    hot_cue_mode(m, d)


# What Mixxx's own mapping lights on the eight KEY SHIFT pads; bit 7 is pad 1.
BUILT_IN_PITCH = {
    0: 0b10000001,
    1: 0b01000000,
    2: 0b00100000,
    3: 0b00010000,
    4: 0b10010000,
    5: 0b01010000,
    6: 0b00110000,
    7: 0b10110000,
    8: 0b01110000,
    9: 0b11110000,
    -1: 0b00000010,
    -2: 0b00000100,
    -3: 0b00001000,
    -4: 0b00001001,
    -5: 0b00001010,
    -6: 0b00001100,
    -7: 0b00001101,
    -8: 0b00001110,
    -9: 0b00001111,
}


def key_shift_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    m.press(d.note, KEY_SHIFT, 0.5)

    def lit() -> tuple[list[int], list[int]]:
        return row(m, d.pad, 0x70), row(m, d.shift_pad, 0x70)

    def shows(label: str, semitones: int, pads: list[int]) -> None:
        got = round(d.get(m, "pitch_adjust"))
        check(
            f"KEY SHIFT lights at {label} {name}",
            got == semitones and lit() == (pads, pads),
            (got, lit()),
        )

    other = (row(m, d.other.pad, 0x70), row(m, d.other.shift_pad, 0x70))
    if mapping == "built-in":

        def pattern(semitones: int) -> list[int]:
            bits = BUILT_IN_PITCH[semitones]
            return [ON if bits & (0x80 >> i) else 0 for i in range(8)]

        m.press(d.pad, 0x72, 0.5)
        for pad, semitones in enumerate([0, 1, 2, 3, -3, -2, -1, 0]):
            m.press(d.pad, 0x70 + pad, 0.5)
            shows(f"pad {pad + 1}", semitones, pattern(semitones))
        # SHIFT+pad 1 raises and SHIFT+pad 8 lowers by one semitone.
        with shift(m, d):
            for semitones in range(1, 10):
                m.press(d.shift_pad, 0x70, 0.4)
                shows(f"{semitones:+} semitones", semitones, pattern(semitones))
            for semitones in range(8, -10, -1):
                m.press(d.shift_pad, 0x77, 0.4)
                shows(f"{semitones:+} semitones", semitones, pattern(semitones))
        m.press(d.pad, 0x70, 0.5)
        shows("zero again", 0, pattern(0))
    else:
        steps = [4, 5, 6, 7, 0, 1, 2, 3]
        for pad, semitones in enumerate(steps):
            m.press(d.pad, 0x70 + pad, 0.5)
            one = [ON if j == pad else 0 for j in range(8)]
            shows(f"pad {pad + 1}", semitones, one)
            if mapping == "rekordbox" and pad > 5:
                continue  # there SHIFT + pads 7 and 8 move what the pads are set to
            shifted_press(m, d, d.shift_pad, 0x70 + pad)
            shows(f"SHIFT+pad {pad + 1}, unchanged", semitones, one)
        m.press(d.pad, 0x74, 0.5)
        shows("zero again", 0, [ON if j == 4 else 0 for j in range(8)])
        if mapping == "rekordbox":
            # The light is on the pad set to the deck's key, and that moves with the pads.
            shifted_press(m, d, d.shift_pad, 0x76)
            shows("SHIFT+pad 7: the pads are +1 to +8, none the deck's key", 0, [0] * 8)
            shifted_press(m, d, d.shift_pad, 0x77)
            shifted_press(m, d, d.shift_pad, 0x77)
            shows(
                "SHIFT+pad 8 twice: pad 6 is now the deck's key",
                0,
                [ON if j == 5 else 0 for j in range(8)],
            )
            shifted_press(m, d, d.shift_pad, 0x76)
            shows(
                "SHIFT+pad 7: pad 5 again", 0, [ON if j == 4 else 0 for j in range(8)]
            )
    check(
        f"the other deck's KEY SHIFT lights do not change {name}",
        (row(m, d.other.pad, 0x70), row(m, d.other.shift_pad, 0x70)) == other,
    )
    hot_cue_mode(m, d)


def keyboard_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    """rekordbox's KEYBOARD mode shows the hot cues, then all pads once one is chosen."""
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    if not no_cues(m, d, range(1, 17)):
        return
    for pad in (0, 2):
        m.press(d.pad, pad, 0.5)
    cues = [ON if i in (0, 2) else 0 for i in range(8)]

    def lit() -> tuple[list[int], list[int]]:
        return row(m, d.pad, 0x40), row(m, d.shift_pad, 0x40)

    m.press(d.note, KEYBOARD, 0.6)
    check(
        f"KEYBOARD mode lights the pads that hold a cue {name}",
        lit() == (cues, cues),
        lit(),
    )
    if mapping == "rekordbox":
        # SHIFT + pads choose nothing; the first plain press chooses, and an empty pad first
        # sets its hot cue.
        for pad in range(6):
            shifted_press(m, d, d.shift_pad, 0x40 + pad, 0.2)
        check(
            f"SHIFT+KEYBOARD pads 1-6 change no light {name}",
            lit() == (cues, cues),
            lit(),
        )
        m.press(d.pad, 0x41, 0.5)
        cues[1] = ON
        check(
            f"an empty KEYBOARD pad sets its hot cue and lights, on both layers {name}",
            d.get(m, "hotcue_2_position") >= 0 and lit() == (cues, cues),
            lit(),
        )
        m.press(d.pad, 0x40, 0.5)
    else:
        shifted_press(m, d, d.shift_pad, 0x41)
        check(
            f"choosing an empty pad changes no light {name}",
            lit() == (cues, cues),
            lit(),
        )
        shifted_press(m, d, d.shift_pad, 0x40)
    check(
        f"with a cue chosen all eight pads are lit, SHIFT still the cues {name}",
        lit() == ([ON] * 8, cues),
        lit(),
    )
    hot_cue_mode(m, d)
    clear_pads(m, d)
    m.press(d.note, KEYBOARD, 0.6)
    check(
        f"with no hot cue the KEYBOARD pads are dark {name}",
        lit() == ([0] * 8, [0] * 8),
        lit(),
    )
    hot_cue_mode(m, d)


def stem_pads(m: Mixxx, d: Deck, mapping: str) -> None:
    """On a track without stems; with stems the lights belong to the stem checks."""
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    m.press(d.note, KEYBOARD, 0.6)

    def mutes() -> list[int]:
        return row(m, d.pad, 0x40, 4) + row(m, d.shift_pad, 0x40, 4)

    for pad in range(4):
        m.press(d.pad, 0x40 + pad, 0.3)
        shifted_press(m, d, d.shift_pad, 0x40 + pad, 0.3)
        check(
            f"stem mute pad {pad + 1} stays dark without stems {name}",
            mutes() == [0] * 8,
            mutes(),
        )
    for pad in range(4):
        rack = f"[QuickEffectRack1_[Channel{d.n}_Stem{pad + 1}]]"
        note = 0x44 + pad
        if mapping == "extended":
            with held(m, d.pad, note):
                pressed = m.led(d.pad, note), m.led(d.shift_pad, note)
            check(
                f"stem pad {pad + 5} stays dark without stems {name}",
                pressed == (0, 0) and m.led(d.pad, note) == 0,
                pressed,
            )
            continue
        # Mixxx's mapping switches the hidden stem effect even without stems.
        for press in (1, 2):
            m.press(d.pad, note, 0.5)
            enabled = m.get(rack, "enabled")
            lit = m.led(d.pad, note), m.led(d.shift_pad, note)
            check(
                f"stem FX pad {pad + 5} light follows its effect switch, press {press} {name}",
                lit == ((ON, ON) if enabled else (0, 0)),
                (enabled, lit),
            )
    hot_cue_mode(m, d)


def pad_fx_rekordbox(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    loop_off(m, d)
    seek_middle(m, d)
    m.press(d.note, PLAY, 0.5)
    for mode, base in ((PAD_FX1, 0x10), (PAD_FX2, 0x50)):
        m.press(d.note, mode, 0.6)

        def lit(base: int = base) -> tuple[list[int], list[int]]:
            return row(m, d.pad, base), row(m, d.shift_pad, base)

        other = row(m, d.other.pad, base)
        check(
            f"PAD FX pads are dark until held (mode {mode:#04x}) {name}",
            lit() == ([0] * 8, [0] * 8),
            lit(),
        )
        for pad in range(8):
            wanted = [ON if j == pad else 0 for j in range(8)]
            for label, status, shifted in (
                ("pad", d.pad, False),
                ("SHIFT+pad", d.shift_pad, True),
            ):
                if shifted:
                    with shift(m, d), held(m, status, base + pad, 0.5):
                        during = lit()
                else:
                    with held(m, status, base + pad, 0.5):
                        during = lit()
                time.sleep(0.6)
                check(
                    f"PAD FX {base + pad:#04x} {label} lights the pad only while held {name}",
                    during == (wanted, [0] * 8) and lit() == ([0] * 8, [0] * 8),
                    (during, lit()),
                )
            if not d.get(m, "play"):
                m.press(d.note, PLAY, 0.5)
        check(
            f"the other deck's PAD FX pads stay dark (mode {mode:#04x}) {name}",
            row(m, d.other.pad, base) == other,
        )
    stop(m)
    hot_cue_mode(m, d)


def unit_state(m: Mixxx, number: int) -> list[float]:
    """Slots 1-3, the unit, then its routing to deck 1 and deck 2."""
    unit = f"[EffectRack1_EffectUnit{number}]"
    return [
        m.get(f"[EffectRack1_EffectUnit{number}_Effect{i}]", "enabled")
        for i in (1, 2, 3)
    ] + [
        m.get(unit, c) for c in ("enabled", *[f"group_{d.group}_enable" for d in DECKS])
    ]


def pad_fx_extended(m: Mixxx, d: Deck, mapping: str) -> None:
    name = f"(deck {d.n}, {mapping})"
    stop(m)
    for mode, base, number in ((PAD_FX1, 0x10, d.n), (PAD_FX2, 0x50, d.n + 2)):
        initial = unit_state(m, number)
        m.press(d.note, mode, 0.6)

        def wanted(number: int = number) -> list[int]:
            state = unit_state(m, number)
            slots, unit, routes = state[:3], state[3], state[4:]
            values = [*slots, unit, routes[d.n - 1], routes[2 - d.n], 0, any(slots)]
            return [ON if v else 0 for v in values]

        def follows(label: str, base: int = base, wanted=wanted) -> list[int]:
            lit = row(m, d.pad, base), row(m, d.shift_pad, base)
            expected = wanted()
            check(
                f"PAD FX lights show unit {number} {label} {name}",
                lit == (expected, expected),
                (lit, expected),
            )
            return lit[0]

        follows("on entering the mode")
        seen = [set() for _ in range(8)]
        for pad in (0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 7):
            m.press(d.pad, base + pad, 0.6)
            for values, value in zip(seen, follows(f"after pad {pad + 1}")):
                values.add(value)
        check(
            f"PAD FX lights 1-6 and 8 of unit {number} were seen on and off, 7 never {name}",
            all(seen[i] == {0, ON} for i in (0, 1, 2, 3, 4, 5, 7)) and seen[6] == {0},
            seen,
        )
        # Slots first: enabling one arms the unit. Pads 5 and 6 route this deck and the other.
        for i, pad in enumerate((0, 1, 2, 3, 3 + d.n, 6 - d.n)):
            if unit_state(m, number)[i] != initial[i]:
                m.press(d.pad, base + pad, 0.6)
        check(
            f"unit {number} is left as it was {name}",
            unit_state(m, number) == initial,
            (initial, unit_state(m, number)),
        )
    hot_cue_mode(m, d)


def beat_fx_light(m: Mixxx, mapping: str) -> None:
    """Mixxx's mapping and rekordbox-style: the light shows the focused slot of unit 1."""
    light, shifted, deck2 = (FX, 0x47), (FX, 0x43), (FX + 1, 0x47)
    right, left = (0x4B, 0x4A) if mapping == "built-in" else (0x6B, 0x66)
    name = f"({mapping})"

    def slot() -> str:
        number = int(m.get(UNIT1, "focused_effect")) or 1
        return f"[EffectRack1_EffectUnit1_Effect{number}]"

    if not m.get(UNIT1, "focused_effect"):
        m.press(FX, right, 0.5)
    mix = m.get(UNIT1, "mix")
    if not m.get(slot(), "loaded_effect"):
        m.press(FX, 0x63, 0.8)
    if m.get(slot(), "enabled"):
        m.press(FX, 0x47, 0.6)
    other = m.led(*deck2)

    def shows(label: str, on: int) -> None:
        got = m.get(slot(), "enabled")
        check(
            f"Beat FX ON lights {label} {name}",
            got == on and m.led(*light) == m.led(*shifted) == (ON if on else 0),
            (got, m.led(*light), m.led(*shifted)),
        )

    for status in (FX, FX + 1):  # the FLX4 changes channel with the CH switch
        m.press(status, 0x47, 0.6)
        shows(f"when {status:02X}:47 turns the effect on", 1)
        m.press(status, 0x47, 0.6)
        shows(f"off when {status:02X}:47 turns it off", 0)
        m.press(status, 0x47, 0.6)
        shows(f"again for SHIFT ({status:02X}:43)", 1)
        m.press(status, 0x43, 0.8)
        shows(f"off on {status:02X}:43, SHIFT+ON", 0)

    m.press(FX, right, 0.6)
    if m.get(slot(), "enabled"):
        m.press(FX, 0x47, 0.6)
    m.press(FX, left, 0.6)
    m.press(FX, 0x47, 0.6)
    shows("for the focused slot", 1)
    m.press(FX, right, 0.6)
    shows("off when the focus moves to a slot that is off", 0)
    m.press(FX, left, 0.6)
    shows("on when the focus moves back", 1)
    m.press(FX, 0x47, 0.6)
    shows("off at the end", 0)
    check(
        f"the second Beat FX ON light (95:47) is never driven {name}",
        m.led(*deck2) == other,
        m.led(*deck2),
    )
    # SHIFT+ON zeroed the mix: walk the LEVEL knob back up to where it was.
    for step in range(11):
        m.send(FX_CC, 0x02, round(min(max(mix, 0), 1) * 127 * step / 10), 0.1)


def beat_fx_light_extended(m: Mixxx, mapping: str) -> None:
    """Extended: lit while any slot of the units the CH switch picks is on."""
    lights = [(FX, 0x47), (FX + 1, 0x47)]
    name = f"({mapping})"
    routed = [
        m.get(f"[EffectRack1_EffectUnit{d.n}]", f"group_{d.group}_enable")
        for d in DECKS
    ]
    enabled = [m.get(f"[EffectRack1_EffectUnit{n}]", "enabled") for n in (1, 2)]
    shifted = m.led(FX, 0x43)

    def assign(one: bool, two: bool) -> None:
        m.send(FX, 0x10, 0x7F if one else 0, 0.3)
        m.send(FX + 1, 0x11, 0x7F if two else 0, 0.5)

    def pad_lights(label: str) -> None:
        """PAD FX 1 shows the same units' slots, so its pads follow Beat FX ON too."""
        for d in DECKS:
            expected = [ON if v else 0 for v in unit_state(m, d.n)[:3]]
            got = row(m, d.pad, 0x10, 3), row(m, d.shift_pad, 0x10, 3)
            check(
                f"PAD FX 1 pads of deck {d.n} follow Beat FX ON, {label} {name}",
                got == (expected, expected),
                (got, expected),
            )

    def shows(label: str, units: tuple[int, ...], on: bool) -> None:
        slots = [v for n in units for v in unit_state(m, n)[:3]]
        got = [m.led(*a) for a in lights]
        check(
            f"Beat FX ON lights {label} {name}",
            any(slots) == on and got == [ON if on else 0] * 2,
            (slots, got),
        )

    for d in DECKS:
        m.press(d.note, PAD_FX1, 0.5)
    assign(True, True)
    m.press(FX, 0x43, 0.8)
    for status in (FX, FX + 1):
        m.press(status, 0x47, 0.8)
        shows(f"when {status:02X}:47 turns both units on", (1, 2), True)
        pad_lights(f"on by {status:02X}:47")
        m.press(status, 0x47, 0.8)
        shows(f"off when {status:02X}:47 turns them off", (1, 2), False)
        pad_lights(f"off by {status:02X}:47")
        m.press(status, 0x47, 0.8)
        m.press(status, 0x43, 0.8)
        shows(f"off on {status:02X}:43, SHIFT+ON", (1, 2), False)

    assign(False, True)
    m.press(FX, 0x47, 0.8)
    shows("for CH 2's unit", (2,), True)
    assign(True, False)
    shows("off when the switch moves to CH 1, whose unit is off", (1,), False)
    assign(False, True)
    shows("on again back on CH 2", (2,), True)
    m.press(FX, 0x47, 0.8)
    shows("off at the end", (2,), False)
    check(
        f"Extended never drives the SHIFT+ON light 94:43 {name}",
        m.led(FX, 0x43) == shifted,
        m.led(FX, 0x43),
    )

    assign(*(bool(v) for v in routed))
    for d in DECKS:  # switching off disabled the units: PAD FX 1 pad 4 brings them back
        if m.get(f"[EffectRack1_EffectUnit{d.n}]", "enabled") != enabled[d.n - 1]:
            m.press(d.pad, 0x13, 0.5)
        hot_cue_mode(m, d)


def smart_cfx_light(m: Mixxx, mapping: str) -> None:
    light = (MIXER, 0x00)
    name = f"({mapping})"

    def filters() -> list[float]:
        return [m.get(f"[QuickEffectRack1_{d.group}]", "enabled") for d in DECKS]

    before, lit = filters(), m.led(*light)
    states = []
    for press in (1, 2):
        m.press(MIXER, 0x00, 0.6)
        states.append(filters())
        if mapping == "built-in":
            check(
                f"SMART CFX lights nothing in Mixxx's mapping, press {press} {name}",
                filters() == before and m.led(*light) == lit == 0,
                (filters(), m.led(*light)),
            )
        else:
            check(
                f"SMART CFX light follows the filters, press {press} {name}",
                m.led(*light) == (ON if any(filters()) else 0),
                (filters(), m.led(*light)),
            )
    if mapping != "built-in":
        check(
            f"SMART CFX light was seen on and off {name}",
            sorted(any(s) for s in states) == [False, True] and filters() == before,
            (before, states),
        )


def vinyl_light(m: Mixxx, mapping: str) -> None:
    """90/91:17 tells the FLX4 its jog mode. Only Extended sends it, on SHIFT+4 BEAT/EXIT."""
    for d in DECKS:
        name = f"(deck {d.n}, {mapping})"
        stop(m)
        loop_off(m, d)
        light, other = (d.note, 0x17), (d.other.note, 0x17)
        start, kept = m.led(*light), m.led(*other)
        seen = []
        for _ in range(2):
            shifted_press(m, d, d.note, SHIFT_EXIT, 0.6)
            seen.append(m.led(*light))
        wanted = [ON, 0] if mapping == "extended" else [start, start]
        what = (
            "switches the vinyl light on and off"
            if mapping == "extended"
            else "sends no vinyl light"
        )
        check(
            f"SHIFT+4 BEAT/EXIT {what} {name}",
            seen == wanted and m.led(*other) == kept,
            seen,
        )
        loop_off(m, d)  # Mixxx's mapping: SHIFT+EXIT restarts the previous loop


def resent(m: Mixxx, addresses, action) -> dict:
    """What `action` makes the mapping send to these lights, even the value they already show."""
    old = {a: m.leds.pop(a) for a in addresses if a in m.leds}
    action()
    time.sleep(1.5)
    got = {a: m.leds.get(a) for a in addresses}
    for address, value in old.items():
        m.leds.setdefault(address, value)
    return got


def track_load_lights(m: Mixxx, mapping: str) -> None:
    board.bring_to_front()  # Mixxx only scrolls its list while its window is in front
    stop(m)
    for d in DECKS:
        name = f"(deck {d.n}, {mapping})"
        loop_off(m, d)
        animation = (0x9F, d.n - 1)
        buttons = on_deck(d, IN_LIGHTS + OUT_LIGHTS)
        exits = on_deck(d, EXIT_LIGHTS)
        loaded = []
        got = resent(
            m,
            [animation, *buttons, *exits],
            lambda d=d, loaded=loaded: loaded.append(board.load_another(m, d)),
        )
        check(f"a track loads for the light checks {name}", loaded == [True])
        if mapping == "built-in":
            check(
                f"loading a track starts the jog light animation {name}",
                got[animation] == ON,
                got[animation],
            )
            check(
                f"loading a track sends the loop buttons nothing {name}",
                all(got[a] is None for a in buttons + exits),
                got,
            )
        else:
            check(
                f"ElHanko's script sends the load animation only at start-up {name}",
                got[animation] is None,
                got[animation],
            )
            check(
                f"a newly loaded track lights LOOP IN and OUT, not EXIT {name}",
                all(got[a] == ON for a in buttons) and all(got[a] == 0 for a in exits),
                got,
            )
    wait_for(lambda: all(d.get(m, "file_bpm") for d in DECKS), 15.0)


def per_deck(name: str, mappings: set, function) -> list:
    return [
        (f"{name}_{d.n}", mappings, lambda m, mapping, d=d: function(m, d, mapping))
        for d in DECKS
    ]


SECTIONS = [
    *per_deck("lights_transport", ALL, transport),
    *per_deck("lights_sync_phones", ALL, sync_and_phones),
    ("lights_vu", ALL, vu_meters),
    *per_deck("lights_loop_buttons", ALL, loop_buttons),
    *per_deck("lights_beat_loop_pads", ALL, beat_loop_pads),
    *per_deck("lights_hot_cue_pads", ALL, hot_cue_pads),
    # rekordbox-style has one bank, like the board: checks_rekordbox_pads.hot_cue_one_bank.
    *per_deck("lights_hot_cue_banks", {"extended"}, hot_cue_banks),
    *per_deck("lights_mode_buttons", ALL, mode_buttons),
    *per_deck("lights_key_shift", ALL, key_shift_pads),
    *per_deck("lights_keyboard", {"rekordbox"}, keyboard_pads),
    *per_deck("lights_stem_pads", {"built-in", "extended"}, stem_pads),
    *per_deck("lights_pad_fx", {"rekordbox"}, pad_fx_rekordbox),
    *per_deck("lights_pad_fx_extended", {"extended"}, pad_fx_extended),
    ("lights_beat_fx", {"built-in", "rekordbox"}, beat_fx_light),
    ("lights_beat_fx_extended", {"extended"}, beat_fx_light_extended),
    ("lights_smart_cfx", ALL, smart_cfx_light),
    ("lights_vinyl", ALL, vinyl_light),
    ("lights_track_load", ALL, track_load_lights),
]

WATCH = [
    *[
        [d.group, f"hotcue_{n}_{what}"]
        for d in DECKS
        for n in range(1, 17)
        for what in ("position", "type")
    ],
    *[[d.group, "hotcue_1_status"] for d in DECKS],
    *[[d.group, f"beatloop_{b}_enabled"] for d in DECKS for b in BEATS],
    *[
        [f"[QuickEffectRack1_[Channel{d.n}_Stem{s}]]", "enabled"]
        for d in DECKS
        for s in (1, 2, 3, 4)
    ],
]
