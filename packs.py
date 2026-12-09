"""Pack sizes and unit conversion. Plain code, no model calls.

parse_pack("4/10#")     -> 4 x 10 lb
parse_pack("CS 6/#10")  -> 6 x #10 can (approximate net weight)
unit_cost(line, "g")    -> as-purchased dollars per gram
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from schemas import InvoiceLine

G_PER_LB = 453.592
G_PER_OZ = 28.3495
ML_PER_FLOZ = 29.5735

# unit token -> (kind, factor to g / ml / each). "oz" is ambiguous: weight or fluid.
UNITS = {
    "#": ("g", G_PER_LB), "LB": ("g", G_PER_LB), "LBS": ("g", G_PER_LB),
    "KG": ("g", 1000.0), "G": ("g", 1.0),
    "OZ": ("oz", 1.0),
    "FL OZ": ("ml", ML_PER_FLOZ), "FLOZ": ("ml", ML_PER_FLOZ),
    "GAL": ("ml", 3785.41), "QT": ("ml", 946.353), "PT": ("ml", 473.176),
    "L": ("ml", 1000.0), "LT": ("ml", 1000.0), "LTR": ("ml", 1000.0), "ML": ("ml", 1.0),
    "DZ": ("each", 12.0), "DOZ": ("each", 12.0), "CT": ("each", 1.0), "EA": ("each", 1.0),
}
# Net weight of a can depends on the product, so these are estimates.
CAN_G = {"10": 102 * G_PER_OZ, "5": 56 * G_PER_OZ, "2.5": 28 * G_PER_OZ}

_UNIT_RE = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True))
_NUM = r"(\d+(?:\.\d+)?)"
_CAN = re.compile(rf"(?:{_NUM}\s*/\s*)?#\s*{_NUM}(?!\s*#)")
_SIZED = re.compile(rf"(?:{_NUM}\s*/\s*)?{_NUM}\s*({_UNIT_RE})(?![A-Z])")


@dataclass
class Pack:
    count: float      # inner units per case
    size: float       # size of one inner unit, in `kind` units
    kind: str         # "g", "ml", "each" or "oz" (ambiguous)
    approx: bool = False

    def total(self, base_unit: str) -> Optional[float]:
        """Case contents in base_unit, or None if the units cannot be converted."""
        return _to_base(self.count * self.size, self.kind, base_unit)

    def inner(self, base_unit: str) -> Optional[float]:
        return _to_base(self.size, self.kind, base_unit)


def _to_base(amount: float, kind: str, base_unit: str) -> Optional[float]:
    if kind == "oz":  # the recipe's unit decides whether OZ means weight or fluid ounces
        return {"g": amount * G_PER_OZ, "ml": amount * ML_PER_FLOZ}.get(base_unit)
    return amount if kind == base_unit else None


def parse_pack(pack_raw: Optional[str]) -> Optional[Pack]:
    if not pack_raw:
        return None
    s = pack_raw.upper().strip()
    approx = "AVG" in s
    s = re.sub(r"\b(CS|CASE|BAG|BX|BOX|AVG)\b", " ", s.replace("AVG", " AVG "))
    s = re.sub(r"\s+", " ", s).strip()

    # "6/#10": cans. Checked first so "#10" is not read as 10 lb.
    m = _CAN.search(s)
    if m and m.group(2) in CAN_G and not re.search(rf"{_NUM}\s*#", s):
        return Pack(float(m.group(1) or 1), CAN_G[m.group(2)], "g", approx=True)

    # "4/10#", "6/1 GAL", "50#", "15 DZ", "12/3 CT"
    m = _SIZED.search(s)
    if m:
        kind, factor = UNITS[m.group(3)]
        return Pack(float(m.group(1) or 1), float(m.group(2)) * factor, kind, approx)
    return None


def unit_cost(line: InvoiceLine, base_unit: str) -> Optional[tuple[float, bool]]:
    """(as-purchased cost per base unit, approx?) or None if it cannot be worked out."""
    uom = line.price_uom.upper().strip()
    pack = parse_pack(line.pack_raw)

    if uom in UNITS and uom not in ("EA", "CT"):
        # Priced by weight or volume ("LB"): the pack size does not matter.
        kind, factor = UNITS[uom]
        per = _to_base(factor, kind, base_unit)
        return (line.unit_price / per, False) if per else None
    if pack is None:
        return None
    if uom in ("CS", "CASE", "BAG", "BX"):
        total = pack.total(base_unit)
    elif uom in ("EA", "CT"):
        total = pack.inner(base_unit)
    else:
        return None
    return (line.unit_price / total, pack.approx) if total else None
