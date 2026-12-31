"""Test signals, recording Mixxx's main mix, and measuring what was recorded.

`uv run --no-project tools/probe/audio.py` writes the two test tracks. Mixxx records into REC,
which configure() selects in mixxx.cfg while Mixxx is closed.
"""

import cmath
import math
import random
import re
import subprocess
import time
import wave
from array import array
from pathlib import Path

RATE = 48000
FFMPEG = "/opt/homebrew/bin/ffmpeg"
MUSIC = Path.home() / "Music" / "flx-pad-test" / "audio"
REC = MUSIC / "rec"
# Mixxx is sandboxed and sees ~/Music through its container.
REC_IN_MIXXX = (
    Path.home() / "Library/Containers/org.mixxx.mixxx/Data/Music/flx-pad-test/audio/rec"
)
CARD, CLOCK = MUSIC / "testcard-v2.wav", MUSIC / "clock-v1.wav"

# The test card is 120 BPM throughout, in four regions of REGION seconds.
BEAT, REGION = 0.5, 40
BURSTS, TONE, BANDS, STEPS = range(4)
LENGTH = 4 * REGION
TONE_HZ = 440.0
BAND_HZ = (80.0, 1000.0, 10000.0)  # clear of Mixxx's EQ crossovers, 250 and 2500 Hz
STEP_HZ = [330.0 * 2 ** (i * 3 / 12) for i in range(16)]  # one tone per beat


def tracks() -> list[Path]:
    return [CARD, CLOCK]


def _write(path: Path, left: array, right: array | None = None) -> None:
    pcm = array("h", bytes(4 * len(left)))
    for side, samples in enumerate((left, left if right is None else right)):
        pcm[side::2] = array("h", (round(32767 * s) for s in samples))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(pcm.tobytes())


def _sine(freq: float, count: int, level: float) -> array:
    step = 2 * math.pi * freq / RATE
    return array("f", (level * math.sin(step * i) for i in range(count)))


def make_tracks() -> None:
    """Writes whichever test track is missing."""
    REC.mkdir(parents=True, exist_ok=True)
    beat = int(BEAT * RATE)
    if not CARD.exists():
        rng = random.Random(1)
        card = array("f", bytes(4 * LENGTH * RATE))
        # A loud burst then a quiet noise bed, identical in every beat, so that two recordings
        # of it match unless something changes the sound.
        one = array("f", bytes(4 * beat))
        for i in range(beat):
            if i < 0.12 * RATE:
                one[i] = 0.2 * (rng.random() * 2 - 1) + 0.15 * math.sin(
                    2 * math.pi * 1500 * i / RATE
                )
            else:
                one[i] = 0.03 * (rng.random() * 2 - 1)
        beats = int(REGION / BEAT)
        card[0 : beats * beat] = one * beats
        # The bursts are different on the right, or what balance, mid/side and the like do
        # with the difference between the sides could not be heard.
        other = array("f", bytes(4 * beat))
        for i in range(beat):
            if i < 0.12 * RATE:
                other[i] = 0.2 * (rng.random() * 2 - 1) + 0.15 * math.sin(
                    2 * math.pi * 2100 * i / RATE
                )
            else:
                other[i] = 0.03 * (rng.random() * 2 - 1)
        region = REGION * RATE
        card[TONE * region : (TONE + 1) * region] = _sine(TONE_HZ, region, 0.25)
        low, mid, high = (_sine(f, RATE, 0.125) for f in BAND_HZ)
        second = array("f", map(sum, zip(low, mid, high)))
        card[BANDS * region : (BANDS + 1) * region] = second * REGION
        edge = int(0.005 * RATE)
        for n in range(beats):
            tone = _sine(STEP_HZ[n % len(STEP_HZ)], beat, 0.25)
            for i in range(edge):
                tone[i] *= i / edge
                tone[-1 - i] *= i / edge
            start = STEPS * region + n * beat
            card[start : start + beat] = tone
        # A click on every beat of the steady regions gives Mixxx a beat grid.
        for n in range(TONE * beats, (BANDS + 1) * beats):
            for i in range(48):
                card[n * beat + i] += 0.3 * (1 - i / 48) * (1 if i % 8 < 4 else -1)
        right = array("f", card)
        right[0 : beats * beat] = other * beats
        _write(CARD, card, right)
    if not CLOCK.exists():
        clock = array("f", bytes(4 * LENGTH * RATE))
        tick = _sine(6000, 240, 0.5)
        for n in range(LENGTH):
            clock[n * RATE : n * RATE + len(tick)] = tick
        _write(CLOCK, clock)


def configure(config: Path) -> None:
    """Records WAV into REC, with no ReplayGain to move the levels. Mixxx must be closed."""
    text = config.read_text(encoding="utf-8")
    for section, key, value in (
        ("Recording", "Directory", REC_IN_MIXXX),
        ("Recording", "Encoding", "WAV"),
        ("ReplayGain", "ReplayGainEnabled", 0),
    ):
        text, count = re.subn(
            rf"(?s)(\[{section}\]\n(?:(?!\n\[).)*?\n?{key} )[^\n]*",
            lambda found: found[1] + str(value),
            text,
            count=1,
        )
        if not count:
            if f"[{section}]\n" not in text:
                text += f"\n[{section}]\n"
            text = text.replace(f"[{section}]\n", f"[{section}]\n{key} {value}\n", 1)
    config.write_text(text, encoding="utf-8")


def decode(path: Path) -> tuple[array, array]:
    """Left and right channels as floats, at RATE."""
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2"]
        + ["-ar", str(RATE), "-"],
        capture_output=True,
        check=True,
    ).stdout
    samples = array("f", raw)
    return samples[0::2], samples[1::2]


