"""The rekordbox mapping's performance pads: KEYBOARD, hot cues, SHIFT + PAD FX and the pad mode buttons."""

import time

from checks_extra import no_cues
from mixxx import DECKS, Deck, Mixxx, check, held, position, seek_middle, shift, stop

PLAY, TO_START = 0x0B, 0x48
HOT_CUE, KEYBOARD, PAD_FX1, PAD_FX2, BEAT_JUMP, BEAT_LOOP, SAMPLER, KEY_SHIFT = (
    0x1B,
    0x69,
    0x1E,
    0x6B,
    0x20,
    0x6D,
    0x22,
    0x6F,
)
MODES = (HOT_CUE, KEYBOARD, PAD_FX1, PAD_FX2, BEAT_JUMP, BEAT_LOOP, SAMPLER, KEY_SHIFT)
SHIFTED_MODES = (
    KEYBOARD,
    PAD_FX2,
    BEAT_LOOP,
    KEY_SHIFT,
)  # the FLX4 sends these with SHIFT held
JUMP_4_ON = 0x25  # BEAT JUMP pad 6
KEYBOARD_PAD = 0x40
ZERO_PITCH = 0x74  # KEY SHIFT pad 5
SEMITONES = [4, 5, 6, 7, 0, 1, 2, 3]


def mode(m: Mixxx, d: Deck) -> None:
    """HOT CUE mode, reached from another mode so the cue bank stays."""
    m.press(d.note, BEAT_JUMP, 0.2)
    m.press(d.note, HOT_CUE, 0.4)


def press_mode(m: Mixxx, d: Deck, button: int) -> None:
    if button in SHIFTED_MODES:
        with shift(m, d):
            m.press(d.note, button, 0.4)
    else:
        m.press(d.note, button, 0.4)


def jump_on(m: Mixxx, d: Deck, times: int = 4) -> None:
    m.press(d.note, BEAT_JUMP, 0.2)
    for _ in range(times):
        m.press(d.pad, JUMP_4_ON, 0.2)
    m.press(d.note, HOT_CUE, 0.3)


def cue(m: Mixxx, d: Deck, number: int) -> float:
    """A hot cue's place as a fraction of the track, or -1 when the slot is empty."""
    samples = d.get(m, f"hotcue_{number}_position")
    return samples / d.get(m, "track_samples") if samples >= 0 else -1


def cues(m: Mixxx, d: Deck) -> list[float]:
    return [cue(m, d, n) for n in range(1, 9)]


def shift_pad(m: Mixxx, d: Deck, note: int, wait: float = 0.4) -> None:
    with shift(m, d):
        m.press(d.shift_pad, note, wait)


def clear_cues(m: Mixxx, d: Deck) -> None:
    mode(m, d)
    for pad in range(8):
        if cue(m, d, pad + 1) >= 0:
            shift_pad(m, d, pad)


def tidy(m: Mixxx, d: Deck) -> None:
    stop(m)
    clear_cues(m, d)
    m.press(d.pad, ZERO_PITCH)


def store_eight(m: Mixxx, d: Deck) -> tuple[list[float], float]:
    """Eight hot cues, 16 beats apart. Returns them and how close counts as being at one."""
    stop(m)
    clear_cues(m, d)
    m.press(d.note, TO_START, 0.5)
    for pad in range(8):
        jump_on(m, d)
        m.press(d.pad, pad, 0.4)
    places = cues(m, d)
    gap = min(b - a for a, b in zip(places, places[1:]))
    check(
        f"HOT CUE pads 1-8 store eight cues at eight places (deck {d.n})",
        places[0] >= 0 and gap > 0.006,
        [round(p, 4) for p in places],
    )
    return places, max(gap / 4, 0.002)


def state(m: Mixxx, d: Deck) -> tuple:
    """What a pad that does nothing must leave alone."""
    return (
        round(position(m, d), 4),
        d.get(m, "play"),
        round(d.get(m, "pitch_adjust"), 2),
        d.get(m, "loop_enabled"),
        d.get(m, "beatjump_size"),
        d.get(m, "beatloop_size"),
        cues(m, d),
    )


# KEYBOARD


