"""Match invoice items to recipe ingredients.

First version: token overlap with a small abbreviation table. No model call yet;
swapping `score` for a model call is the next step (see README.md).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from schemas import Ingredient, InvoiceLine

CONFIRMATIONS = Path(__file__).parent / "data" / "confirmations.json"
THRESHOLD = 0.5

ABBREV = {
    "BNLS": "boneless", "SKLS": "skinless", "XVRGN": "extra virgin", "HVY": "heavy",
    "UNSLTD": "unsalted", "LG": "large", "WHT": "white", "SHRD": "shredded",
    "MOZZ": "mozzarella", "PARM": "parmesan", "CHIX": "chicken",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z]+", text.upper())
    out: set[str] = set()
    for w in words:
        out.update(ABBREV.get(w, w).lower().split())
    return {t.rstrip("s") for t in out}


def score(description: str, ingredient: Ingredient) -> float:
    """Share of the ingredient's name words that appear in the invoice description."""
    want, have = _tokens(ingredient.name), _tokens(description)
    return len(want & have) / len(want) if want else 0.0


def best_match(description: str, ingredients: list[Ingredient]) -> tuple[Optional[str], float]:
    ranked = sorted(((score(description, i), i.ingredient_id) for i in ingredients), reverse=True)
    top, top_id = ranked[0]
    if top < THRESHOLD:
        return None, top
    # Two ingredients tied on the same words: lower the confidence.
    tied = len(ranked) > 1 and ranked[1][0] == top
    return top_id, round(top * (0.6 if tied else 1.0), 2)


def item_key(line: InvoiceLine) -> str:
    return line.item_code or line.raw_description


def match_lines(lines: list[InvoiceLine], ingredients: list[Ingredient],
                confirmations: dict[str, Optional[str]]) -> dict[str, dict]:
    """item key -> {ingredient_id, confidence, confirmed}. Chef confirmations win."""
    out: dict[str, dict] = {}
    for line in lines:
        if line.is_credit:
            continue
        key = item_key(line)
        if key in confirmations:
            out[key] = {"ingredient_id": confirmations[key], "confidence": 1.0, "confirmed": True}
        else:
            ing, conf = best_match(line.raw_description, ingredients)
            out[key] = {"ingredient_id": ing, "confidence": conf, "confirmed": False}
    return out


def load_confirmations() -> dict[str, Optional[str]]:
    return json.loads(CONFIRMATIONS.read_text()) if CONFIRMATIONS.exists() else {}


def save_confirmation(key: str, ingredient_id: Optional[str]) -> None:
    data = load_confirmations()
    data[key] = ingredient_id
    CONFIRMATIONS.write_text(json.dumps(data, indent=2))
