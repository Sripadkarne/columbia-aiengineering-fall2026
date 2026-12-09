"""Match invoice items to recipe ingredients.

Two matchers:
  - model: one Gemini call for a batch of new items. Answers are cached in
    data/match_cache.json, so each product is only ever sent once and everything
    downstream runs without a key.
  - word overlap with a small abbreviation table: the fallback for any item the
    model has not seen (no key, or PERPLATE_MATCHER=overlap).
Chef confirmations override both.

    python match.py        # send unmatched sample items to the model and update the cache
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Optional

from schemas import Ingredient, InvoiceLine

CONFIRMATIONS = Path(__file__).parent / "data" / "confirmations.json"
MATCH_CACHE = Path(__file__).parent / "data" / "match_cache.json"
THRESHOLD = 0.5
BATCH = 40

MATCH_PROMPT = """You match restaurant supplier invoice items to the restaurant's recipe ingredients.

Ingredients (id: name):
{ingredients}

Invoice items (key | description as printed | pack):
{items}

Return ONLY a JSON array with one object per invoice item, with exactly these keys:
key (string, copied exactly), ingredient_id (one of the ids above, or null),
confidence (number from 0 to 1: how likely your ingredient_id, or your null, is right).

Rules: descriptions are abbreviated distributor text (BNLS = boneless, B/S = boneless
skinless, HVY = heavy, CHDR = cheddar, and so on). Use null for anything that is not
one of the listed ingredients: paper goods, chemicals, or a food the recipes do not
use. A different brand or pack of the same ingredient is still that ingredient. Give
a low confidence when two ingredients are plausible or the description is unclear."""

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


def load_model_matches() -> dict[str, dict]:
    """Cached model answers: item key -> {ingredient_id, confidence}. Empty if none, or if switched off."""
    if os.environ.get("PERPLATE_MATCHER") == "overlap" or not MATCH_CACHE.exists():
        return {}
    return json.loads(MATCH_CACHE.read_text())


def model_match(lines: list[InvoiceLine], ingredients: list[Ingredient]) -> dict[str, dict]:
    """Ask the model about every item not yet in the cache, save the answers, return the whole cache."""
    from extract import MODEL, has_api_key
    cache = json.loads(MATCH_CACHE.read_text()) if MATCH_CACHE.exists() else {}
    new = {item_key(l): l for l in lines if not l.is_credit and item_key(l) not in cache}
    if not new:
        return cache
    if not has_api_key():
        raise RuntimeError("GEMINI_API_KEY is not set, so new items cannot be matched by the model.")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    valid = {i.ingredient_id for i in ingredients}
    listing = "\n".join(f"{i.ingredient_id}: {i.name}" for i in ingredients)
    keys = list(new)
    for start in range(0, len(keys), BATCH):
        batch = keys[start:start + BATCH]
        items = "\n".join(f"{k} | {new[k].raw_description} | {new[k].pack_raw or ''}" for k in batch)
        response = client.models.generate_content(
            model=MODEL, contents=[MATCH_PROMPT.format(ingredients=listing, items=items)],
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0))
        for row in json.loads(response.text):
            if row.get("key") in new:      # ignore keys the model invented
                ing = row.get("ingredient_id") if row.get("ingredient_id") in valid else None
                conf = min(1.0, max(0.0, float(row.get("confidence") or 0)))
                cache[row["key"]] = {"ingredient_id": ing, "confidence": round(conf, 2), "model": MODEL}
        MATCH_CACHE.write_text(json.dumps(cache, indent=1))   # save after every batch
    return cache


def match_lines(lines: list[InvoiceLine], ingredients: list[Ingredient],
                confirmations: dict[str, Optional[str]],
                model_matches: Optional[dict[str, dict]] = None) -> dict[str, dict]:
    """item key -> {ingredient_id, confidence, confirmed, source}. Chef confirmations win, then the model, then word overlap."""
    model_matches = load_model_matches() if model_matches is None else model_matches
    out: dict[str, dict] = {}
    for line in lines:
        if line.is_credit:
            continue
        key = item_key(line)
        if key in confirmations:
            out[key] = {"ingredient_id": confirmations[key], "confidence": 1.0, "confirmed": True, "source": "chef"}
        elif key in model_matches:
            m = model_matches[key]
            out[key] = {"ingredient_id": m["ingredient_id"], "confidence": m["confidence"], "confirmed": False, "source": "model"}
        else:
            ing, conf = best_match(line.raw_description, ingredients)
            out[key] = {"ingredient_id": ing, "confidence": conf, "confirmed": False, "source": "overlap"}
    return out


def load_confirmations() -> dict[str, Optional[str]]:
    return json.loads(CONFIRMATIONS.read_text()) if CONFIRMATIONS.exists() else {}


def save_confirmation(key: str, ingredient_id: Optional[str]) -> None:
    data = load_confirmations()
    data[key] = ingredient_id
    CONFIRMATIONS.write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    from costing import load_ingredients
    from extract import load_sample_lines

    lines = load_sample_lines()
    cache = model_match(lines, load_ingredients())
    print(f"{len(cache)} items in {MATCH_CACHE.name}")
