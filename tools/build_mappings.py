"""Builds mappings/dist from ElHanko's mapping and this project's overrides.

Run: uv run --no-project tools/build_mappings.py
"""

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "mappings"
ELHANKO = ROOT / "elhanko"
DIST = ROOT / "dist"

BASIC_XML = ELHANKO / "Pioneer-DDJ-FLX4-2.0.midi.xml"
BASIC_JS = "Pioneer-DDJ-FLX4-2.0.script.js"
EXTENDED_JS = "Pioneer-DDJ-FLX4-extended-scripts.js"
REKORDBOX_JS = "Pioneer-DDJ-FLX4-rekordbox-scripts.js"


def control(
    group: str, key: str, status: int, note: int, option: str = "Script-Binding"
) -> str:
    return f"""      <control>
        <group>{group}</group>
        <key>{key}</key>
        <status>0x{status:02X}</status>
        <midino>0x{note:02X}</midino>
        <options>
          <{option} />
        </options>
      </control>
"""


def rebind(
    xml: str, status: int, note: int, key: str, option: str, description: str
) -> str:
    """Gives the one input bound to (status, note) another target."""
    pattern = (
        r"(<control>\s*<description>)[^<]*((?:(?!</control>).)*?<key>)[^<]*(</key>\s*"
        rf"<status>0x{status:02X}</status>\s*<midino>0x{note:02X}</midino>\s*"
        r"<options>\s*<)[^>]*?( />\s*</options>\s*</control>)"
    )
    inputs, end, rest = xml.partition("</controls>")
    inputs, count = re.subn(
        pattern,
        rf"\g<1>{description}\g<2>{key}\g<3>{option}\g<4>",
        inputs,
        flags=re.S,
    )
    assert count == 1, (status, note, count)
    return inputs + end + rest


def rekordbox_rebinds(xml: str) -> str:
    """Inputs of ElHanko's Basic that rekordbox does differently (docs/FLX4-REFERENCE.md)."""
    for deck in (0, 1):
        name = f"(DECK{deck + 1})"
        # SHIFT + PLAY is Play/Pause too (rekordbox hardware diagram p.2).
        xml = rebind(
            xml,
            0x90 + deck,
            0x0E,
            "PioneerDDJFLX4.playPressed",
            "Script-Binding",
            f"PLAY/PAUSE +SHIFT {name} - press - Play/Pause",
        )
        # BEAT JUMP pads 7 and 8 jump 8 beats (FLX4 manual p.60).
        for pad, way in ((7, "backward"), (8, "forward")):
            key = f"beatjump_8_{way}"
            description = f"BEATJUMP PAD {pad} {name} - {key}"
            xml = rebind(xml, 0x97 + deck * 2, 0x1F + pad, key, "Normal", description)
    return xml


def rekordbox_controls() -> str:
    out = []
    # PAD FX: all 16 pads of both decks, with and without SHIFT.
    for deck, statuses in ((1, (0x97, 0x98)), (2, (0x99, 0x9A))):
        for status in statuses:
            for base in (0x10, 0x50):
                for pad in range(8):
                    out.append(
                        control(
                            f"[Channel{deck}]",
                            "PioneerDDJFLX4.padFxPadPressed",
                            status,
                            base + pad,
                        )
                    )
    # SHIFT + BEAT arrows move between effect slots.
    out.append(
        control("[EffectRack1_EffectUnit1]", "FLXPadRekordbox.focusLeft", 0x94, 0x66)
    )
    out.append(
        control("[EffectRack1_EffectUnit1]", "FLXPadRekordbox.focusRight", 0x94, 0x6B)
    )
    # MASTER and headphone LEVEL knobs (14-bit).
    for key, msb in (("gain", 0x08), ("headGain", 0x0D)):
        out.append(control("[Master]", key, 0xB6, msb, "fourteen-bit-msb"))
        out.append(control("[Master]", key, 0xB6, msb + 0x20, "fourteen-bit-lsb"))
    return "".join(out)


def build(
    xml: str, name: str, scripts: list[str], extra: str = "", drop_key: str = ""
) -> str:
    if drop_key:
        xml = re.sub(
            r"[ \t]*<control>(?:(?!</control>).)*?"
            + re.escape(drop_key)
            + r"(?:(?!</control>).)*?</control>\n",
            "",
            xml,
            flags=re.S,
        )
    xml, count = re.subn(r"<name>[^<]*</name>", f"<name>{name}</name>", xml, count=1)
    assert count == 1
    lines = "".join(
        f'\n      <file functionprefix="" filename="{s}" />' for s in scripts
    )
    xml, count = re.subn(
        r"(<file [^>]*" + re.escape(BASIC_JS) + r'" />)', r"\1" + lines, xml
    )
    assert count == 1
    if extra:
        assert xml.count("</controls>") == 1
        xml = xml.replace("</controls>", extra + "    </controls>")
    return xml


def main() -> None:
    DIST.mkdir(exist_ok=True)
    basic = BASIC_XML.read_text(encoding="utf-8")
    outputs = {
        "Pioneer-DDJ-FLX4-flxpad-extended.midi.xml": build(
            basic, "FLX-Pad Extended", [EXTENDED_JS]
        ),
        "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml": build(
            rekordbox_rebinds(basic),
            "FLX-Pad rekordbox-style",
            [REKORDBOX_JS],
            extra=rekordbox_controls(),
            drop_key="padFxPadPressed",
        ),
    }
    for filename, text in outputs.items():
        (DIST / filename).write_text(text, encoding="utf-8")
    for script in (
        ELHANKO / BASIC_JS,
        ELHANKO / EXTENDED_JS,
        ROOT / "rekordbox-style" / REKORDBOX_JS,
    ):
        shutil.copy(script, DIST / script.name)


if __name__ == "__main__":
    main()
