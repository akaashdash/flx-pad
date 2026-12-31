"""Checks that listen: each records Mixxx's main mix and measures it.

They need the test tracks from audio.py on the decks: test_all.py runs them once with the test
card on deck 1 and once, with --deck 2, with it on deck 2. The headphone output is not in the
recording, and nothing here says whether something sounds good.
FLXPAD_AUDIO_NEGATE=1 leaves out the control under test, to show that each check can fail.
"""

import math
import os
import statistics
import time

import audio
from mixxx import Deck, Mixxx, check, note, shift

AUDIO = True  # run.py runs these only with --audio
WATCH = [["[Recording]", "status"]]
NEGATE = bool(os.environ.get("FLXPAD_AUDIO_NEGATE"))
# The deck under test, which holds the test card; the other one holds the clicks.
D = Deck(int(os.environ.get("FLXPAD_DECK", "1")))
CH, OTHER = D.group, D.other.group
DECK, DECK_CC, PADS, SHIFT_PADS = D.note, D.cc, D.pad, D.shift_pad
OTHER_DECK, OTHER_CC, MIXER_CC, FX = D.other.note, D.other.cc, 0xB6, 0x94
OWN_SIDE = 0.0 if D.n == 1 else 1.0  # of the crossfader
PLAY, LOOP, HALVE, EXIT_SHIFT, PHONES_SHIFT, SHIFT_PLAY, TOUCH = (
    0x0B,
    0x4D,
    0x51,
    0x50,
    0x68,
    0x0E,
    0x36,
)
TEMPO, TRIM, HIGH, MID, LOW, VOLUME = 0x00, 0x04, 0x07, 0x0B, 0x0F, 0x13
MASTER, FILTER, CROSSFADER = 0x08, 0x16 + D.n, 0x1F
LOOP_IN, LOOP_OUT = 0x10, 0x11
BUFFER = 1024 / audio.RATE  # Mixxx's buffer with the sound settings test_all.py writes
ALL = {"built-in", "rekordbox", "extended"}
CHANGED, RESTORED = (
    0.12,
    0.1,
)  # mean dB between fingerprints; two dry ones differ by 0.03


def do(action) -> None:
    """The control under test."""
    if not NEGATE:
        action()


class Desk:
    """Where each knob is, so that soft takeover follows every move."""

    def __init__(self, m: Mixxx):
        self.m, self.at = m, {}

    def set(self, status: int, cc: int, value: float) -> None:
        start = self.at.get((status, cc))
        if start is None:
            self.m.sweep(status, cc, 0.0, 1.0)
            start = 1.0
        # Soft takeover ignores jumps, so move in small steps.
        steps = max(1, math.ceil(abs(value - start) * 64))
        for step in range(1, steps + 1):
            self.m.cc14(status, cc, start + (value - start) * step / steps, 0.005)
        time.sleep(0.12)
        self.at[(status, cc)] = value


DESKS: dict[int, Desk] = {}  # positions are remembered from section to section


def seek(m: Mixxx, region: int, pause: float = 0.5) -> None:
    """Puts the deck under test at the start of a region of the test card."""
    m.send(0x9D, 0, 10 + 4 * (D.n - 1) + region, pause)


def neutral(m: Mixxx) -> Desk:
    """Both decks stopped, the deck under test alone in the mix with everything at its middle."""
    for number, status in ((1, 0x90), (2, 0x91)):
        group = f"[Channel{number}]"
        if m.get(group, "play"):
            m.press(status, PLAY)
        if m.get(group, "loop_enabled"):
            m.press(status, LOOP)
    desk = DESKS.setdefault(id(m), Desk(m))
    for cc in (TRIM, HIGH, MID, LOW):
        desk.set(DECK_CC, cc, 0.5)
    desk.set(DECK_CC, TEMPO, 0.5)
    desk.set(DECK_CC, VOLUME, 1.0)
    desk.set(OTHER_CC, VOLUME, 0.0)
    desk.set(MIXER_CC, CROSSFADER, 0.5)
    desk.set(MIXER_CC, FILTER, 0.5)
    return desk


def wait_for(m: Mixxx, group: str, control: str, value: float) -> None:
    deadline = time.monotonic() + 3
    while m.get(group, control) != value:
        if time.monotonic() > deadline:
            raise RuntimeError(f"{group} {control} did not become {value}")
        time.sleep(0.01)


