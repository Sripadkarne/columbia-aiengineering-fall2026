"""Render data/invoices/*.json as PNG images so extraction has something to read.

    python scripts/make_sample_invoice.py

These are synthetic and far cleaner than a real invoice photo.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

INVOICES = Path(__file__).resolve().parent.parent / "data" / "invoices"


def font(size: int):
    for name in ("DejaVuSansMono.ttf", "Menlo.ttc", "Courier New.ttf", "cour.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render(path: Path) -> None:
    rows = json.loads(path.read_text())
    head = rows[0]
    f, big = font(18), font(28)
    img = Image.new("RGB", (1500, 240 + 34 * len(rows)), "white")
    d = ImageDraw.Draw(img)
    d.text((40, 30), head["vendor"].upper(), font=big, fill="black")
    d.text((40, 80), f"INVOICE {head['invoice_id']}    DATE {head['invoice_date']}", font=f, fill="black")
    header = f"{'LN':<4}{'ITEM':<10}{'DESCRIPTION':<42}{'PACK':<14}{'QTY':>5} {'UOM':<5}{'PRICE':>9}{'WEIGHT':>9}{'EXT':>10}"
    d.text((40, 140), header, font=f, fill="black")
    d.line((40, 168, 1460, 168), fill="black")
    total = 0.0
    for i, r in enumerate(rows):
        weight = f"{r['catch_weight_lb']:.1f}" if r["catch_weight_lb"] else ""
        text = (f"{r['line_no']:<4}{r['item_code']:<10}{r['raw_description'][:40]:<42}{r['pack_raw']:<14}"
                f"{r['qty']:>5g} {r['price_uom']:<5}{r['unit_price']:>9.2f}{weight:>9}{r['extended_price']:>10.2f}")
        d.text((40, 180 + 34 * i), text, font=f, fill="black")
        total += r["extended_price"]
    d.text((40, 195 + 34 * len(rows)), f"{'INVOICE TOTAL':>93}{total:>10.2f}", font=f, fill="black")
    img.save(path.with_suffix(".png"))
    print("wrote", path.with_suffix(".png").name)


if __name__ == "__main__":
    for p in sorted(INVOICES.glob("*.json")):
        render(p)