def recordings() -> set[Path]:
    return set(REC.glob("*.wav"))


def take(before: set[Path], timeout: float = 5.0) -> tuple[array, array]:
    """Reads the recording made since `before`, then deletes it and its cue sheet."""
    deadline = time.monotonic() + timeout
    while not (new := recordings() - before):
        if time.monotonic() > deadline:
            raise RuntimeError(f"Mixxx wrote no recording in {REC}")
        time.sleep(0.1)
    size = -1
    while size != (size := sum(p.stat().st_size for p in new)):
        time.sleep(0.3)
    path = sorted(new)[-1]
    sound = decode(path)
    for file in [*new, *REC.glob("*.cue")]:
        file.unlink(missing_ok=True)
    return sound


def cut(sound: array, start: float, end: float) -> array:
    # Rounded: cut short, two stretches a whole number of samples apart can come out one sample
    # apart, which on noise looks like a different sound.
    return sound[max(0, round(start * RATE)) : round(end * RATE)]


def rms(sound: array) -> float:
    return math.sqrt(sum(s * s for s in sound) / len(sound)) if len(sound) else 0.0


def db(value: float) -> float:
    return 20 * math.log10(max(value, 1e-6))


def amplitude(sound: array, freq: float) -> float:
    """The level of one frequency (Goertzel, Hann window): a full-scale sine gives 1."""
    n = len(sound)
    if not n:
        return 0.0
    coefficient = 2 * math.cos(2 * math.pi * freq / RATE)
    window = 2 * math.pi / n
    a = b = 0.0
    for i, s in enumerate(sound):
        a, b = s * (0.5 - 0.5 * math.cos(window * i)) + coefficient * a - b, a
    return 4 * math.sqrt(max(a * a + b * b - coefficient * a * b, 0)) / n


def _fft(data: list[complex]) -> list[complex]:
    n = len(data)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            data[i], data[j] = data[j], data[i]
    size = 2
    while size <= n:
        half = size // 2
        turns = [cmath.exp(-2j * math.pi * k / size) for k in range(half)]
        for start in range(0, n, size):
            for k in range(half):
                even = data[start + k]
                odd = data[start + k + half] * turns[k]
                data[start + k] = even + odd
                data[start + k + half] = even - odd
        size *= 2
    return data


def spectrum(sound: array, size: int = 4096) -> list[float]:
    """Mean magnitude of each bin over the sound, in Hann windows of `size` samples."""
    window = [0.5 - 0.5 * math.cos(2 * math.pi * i / size) for i in range(size)]
    total, count = [0.0] * (size // 2), 0
    for start in range(0, max(len(sound) - size, 0) + 1, size):
        piece = sound[start : start + size]
        data = [complex(s * w) for s, w in zip(piece, window)]
        data += [0j] * (size - len(data))
        for i, value in enumerate(_fft(data)[: size // 2]):
            total[i] += abs(value)
        count += 1
    return [value * 4 / size / count for value in total]


def pitch(sound: array, low: float = 100, high: float = 8000) -> float:
    """The loudest frequency between low and high, or 0 for silence."""
    if rms(sound) < 0.002:
        return 0.0
    size = 8192
    while size > len(sound) and size > 512:
        size //= 2
    bins = spectrum(sound, size)
    first = max(1, int(low * size / RATE))
    last = min(len(bins) - 1, int(high * size / RATE) + 1)
    peak = max(range(first, last), key=bins.__getitem__)
    a, b, c = (math.log(bins[i] + 1e-12) for i in (peak - 1, peak, peak + 1))
    shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0
    return (peak + shift) * RATE / size


def semitones(freq: float, reference: float) -> float:
    return 12 * math.log2(freq / reference) if freq > 0 else float("-inf")


def onsets(sound: array, threshold: float, gap: float = 0.2) -> list[float]:
    """Times where the sound first exceeds the threshold after `gap` seconds below it."""
    found, quiet_until = [], 0
    for i, s in enumerate(sound):
        if abs(s) > threshold:
            if i >= quiet_until:
                found.append(i / RATE)
            quiet_until = i + int(gap * RATE)
    return found


def residual(one: array, other: array) -> float:
    """How much is left, in dB against `one`, after taking `other` away sample by sample.

    It hears what a fingerprint cannot, such as a change of phase. Silence left over is -120.
    """
    count = min(len(one), len(other))
    left = array("f", (one[i] - other[i] for i in range(count)))
    return db(rms(left)) - db(rms(one[:count]))


def fingerprint(sound: array, hop: float = 0.05) -> list[list[float]]:
    """For each slice of one beat: the level in dB of eight octave-wide bands, averaged over
    every beat in the sound. The sound must start on a beat.
    """
    size, beat = 2048, int(BEAT * RATE)
    edges = [40, 120, 300, 700, 1300, 2500, 5000, 10000, 20000]
    step = int(hop * RATE)
    slices = beat // step
    total = [[0.0] * 8 for _ in range(slices)]
    count = 0
    for start in range(0, len(sound) - beat - size + 1, beat):
        for i in range(slices):
            piece = sound[start + i * step : start + i * step + size]
            bins = spectrum(piece, size)
            for band in range(8):
                lo, hi = (int(e * size / RATE) for e in edges[band : band + 2])
                total[i][band] += sum(v * v for v in bins[lo : hi + 1])
        count += 1
    return [[10 * math.log10(v / max(count, 1) + 1e-8) for v in row] for row in total]


def difference(one: list[list[float]], other: list[list[float]]) -> float:
    """Mean difference in dB between two fingerprints."""
    cells = [abs(a - b) for x, y in zip(one, other) for a, b in zip(x, y)]
    return sum(cells) / len(cells)


if __name__ == "__main__":
    make_tracks()
    print(*tracks())