class Take:
    """One recording of the deck under test playing from the start of a region of the test card.

    Times are in seconds since PLAY was pressed; `cut` returns what was heard then.
    """

    def __init__(self, m: Mixxx, region: int):
        self.m, self.region = m, region

    def __enter__(self) -> "Take":
        m = self.m
        seek(m, self.region)
        self.before = audio.recordings()
        m.send(0x9D, 0, 1)
        wait_for(m, "[Recording]", "status", 2)
        time.sleep(0.3)
        self.start = time.monotonic()
        m.send(DECK, PLAY, 0x7F, 0.05)
        m.send(DECK, PLAY, 0)
        return self

    def now(self) -> float:
        return time.monotonic() - self.start

    def at(self, seconds: float) -> None:
        time.sleep(max(0, seconds - self.now()))

    def __exit__(self, failed, *_) -> None:
        m = self.m
        if m.get(CH, "play"):
            m.press(DECK, PLAY, 0.2)
        time.sleep(0.2)
        if m.get("[Recording]", "status"):
            m.send(0x9D, 0, 1)
            wait_for(m, "[Recording]", "status", 0)
        sound = audio.take(self.before)
        if failed:
            return
        first = next((i for i, s in enumerate(sound[0]) if abs(s) > 0.003), None)
        if first is None:
            raise RuntimeError("the recording is silent")
        self.onset, self.sound = first / audio.RATE, sound

    def cut(self, start: float, end: float, side: int = 0):
        return audio.cut(self.sound[side], self.onset + start, self.onset + end)

    def level(self, start: float, end: float) -> float:
        return audio.db(audio.rms(self.cut(start, end)))

    def tone(self, start: float, end: float, freq: float) -> float:
        return audio.db(audio.amplitude(self.cut(start, end), freq))

    def pitch(self, start: float, end: float) -> float:
        return audio.pitch(self.cut(start, end))

    def steps(self, start: float, end: float) -> list[int]:
        """Which tones of the STEPS region were heard, in order, without immediate repeats."""
        heard, t = [], start
        while t + 0.09 <= end:
            freq = self.pitch(t, t + 0.09)
            nearest = min(
                range(16),
                key=lambda i: abs(audio.semitones(freq, audio.STEP_HZ[i])),
            )
            steady = abs(audio.semitones(freq, audio.STEP_HZ[nearest])) < 0.6
            if steady and (not heard or heard[-1] != nearest):
                heard.append(nearest)
            t += 0.05
        return heard


# Mixer


def marks(take: Take, moves: list, length: float = 0.45) -> list[float]:
    """Makes each move in turn; returns when the sound after each one can be measured."""
    times = []
    for move in moves:
        move()
        time.sleep(0.15)
        times.append(take.now())
        time.sleep(length)
    return times


def levels(m: Mixxx, mapping: str) -> None:
    desk = neutral(m)

    def to(status, cc, value):
        return lambda: do(lambda: desk.set(status, cc, value))

    names = ["reference", "half volume", "no volume", "back", "trim down", "trim up"]
    names += ["trim back", "crossfader away", "crossfader own side", "master down"]
    with Take(m, audio.BANDS) as take:
        times = marks(
            take,
            [
                lambda: None,
                to(DECK_CC, VOLUME, 0.5),
                to(DECK_CC, VOLUME, 0.0),
                to(DECK_CC, VOLUME, 1.0),
                to(DECK_CC, TRIM, 0.25),
                to(DECK_CC, TRIM, 0.75),
                to(DECK_CC, TRIM, 0.5),
                to(MIXER_CC, CROSSFADER, 1.0 - OWN_SIDE),
                to(MIXER_CC, CROSSFADER, OWN_SIDE),
                to(MIXER_CC, MASTER, 0.25),
            ],
        )
    desk.set(MIXER_CC, MASTER, 0.5)
    desk.set(MIXER_CC, CROSSFADER, 0.5)
    got = {n: round(take.level(t, t + 0.4), 1) for n, t in zip(names, times)}
    ref = got["reference"]
    check(
        "channel fader lowers the level and silences at the bottom",
        ref - 40 < got["half volume"] < ref - 3 and got["no volume"] < -70,
        got,
    )
    check(
        "channel fader back up restores the level",
        got["no volume"] < -70 and abs(got["back"] - ref) < 0.3,
        got,
    )
    check(
        "TRIM lowers and raises the level",
        got["trim down"] < ref - 3 and got["trim up"] > ref + 2,
        got,
    )
    check(
        f"crossfader silences deck {D.n} on the far side and not on its own",
        got["crossfader away"] < -70 and abs(got["crossfader own side"] - ref) < 0.5,
        got,
    )
    if mapping == "rekordbox":
        check(
            "MASTER knob lowers the recorded main mix",
            got["master down"] < ref - 4,
            got,
        )
    note("levels, dB RMS", got)


