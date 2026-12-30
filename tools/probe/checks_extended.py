"""Extended only: PAD FX, keyboard pads without stems, shifted pads and Beat FX.

Beat FX picks chain presets by position, so the contents checks expect 01_ to 14_ to be at the
top of Preferences > Effects, in order (mappings/README.md).
"""

from checks_extra import no_cues
from mixxx import DECKS, Deck, Mixxx, check, held, note, seek_middle, shift, stop

FX, FX2, KNOB, KNOB2 = 0x94, 0x95, 0xB4, 0xB5
SELECT, SHIFT_SELECT, LEFT, RIGHT = 0x63, 0x64, 0x4A, 0x4B
ON, SHIFT_ON, LEVEL, LEVEL_LSB = 0x47, 0x43, 0x02, 0x22
HOTCUE, JUMP, LOOP, KEYBOARD, KEYSHIFT = 0x1B, 0x20, 0x6D, 0x69, 0x6F
PADFX1, PADFX2 = 0x1E, 0x6B


def unit_name(number: int) -> str:
    return f"[EffectRack1_EffectUnit{number}]"


def slot_name(unit: int, slot: int) -> str:
    return f"[EffectRack1_EffectUnit{unit}_Effect{slot}]"


WATCH = [[unit_name(u), "loaded_chain_preset"] for u in (1, 2)]
for _deck in (1, 2):
    WATCH.append([f"[Channel{_deck}]", "stem_count"])
    for _stem in (1, 2, 3, 4):
        _group = f"[Channel{_deck}_Stem{_stem}]"
        WATCH.append([_group, "mute"])
        WATCH.append([f"[QuickEffectRack1_{_group}]", "enabled"])
        WATCH.append([f"[QuickEffectRack1_{_group}]", "loaded_chain_preset"])


def hot_cue_mode(m: Mixxx, d: Deck) -> None:
    """Back to HOT CUE by way of BEAT JUMP, so the cue bank does not change."""
    m.press(d.note, JUMP)
    m.press(d.note, HOTCUE)


# An effect unit is [enabled, routed to deck 1, routed to deck 2, slot 1, slot 2, slot 3].
ENABLED, ROUTE, SLOT = 0, {1: 1, 2: 2}, (3, 4, 5)


def units(m: Mixxx) -> dict[int, list[int]]:
    return {
        u: [int(m.get(unit_name(u), "enabled"))]
        + [int(m.get(unit_name(u), f"group_[Channel{c}]_enable")) for c in (1, 2)]
        + [int(m.get(slot_name(u, s), "enabled")) for s in (1, 2, 3)]
        for u in (1, 2, 3, 4)
    }


def set_units(m: Mixxx, target: dict[int, list[int]]) -> None:
    """Puts the effect units in a wanted state with the PAD FX pads."""
    touched = set()
    for u, wanted in target.items():
        if units(m)[u] == wanted:
            continue
        deck = DECKS[(u - 1) % 2]
        mode, base = (PADFX1, 0x10) if u <= 2 else (PADFX2, 0x50)
        m.press(deck.note, mode)
        touched.add(deck)
        # Slots first: switching one on also switches the unit and its routing on.
        for place, pad in (
            (SLOT[0], 0),
            (SLOT[1], 1),
            (SLOT[2], 2),
            (ENABLED, 3),
            (ROUTE[deck.n], 4),
            (ROUTE[deck.other.n], 5),
        ):
            if units(m)[u][place] != wanted[place]:
                m.press(deck.pad, base + pad)
    for deck in touched:
        hot_cue_mode(m, deck)


def after_pad(before: list[int], d: Deck, pad: int) -> list[int]:
    """What PAD FX pad 1-8 of the extended script does to its unit."""
    state = list(before)
    own, other = ROUTE[d.n], ROUTE[d.other.n]
    if pad <= 3:
        state[SLOT[pad - 1]] ^= 1
        if state[SLOT[pad - 1]]:
            state[ENABLED] = state[own] = 1
    elif pad == 4:
        state[ENABLED] ^= 1
    elif pad == 5:
        state[own] ^= 1
    elif pad == 6:
        state[other] ^= 1
    elif pad == 8:
        on = int(not all(state[i] for i in (ENABLED, *SLOT)))
        for i in (ENABLED, own, *SLOT):
            state[i] = on
    return state


