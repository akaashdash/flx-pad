"""Checks for the mixer, the effects, the library and the sampler."""

import os
import subprocess
import time

from mixxx import (
    DECKS,
    Deck,
    Front,
    Mixxx,
    check,
    held,
    note,
    seek_middle,
    shift,
    stop,
)

MIXER, MIXER_CC, FX, FX_CC = 0x96, 0xB6, 0x94, 0xB4
SELECT, SHIFT_SELECT, ON, SHIFT_ON, LEVEL = 0x63, 0x64, 0x47, 0x43, 0x02
LEFT, RIGHT, SHIFT_FX_LEFT, SHIFT_FX_RIGHT = 0x4A, 0x4B, 0x66, 0x6B
UNITS = [f"[EffectRack1_EffectUnit{u}]" for u in (1, 2, 3, 4)]


def slot_of(unit: str, number: int) -> str:
    return f"{unit[:-1]}_Effect{number}]"


def master(m: Mixxx, mapping: str) -> None:
    m.sweep(MIXER_CC, 0x1F, 0.5, 1.0)
    right = m.get("[Master]", "crossfader")
    m.sweep(MIXER_CC, 0x1F, 1.0, 0.0)
    left = m.get("[Master]", "crossfader")
    m.sweep(MIXER_CC, 0x1F, 0.0, 0.5)
    check("crossfader moves both ways", right > 0.9 and left < -0.9, (left, right))
    m.sweep(MIXER_CC, 0x0C, 0.5, 0.8)
    mix = m.get("[Master]", "headMix")
    m.sweep(MIXER_CC, 0x0C, 0.8, 0.5)
    check("HEAD MIX knob moves", mix > 0.3, mix)
    if mapping == "rekordbox":
        for cc, key, label in ((0x08, "gain", "MASTER"), (0x0D, "headGain", "PHONES")):
            m.sweep(MIXER_CC, cc, 0.5, 0.4)
            low = m.get("[Master]", key)
            m.sweep(MIXER_CC, cc, 0.4, 0.5)
            check(
                f"{label} knob changes its level",
                low < m.get("[Master]", key),
                (low, m.get("[Master]", key)),
            )


def smart_cfx(m: Mixxx, mapping: str) -> None:
    racks = [f"[QuickEffectRack1_{d.group}]" for d in DECKS]

    def state(control: str) -> list[float]:
        return [m.get(rack, control) for rack in racks]

    before = state("enabled")
    m.press(MIXER, 0x00, 0.5)
    after = state("enabled")
    if mapping == "built-in":
        check(
            "SMART CFX does nothing in Mixxx's own mapping",
            before == after,
            (before, after),
        )
        return
    m.press(MIXER, 0x00, 0.5)
    check(
        "SMART CFX switches the filters off and on for both decks",
        after != before and len(set(after)) == 1 and state("enabled") == before,
        (before, after, state("enabled")),
    )
    preset = state("loaded_chain_preset")
    with shift(m):
        m.press(MIXER, 0x08, 0.8)
    check(
        "SHIFT+SMART CFX changes the filter effect",
        all(a != b for a, b in zip(preset, state("loaded_chain_preset"))),
        (preset, state("loaded_chain_preset")),
    )