def keyboard_deck(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    places, close = store_eight(m, d)

    def keyboard_lights(status: int) -> list[bool]:
        return [m.led(status, KEYBOARD_PAD + pad) > 0 for pad in range(8)]

    def play_pad(pad: int) -> tuple[float, int, float]:
        with held(m, d.pad, KEYBOARD_PAD + pad, 0.4):
            during = position(m, d)
            pitch = round(d.get(m, "pitch_adjust"))
        return during, pitch, position(m, d)

    def plays(result: tuple[float, int, float], number: int, pad: int) -> bool:
        during, pitch, after = result
        start = places[number]
        return (
            start < during < start + close
            and pitch == SEMITONES[pad]
            and abs(after - start) < close
        )

    m.press(d.pad, ZERO_PITCH)
    press_mode(m, d, KEYBOARD)
    check(
        f"KEYBOARD mode lights the pads that have a hot cue {name}",
        all(keyboard_lights(d.pad)) and all(keyboard_lights(d.shift_pad)),
        (keyboard_lights(d.pad), keyboard_lights(d.shift_pad)),
    )
    before = state(m, d)
    m.press(d.pad, KEYBOARD_PAD, 0.5)
    check(
        f"with no hot cue chosen, a KEYBOARD pad only chooses one {name}",
        state(m, d) == before,
        (before, state(m, d)),
    )
    got = play_pad(1)
    check(f"the next pad plays the hot cue just chosen {name}", plays(got, 0, 1), got)
    press_mode(m, d, KEYBOARD)
    before = state(m, d)
    m.press(d.pad, KEYBOARD_PAD + 2, 0.5)
    check(
        f"pressing KEYBOARD again forgets the chosen hot cue {name}",
        state(m, d) == before,
        (before, state(m, d)),
    )

    for number in range(8):
        before = state(m, d)
        shift_pad(m, d, KEYBOARD_PAD + number)
        check(
            f"SHIFT+KEYBOARD pad {number + 1} chooses its hot cue without playing {name}",
            state(m, d) == before,
            (before, state(m, d)),
        )
        results = [play_pad(pad) for pad in range(8)]
        wrong = {
            pad + 1: result
            for pad, result in enumerate(results)
            if not plays(result, number, pad)
        }
        check(
            f"KEYBOARD pads 1-8 play hot cue {number + 1} at {SEMITONES} semitones while held {name}",
            not wrong,
            (places[number], wrong),
        )
    check(
        f"all KEYBOARD pads stay lit once a hot cue is chosen {name}",
        all(keyboard_lights(d.pad)),
        keyboard_lights(d.pad),
    )

    shift_pad(m, d, KEYBOARD_PAD + 1)
    m.press(d.note, PLAY, 0.6)
    m.press(d.pad, KEYBOARD_PAD + 4, 0.5)
    check(
        f"on a playing deck a KEYBOARD pad jumps to the chosen cue and keeps playing {name}",
        d.get(m, "play") == 1
        and places[1] - close / 4 < position(m, d) < places[1] + close
        and round(d.get(m, "pitch_adjust")) == 0,
        (places[1], position(m, d), d.get(m, "play")),
    )
    stop(m)

    mode(m, d)
    shift_pad(m, d, 7)
    press_mode(m, d, KEYBOARD)
    check(
        f"a KEYBOARD pad without a hot cue stays dark {name}",
        keyboard_lights(d.pad) == keyboard_lights(d.shift_pad) == [True] * 7 + [False],
        (keyboard_lights(d.pad), keyboard_lights(d.shift_pad)),
    )
    before = state(m, d)
    m.press(d.pad, KEYBOARD_PAD + 7, 0.5)
    m.press(d.pad, KEYBOARD_PAD, 0.5)
    check(
        f"an empty KEYBOARD pad chooses nothing {name}",
        state(m, d) == before,
        (before, state(m, d)),
    )
    shift_pad(m, d, KEYBOARD_PAD + 7)
    got = play_pad(2)
    check(
        f"SHIFT+pad with no hot cue keeps the earlier choice {name}",
        plays(got, 0, 2),
        got,
    )

    mode(m, d)
    m.press(d.pad, ZERO_PITCH)
    m.press(d.pad, 6, 0.5)  # go and wait somewhere else than the chosen cue
    before = state(m, d)
    for pad in range(8):
        m.press(d.pad, KEYBOARD_PAD + pad, 0.2)
        shift_pad(m, d, KEYBOARD_PAD + pad, 0.2)
    time.sleep(0.4)
    check(
        f"KEYBOARD pads, plain and SHIFT, do nothing outside KEYBOARD mode {name}",
        state(m, d) == before,
        (before, state(m, d)),
    )


# HOT CUE


def hot_cue_deck(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    clear_cues(m, d)
    seek_middle(m, d)
    mode(m, d)
    before = state(m, d)
    for pad in range(8):
        shift_pad(m, d, pad, 0.2)
    time.sleep(0.4)
    check(
        f"SHIFT+HOT CUE pads with no cue do nothing {name}",
        state(m, d) == before,
        (before, state(m, d)),
    )
    places, close = store_eight(m, d)

    def lights(pad: int) -> tuple[bool, bool]:
        return m.led(d.pad, pad) > 0, m.led(d.shift_pad, pad) > 0

    for pad in range(8):
        check(
            f"HOT CUE pad {pad + 1} lights on both layers {name}",
            lights(pad) == (True, True),
            lights(pad),
        )
        start = places[pad]
        with held(m, d.pad, pad, 0.6):
            during, playing = position(m, d), d.get(m, "play")
        check(
            f"stopped, HOT CUE pad {pad + 1} plays from its cue while held {name}",
            playing == 1 and start < during < start + close,
            (start, during, playing),
        )
        check(
            f"releasing HOT CUE pad {pad + 1} stops and returns to the cue {name}",
            d.get(m, "play") == 0 and abs(position(m, d) - start) < close,
            (start, position(m, d), d.get(m, "play")),
        )

        m.press(d.pad, (pad + 4) % 8, 0.5)
        m.press(d.note, PLAY, 0.6)
        m.press(d.pad, pad, 0.5)
        check(
            f"playing, HOT CUE pad {pad + 1} jumps to its cue and keeps playing {name}",
            d.get(m, "play") == 1
            and start - close / 4 < position(m, d) < start + close,
            (start, position(m, d), d.get(m, "play")),
        )
        stop(m)

    for pad in range(8):
        expected = cues(m, d)
        expected[pad] = -1
        shift_pad(m, d, pad, 0.6)
        check(
            f"SHIFT+HOT CUE pad {pad + 1} deletes only its cue {name}",
            cues(m, d) == expected and lights(pad) == (False, False),
            (cues(m, d), lights(pad)),
        )
        before = state(m, d)
        shift_pad(m, d, pad)
        check(
            f"SHIFT+HOT CUE pad {pad + 1} again changes nothing {name}",
            state(m, d) == before,
            (before, state(m, d)),
        )


# Pad mode buttons


def mode_lights(m: Mixxx, d: Deck) -> list[str]:
    return [f"{button:#04x}" for button in MODES if m.led(d.note, button)]


def mode_buttons_deck(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    clear_cues(m, d)
    m.press(d.note, TO_START, 0.5)
    jump_on(m, d)
    m.press(d.pad, 0)
    first = cue(m, d, 1)
    jump_on(m, d)

    for button in (
        BEAT_JUMP,
        PAD_FX1,
        PAD_FX2,
        KEYBOARD,
        SAMPLER,
        BEAT_LOOP,
        KEY_SHIFT,
    ):
        other = mode_lights(m, d.other)
        press_mode(m, d, button)
        check(
            f"pad mode button {button:#04x} lights alone, on its own deck {name}",
            mode_lights(m, d) == [f"{button:#04x}"]
            and mode_lights(m, d.other) == other,
            (mode_lights(m, d), other, mode_lights(m, d.other)),
        )
        lit = mode_lights(m, d)
        for released in MODES:
            m.send(d.note, released, 0, 0.02)
        time.sleep(0.3)
        check(
            f"releasing pad mode buttons changes nothing, in mode {button:#04x} {name}",
            mode_lights(m, d) == lit,
            (lit, mode_lights(m, d)),
        )
        before = state(m, d)
        m.press(d.pad, 0)  # in HOT CUE mode this would jump to cue 1
        shift_pad(m, d, 0)  # ... delete it
        m.press(d.pad, 1)  # ... and store cue 2
        check(
            f"HOT CUE pads are dead in pad mode {button:#04x} {name}",
            state(m, d) == before,
            (before, state(m, d)),
        )

    press_mode(m, d, HOT_CUE)
    check(
        f"HOT CUE mode button lights alone {name}",
        mode_lights(m, d) == ["0x1b"],
        mode_lights(m, d),
    )
    m.press(d.pad, 0, 0.6)
    check(
        f"back in HOT CUE mode the pads work again {name}",
        abs(position(m, d) - first) < 0.003,
        (first, position(m, d)),
    )
    hot_cue_banks(m, d, first)


def hot_cue_banks(m: Mixxx, d: Deck, first: float) -> None:
    """Pressing HOT CUE again in HOT CUE mode moves to the next of four banks of eight cues."""
    name = f"(deck {d.n})"
    bank = 0

    def next_bank() -> None:
        nonlocal bank
        m.press(d.note, HOT_CUE, 0.8)  # the pads flash for a moment
        bank = (bank + 1) % 4

    try:
        for number in (9, 17, 25):
            jump_on(m, d)
            next_bank()
            empty = m.led(d.pad, 0)
            m.press(d.pad, 0, 0.5)
            here = position(m, d)
            check(
                f"HOT CUE again moves to the bank where pad 1 is cue {number} {name}",
                empty == 0
                and m.led(d.pad, 0) > 0
                and abs(cue(m, d, number) - here) < 0.003
                and cue(m, d, 1) == first,
                (empty, cue(m, d, number), here, cue(m, d, 1)),
            )
            if number == 9:
                place = cue(m, d, 9)
                jump_on(m, d)
                press_mode(m, d, KEYBOARD)
                shift_pad(m, d, KEYBOARD_PAD)
                with held(m, d.pad, KEYBOARD_PAD + 4, 0.4):
                    during = position(m, d)
                check(
                    f"KEYBOARD chooses from the current hot cue bank {name}",
                    place < during < place + 0.005,
                    (place, during),
                )
                press_mode(m, d, HOT_CUE)
        next_bank()
        lit = m.led(d.pad, 0)
        m.press(d.pad, 0, 0.6)
        check(
            f"the fourth HOT CUE press comes back to the first bank {name}",
            lit > 0 and abs(position(m, d) - first) < 0.003,
            (lit, first, position(m, d)),
        )
        for number in (9, 17, 25):
            next_bank()
            shift_pad(m, d, 0, 0.6)
            check(
                f"SHIFT+pad 1 deletes cue {number} of its bank only {name}",
                cue(m, d, number) < 0 and cue(m, d, 1) == first,
                (cue(m, d, number), cue(m, d, 1)),
            )
    finally:
        mode(m, d)
        while bank:  # leave the first bank, with every bank empty
            shift_pad(m, d, 0)
            next_bank()


# SHIFT + PAD FX

# pad: effect number in loaded_effect, then the parameters the mapping sets
HELD_FX = {
    0x10: (15, {1: 0.25, 2: 0.6, 4: 1}),
    0x11: (15, {1: 0.5, 2: 0.6, 4: 1}),
    0x12: (15, {1: 1, 2: 0.6, 4: 1}),
    0x13: (3, {1: 0.75, 4: 0.8}),
    0x14: (13, {1: 4}),
    0x15: (5, {1: 2, 5: 1}),
    0x16: (14, {1: 800}),
    0x17: (20, {1: 6, 2: 0.3}),
    0x54: (2, {1: 1, 2: 4}),
    0x55: (2, {1: 1, 2: 2}),
}
ROLLS = {0x50: 0.0625, 0x51: 0.125, 0x52: 0.25, 0x53: 0.5}


def pad_fx_deck(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    unit = f"[EffectRack1_EffectUnit{d.n + 1}]"
    slot = f"[EffectRack1_EffectUnit{d.n + 1}_Effect1]"
    stop(m)
    seek_middle(m, d)
    press_mode(m, d, PAD_FX1)
    start_cues = cues(m, d)

    def routing() -> tuple[float, float]:
        return m.get(unit, f"group_{d.group}_enable"), m.get(
            unit, f"group_{d.other.group}_enable"
        )

    def off() -> bool:
        return m.get(slot, "enabled") == 0 and routing() == (0, 0)

    def loaded(pad: int) -> bool:
        effect, parameters = HELD_FX[pad]
        return (
            m.get(slot, "loaded_effect") == effect
            and all(
                abs(m.get(slot, f"parameter{n}") - v) <= 0.02 * v
                for n, v in parameters.items()
            )
            and m.get(slot, "enabled") == 1
            and routing() == (1, 0)
        )

    def found() -> tuple:
        return (
            m.get(slot, "loaded_effect"),
            [m.get(slot, f"parameter{n}") for n in range(1, 6)],
            m.get(slot, "enabled"),
            routing(),
        )

    for pad in HELD_FX:
        if pad == 0x54:
            press_mode(m, d, PAD_FX2)
        with shift(m, d):
            with held(m, d.shift_pad, pad, 0.7):
                ok, seen, light = loaded(pad), found(), m.led(d.pad, pad)
        check(
            f"SHIFT+PAD FX pad {pad:#04x} applies its effect to this deck while held {name}",
            ok and light > 0,
            (seen, light),
        )
        check(
            f"releasing SHIFT+PAD FX pad {pad:#04x} ends it {name}",
            off() and m.led(d.pad, pad) == 0,
            (found(), m.led(d.pad, pad)),
        )

    press_mode(m, d, PAD_FX1)
    m.send(d.pad, 0x10, 0x7F, 0.7)
    with shift(m, d):
        m.send(d.shift_pad, 0x10, 0, 0.5)
    check(
        f"a pad pressed plain and released with SHIFT held ends its effect {name}",
        off(),
        found(),
    )
    with shift(m, d):
        m.send(d.shift_pad, 0x10, 0x7F, 0.7)
    m.send(d.pad, 0x10, 0, 0.5)
    check(
        f"a pad pressed with SHIFT and released without ends its effect {name}",
        off(),
        found(),
    )
    with shift(m, d):
        with held(m, d.shift_pad, 0x10, 0.7):
            with held(m, d.shift_pad, 0x13, 0.7):
                newest = loaded(0x13)
            time.sleep(0.4)
            earlier = loaded(0x10)
    check(
        f"the newest SHIFT+PAD FX pad wins and releasing it returns to the one before {name}",
        newest and earlier and off(),
        (newest, earlier, found()),
    )

    press_mode(m, d, PAD_FX2)
    for pad, beats in ROLLS.items():
        with shift(m, d):
            with held(m, d.shift_pad, pad, 0.6):
                looping = d.get(m, "loop_enabled")
                length = d.get(m, "loop_end_position") - d.get(m, "loop_start_position")
                measured = (
                    length
                    / d.get(m, "track_samples")
                    * d.get(m, "duration")
                    * d.get(m, "file_bpm")
                    / 60
                )
        check(
            f"SHIFT+PAD FX pad {pad:#04x} rolls {beats} beats only while held {name}",
            looping == 1
            and abs(measured - beats) < 0.1 * beats
            and d.get(m, "loop_enabled") == 0,
            (looping, measured, d.get(m, "loop_enabled")),
        )

    def travel() -> float:
        before = position(m, d)
        time.sleep(1.0)
        return position(m, d) - before

    for pad, label, limit in ((0x56, "brake", 0.3), (0x57, "spinback", 0.5)):
        stop(m)
        seek_middle(m, d)
        press_mode(m, d, PAD_FX2)
        m.press(d.note, PLAY, 0.6)
        normal = travel()
        with shift(m, d):
            m.send(d.shift_pad, pad, 0x7F, 1.5)
            stopped = travel()
            m.send(d.shift_pad, pad, 0, 1.5)
        after = travel()
        check(
            f"SHIFT+PAD FX {label} stops the music while held {name}",
            stopped < normal * limit,
            (normal, stopped),
        )
        check(
            f"releasing SHIFT+PAD FX {label} carries on playing {name}",
            after > normal * 0.6,
            (normal, after),
        )
    check(
        f"SHIFT+PAD FX leaves the hot cues alone {name}",
        cues(m, d) == start_cues,
        (start_cues, cues(m, d)),
    )


# SHIFT + BEAT JUMP


def shift_beat_jump_deck(m: Mixxx, d: Deck) -> None:
    """A real FLX4 sends these; the mapping binds none of them."""
    stop(m)
    seek_middle(m, d)
    press_mode(m, d, BEAT_JUMP)
    before = state(m, d)
    for pad in range(0x20, 0x28):
        shift_pad(m, d, pad, 0.3)
    time.sleep(0.4)
    check(
        f"SHIFT+BEAT JUMP pads 1-8 change nothing (deck {d.n})",
        state(m, d) == before,
        (before, state(m, d)),
    )


def on_both_decks(function):
    def run(m: Mixxx, mapping: str) -> None:
        for d in DECKS:
            if not no_cues(m, d, [*range(1, 9), 9, 17, 25]):
                continue  # tidy() deletes every cue it finds
            try:
                function(m, d)
            finally:
                tidy(m, d)

    return run


SECTIONS = [
    ("rekordbox_keyboard", {"rekordbox"}, on_both_decks(keyboard_deck)),
    ("rekordbox_hot_cue_pads", {"rekordbox"}, on_both_decks(hot_cue_deck)),
    ("rekordbox_mode_buttons", {"rekordbox"}, on_both_decks(mode_buttons_deck)),
    ("rekordbox_shift_pad_fx", {"rekordbox"}, on_both_decks(pad_fx_deck)),
    ("rekordbox_shift_beat_jump", {"rekordbox"}, on_both_decks(shift_beat_jump_deck)),
]

WATCH = [[d.group, "duration"] for d in DECKS] + [
    [d.group, f"hotcue_{number}_position"] for d in DECKS for number in (9, 17, 25)
]
