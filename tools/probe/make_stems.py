"""Makes two stem files from the test tracks, for the stem pad checks.

A Native Instruments style .stem.mp4 holds five stereo streams (the mix, then four stems) and
a JSON manifest in the moov/udta/stem atom, which is what Mixxx reads. The "stems" here are
only frequency bands of the track: enough to load and mute, not a real separation.

Run: uv run --no-project tools/probe/make_stems.py
"""

import json
import struct
import subprocess
import sys
from pathlib import Path

MUSIC = Path.home() / "Music" / "flx-pad-test"
STEMS = MUSIC / "stems"
FFMPEG, FFPROBE = "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe"
BANDS = [
    ("Drums", "#009E73", "lowpass=f=150"),
    ("Bass", "#D55E00", "highpass=f=150,lowpass=f=600"),
    ("Other", "#CC79A7", "highpass=f=600,lowpass=f=2500"),
    ("Vocals", "#56B4E9", "highpass=f=2500"),
]
MANIFEST = json.dumps(
    {
        "version": 1,
        "stems": [{"name": name, "color": color} for name, color, _ in BANDS],
    }
).encode()


def encode(source: Path, target: Path) -> None:
    split = "[0:a:0]aformat=sample_rates=44100:channel_layouts=stereo,asplit=5[mix]"
    split += "".join(f"[in{i}]" for i in range(len(BANDS)))
    graph = [split] + [f"[in{i}]{band[2]}[s{i}]" for i, band in enumerate(BANDS)]
    maps = ["-map", "[mix]"]
    for i in range(len(BANDS)):
        maps += ["-map", f"[s{i}]"]
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(source)]
        + ["-filter_complex", ";".join(graph), *maps]
        + ["-c:a", "aac", "-b:a", "192k"]
        + ["-metadata", f"title={source.stem} (stems)", "-f", "mp4", str(target)],
        check=True,
    )


def boxes(data: bytes, start: int, end: int):
    """(type, start, header length, end) of each MP4 box between two offsets."""
    while start + 8 <= end:
        size, kind = struct.unpack_from(">I4s", data, start)
        header = 8
        if size == 1:
            size, header = struct.unpack_from(">Q", data, start + 8)[0], 16
        elif size == 0:
            size = end - start
        if size < header:
            raise ValueError(f"broken box at {start}")
        yield kind, start, header, start + size
        start += size


def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", len(payload) + 8, kind) + payload


def add_manifest(path: Path) -> None:
    """Puts the stem atom into moov/udta. moov is last, so no sample offset moves."""
    data = path.read_bytes()
    top = list(boxes(data, 0, len(data)))
    kind, start, header, end = top[-1]
    if kind != b"moov" or header != 8:
        raise ValueError("expected ffmpeg to write moov last")
    children, found = b"", False
    for kind, child, head, stop in boxes(data, start + header, end):
        if kind == b"udta" and not found:
            found = True
            children += box(b"udta", data[child + head : stop] + box(b"stem", MANIFEST))
        else:
            children += data[child:stop]
    if not found:
        children += box(b"udta", box(b"stem", MANIFEST))
    path.write_bytes(data[:start] + box(b"moov", children))


def read_manifest(path: Path) -> dict:
    """Finds the atom as Mixxx does: the first moov, its first udta, then stem."""
    data = path.read_bytes()
    start, end = 0, len(data)
    for wanted in (b"moov", b"udta", b"stem"):
        start, end = next(
            (s + h, e) for k, s, h, e in boxes(data, start, end) if k == wanted
        )
    return json.loads(data[start:end])


def verify(path: Path) -> None:
    probe = subprocess.run(
        [FFPROBE, "-v", "error", "-show_streams", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = [
        (s["codec_type"], s["codec_name"], s["channels"], s["sample_rate"])
        for s in json.loads(probe.stdout)["streams"]
    ]
    if streams != [("audio", "aac", 2, "44100")] * 5:
        sys.exit(f"{path.name}: wrong streams {streams}")
    if len(read_manifest(path)["stems"]) != 4:
        sys.exit(f"{path.name}: wrong stem manifest")
    print(f"{path}: 5 stereo AAC streams and a stem manifest")


# For the stem sound checks: each stem a steady tone of its own, a whole number of Hz so that
# every second is the same.
TONES = STEMS / "tones" / "tones.stem.mp4"
TONE_HZ = (220, 500, 1200, 3000)


def make_tones() -> None:
    TONES.parent.mkdir(exist_ok=True)
    inputs = []
    for freq in TONE_HZ:
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100"]
    graph = [
        f"[{i}]volume=1.2,aformat=channel_layouts=stereo,asplit[a{i}][b{i}]"
        for i in range(4)
    ]
    graph.append("[a0][a1][a2][a3]amix=inputs=4:normalize=0[mix]")
    maps = ["-map", "[mix]"]
    for i in range(4):
        maps += ["-map", f"[b{i}]"]
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", *inputs]
        + ["-filter_complex", ";".join(graph), *maps, "-t", "160"]
        + ["-c:a", "aac", "-b:a", "192k"]
        + ["-metadata", "title=tones (stems)", "-f", "mp4", str(TONES)],
        check=True,
    )
    add_manifest(TONES)
    verify(TONES)


def main() -> None:
    tracks = sorted(MUSIC.glob("*.mp3"))[:2]  # the same two that tools/test_all.py uses
    if len(tracks) < 2:
        sys.exit(f"Put two test tracks in {MUSIC}")
    STEMS.mkdir(exist_ok=True)
    for track in tracks:
        target = STEMS / f"{track.stem}.stem.mp4"
        encode(track, target)
        add_manifest(target)
        verify(target)
    make_tones()


if __name__ == "__main__":
    main()