def pad_lights(state: list[int], d: Deck) -> list[int]:
    slots = [state[i] for i in SLOT]
    return [
        *slots,
        state[ENABLED],
        state[ROUTE[d.n]],
        state[ROUTE[d.other.n]],
        0,
        int(any(slots)),
    ]


# Each pad both ways, from a unit that is off, and pad 8 from partly and fully on.
PAD_ORDER = [1, 1, 4, 5, 2, 2, 4, 5, 3, 3, 4, 4, 5, 5, 6, 6, 7, 1, 8, 8, 7]


def pad_fx(m: Mixxx, d: Deck) -> None:
    stop(m)
    found = units(m)
    for bank, mode, base, u in ((1, PADFX1, 0x10, d.n), (2, PADFX2, 0x50, d.n + 2)):
        for shifted in (False, True):
            label = f"{'SHIFT+' if shifted else ''}PAD FX {bank}"
            set_units(m, {u: [0] * 6})
            m.press(d.note, mode)
            status = d.shift_pad if shifted else d.pad
            for step, pad in enumerate(PAD_ORDER):
                before = units(m)
                expected = {**before, u: after_pad(before[u], d, pad)}
                if shifted:
                    with shift(m, d):
                        m.press(status, base + pad - 1, 0.45)
                else:
                    m.press(status, base + pad - 1, 0.45)
                now = units(m)
                check(
                    f"{label} pad {pad}, step {step + 1} (deck {d.n})",
                    now == expected,
                    {"before": before, "expected": expected[u], "now": now},
                )
                lights = [
                    [int(m.led(s, base + i) > 0) for i in range(8)]
                    for s in (d.pad, d.shift_pad)
                ]
                check(
                    f"{label} pad lights show the unit after step {step + 1} (deck {d.n})",
                    lights == [pad_lights(now[u], d)] * 2,
                    (pad_lights(now[u], d), lights),
                )
            hot_cue_mode(m, d)
    set_units(m, found)
    check(f"PAD FX units are left as found (deck {d.n})", units(m) == found, units(m))


def deck_state(m: Mixxx, d: Deck) -> dict:
    """Everything a pad could plausibly change on a deck."""
    state: dict = {
        control: d.get(m, control)
        for control in (
            "play",
            "pitch",
            "pitch_adjust",
            "beatjump_size",
            "beatloop_size",
            "loop_enabled",
            "loop_start_position",
            "loop_end_position",
            "slip_enabled",
            "reverse",
            "sync_enabled",
        )
    }
    state["playposition"] = round(d.get(m, "playposition"), 3)
    state["hotcues"] = [d.get(m, f"hotcue_{i}_position") for i in range(1, 9)]
    for stem in (1, 2, 3, 4):
        group = f"[Channel{d.n}_Stem{stem}]"
        rack = f"[QuickEffectRack1_{group}]"
        state[group] = (
            m.get(group, "mute"),
            m.get(rack, "enabled"),
            m.get(rack, "loaded_chain_preset"),
        )
    rack = f"[QuickEffectRack1_{d.group}]"
    state["filter"] = (
        m.get(rack, "enabled"),
        m.get(rack, "loaded_chain_preset"),
        m.get(rack, "super1"),
    )
    state["units"] = units(m)
    return state


def differences(before: dict, after: dict) -> dict:
    return {k: (v, after[k]) for k, v in before.items() if after[k] != v}