def filters(m: Mixxx, mapping: str) -> None:
    desk = neutral(m)

    def to(status, cc, value):
        return lambda: do(lambda: desk.set(status, cc, value))

    knobs = [(DECK_CC, LOW, "LOW"), (DECK_CC, MID, "MID"), (DECK_CC, HIGH, "HI")]
    moves, names = [lambda: None], ["flat"]
    for status, cc, label in knobs:
        for value, what in ((0.0, "cut"), (1.0, "boost"), (0.5, "back")):
            moves.append(to(status, cc, value))
            names.append(f"{label} {what}")
    for value, what in ((0.1, "left"), (0.5, "centre"), (0.9, "right"), (0.5, "off")):
        moves.append(to(MIXER_CC, FILTER, value))
        names.append(f"CFX {what}")
    with Take(m, audio.BANDS) as take:
        times = marks(take, moves)
    got = {
        name: [take.tone(t, t + 0.4, f) for f in audio.BAND_HZ]
        for name, t in zip(names, times)
    }
    flat = got["flat"]
    change = {
        name: [round(v - f, 1) for v, f in zip(row, flat)] for name, row in got.items()
    }
    for band, (_, _, label) in enumerate(knobs):
        cut, boost = change[f"{label} cut"], change[f"{label} boost"]
        others = [i for i in range(3) if i != band]
        check(
            f"EQ {label} cuts its own band and leaves the other two",
            cut[band] < -20 and all(abs(cut[i]) < 6 for i in others),
            f"80 Hz, 1 kHz, 10 kHz change {cut}",
        )
        check(
            f"EQ {label} boosts its own band",
            boost[band] > 3 and all(abs(boost[i]) < 3 for i in others),
            boost,
        )
        check(
            f"EQ {label} centred is flat again",
            cut[band] < -20 and all(abs(v) < 0.5 for v in change[f"{label} back"]),
            change[f"{label} back"],
        )
    check(
        "CFX left is a low-pass: highs go, lows stay",
        change["CFX left"][2] < -20 and abs(change["CFX left"][0]) < 6,
        change["CFX left"],
    )
    check(
        "CFX right is a high-pass: lows go, highs stay",
        change["CFX right"][0] < -20 and abs(change["CFX right"][2]) < 6,
        change["CFX right"],
    )
    check(
        "CFX centred changes nothing",
        change["CFX left"][2] < -20
        and all(abs(v) < 1 for n in ("CFX centre", "CFX off") for v in change[n]),
        (change["CFX centre"], change["CFX off"]),
    )
    note(
        "EQ and CFX, dB change at 80 Hz, 1 kHz, 10 kHz",
        {k: v for k, v in change.items()},
    )


# Speed and pitch


def clicks(sound) -> float:
    """Seconds between the clicks of the TONE region, which are far steeper than its tone.

    Key lock's time stretching can swallow a click, so a gap of several beats counts as that many.
    """
    steps = [b - a for a, b in zip(sound, sound[1:])]
    found = audio.onsets(steps, 0.08)
    gaps = [b - a for a, b in zip(found, found[1:])]
    if not gaps:
        return 0.0
    shortest = min(gaps)
    return statistics.median(g / round(g / shortest) for g in gaps)


def tempo(m: Mixxx, mapping: str) -> None:
    desk = neutral(m)
    got = {}

    def measure(take: Take, name: str) -> None:
        time.sleep(0.4)
        start = take.now()
        time.sleep(2.6)
        got[name] = (m.get(CH, "bpm") / m.get(CH, "file_bpm"), start)

    keylock = mapping == "extended"  # the only mapping with a key lock control
    with Take(m, audio.TONE) as take:
        for name, value in (("faster", 1.0), ("slower", 0.0), ("centre", 0.5)):
            do(lambda v=value: desk.set(DECK_CC, TEMPO, v))
            measure(take, name)
        if keylock:

            def hold() -> None:
                with shift(m, D):
                    m.send(DECK, PHONES_SHIFT, 0x7F, 1.2)
                    m.send(DECK, PHONES_SHIFT, 0, 0.2)

            do(hold)
            do(lambda: desk.set(DECK_CC, TEMPO, 1.0))
            measure(take, "locked")
            locked = m.get(CH, "keylock")
            do(hold)
    desk.set(DECK_CC, TEMPO, 0.5)
    heard = {
        name: (
            round(ratio, 4),
            round(take.pitch(t, t + 1.6), 1),
            round(audio.BEAT / clicks(take.cut(t, t + 2.5)), 4),
        )
        for name, (ratio, t) in got.items()
    }
    detail = f"(tempo ratio, Hz of a 440 tone, speed heard from the beat) {heard}"
    for name, sign in (("faster", 1), ("slower", -1)):
        ratio, freq, speed = heard[name]
        check(
            f"TEMPO {name} changes speed and pitch together",
            (ratio - 1) * sign > 0.04
            and abs(speed - ratio) < 0.01
            and abs(freq / audio.TONE_HZ - ratio) < 0.005,
            detail,
        )
    check(
        "TEMPO centred is the original speed and pitch",
        heard["slower"][1] < audio.TONE_HZ - 10
        and abs(heard["centre"][1] - audio.TONE_HZ) < 1
        and abs(heard["centre"][2] - 1) < 0.01,
        detail,
    )
    if keylock:
        ratio, freq, speed = heard["locked"]
        check(
            "with key lock, TEMPO changes speed but not pitch",
            locked == 1
            and speed > 1.04
            and abs(speed - ratio) < 0.01
            and abs(audio.semitones(freq, audio.TONE_HZ)) < 0.15,
            detail,
        )


