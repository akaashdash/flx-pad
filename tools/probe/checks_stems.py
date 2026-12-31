"""Stem pads and the stem side of the EQ knobs, with a stem track on both decks."""

import time

from mixxx import DECKS, Deck, Mixxx, check, held, shift, stop

STEMS = True

NUMBERS = range(1, 5)
MUTE_PAD, FIFTH_PAD = 0x40, 0x44  # notes of pad 1 and pad 5 in KEYBOARD mode
BANDS = (("LOW", 0x0F, (1, 2)), ("MID", 0x0B, (3,)), ("HI", 0x07, (4,)))


def stem(d: Deck, number: int) -> str:
    return f"[Channel{d.n}_Stem{number}]"


def rack(d: Deck, number: int) -> str:
    return f"[QuickEffectRack1_[Channel{d.n}_Stem{number}]]"


WATCH = [[d.group, "stem_count"] for d in DECKS] + [
    [group, control]
    for d in DECKS
    for number in NUMBERS
    for group, control in (
        (stem(d, number), "mute"),
        (stem(d, number), "volume"),
        (rack(d, number), "enabled"),
        (rack(d, number), "loaded_chain_preset"),
    )
]


def mutes(m: Mixxx, d: Deck) -> list[int]:
    return [round(m.get(stem(d, n), "mute")) for n in NUMBERS]


def volumes(m: Mixxx, d: Deck) -> list[float]:
    return [round(m.get(stem(d, n), "volume"), 2) for n in NUMBERS]


def effects(m: Mixxx, d: Deck) -> list[tuple[int, int]]:
    """Each stem's quick effect: (switched on, which preset)."""
    return [
        (
            round(m.get(rack(d, n), "enabled")),
            round(m.get(rack(d, n), "loaded_chain_preset")),
        )
        for n in NUMBERS
    ]


def eqs(m: Mixxx, d: Deck) -> list[float]:
    group = f"[EqualizerRack1_{d.group}_Effect1]"
    return [round(m.get(group, f"parameter{n}"), 2) for n in (1, 2, 3)]


def lights(m: Mixxx, d: Deck) -> list[bool]:
    return [m.led(d.pad, MUTE_PAD + i) > 0 for i in range(4)]


def only(number: int) -> list[int]:
    return [0 if n == number else 1 for n in NUMBERS]


def all_but(number: int) -> list[int]:
    return [1 if n == number else 0 for n in NUMBERS]


def keyboard_mode(m: Mixxx, d: Deck) -> None:
    m.press(d.note, 0x69)


def hot_cue_mode(m: Mixxx, d: Deck) -> None:
    m.press(d.note, 0x20)
    m.press(d.note, 0x1B)


def unmute(m: Mixxx, d: Deck) -> None:
    for i, muted in enumerate(mutes(m, d)):
        if muted:
            m.press(d.pad, MUTE_PAD + i)


def relight(m: Mixxx, d: Deck) -> None:
    """Mutes and unmutes every stem: lights sent before this run connected are unknown."""
    for i in range(4):
        m.press(d.pad, MUTE_PAD + i)
        m.press(d.pad, MUTE_PAD + i)


