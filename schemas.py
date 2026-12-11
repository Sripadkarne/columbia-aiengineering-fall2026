"""Shared data contracts for Per Plate.

Pipeline:  invoice photo --(extract.py)--> InvoiceLine
           InvoiceLine   --(packs.py + match.py + costing.py)--> IngredientCost
           IngredientCost + Recipe --(costing.py)--> DishCost

Run `python schemas.py` to check fixtures/sample.json against these models.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field

BaseUnit = Literal["g", "ml", "each"]


class InvoiceLine(BaseModel):
    """One line of a supplier invoice, exactly as printed. No interpretation here."""

    invoice_id: str
    vendor: str
    invoice_date: date
    line_no: int
    item_code: Optional[str] = None
    raw_description: str                      # "CHICKEN THIGH BNLS SKLS"
    pack_raw: Optional[str] = None            # "4/10#", "CS 6/#10", left unparsed
    qty: float                                # negative on credits/returns
    price_uom: str                            # unit the price is quoted in: "CS", "LB", "EA"
    unit_price: float
    catch_weight_lb: Optional[float] = None   # actual shipped weight, for items priced by weight
    extended_price: float                     # line total as printed; negative on credits
    is_credit: bool = False


class Ingredient(BaseModel):
    """A recipe ingredient the restaurant tracks (data/ingredients.json)."""

    ingredient_id: str                        # stable key recipes refer to: "chicken_thigh"
    name: str
    base_unit: BaseUnit
    yield_pct: float = Field(1.0, gt=0, le=1) # usable fraction after trim/cooking loss


class IngredientCost(BaseModel):
    """Current cost of one recipe ingredient, normalized to a base unit."""

    ingredient_id: str
    name: str
    base_unit: BaseUnit
    cost_per_base_unit: float                 # as purchased, before yield
    yield_pct: float = Field(1.0, gt=0, le=1) # costing divides by this
    as_of: date
    source_invoice_id: str
    source_line_no: int
    source_item_code: Optional[str] = None
    match_confidence: float = Field(ge=0, le=1)
    confirmed: bool = False                   # True once the chef has confirmed the match
    approx: bool = False                      # pack size was an estimate (can sizes, "AVG")


class RecipeIngredient(BaseModel):
    ingredient_id: str
    quantity: float                           # usable amount on the plate
    unit: BaseUnit                            # must equal the ingredient's base_unit


class Recipe(BaseModel):
    dish_id: str
    name: str
    menu_price: float
    target_food_cost_pct: float = 0.30
    ingredients: list[RecipeIngredient]


class DishCost(BaseModel):
    """Output of costing. Food cost and food margin only: no labor or overhead."""

    dish_id: str
    name: str = ""
    menu_price: float = 0.0
    food_cost: float
    food_margin: float                        # menu_price - food_cost
    food_cost_pct: float                      # food_cost / menu_price
    negative_margin: bool                     # food_cost > menu_price
    below_target: bool                        # food_cost_pct > target_food_cost_pct
    target_food_cost_pct: float = 0.30        # the owner's target for this dish
    unconfirmed_ingredients: list[str] = []   # cost depends on these unconfirmed matches
    missing_ingredients: list[str] = []       # no price found; food_cost is understated


def cost_dish(recipe: Recipe, costs: dict[str, IngredientCost]) -> DishCost:
    total = 0.0
    unconfirmed, missing = [], []
    for ri in recipe.ingredients:
        c = costs.get(ri.ingredient_id)
        if c is None:
            missing.append(ri.ingredient_id)
            continue
        assert ri.unit == c.base_unit, f"unit mismatch on {ri.ingredient_id}"
        total += ri.quantity * c.cost_per_base_unit / c.yield_pct
        if not c.confirmed:
            unconfirmed.append(c.ingredient_id)
    pct = total / recipe.menu_price
    return DishCost(
        dish_id=recipe.dish_id,
        name=recipe.name,
        menu_price=recipe.menu_price,
        food_cost=round(total, 2),
        food_margin=round(recipe.menu_price - total, 2),
        food_cost_pct=round(pct, 4),
        negative_margin=total > recipe.menu_price,
        below_target=pct > recipe.target_food_cost_pct,
        target_food_cost_pct=recipe.target_food_cost_pct,
        unconfirmed_ingredients=unconfirmed,
        missing_ingredients=missing,
    )


if __name__ == "__main__":
    data = json.loads((Path(__file__).parent / "fixtures" / "sample.json").read_text())
    lines = [InvoiceLine(**x) for x in data["invoice_lines"]]
    costs = {c["ingredient_id"]: IngredientCost(**c) for c in data["ingredient_costs"]}
    recipes = [Recipe(**r) for r in data["recipes"]]
    print(f"OK: {len(lines)} invoice lines, {len(costs)} ingredient costs, {len(recipes)} recipes")
    for r in recipes:
        print(cost_dish(r, costs).model_dump())