def beat_fx(m: Mixxx, mapping: str) -> None:
    """Mixxx's mapping and rekordbox-style: effect unit 1."""
    unit = UNITS[0]
    for deck, status, button in ((1, 0x94, 0x10), (2, 0x95, 0x11)):
        routed = f"group_[Channel{deck}]_enable"
        m.send(status, button, 0x7F, 0.5)
        on = m.get(unit, routed)
        m.send(status, button, 0, 0.5)
        check(
            f"the CH{deck} switch routes Beat FX to deck {deck}",
            on == 1 and m.get(unit, routed) == 0,
            on,
        )

    if mapping == "built-in":
        if not m.get(unit, "focused_effect"):
            before = [
                m.get(slot_of(unit, i), c)
                for i in (1, 2, 3)
                for c in ("loaded_effect", "enabled")
            ]
            m.press(FX, SELECT, 0.6)
            m.press(FX, ON)
            check(
                "with no slot focused, SELECT and ON do nothing until a BEAT arrow is pressed",
                before
                == [
                    m.get(slot_of(unit, i), c)
                    for i in (1, 2, 3)
                    for c in ("loaded_effect", "enabled")
                ],
            )
            m.press(FX, RIGHT)
    slot = slot_of(unit, int(m.get(unit, "focused_effect")) or 1)
    if not m.get(slot, "loaded_effect"):
        m.press(FX, SELECT, 0.6)  # an empty slot is skipped on the way back
    first = m.get(slot, "loaded_effect")
    m.press(FX, SELECT, 0.6)
    second = m.get(slot, "loaded_effect")
    with shift(m):
        m.press(FX, SHIFT_SELECT, 0.6)
    check(
        "FX SELECT picks the next effect, SHIFT the previous one",
        second != first == m.get(slot, "loaded_effect"),
        (first, second, m.get(slot, "loaded_effect")),
    )

    before = m.get(slot, "enabled")
    m.press(FX, ON)
    flipped = m.get(slot, "enabled")
    m.press(FX, ON)
    check(
        "Beat FX ON toggles the effect",
        flipped != before == m.get(slot, "enabled"),
        (before, flipped),
    )

    def fx_state() -> tuple:
        return (
            [m.get(slot_of(unit, i), "enabled") for i in (1, 2, 3)],
            m.get(unit, "mix"),
        )

    if not m.get(slot, "enabled"):
        m.press(FX, ON, 0.6)
    for value in (
        127,
        100,
        127,
    ):  # tell Mixxx where the LEVEL knob is, as the app does on connecting
        m.send(FX_CC, LEVEL, value, 0.3)
    before = fx_state()
    with shift(m):
        m.press(FX, SHIFT_ON, 0.8)
    after = fx_state()
    check(
        "SHIFT+ON switches every Beat FX off",
        after == ([0, 0, 0], 0),
        {"before": before, "after": after},
    )

    values = []
    for value in (0, 40, 80, 127, 0):
        m.send(FX_CC, LEVEL, value, 0.3)
        values.append(m.get(unit, "mix"))
    check(
        "Beat FX LEVEL changes the mix", max(values) > 0.9 and values[-1] < 0.1, values
    )
    values = []
    with shift(m):
        for value in (0, 40, 80, 127, 64):
            m.send(FX_CC, LEVEL, value, 0.3)
            values.append(m.get(slot, "meta"))
    check(
        "SHIFT+LEVEL changes the effect's own knob",
        max(values) - min(values) > 0.5,
        values,
    )


def beat_fx_built_in_arrows(m: Mixxx) -> None:
    unit = UNITS[0]
    focus = m.get(unit, "focused_effect")
    m.press(FX, RIGHT)
    moved = m.get(unit, "focused_effect")
    m.press(FX, LEFT)
    check(
        "Beat FX arrows move between slots",
        moved != focus == m.get(unit, "focused_effect"),
        (focus, moved),
    )


def beat_fx_rekordbox_arrows(m: Mixxx) -> None:
    unit = UNITS[0]
    slot = slot_of(unit, int(m.get(unit, "focused_effect")) or 1)
    for _ in range(40):  # find the echo, which has a time setting
        if int(m.get(slot, "loaded_effect")) == 15:
            break
        m.press(FX, SELECT, 0.45)
    before = m.get(slot, "parameter1")
    m.press(FX, RIGHT)
    doubled = m.get(slot, "parameter1")
    m.press(FX, LEFT)
    check(
        "BEAT arrows double and halve the effect time",
        abs(doubled - before * 2) < 0.01
        and abs(m.get(slot, "parameter1") - before) < 0.01,
        (before, doubled, m.get(slot, "parameter1")),
    )
    focus = m.get(unit, "focused_effect")
    with shift(m):
        m.press(FX, SHIFT_FX_RIGHT)
        moved = m.get(unit, "focused_effect")
        m.press(FX, SHIFT_FX_LEFT)
    check(
        "SHIFT+BEAT arrows move between slots",
        moved != focus == m.get(unit, "focused_effect"),
        (focus, moved),
    )