def keyboard_without_stems(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    if not no_cues(m, d, range(1, 9)):
        return
    m.press(d.pad, 0)  # a cue, so that Basic's pitch play would have something to do
    check(
        f"a hot cue is set before the keyboard pads {name}",
        d.get(m, "hotcue_1_position") >= 0 and d.get(m, "stem_count") == 0,
        (d.get(m, "hotcue_1_position"), d.get(m, "stem_count")),
    )
    m.press(d.note, 0x48)  # away from the cue
    m.press(d.note, KEYBOARD)
    before = deck_state(m, d)
    for shifted, status in ((False, d.pad), (True, d.shift_pad)):
        for pad in range(8):
            if shifted:
                m.send(d.note, 0x3F, 0x7F, 0.1)
            with held(m, status, 0x40 + pad):
                during = differences(before, deck_state(m, d))
            if shifted:
                m.send(d.note, 0x3F, 0, 0.1)
            after = differences(before, deck_state(m, d))
            check(
                f"{'SHIFT+' if shifted else ''}KEYBOARD pad {pad + 1} does nothing "
                f"without stems {name}",
                not during and not after,
                {"held": during, "released": after},
            )
    hot_cue_mode(m, d)
    with shift(m, d):
        m.press(d.shift_pad, 0, 0.5)
    check(f"the keyboard test cue is removed {name}", d.get(m, "hotcue_1_position") < 0)


def shifted_hot_cue_pads(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    hot_cue_mode(m, d)
    if not no_cues(m, d, range(1, 9)):
        return

    def cues() -> list[float]:
        return [d.get(m, f"hotcue_{i}_position") for i in range(1, 9)]

    for pad in range(8):
        m.press(d.pad, pad)
    check(f"all eight hot cues are set {name}", min(cues()) >= 0, cues())
    for pad in range(8):
        for empty in (False, True):
            before, here = cues(), d.get(m, "playposition")
            with shift(m, d):
                m.press(d.shift_pad, pad, 0.5)
            expected = list(before)
            expected[pad] = -1
            check(
                f"SHIFT+HOT CUE pad {pad + 1} "
                f"{'does nothing when empty' if empty else 'deletes only its cue'} {name}",
                cues() == expected
                and abs(d.get(m, "playposition") - here) < 0.001
                and not d.get(m, "play"),
                (before, cues()),
            )


def shifted_jump_and_loop_pads(m: Mixxx, d: Deck) -> None:
    """Extended binds nothing here, but a real FLX4 sends these notes."""
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    for label, mode, base in (("BEAT JUMP", JUMP, 0x20), ("BEAT LOOP", LOOP, 0x60)):
        m.press(d.note, mode)
        before = deck_state(m, d)
        for pad in range(8):
            with shift(m, d):
                m.press(d.shift_pad, base + pad, 0.5)
            changed = differences(before, deck_state(m, d))
            check(
                f"SHIFT+{label} pad {pad + 1} does nothing {name}",
                not changed,
                changed,
            )
    hot_cue_mode(m, d)


def shifted_key_shift_pads(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    m.press(d.note, KEYSHIFT)
    m.press(d.pad, 0x73, 0.6)  # +7, so that a reset or another step would show
    before = deck_state(m, d)
    check(
        f"KEY SHIFT pad 4 raises the key before the shifted pads {name}",
        abs(before["pitch_adjust"] - 7) < 0.01,
        before["pitch_adjust"],
    )
    for pad in range(8):
        with shift(m, d):
            m.press(d.shift_pad, 0x70 + pad, 0.5)
        changed = differences(before, deck_state(m, d))
        check(
            f"SHIFT+KEY SHIFT pad {pad + 1} does nothing {name}",
            not changed,
            changed,
        )
    m.press(d.pad, 0x74, 0.6)
    check(
        f"KEY SHIFT pad 5 returns to the original key {name}",
        abs(d.get(m, "pitch_adjust")) < 0.01,
        d.get(m, "pitch_adjust"),
    )
    hot_cue_mode(m, d)


def switches(m: Mixxx, one: int, two: int) -> None:
    """The Beat FX channel switch, as the hardware reports its three positions."""
    m.send(FX, 0x10, 0x7F if one else 0, 0.1)
    m.send(FX2, 0x11, 0x7F if two else 0, 0.5)


# The type and variant behind each preset position, and the script's order of types.
ECHO, REVERB, TRANS, FLANGER, PHASER = "Echo", "Reverb", "Trans", "Flanger", "Phaser"
# position: (type, loaded slots, slot and parameter that tell variants apart, value)
PRESETS = {
    0: (ECHO, [1, 1, 0], 2, 1, 0.25),
    1: (ECHO, [1, 1, 0], 2, 1, 0.5),
    2: (ECHO, [1, 1, 0], 2, 1, 1),
    3: (ECHO, [1, 1, 0], 2, 1, 2),
    4: (ECHO, [1, 1, 0], 2, 1, 4),
    5: (REVERB, [1, 1, 0], 2, 2, 0.72),
    6: (REVERB, [1, 1, 0], 2, 2, 0.65),
    7: (TRANS, [1, 0, 0], 1, 2, 4),
    8: (TRANS, [1, 0, 0], 1, 2, 2),
    9: (TRANS, [1, 0, 0], 1, 2, 1),
    10: (TRANS, [1, 0, 0], 1, 2, 0.5),
    11: (TRANS, [1, 0, 0], 1, 2, 0.25),
    12: (FLANGER, [1, 0, 0], 1, 1, 8),
    13: (PHASER, [1, 0, 0], 1, 1, 1),
}


def chain_positions(m: Mixxx) -> list[int]:
    return [int(m.get(unit_name(u), "loaded_chain_preset")) for u in (1, 2)]


def beat_fx_selection(m: Mixxx) -> None:
    stop(m)
    for _ in range(5):  # the script starts on Echo 1 beat, its third preset
        if chain_positions(m)[0] == 3:
            break
        m.press(FX, SELECT, 0.8)
    check(
        "Beat FX starts on the 1 beat echo on both units",
        chain_positions(m) == [3, 3],
        chain_positions(m),
    )
    effects: dict[str, set[int]] = {}
    checked: set[int] = set()

    def contents(preset: int) -> None:
        if preset in checked:
            return
        checked.add(preset)
        kind, loaded, slot, parameter, value = PRESETS[preset]
        for u in (1, 2):
            name = f"preset {preset + 1} ({kind} {value}) on unit {u}"
            have = [int(m.get(slot_name(u, s), "loaded")) for s in (1, 2, 3)]
            got = m.get(slot_name(u, slot), f"parameter{parameter}")
            # Mixxx's echo stops at 2 beats, so the 4 beat echo preset may be cut to that.
            allowed = [value, 2] if preset == 4 else [value]
            check(
                f"Beat FX {name} has its effects and setting",
                have == loaded and any(abs(got - a) < 0.01 for a in allowed),
                (have, got),
            )
            if preset == 4:
                note(f"Beat FX {name} delay in beats", got)
            effects.setdefault(kind, set()).add(
                int(m.get(slot_name(u, slot), "loaded_effect"))
            )

    def step(status: int, button: int, preset: int, label: str) -> None:
        before = units(m), m.get(unit_name(1), "focused_effect")
        if button == SHIFT_SELECT:
            with shift(m):
                m.press(status, button, 0.8)
        else:
            m.press(status, button, 0.8)
        check(
            f"Beat FX {label} loads preset {preset + 1} on both units",
            chain_positions(m) == [preset + 1] * 2,
            chain_positions(m),
        )
        check(
            f"Beat FX {label} changes no switch or focus",
            (units(m), m.get(unit_name(1), "focused_effect")) == before,
            (before, units(m)),
        )
        if chain_positions(m) == [preset + 1] * 2:
            contents(preset)

    contents(2)

    def arrows(presses: list[tuple[int, int]]) -> None:
        for count, (button, preset) in enumerate(presses):
            side = "LEFT" if button == LEFT else "RIGHT"
            kind = PRESETS[preset][0]
            step(FX, button, preset, f"BEAT {side} in {kind} (press {count + 1})")

    left = [(LEFT, p) for p in (1, 0, 0)]
    arrows(left + [(RIGHT, p) for p in (1, 2, 3, 4, 4)] + [(LEFT, 3), (LEFT, 2)])
    step(FX, SELECT, 5, "SELECT from Echo")
    arrows([(LEFT, 5), (RIGHT, 6), (RIGHT, 6), (LEFT, 5)])
    step(FX, SELECT, 9, "SELECT from Reverb")
    arrows([(RIGHT, p) for p in (10, 11, 11)])
    arrows([(LEFT, p) for p in (10, 9, 8, 7, 7)])
    step(FX, SELECT, 12, "SELECT from Trans")
    arrows([(LEFT, 12), (RIGHT, 12)])
    step(FX, SELECT, 13, "SELECT from Flanger")
    arrows([(LEFT, 13), (RIGHT, 13)])
    step(FX, SELECT, 2, "SELECT from Phaser")
    for preset, label in (
        (13, "from Echo"),
        (12, "from Phaser"),
        (9, "from Flanger"),
        (5, "from Trans"),
        (2, "from Reverb"),
    ):
        step(FX, SHIFT_SELECT, preset, f"SHIFT+SELECT {label}")

    ids = [sorted(v) for v in effects.values()]
    check(
        "each Beat FX type loads its own effect",
        len(ids) == 5
        and all(len(v) == 1 for v in ids)
        and len({v[0] for v in ids}) == 5,
        effects,
    )
    # Notes a real FLX4 may send that Extended does not bind.
    for status, button, shifted in (
        (FX, 0x66, True),
        (FX, 0x6B, True),
        (FX2, SELECT, False),
        (FX2, SHIFT_SELECT, True),
        (FX2, LEFT, False),
        (FX2, RIGHT, False),
    ):
        before = chain_positions(m), units(m)
        if shifted:
            with shift(m):
                m.press(status, button, 0.6)
        else:
            m.press(status, button, 0.6)
        check(
            f"unbound Beat FX note {status:02X}:{button:02X} does nothing",
            (chain_positions(m), units(m)) == before,
            (before, chain_positions(m), units(m)),
        )


def routed(state: dict, one: int, two: int) -> dict:
    """Unit 1 carries deck 1 and unit 2 deck 2, as far as the switch selects them."""
    out = {u: list(v) for u, v in state.items()}
    out[1][1], out[1][2] = one, 0
    out[2][1], out[2][2] = 0, two
    return out


def after_on(state: dict, targets: list[int], on: bool) -> dict:
    out = {u: list(v) for u, v in state.items()}
    for u in targets:
        for i in (ENABLED, ROUTE[u], *SLOT):
            out[u][i] = int(on)
    return out


def beat_fx_switches_and_on(m: Mixxx) -> None:
    stop(m)
    found = units(m)
    for one, two, label in ((1, 0, "CH1"), (0, 1, "CH2"), (0, 0, "off"), (1, 1, "1&2")):
        before = units(m)
        switches(m, one, two)
        check(
            f"the Beat FX channel switch at {label} routes the units",
            units(m) == routed(before, one, two),
            (before, units(m)),
        )

    def press(status: int, button: int) -> None:
        if button == SHIFT_ON:
            with shift(m):
                m.press(status, button, 0.6)
        else:
            m.press(status, button, 0.6)

    for one, two, label in ((1, 1, "1&2"), (1, 0, "CH1"), (0, 1, "CH2"), (0, 0, "off")):
        set_units(m, {u: [found[u][0], 0, 0, 0, 0, 0] for u in (1, 2)})
        switches(m, one, two)
        targets = [u for u, assigned in ((1, one), (2, two)) if assigned]
        for status in (FX, FX2):
            for button, on, what in (
                (ON, True, "ON switches them on"),
                (ON, False, "ON again switches them off"),
                (ON, True, "ON switches them on once more"),
                (SHIFT_ON, False, "SHIFT+ON switches them off"),
                (SHIFT_ON, False, "SHIFT+ON again keeps them off"),
            ):
                expected = after_on(units(m), targets, on)
                press(status, button)
                check(
                    f"Beat FX {what} (switch {label}, status {status:02X})",
                    units(m) == expected,
                    (expected, units(m)),
                )
                lit = [m.led(s, ON) > 0 for s in (FX, FX2)]
                check(
                    f"Beat FX ON lights follow: {what} (switch {label}, {status:02X})",
                    lit == [bool(targets) and on] * 2,
                    lit,
                )

    switches(m, 1, 1)
    set_units(m, {1: [0, 1, 0, 1, 0, 0], 2: [0, 0, 1, 0, 0, 0]})
    expected = after_on(units(m), [1, 2], False)
    press(FX, ON)
    check(
        "Beat FX ON with a single effect running switches everything off",
        units(m) == expected,
        (expected, units(m)),
    )
    set_units(m, found)
    switches(m, found[1][1], found[2][2])
    check("Beat FX units are left as found", units(m) == found, (found, units(m)))


def beat_fx_level(m: Mixxx) -> None:
    stop(m)
    routes = units(m)[1][1], units(m)[2][2]

    def values() -> dict:
        return {
            (u, key): m.get(unit_name(u), key)
            for u in (1, 2, 3, 4)
            for key in ("super1", "mix")
        }

    found = values()

    def expect(label: str, before: dict, key: str, targets: list, value: float) -> None:
        now = values()
        ok = all(
            abs(now[k] - value) < 0.002
            if k[0] in targets and k[1] == key
            else abs(now[k] - before[k]) < 0.0001
            for k in now
        )
        check(label, ok, (value, before, now))

    for one, two, label in ((1, 1, "1&2"), (1, 0, "CH1"), (0, 1, "CH2")):
        switches(m, one, two)
        targets = [u for u, assigned in ((1, one), (2, two)) if assigned]
        for status, end in ((KNOB, 0.3), (KNOB2, 0.7)):
            for shifted, key, deck in (
                (False, "super1", DECKS[0]),
                (True, "mix", DECKS[0]),
                (True, "mix", DECKS[1]),
            ):
                name = (
                    f"{'SHIFT+' if shifted else ''}Beat FX LEVEL "
                    f"(switch {label}, status {status:02X}, SHIFT of deck {deck.n})"
                )
                goal = end if deck.n == 1 else end - 0.15
                if shifted:
                    m.send(deck.note, 0x3F, 0x7F, 0.1)
                before = values()
                # A full swing, so that soft takeover has picked the knob up.
                m.sweep(status, LEVEL, 0.0, 1.0)
                m.sweep(status, LEVEL, 1.0, goal)
                expect(f"{name} sets {key}", before, key, targets, goal)
                raw = round(goal * 16383)
                fine = (raw & 0x7F) ^ 0x40
                before = values()
                m.send(status, LEVEL_LSB, fine, 0.5)
                expect(
                    f"{name} fine byte alone moves {key}",
                    before,
                    key,
                    targets,
                    ((raw & ~0x7F) | fine) / 16383,
                )
                if shifted:
                    m.send(deck.note, 0x3F, 0, 0.1)

    switches(m, 1, 1)
    m.sweep(KNOB, LEVEL, 0.0, 1.0)
    m.sweep(KNOB, LEVEL, 1.0, found[(1, "super1")])
    with shift(m):
        m.sweep(KNOB, LEVEL, 0.0, 1.0)
        m.sweep(KNOB, LEVEL, 1.0, found[(1, "mix")])
    switches(m, *routes)


def per_deck(function):
    def run(m: Mixxx, _mapping: str) -> None:
        for deck in DECKS:
            function(m, deck)

    return run


EXTENDED = {"extended"}
SECTIONS = [
    ("extended_pad_fx", EXTENDED, per_deck(pad_fx)),
    ("extended_keyboard", EXTENDED, per_deck(keyboard_without_stems)),
    ("extended_shift_hot_cue", EXTENDED, per_deck(shifted_hot_cue_pads)),
    ("extended_shift_jump_loop", EXTENDED, per_deck(shifted_jump_and_loop_pads)),
    ("extended_shift_key_shift", EXTENDED, per_deck(shifted_key_shift_pads)),
    ("extended_beat_fx_select", EXTENDED, lambda m, _: beat_fx_selection(m)),
    ("extended_beat_fx_on", EXTENDED, lambda m, _: beat_fx_switches_and_on(m)),
    ("extended_beat_fx_level", EXTENDED, lambda m, _: beat_fx_level(m)),
]