def pad_pitches(m: Mixxx, take: Take, pads: list[int], held: bool) -> list[float]:
    heard = []
    for note_number in pads:
        do(lambda n=note_number: m.send(PADS, n, 0x7F, 0.05))
        if not held:
            do(lambda n=note_number: m.send(PADS, n, 0))
        time.sleep(0.25)
        start = take.now()
        time.sleep(0.45)
        heard.append(start)
        if held:
            do(lambda n=note_number: m.send(PADS, n, 0, 0.1))
    return heard


def check_semitones(
    name: str, take: Take, times: list[float], expected: list[int]
) -> None:
    got = [
        round(audio.semitones(take.pitch(t, t + 0.4), audio.TONE_HZ), 2) for t in times
    ]
    check(name, all(abs(g - e) < 0.2 for g, e in zip(got, expected)), (got, expected))


def key_shift(m: Mixxx, mapping: str) -> None:
    neutral(m)
    expected = (
        [0, 1, 2, 3, -3, -2, -1, 0]
        if mapping == "built-in"
        else [4, 5, 6, 7, 0, 1, 2, 3]
    )
    m.press(DECK, 0x6F)
    with Take(m, audio.TONE) as take:
        time.sleep(0.5)
        times = pad_pitches(m, take, [0x70 + pad for pad in range(8)], held=False)
        if mapping == "rekordbox":
            moved = moved_pads(m, take, 0x70, held=False)
    m.press(PADS, 0x70 + expected.index(0))
    m.press(DECK, 0x1B)
    check_semitones("KEY SHIFT pads move the heard pitch", take, times, expected)
    if mapping == "rekordbox":
        check_semitones(
            "SHIFT+KEY SHIFT pad 7 raises and pad 8 lowers what pads 5 and 1 are heard at",
            take,
            moved,
            [1, 5, -1, 3],
        )


def moved_pads(m: Mixxx, take: Take, first: int, held: bool) -> list[float]:
    """rekordbox-style: SHIFT + pad 7, pads 5 and 1, SHIFT + pad 8 twice, the same pads, and
    SHIFT + pad 7 to end where it began."""

    def shifted(pad: int, times: int = 1) -> None:
        with shift(m, D):
            for _ in range(times):
                m.press(SHIFT_PADS, first + pad, 0.2)

    do(lambda: shifted(6))
    times = pad_pitches(m, take, [first + 4, first], held)
    do(lambda: shifted(7, 2))
    times += pad_pitches(m, take, [first + 4, first], held)
    do(lambda: shifted(6))
    return times


def keyboard(m: Mixxx, mapping: str) -> None:
    neutral(m)
    expected = [4, 5, 6, 7, 0, 1, 2, 3]
    seek(m, audio.TONE)
    m.press(DECK, 0x1B)
    m.press(PADS, 0x00)  # a hot cue in the tone region for the keyboard to play
    m.press(DECK, 0x69)
    m.press(PADS, 0x40)  # the first press chooses that hot cue
    with Take(m, audio.TONE) as take:
        time.sleep(0.5)
        times = pad_pitches(m, take, [0x40 + pad for pad in range(8)], held=True)
        moved = moved_pads(m, take, 0x40, held=True)
    m.press(DECK, 0x1B)
    with shift(m, D):
        m.press(SHIFT_PADS, 0x00, 0.6)
    m.press(DECK, 0x6F)  # KEY SHIFT pad 5 is no shift
    m.press(PADS, 0x74)
    m.press(DECK, 0x1B)
    check_semitones("KEYBOARD pads play the heard pitch", take, times, expected)
    check_semitones(
        "SHIFT+KEYBOARD pad 7 raises and pad 8 lowers what pads 5 and 1 are heard at",
        take,
        moved,
        [1, 5, -1, 3],
    )


