"""The lights that show a deck has a track: they go off only when it is ejected."""


from mixxx import DECKS, Mixxx, check, stop


def track_loaded_lights(m: Mixxx, mapping: str) -> None:
    stop(m)
    for d in DECKS:
        status = d.shift_pad
        for loaded in (
            0,
            1,
        ):  # eject, then eject again, which brings the same track back
            m.press(0x9D, d.n, 1.5)
            lights = [m.led(status, note) for note in (0x26, 0x27)]
            check(
                f"deck {d.n} {'track loaded' if loaded else 'empty'}: its two track lights follow",
                d.get(m, "track_loaded") == loaded
                and all((v > 0) == bool(loaded) for v in lights),
                (d.get(m, "track_loaded"), lights),
            )


SECTIONS = [
    ("track_loaded_lights", {"built-in", "rekordbox", "extended"}, track_loaded_lights)
]