def beat_fx_extended(m: Mixxx) -> None:
    """Extended picks effects from presets that are not installed, so only the rest is checked."""

    def values(control: str) -> list[float]:
        return [m.get(unit, control) for unit in UNITS]

    def slots() -> list[float]:
        return [m.get(slot_of(unit, i), "enabled") for unit in UNITS for i in (1, 2, 3)]

    for deck, status, button in ((1, 0x94, 0x10), (2, 0x95, 0x11)):
        m.send(status, button, 0x7F, 0.6)
        on = sum(values(f"group_[Channel{deck}]_enable"))
        m.send(status, button, 0, 0.6)
        off = sum(values(f"group_[Channel{deck}]_enable"))
        check(f"the CH{deck} switch routes Beat FX to deck {deck}", on > off, (on, off))
    m.send(0x94, 0x10, 0x7F, 0.6)
    before = slots()
    m.press(FX, ON, 0.6)
    after = slots()
    m.press(FX, ON, 0.6)
    check(
        "Beat FX ON switches effects on and off",
        after != before,
        (sum(before), sum(after), sum(slots())),
    )
    if not any(slots()):
        m.press(FX, ON, 0.6)
    with shift(m):
        m.press(FX, SHIFT_ON, 0.6)
    check(
        "SHIFT+ON switches Beat FX off",
        sum(slots()) < max(sum(after), sum(before), 1),
        slots(),
    )
    for label, shifted, control in (
        ("LEVEL", False, "super1"),
        ("SHIFT+LEVEL", True, "mix"),
    ):
        seen = []
        if shifted:
            m.send(0x90, 0x3F, 0x7F, 0.1)
        for value in (0, 127, 20, 90):
            m.send(FX_CC, LEVEL, value, 0.4)
            seen.append(tuple(values(control)))
        if shifted:
            m.send(0x90, 0x3F, 0, 0.1)
        check(
            f"Beat FX {label} changes the effect's {control}", len(set(seen)) > 1, seen
        )
    m.send(0x94, 0x10, 0, 0.4)


# Effect each held rekordbox PAD FX pad should load, and its first parameter.
PAD_FX = {
    0x10: ("echo", 0.25),
    0x11: ("echo", 0.5),
    0x12: ("echo", 1),
    0x13: ("reverb", 0.75),
    0x14: ("flanger", 4),
    0x15: ("phaser", 2),
    0x16: ("filter", 800),
    0x17: ("bitcrusher", 6),
    0x54: ("tremolo", 1),
    0x55: ("tremolo", 1),
}