def starts(m: Mixxx, mapping: str) -> None:
    """rekordbox-style: a hot cue pad starts a paused deck, and so does fader start."""
    neutral(m)
    seek(m, audio.TONE)
    m.press(DECK, 0x1B)
    m.press(DECK, 0x0C)  # the cue point, for fader start
    m.press(PADS, 0x00)  # and a hot cue, both where the tone begins
    heard = {}

    def listen(name: str) -> None:
        time.sleep(0.3)
        heard[name] = take.now()
        time.sleep(0.5)

    def fader(note: int) -> None:
        with shift(m, D):
            m.press(DECK, note, 0.1)

    with Take(m, audio.TONE) as take:
        listen("playing")
        m.press(DECK, PLAY, 0.1)
        listen("paused")
        do(lambda: m.press(PADS, 0x00, 0.1))
        listen("hot cue")
        m.press(DECK, PLAY, 0.1)
        listen("paused again")
        do(lambda: fader(0x66))
        listen("fader start")
        do(lambda: fader(0x52))
        listen("fader back")
    with shift(m, D):
        m.press(SHIFT_PADS, 0x00, 0.6)
    got = {
        name: round(take.tone(t, t + 0.4, audio.TONE_HZ), 1)
        for name, t in heard.items()
    }
    loud, quiet = got["playing"] - 3, got["playing"] - 40
    check(
        "a HOT CUE pad on a paused deck is heard, and still after the pad is released",
        got["paused"] < quiet and got["hot cue"] > loud,
        got,
    )
    check(
        "fader start (SHIFT + fader up) is heard, and fader back is silence again",
        got["paused again"] < quiet
        and got["fader start"] > loud
        and got["fader back"] < quiet,
        got,
    )


# Loops, reverse, scratching


def loops(m: Mixxx, mapping: str) -> None:
    neutral(m)
    with Take(m, audio.STEPS) as take:
        take.at(2.2)
        if mapping == "built-in":  # 4 BEAT/EXIT only re-enters or leaves a loop there

            def in_and_out() -> None:
                m.press(DECK, LOOP_IN, 0.1)
                take.at(4.2)
                m.press(DECK, LOOP_OUT, 0.1)

            do(in_and_out)
        else:
            do(lambda: m.press(DECK, LOOP, 0.1))
        take.at(9.0)
        do(lambda: m.press(DECK, HALVE, 0.1))
        take.at(12.5)
        do(lambda: m.press(DECK, LOOP, 0.1))
        take.at(17.0)
    four, two, after = take.steps(4.6, 9), take.steps(10, 12.5), take.steps(13.5, 17)
    check("a 4-beat loop repeats four tones", 3 <= len(set(four)) <= 5, four)
    check("halving the loop repeats two tones", 1 <= len(set(two)) <= 3, two)
    check(
        "leaving the loop plays on",
        len(set(four)) <= 5 and len(set(after)) >= 6,
        (four, after),
    )


def reverse(m: Mixxx, mapping: str) -> None:
    neutral(m)
    with Take(m, audio.STEPS) as take:
        take.at(4.0)

        def held_shift() -> None:
            with shift(m, D):
                m.send(DECK, SHIFT_PLAY, 0x7F, 2.5)
                m.send(DECK, SHIFT_PLAY, 0)

        do(held_shift)
        take.at(9.5)
    backwards, after = take.steps(4.3, 6.4), take.steps(7.3, 9.5)

    def direction(heard: list[int]) -> list[int]:
        return [(b - a + 8) % 16 - 8 for a, b in zip(heard, heard[1:])]

    check(
        "SHIFT+PLAY is heard backwards",
        len(backwards) >= 4 and all(d == -1 for d in direction(backwards)),
        backwards,
    )
    expected = int(8.5 / audio.BEAT) % 16
    heard = take.steps(8.55, 8.95)
    check(
        "after reverse the track is where it would have been",
        -1 in direction(backwards)
        and len(after) >= 3
        and all(d == 1 for d in direction(after))
        and heard[:1] == [expected],
        (after, heard, expected),
    )


def turn(m: Mixxx, ticks: int, seconds: float) -> float:
    """Turns the platter evenly; returns the ticks a second actually sent."""
    start, count = time.monotonic(), 0
    while (now := time.monotonic() - start) < seconds:
        do(lambda: m.send(DECK_CC, 0x22, 64 + ticks))
        count += 1
        time.sleep(max(0, count * 0.01 - now))
    return count * ticks / (time.monotonic() - start)


