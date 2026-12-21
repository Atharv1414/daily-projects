"""Works out how wide each metal sort would be, from the real letter widths of Besley at weight 600.

Run once by hand: python scripts/measure_type.py. Needs fonttools and brotli. The result is committed.
Widths are in units of 1/120 em, rounded to 5 units, which is half a point on a 12 point body. That is the
thickness of the thinnest copper space, so every line can be filled exactly.
"""

import json
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).parent.parent
FONT = ROOT / "node_modules/@fontsource-variable/besley/files/besley-latin-wght-normal.woff2"
# The letters are drawn a little smaller than the body so that tails and stems stay on the metal, as they must.
FACE = 110
CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,;:!?'-–()*/£&+"

font = instantiateVariableFont(TTFont(FONT), {"wght": 600})
cmap, advance, upem = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
missing = [c for c in CHARS if ord(c) not in cmap]
assert not missing, missing
widths = {c: max(5, round(advance[cmap[ord(c)]][0] / upem * FACE / 5) * 5) for c in CHARS}
(ROOT / "src/lib/widths.json").write_text(json.dumps(widths, ensure_ascii=False) + "\n")
