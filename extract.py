"""Invoice photo -> InvoiceLine rows.

With GEMINI_API_KEY set, calls the Gemini API (free tier works).
Without a key, `load_sample_lines()` returns the hand-labeled sample invoices so
the rest of the app still runs.

    python extract.py data/invoices/INV-1001.png
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
from pathlib import Path

from schemas import InvoiceLine

MODEL = os.environ.get("PERPLATE_MODEL", "gemini-3.5-flash-lite")
DATA = Path(__file__).parent / "data"

PROMPT = """You are reading a restaurant supplier invoice. Return ONLY a JSON array,
one object per product line, with exactly these keys:

invoice_id (string), vendor (string), invoice_date (YYYY-MM-DD), line_no (integer),
item_code (string or null), raw_description (string, copied exactly as printed),
pack_raw (string or null, the pack size copied exactly as printed, e.g. "4/10#" or "CS 6/#10"),
qty (number shipped; negative for credits and returns),
price_uom (the unit the price is quoted in, e.g. "CS", "LB", "EA"),
unit_price (number), catch_weight_lb (number or null; the actual weight shipped when
the item is priced by weight), extended_price (number; negative for credits),
is_credit (boolean).

Rules: copy text exactly, do not expand abbreviations, do not convert units, do not
compute anything. Skip subtotals, tax, fuel surcharges and delivery fees."""


def has_api_key() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def extract_invoice(image: bytes, mime_type: str = "image/png") -> list[InvoiceLine]:
    """One model call. Raises if the key is missing or the output is not valid."""
    if not has_api_key():
        raise RuntimeError("GEMINI_API_KEY is not set. See README for the free-tier key.")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=MODEL,
        contents=[types.Part.from_bytes(data=image, mime_type=mime_type), PROMPT],
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
    )
    return [InvoiceLine(**row) for row in json.loads(response.text)]


def load_sample_lines() -> list[InvoiceLine]:
    """Hand-labeled lines for the sample invoices in data/invoices/*.json."""
    lines: list[InvoiceLine] = []
    for path in sorted((DATA / "invoices").glob("*.json")):
        lines += [InvoiceLine(**row) for row in json.loads(path.read_text())]
    return lines


if __name__ == "__main__":
    path = Path(sys.argv[1])
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    for line in extract_invoice(path.read_bytes(), mime):
        print(line.model_dump_json())