def scratch(m: Mixxx, mapping: str) -> None:
    neutral(m)

    def vinyl() -> None:
        with shift(m, D):
            m.press(DECK, EXIT_SHIFT)

    if mapping == "extended":
        vinyl()  # it starts off
    moves = {}
    # ElHanko's script, under rekordbox and Extended, multiplies every platter tick by 1.8.
    scale = 1.0 if mapping == "built-in" else 1.8
    with Take(m, audio.TONE) as take:
        take.at(1.0)
        do(lambda: m.send(DECK, TOUCH, 0x7F))
        time.sleep(0.8)
        # Ends a little early: the recording's clock is a few tens of ms off ours, and the first
        # of the turning must not count as sound from a held platter.
        moves["still"] = (take.now() - 0.4, take.now() - 0.1, 0.0)
        # None of these may land near 440 Hz, or an ignored platter would pass.
        slow, back = (2, -2) if mapping == "built-in" else (3, -4)
        for name, ticks in (("slow", slow), ("fast", 8), ("back", back)):
            begin = take.now()
            rate = turn(m, ticks, 1.2)
            moves[name] = (begin + 0.4, take.now() - 0.1, rate)
        do(lambda: m.send(DECK, TOUCH, 0))
        time.sleep(1.5)
        moves["released"] = (take.now() - 0.5, take.now(), 400.0)
    if mapping == "extended":
        vinyl()
    check(
        "a held platter is silent",
        take.level(*moves["still"][:2]) < -50,
        take.level(*moves["still"][:2]),
    )
    for name in ("slow", "fast", "back"):
        start, end, rate = moves[name]
        # 720 ticks a turn at 33 1/3 turns a minute is 400 ticks a second for normal speed.
        expected = audio.TONE_HZ * abs(rate) / 400 * scale
        pieces = [
            take.pitch(start + i * 0.1, start + i * 0.1 + 0.15)
            for i in range(int((end - start - 0.15) / 0.1) + 1)
        ]
        freq = statistics.median(pieces)
        check(
            f"scratching {name} is heard at the platter's speed",
            0.8 < freq / expected < 1.25,
            f"{freq:.0f} Hz for {rate:.0f} ticks/s, expected {expected:.0f}",
        )
    freq = take.pitch(*moves["released"][:2])
    check(
        "letting go plays at normal speed",
        take.level(*moves["still"][:2]) < -50 and abs(freq - audio.TONE_HZ) < 2,
        freq,
    )


def scratch_direction(m: Mixxx, mapping: str) -> None:
    """On the STEPS region, where going forwards climbs the tones and going back descends."""
    neutral(m)

    def vinyl() -> None:
        with shift(m, D):
            m.press(DECK, EXIT_SHIFT)

    if mapping == "extended":
        vinyl()
    scale = 1.0 if mapping == "built-in" else 1.8
    ticks = 8 if mapping == "built-in" else 4
    turns = {}
    with Take(m, audio.STEPS) as take:
        take.at(0.8)
        do(lambda: m.send(DECK, TOUCH, 0x7F))
        time.sleep(0.5)
        for name, way, seconds in (("forwards", 1, 2.4), ("backwards", -1, 1.8)):
            begin = take.now()
            rate = turn(m, way * ticks, seconds)
            turns[name] = (begin + 0.3, take.now() - 0.1, abs(rate) * scale / 400)
        do(lambda: m.send(DECK, TOUCH, 0))
        time.sleep(0.5)
    if mapping == "extended":
        vinyl()
    for name, sign in (("forwards", 1), ("backwards", -1)):
        start, end, speed = turns[name]
        slope, spread = climb(take, start, end, speed)
        # A tone lasts half a second of the track, so twice the platter's speed pass each second.
        # A deck that ignored the platter would climb at 2 a second, whichever way it was turned.
        expected = sign * 2 * speed
        check(
            f"the platter turned {name} is heard going {name}",
            0.75 < slope / expected < 1.25 and spread < 1,
            f"{slope:.2f} tones/s, expected {expected:.2f}; {spread:.2f} tones off a line",
        )