def pad_fx_rekordbox(m: Mixxx, d: Deck) -> None:
    unit = f"[EffectRack1_EffectUnit{d.n + 1}]"
    slot = slot_of(unit, 1)
    name = f"(deck {d.n})"
    stop(m)
    seek_middle(m, d)
    m.press(d.note, 0x0B, 0.5)
    m.press(d.note, 0x1E)
    loaded = {}
    for pad, (effect, first) in PAD_FX.items():
        if pad == 0x54:
            m.press(d.note, 0x6B)
        with held(m, d.pad, pad, 0.6):
            number, value = m.get(slot, "loaded_effect"), m.get(slot, "parameter1")
            on = (
                m.get(slot, "enabled"),
                m.get(unit, f"group_{d.group}_enable"),
                m.get(unit, f"group_{d.other.group}_enable"),
            )
        loaded.setdefault(effect, number)
        check(
            f"PAD FX pad {pad:#04x} loads {effect} {first} {name}",
            abs(value - first) < 0.02 * first,
            (number, value),
        )
        check(
            f"PAD FX pad {pad:#04x} is on for this deck only while held {name}",
            on == (1, 1, 0)
            and m.get(slot, "enabled") == 0
            and m.get(unit, f"group_{d.group}_enable") == 0,
            on,
        )
    check(
        f"each PAD FX effect is a different one {name}",
        len(set(loaded.values())) == len(loaded),
        loaded,
    )
    m.press(d.note, 0x6B)
    for pad, beats in zip(range(0x50, 0x54), ["1/16", "1/8", "1/4", "1/2"]):
        with held(m, d.pad, pad, 0.5):
            looping = d.get(m, "loop_enabled")
        check(
            f"loop roll {beats} loops only while held {name}",
            looping == 1 and d.get(m, "loop_enabled") == 0,
            looping,
        )

    def travel(seconds: float) -> float:
        before = d.get(m, "playposition")
        time.sleep(seconds)
        return d.get(m, "playposition") - before

    normal = travel(1.0)
    for pad, label, limit in ((0x56, "brake", 0.3), (0x57, "spinback", 0.5)):
        m.send(d.pad, pad, 0x7F, 1.5)
        stopped = travel(1.0)
        m.send(d.pad, pad, 0, 1.5)
        after = travel(1.0)
        check(
            f"{label} stops the music while held {name}",
            stopped < normal * limit,
            (normal, stopped),
        )
        check(
            f"releasing {label} carries on playing {name}",
            after > normal * 0.6,
            (normal, after),
        )
        if not d.get(m, "play"):
            m.press(d.note, 0x0B)
    # Held on, both come to a standstill: Mixxx pauses the deck there, and letting go plays again.
    for pad, label in ((0x56, "brake"), (0x57, "spinback")):
        seek_middle(m, d)
        if not d.get(m, "play"):
            m.press(d.note, 0x0B)
        time.sleep(0.5)
        start = d.get(m, "playposition") * d.get(m, "duration")
        m.send(d.pad, pad, 0x7F, 0.3)
        early = d.get(m, "scratch2")
        time.sleep(3.7)
        moved = d.get(m, "playposition") * d.get(m, "duration") - start
        still = travel(0.5)
        if label == "spinback":
            check(
                f"spinback starts backwards, slower than it began, and runs back 2 to 8 seconds {name}",
                -10 < early < -1 and -8 < moved < -2,
                (early, moved),
            )
        check(
            f"{label} held on comes to a standstill {name}",
            still == 0 and d.get(m, "scratch2") == 0,
            (still, d.get(m, "scratch2")),
        )
        m.send(d.pad, pad, 0, 0.5)
        after = travel(1.0)
        check(
            f"letting go of a {label} that came to a standstill plays again {name}",
            d.get(m, "play") == 1 and after > normal * 0.6,
            (d.get(m, "play"), normal, after),
        )
    stop(m)
    m.press(d.note, 0x1B)


def pad_fx_extended(m: Mixxx, d: Deck) -> None:
    name = f"(deck {d.n})"
    stop(m)
    for mode, base, number in ((0x1E, 0x10, d.n), (0x6B, 0x50, d.n + 2)):
        unit = UNITS[number - 1]
        m.press(d.note, mode)
        for pad in range(3):
            slot = slot_of(unit, pad + 1)
            before = m.get(slot, "enabled")
            m.press(d.pad, base + pad, 0.5)
            after = m.get(slot, "enabled")
            m.press(d.pad, base + pad, 0.5)
            check(
                f"PAD FX {base:#04x} pad {pad + 1} toggles effect {pad + 1} of unit {number} {name}",
                after != before == m.get(slot, "enabled"),
                (before, after),
            )
        for pad, control, what in (
            (3, "enabled", "the unit"),
            (4, f"group_{d.group}_enable", "this deck's routing"),
            (5, f"group_{d.other.group}_enable", "the other deck's routing"),
        ):
            before = m.get(unit, control)
            m.press(d.pad, base + pad, 0.5)
            after = m.get(unit, control)
            m.press(d.pad, base + pad, 0.5)
            check(
                f"PAD FX {base:#04x} pad {pad + 1} toggles {what} {name}",
                after != before == m.get(unit, control),
                (before, after),
            )
        slot = slot_of(unit, 1)
        before = m.get(slot, "enabled")
        with shift(m, d):
            m.press(d.shift_pad, base, 0.5)
            after = m.get(slot, "enabled")
            m.press(d.shift_pad, base, 0.5)
        check(
            f"SHIFT+PAD FX {base:#04x} pad 1 does the same {name}",
            after != before,
            (before, after),
        )
    m.press(d.note, 0x1B)


