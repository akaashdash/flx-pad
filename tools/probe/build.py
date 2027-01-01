"""Builds throwaway copies of the three mappings with the probe added, in build/probe.

Run: uv run --no-project tools/probe/build.py
"""

import importlib
import json
import os
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUNDLED = Path("/Applications/Mixxx.app/Contents/Resources/controllers")
# tools/test_all.py gives each run a folder of its own, so two runs can go at once.
OUT = Path(os.environ.get("FLXPAD_PROBE") or ROOT / "build" / "probe")
PREFIX = "FLXPad-TEST-"

DUMP = """      <control>
        <group>[Master]</group>
        <key>FLXPadProbe.dump</key>
        <status>0x9D</status>
        <midino>0x00</midino>
        <options>
          <Script-Binding />
        </options>
      </control>
"""

DUMP += """      <control>
        <group>[Master]</group>
        <key>FLXPadProbe.ping</key>
        <status>0x9D</status>
        <midino>0x7E</midino>
        <options>
          <Script-Binding />
        </options>
      </control>
"""

DUMP += "".join(
    f"""      <control>
        <group>[Master]</group>
        <key>FLXPadProbe.set</key>
        <status>0x9D</status>
        <midino>0x{note:02X}</midino>
        <options>
          <Script-Binding />
        </options>
      </control>
"""
    for note in range(0x70, 0x76)
)

# Test only: no mapping can eject a deck, and a light driven by "track loaded" only goes off then.
EJECT = "".join(
    f"""      <control>
        <group>[Channel{deck}]</group>
        <key>eject</key>
        <status>0x9D</status>
        <midino>0x0{deck}</midino>
        <options>
          <normal />
        </options>
      </control>
"""
    for deck in (1, 2)
)


def build(source: Path, name: str, short: str) -> None:
    xml = source.read_text(encoding="utf-8")
    for script in re.findall(r'<file [^>]*filename="([^"]+)"', xml):
        shutil.copy(source.parent / script, OUT / (PREFIX + script))
        xml = xml.replace(f'filename="{script}"', f'filename="{PREFIX}{script}"')
    xml, count = re.subn(r"<name>[^<]*</name>", f"<name>{name}</name>", xml, count=1)
    assert count == 1
    probe = f'  <file functionprefix="FLXPadProbe" filename="{PREFIX}probe.js" />\n    </scriptfiles>'
    assert xml.count("</scriptfiles>") == 1 and xml.count("</controls>") == 1
    xml = xml.replace("</scriptfiles>", probe).replace(
        "</controls>", DUMP + EJECT + "    </controls>"
    )
    (OUT / f"{PREFIX}{short}.midi.xml").write_text(xml, encoding="utf-8")


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    watch = []  # each checks_*.py may ask for more of Mixxx's controls to be reported
    for module in sorted(HERE.glob("checks_*.py")):
        watch += getattr(importlib.import_module(module.stem), "WATCH", [])
    probe = (HERE / f"{PREFIX}probe.js").read_text(encoding="utf-8")
    extra = f"\nFLXPadProbe.extra = {json.dumps(watch)};\n"
    (OUT / f"{PREFIX}probe.js").write_text(probe + extra, encoding="utf-8")
    dist = ROOT / "mappings" / "dist"
    build(BUNDLED / "Pioneer-DDJ-FLX4.midi.xml", "TEST 1 built-in", "1-built-in")
    build(
        dist / "Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml",
        "TEST 2 rekordbox",
        "2-rekordbox",
    )
    build(
        dist / "Pioneer-DDJ-FLX4-flxpad-extended.midi.xml",
        "TEST 3 extended",
        "3-extended",
    )


if __name__ == "__main__":
    main()