def climb(take: "Take", start: float, end: float, speed: float) -> tuple[float, float]:
    """How many tones of the STEPS region go by each second, negative when going down, and how
    far they stray from a steady run."""
    times, places, t = [], [], start
    while t + 0.06 <= end:
        freq = audio.pitch(take.cut(t, t + 0.06), 200, 12000)
        if freq:
            place = audio.semitones(freq / speed, audio.STEP_HZ[0]) / 3
            if places:  # the sixteen tones come round again
                place = places[-1] + (place - places[-1] + 8) % 16 - 8
            times.append(t)
            places.append(place)
        t += 0.02
    if len(places) < 10:
        return 0.0, float("inf")
    # A scratch wavers from one buffer to the next: take the middle of five.
    places = [
        statistics.median(places[max(0, i - 2) : i + 3]) for i in range(len(places))
    ]
    mean_t, mean_p = statistics.fmean(times), statistics.fmean(places)
    slope = sum((t - mean_t) * (p - mean_p) for t, p in zip(times, places)) / sum(
        (t - mean_t) ** 2 for t in times
    )
    off = [p - mean_p - slope * (t - mean_t) for t, p in zip(times, places)]
    return slope, math.sqrt(statistics.fmean(v * v for v in off))


def brake(m: Mixxx, mapping: str) -> None:
    """Held briefly, both let the deck carry on; held long, both come to a standstill, and
    letting go plays again.
    """
    neutral(m)
    m.press(DECK, 0x6B)  # PAD FX 2
    seen = {}
    for name, pad, hold in (
        ("brake", 0x56, 1.6),
        ("spinback", 0x57, 0.8),
        ("long brake", 0x56, 3.6),
        ("long spinback", 0x57, 2.5),
    ):
        # Spinback rewinds several seconds, out of the BANDS region into the 440 Hz one.
        region = audio.BANDS if name.endswith("spinback") else audio.TONE
        with Take(m, region) as take:
            take.at(1.5)
            do(lambda p=pad: m.send(PADS, p, 0x7F))
            take.at(1.5 + hold)
            do(lambda p=pad: m.send(PADS, p, 0))
            take.at(2.5 + hold + 1.3)
        seen[name] = (
            [round(take.pitch(1.55 + i * 0.15, 1.7 + i * 0.15)) for i in range(6)],
            round(take.level(hold + 1.1, hold + 1.4), 1),
            round(take.pitch(hold + 2.6, hold + 3.6), 1),
            round(take.level(hold + 2.6, hold + 3.6), 1),
        )
        if name == "spinback":
            mid = audio.BAND_HZ[1]
            kilohertz = (take.tone(0.5, 1.4, mid), take.tone(1.6, 2.2, mid))
        if not m.get(CH, "play"):
            seek(m, audio.TONE, 0.3)
    m.press(DECK, 0x1B)
    pitches, _, after, _ = seen["brake"]
    check(
        "brake is heard sliding down while held",
        all(pitches) and pitches == sorted(pitches, reverse=True) and pitches[-1] < 400,
        pitches,
    )
    check(
        "releasing the brake early plays at normal speed again",
        pitches[-1] < 400 and abs(after - audio.TONE_HZ) < 2,
        after,
    )
    _, _, after, _ = seen["spinback"]
    check(
        "spinback is heard: the steady tones break up while held",
        kilohertz[1] < kilohertz[0] - 10,
        kilohertz,
    )
    check(
        "after spinback the deck plays at normal speed, from further back",
        kilohertz[1] < kilohertz[0] - 10 and abs(after - audio.TONE_HZ) < 2,
        after,
    )
    _, stopped, after, _ = seen["long brake"]
    check("a brake held for 3.6 s ends in silence", stopped < -60, stopped)
    check(
        "letting go of a brake that ended in silence plays at normal speed again",
        stopped < -60 and abs(after - audio.TONE_HZ) < 2,
        after,
    )
    _, stopped, _, level = seen["long spinback"]
    check("a spinback held for 2.5 s ends in silence", stopped < -60, stopped)
    check(
        "letting go of a spinback that ended in silence is heard playing again",
        stopped < -60 and level > -40,
        level,
    )


def rolls(m: Mixxx, mapping: str) -> None:
    neutral(m)
    m.press(DECK, 0x6B)
    spans = []
    with Take(m, audio.STEPS) as take:
        for index, pad in enumerate((0x50, 0x51, 0x52, 0x53)):
            take.at(1.5 + index * 4)
            start = take.now()
            do(lambda p=pad: m.send(PADS, p, 0x7F))
            take.at(3.6 + index * 4)
            spans.append((start + 0.2, take.now()))
            do(lambda p=pad: m.send(PADS, p, 0))
        take.at(17.5)
    m.press(DECK, 0x1B)
    for beats, (start, end) in zip(("1/16", "1/8", "1/4", "1/2"), spans):
        heard = take.steps(start, end)
        middle = audio.spectrum(take.cut(start, end))
        # A roll shorter than a beat keeps to one tone (two if it straddles a beat).
        check(
            f"loop roll {beats} repeats while held",
            len(set(heard)) <= 2 and max(middle) > 0.01,
            heard,
        )
        # Slip: afterwards the tone is the one the track would have reached anyway.
        probe = int((end + 0.7) / audio.BEAT) * audio.BEAT
        after = take.steps(probe + 0.1, probe + 0.4)
        check(
            f"after roll {beats} the track has moved on as if never held",
            len(set(heard)) <= 2 and after[:1] == [int(probe / audio.BEAT) % 16],
            (after, int(probe / audio.BEAT) % 16),
        )