def bring_to_front() -> None:
    pid = os.environ.get("FLXPAD_MIXXX_PID")
    Front.take()  # held until the section ends
    script = 'tell application "Mixxx" to activate'
    if pid:  # by name, AppleScript cannot tell instances apart, and may start one more
        script = (
            'tell application "System Events" to set frontmost of '
            f"(first process whose unix id is {pid}) to true"
        )
    subprocess.run(["osascript", "-e", script], capture_output=True)
    time.sleep(1)


def frontmost() -> bool:
    if pid := os.environ.get("FLXPAD_MIXXX_PID"):
        bring_to_front()  # another instance may have had its turn since this one started
        front = subprocess.run(
            "lsappinfo info -only pid $(lsappinfo front)",
            shell=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return front.endswith(f"={pid}")
    name = subprocess.run(
        [
            "osascript",
            "-e",
            "name of application (path to frontmost application as text)",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return name == "Mixxx"


def load_another(m: Mixxx, d: Deck) -> bool:
    """Scrolls the library and presses LOAD until the deck holds a different track."""
    before = d.get(m, "track_samples")
    for _ in range(
        4
    ):  # BROWSE moves whatever has focus, so try again after each press of it
        for direction in (0x01, 0x01, 0x7F, 0x7F, 0x7F):
            m.send(MIXER_CC, 0x40, direction, 0.3)
            m.press(MIXER, 0x45 + d.n, 1.2)
            if d.get(m, "track_samples") != before:
                return True
        m.press(MIXER, 0x41)
    return False


def library(m: Mixxx, mapping: str) -> None:
    if not frontmost():
        note(
            "library and sampler",
            "SKIPPED: Mixxx only scrolls its list while its window is in front",
        )
        return
    stop(m)
    for d in DECKS:
        check(f"browse + LOAD {d.n} loads another track", load_another(m, d))

    if mapping != "built-in":
        first, second = DECKS
        load_another(m, second)
        m.press(MIXER, 0x47, 0.1)
        m.press(MIXER, 0x47, 2.0)
        check(
            "LOAD 2 twice quickly copies deck 1 onto deck 2",
            second.get(m, "track_samples") == first.get(m, "track_samples"),
        )
        # rekordbox enlarges the browser with SHIFT + LOAD 2, ElHanko with SHIFT + LOAD 1.
        deck, load = (2, 0x7A) if mapping == "rekordbox" else (1, 0x68)
        before = m.get("[Master]", "maximize_library")
        with shift(m):
            m.press(MIXER, load, 0.8)
            after = m.get("[Master]", "maximize_library")
            m.press(MIXER, load, 0.8)
        check(
            f"SHIFT+LOAD {deck} enlarges the library and back",
            after != before == m.get("[Master]", "maximize_library"),
            (before, after),
        )
        focus = m.get("[Library]", "focused_widget")
        m.press(MIXER, 0x41, 0.8)
        check(
            "BROWSE press moves between the track list and the sidebar",
            m.get("[Library]", "focused_widget") != focus,
            (focus, m.get("[Library]", "focused_widget")),
        )
        m.press(MIXER, 0x41, 0.8)
    else:
        for button, label, shifted in (
            (0x41, "BROWSE press", False),
            (0x42, "SHIFT+BROWSE press", True),
        ):
            focus = m.get("[Library]", "focused_widget")
            if shifted:
                with shift(m):
                    m.press(MIXER, button, 0.8)
            else:
                m.press(MIXER, button, 0.8)
            check(
                f"{label} moves the focus",
                m.get("[Library]", "focused_widget") != focus,
                focus,
            )


def waveform_zoom(m: Mixxx, mapping: str) -> None:
    def zoom() -> list[float]:
        return [d.get(m, "waveform_zoom") for d in DECKS]

    seen = [zoom()]
    with shift(m):
        for direction in (0x7F, 0x01):
            m.send(MIXER_CC, 0x64, direction, 0.6)
            seen.append(zoom())
    check(
        "SHIFT+BROWSE turn zooms the waveform and back",
        seen[0] != seen[1] and seen[1] != seen[2],
        seen,
    )