def loaded(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        count = d.get(m, "stem_count")
        check(f"the track has four stems (deck {d.n})", count == 4, count)


def mute_pads(m: Mixxx, mapping: str) -> None:
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        keyboard_mode(m, d)
        unmute(m, d)
        relight(m, d)
        check(f"every stem starts unmuted {name}", mutes(m, d) == [0] * 4, mutes(m, d))
        other = mutes(m, d.other), effects(m, d.other)
        fx = effects(m, d)
        for i, number in enumerate(NUMBERS):
            with held(m, d.pad, MUTE_PAD + i):
                down, dark = mutes(m, d), lights(m, d)
            check(
                f"stem pad {number} mutes only stem {number}, release keeps it {name}",
                down == all_but(number) and mutes(m, d) == down,
                (down, mutes(m, d)),
            )
            check(
                f"the light of muted stem pad {number} goes out {name}",
                dark == [n != number for n in NUMBERS],
                dark,
            )
            m.press(d.pad, MUTE_PAD + i)
            check(
                f"stem pad {number} again unmutes it and lights {name}",
                mutes(m, d) == [0] * 4 and m.led(d.pad, MUTE_PAD + i) > 0,
                (mutes(m, d), lights(m, d)),
            )
        for i, number in enumerate(NUMBERS):
            # from the second on, this has to unmute a stem the last one muted
            with shift(m, d):
                with held(m, d.shift_pad, MUTE_PAD + i):
                    down = mutes(m, d)
            check(
                f"SHIFT+stem pad {number} leaves only stem {number} {name}",
                down == only(number) and mutes(m, d) == down,
                (down, mutes(m, d)),
            )
        with shift(m, d):
            m.press(d.shift_pad, MUTE_PAD + 3)
        check(
            f"SHIFT+stem pad again changes nothing {name}",
            mutes(m, d) == only(4),
            mutes(m, d),
        )
        unmute(m, d)
        check(
            f"stem mute pads leave stem effects and the other deck alone {name}",
            effects(m, d) == fx and (mutes(m, d.other), effects(m, d.other)) == other,
            (effects(m, d), mutes(m, d.other)),
        )
        hot_cue_mode(m, d)


def fx_pads(m: Mixxx, mapping: str) -> None:
    """built-in: pads 5-8 switch each stem's quick effect, SHIFT picks the next one."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        keyboard_mode(m, d)
        unmute(m, d)
        other = effects(m, d.other)
        for i, number in enumerate(NUMBERS):
            pad = FIFTH_PAD + i
            if effects(m, d)[i][1] < 0:
                # Nothing from the preset list is loaded yet, and stepping through the list
                # cannot lead back to that: load one, so there is a state to return to.
                with shift(m, d):
                    m.press(d.shift_pad, pad)
                check(
                    f"SHIFT+pad {number + 4} gives stem {number} a first effect {name}",
                    effects(m, d)[i][1] >= 0,
                    effects(m, d),
                )
            start = effects(m, d)
            was = start[i][0]
            wanted = list(start)
            wanted[i] = (1 - was, start[i][1])
            with held(m, d.pad, pad):
                down, light = effects(m, d), m.led(d.pad, pad)
            check(
                f"pad {number + 4} switches stem {number}'s effect, release keeps it "
                f"{name}",
                down == wanted and effects(m, d) == down,
                (start, down, effects(m, d)),
            )
            check(
                f"pad {number + 4} lights with the effect {name}",
                (light > 0) == (wanted[i][0] == 1),
                light,
            )
            m.press(d.pad, pad)
            check(
                f"pad {number + 4} again switches it back {name}",
                effects(m, d) == start and (m.led(d.pad, pad) > 0) == (was == 1),
                (effects(m, d), m.led(d.pad, pad)),
            )

            preset = start[i][1]
            with shift(m, d):
                with held(m, d.shift_pad, pad):
                    down = effects(m, d)
            check(
                f"SHIFT+pad {number + 4} picks stem {number}'s next effect, once {name}",
                down[i][1] != preset
                and effects(m, d) == down
                and [p for j, (_, p) in enumerate(down) if j != i]
                == [p for j, (_, p) in enumerate(start) if j != i],
                (start, down, effects(m, d)),
            )
            for _ in range(60):  # the only way back is all the way round
                was_at = effects(m, d)[i][1]
                if was_at == preset:
                    break
                with shift(m, d):
                    m.press(d.shift_pad, pad)
                for _ in range(
                    15
                ):  # on a busy machine Mixxx can take a moment to load the next one
                    if effects(m, d)[i][1] != was_at:
                        break
                    time.sleep(0.1)
                else:
                    break  # stuck, which the check below reports
            if effects(m, d)[i][0] != was:
                m.press(d.pad, pad)
            check(
                f"stem {number}'s effect is as it was {name}",
                effects(m, d) == start,
                (start, effects(m, d)),
            )
        check(
            f"stem effect pads leave mutes and the other deck alone {name}",
            mutes(m, d) == [0] * 4 and effects(m, d.other) == other,
            (mutes(m, d), effects(m, d.other)),
        )
        hot_cue_mode(m, d)


def solo_pads(m: Mixxx, mapping: str) -> None:
    """extended: pads 5-8 solo a stem while held, with SHIFT they mute it while held."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        keyboard_mode(m, d)
        unmute(m, d)
        relight(m, d)
        fx, other = effects(m, d), (mutes(m, d.other), effects(m, d.other))
        for i, number in enumerate(NUMBERS):
            pad = FIFTH_PAD + i
            # one other stem already muted, so release has something to bring back
            muted = i + 1 if i < 3 else 0
            m.press(d.pad, MUTE_PAD + muted)
            before = mutes(m, d)
            with held(m, d.pad, pad):
                down, lit = mutes(m, d), lights(m, d)
            check(
                f"pad {number + 4} solos stem {number} only while held {name}",
                down == only(number) and mutes(m, d) == before,
                (before, down, mutes(m, d)),
            )
            check(
                f"the stem lights follow the solo of pad {number + 4} {name}",
                lit == [n == number for n in NUMBERS]
                and lights(m, d) == [not x for x in before],
                (lit, lights(m, d)),
            )
            with shift(m, d):
                with held(m, d.shift_pad, pad):
                    down = mutes(m, d)
            check(
                f"SHIFT+pad {number + 4} mutes only stem {number} while held {name}",
                down == all_but(number) and mutes(m, d) == before,
                (before, down, mutes(m, d)),
            )
            # SHIFT released first: the pad is still the same press
            m.send(d.note, 0x3F, 0x7F, 0.1)
            m.send(d.shift_pad, pad, 0x7F, 0.3)
            m.send(d.note, 0x3F, 0, 0.2)
            kept = mutes(m, d)
            m.send(d.shift_pad, pad, 0, 0.4)
            check(
                f"letting go of SHIFT first keeps pad {number + 4}'s mute until the pad "
                f"is let go {name}",
                kept == all_but(number) and mutes(m, d) == before,
                (kept, mutes(m, d)),
            )
            m.press(d.pad, MUTE_PAD + muted)

        before = mutes(m, d)
        with held(m, d.pad, FIFTH_PAD):
            with held(m, d.pad, FIFTH_PAD + 1):
                second = mutes(m, d)
            after_second = mutes(m, d)
        check(
            f"a second solo pad changes nothing while the first is held {name}",
            second == after_second == only(1) and mutes(m, d) == before,
            (second, after_second, mutes(m, d)),
        )
        for note, label in ((FIFTH_PAD, "solo"), (FIFTH_PAD + 3, "mute")):
            status = d.pad if label == "solo" else d.shift_pad
            m.send(status, note, 0, 0.4)
            check(
                f"a {label} pad release without a press changes nothing {name}",
                mutes(m, d) == before,
                mutes(m, d),
            )

        # A release on the other pad channel, as if SHIFT changed what the pad sends
        for label, down_on, up_on in (
            ("SHIFT+pad released on the unshifted channel", d.shift_pad, d.pad),
            ("pad released on the SHIFT channel", d.pad, d.shift_pad),
        ):
            before = mutes(m, d)
            m.send(down_on, FIFTH_PAD, 0x7F, 0.4)
            m.send(up_on, FIFTH_PAD, 0, 0.4)
            after = mutes(m, d)
            check(
                f"{label} does not leave stems muted {name}",
                after == before,
                (before, after),
            )
            m.send(down_on, FIFTH_PAD, 0, 0.4)  # the matching release, to tidy up
            unmute(m, d)

        check(
            f"solo pads leave stem effects and the other deck alone {name}",
            effects(m, d) == fx and (mutes(m, d.other), effects(m, d.other)) == other,
            (effects(m, d), mutes(m, d.other)),
        )
        hot_cue_mode(m, d)


def eq_knobs(m: Mixxx, mapping: str) -> None:
    """built-in: SHIFT does not turn the EQ knobs into stem faders."""
    for d in DECKS:
        stop(m)
        for label, cc, _ in BANDS:
            name = f"(deck {d.n})"
            m.sweep(d.cc, cc, 0.5, 0.5)
            start = eqs(m, d)
            with shift(m, d):
                m.sweep(d.cc, cc, 0.5, 0.75)
                turned = eqs(m, d), volumes(m, d)
                m.sweep(d.cc, cc, 0.75, 0.5)
            check(
                f"SHIFT+{label} is still the EQ, not a stem level {name}",
                turned[0] != start and turned[1] == [1.0] * 4 and eqs(m, d) == start,
                (start, turned, eqs(m, d)),
            )


def eq_stem_levels(m: Mixxx, mapping: str) -> None:
    """extended: SHIFT+EQ sets stem volumes, each way with its own pickup."""
    for d in DECKS:
        name = f"(deck {d.n})"
        stop(m)
        for label, cc, numbers in BANDS:
            m.sweep(d.cc, cc, 0.5, 0.5)
            flat = eqs(m, d)
            full = [1.0] * 4
            check(
                f"stem levels start full {name}", volumes(m, d) == full, volumes(m, d)
            )

            with shift(m, d):
                m.sweep(d.cc, cc, 0.5, 0.7)
                early = volumes(m, d), eqs(m, d)
                m.sweep(d.cc, cc, 0.7, 1.0)
                m.sweep(d.cc, cc, 1.0, 0.3)
                down = volumes(m, d), eqs(m, d)
            check(
                f"SHIFT+{label} does nothing until it reaches the stem level {name}",
                early == (full, flat),
                early,
            )
            wanted = [0.3 if n in numbers else 1.0 for n in NUMBERS]
            check(
                f"SHIFT+{label} sets the level of stems {numbers} and not the EQ {name}",
                all(abs(a - b) < 0.02 for a, b in zip(down[0], wanted))
                and down[1] == flat,
                down,
            )
            low = down[0]

            m.sweep(d.cc, cc, 0.3, 0.35)
            early = volumes(m, d), eqs(m, d)
            m.sweep(d.cc, cc, 0.35, 0.5)
            m.sweep(d.cc, cc, 0.5, 0.75)
            turned = volumes(m, d), eqs(m, d)
            m.sweep(d.cc, cc, 0.75, 0.5)
            check(
                f"{label} without SHIFT waits for the EQ, then moves only it {name}",
                early == (low, flat)
                and turned[0] == low
                and turned[1] != flat
                and eqs(m, d) == flat,
                (early, turned, eqs(m, d)),
            )

            with shift(m, d):
                m.sweep(d.cc, cc, 0.5, 0.45)
                early = volumes(m, d)
                m.sweep(d.cc, cc, 0.45, 0.3)
                m.sweep(d.cc, cc, 0.3, 1.0)
            check(
                f"SHIFT+{label} picks the stem level up again and restores it {name}",
                early == low and volumes(m, d) == full and eqs(m, d) == flat,
                (early, volumes(m, d), eqs(m, d)),
            )
            m.sweep(d.cc, cc, 0.5, 0.5)

            with shift(m, d.other):
                m.sweep(d.cc, cc, 0.5, 0.75)
                turned = volumes(m, d), eqs(m, d)
                m.sweep(d.cc, cc, 0.75, 0.5)
            check(
                f"the other deck's SHIFT leaves {label} an EQ knob {name}",
                turned[0] == full and turned[1] != flat and eqs(m, d) == flat,
                (turned, eqs(m, d)),
            )


SECTIONS = [
    ("stems_loaded", {"built-in", "extended"}, loaded),
    ("stem_mute_pads", {"built-in", "extended"}, mute_pads),
    ("stem_fx_pads", {"built-in"}, fx_pads),
    ("stem_solo_pads", {"extended"}, solo_pads),
    ("stem_eq_built_in", {"built-in"}, eq_knobs),
    ("stem_eq_levels", {"extended"}, eq_stem_levels),
]