# Effects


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
        return max(
            audio.difference(a, b)
            for a, b in zip(self.print(one), self.print(other), strict=True)
        )

    def peak(self) -> float:
        return max(map(abs, self.take.sound[0]))


# Latency


def latency(m: Mixxx, mapping: str) -> None:
    """From sending PLAY to the sound being in Mixxx's mix (not yet at the speaker).

    The other deck plays a click every second. Its position reports tie the recording to this
    computer's clock: the smallest gap between when a report arrives and the track time it
    names is the offset. A report names the end of the buffer Mixxx has just mixed, so one
    buffer is added back. A press waits for the next buffer, so delays spread over one buffer.
    """
    desk = neutral(m)
    desk.set(OTHER_CC, VOLUME, 1.0)
    index = m.index[(OTHER, "playposition")]
    offsets, presses = [], []

    def watch(seconds: float) -> None:
        last, end = m.values[index], time.monotonic() + seconds
        while time.monotonic() < end:
            if m.values[index] != last:
                last = m.values[index]
                offsets.append(time.monotonic() - last * audio.LENGTH)
            time.sleep(0.0005)

    m.press(OTHER_DECK, 0x48)  # the clicks to their start
    seek(m, audio.BANDS)
    before = audio.recordings()
    m.send(0x9D, 0, 1)
    wait_for(m, "[Recording]", "status", 2)
    try:
        time.sleep(0.3)
        m.press(OTHER_DECK, PLAY, 0.1)
        watch(2.0)
        for _ in range(8):
            presses.append(time.monotonic())
            do(lambda: m.send(DECK, PLAY, 0x7F))
            m.send(DECK, PLAY, 0)
            watch(0.6)
            do(lambda: m.press(DECK, PLAY, 0.05))
            watch(0.63)
    finally:
        m.press(OTHER_DECK, PLAY, 0.2)
        m.send(0x9D, 0, 1)
        wait_for(m, "[Recording]", "status", 0)
        sound = audio.take(before)[0]
    desk.set(OTHER_CC, VOLUME, 0.0)
    first = audio.onsets(sound, 0.05, gap=0.5)[0]  # the first click, at track time 0
    # The tested deck's 80 Hz and 1 kHz outlast any 5 ms click, so ignore the clicks' windows.
    quiet = sound[:]
    for n in range(int(len(sound) / audio.RATE - first) + 1):
        a = int((first + n - 0.003) * audio.RATE)
        b = min(int((first + n + 0.012) * audio.RATE), len(quiet))
        for i in range(max(a, 0), b):
            quiet[i] = 0.0
    starts = audio.onsets(quiet, 0.02, gap=0.3)
    offset = min(offsets)
    delays = []
    for sent in presses:
        due = (
            sent - offset + first - BUFFER
        )  # where in the recording the press was made
        heard = [s - due for s in starts if -0.05 < s - due < 0.4]
        delays.append(round(min(heard) * 1000, 1) if heard else None)
    measured = [d for d in delays if d is not None]
    check(
        "sound follows a PLAY press within 60 ms (in the mix, before the speaker)",
        len(measured) == len(presses)
        and -BUFFER * 1000 < min(measured) <= max(measured) < 60,
        delays,
    )
    note(
        "PLAY press to sound in the mix, ms; the output device adds its own latency",
        delays,
    )


SECTIONS = [
    ("audio_levels", ALL, levels),
    ("audio_filters", ALL, filters),
    ("audio_tempo", ALL, tempo),
    ("audio_key_shift", ALL, key_shift),
    ("audio_keyboard", {"rekordbox"}, keyboard),
    ("audio_starts", {"rekordbox"}, starts),
    ("audio_loops", ALL, loops),
    (
        "audio_reverse",
        {"built-in", "extended"},
        reverse,
    ),  # rekordbox-style: SHIFT+PLAY is play/pause
    ("audio_scratch", ALL, scratch),
    ("audio_scratch_direction", ALL, scratch_direction),
    ("audio_brake", {"rekordbox"}, brake),
    ("audio_rolls", {"rekordbox"}, rolls),
    ("audio_latency", ALL, latency),
]
