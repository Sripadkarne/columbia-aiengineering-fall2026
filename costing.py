"""Invoice lines + matches -> ingredient costs -> dish costs, and the confirmation queue.

Plain arithmetic. Every number is food cost or food margin, never profit.

    python costing.py        # prints the dish table for the sample restaurant
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Optional

from match import item_key, load_confirmations, match_lines
from packs import unit_cost
from schemas import DishCost, Ingredient, IngredientCost, InvoiceLine, Recipe, cost_dish

DATA = Path(__file__).parent / "data"


def load_ingredients() -> list[Ingredient]:
    return [Ingredient(**x) for x in json.loads((DATA / "ingredients.json").read_text())]


def load_recipes() -> list[Recipe]:
    return [Recipe(**x) for x in json.loads((DATA / "recipes.json").read_text())]


def load_sales() -> dict[str, float]:
    with open(DATA / "sales.csv") as f:
        return {row["dish_id"]: float(row["units_sold"]) for row in csv.DictReader(f)}


def build_costs(lines: list[InvoiceLine], ingredients: list[Ingredient],
                matches: dict[str, dict]) -> dict[str, IngredientCost]:
    """Latest non-credit purchase of each ingredient sets its current cost.

    Credits and returns never set a price. A substitute item matched to the same
    ingredient replaces the old price if it is more recent.
    """
    by_id = {i.ingredient_id: i for i in ingredients}
    costs: dict[str, IngredientCost] = {}
    for line in sorted(lines, key=lambda l: (l.invoice_date, l.invoice_id, l.line_no)):
        if line.is_credit or line.qty <= 0:
            continue
        m = matches.get(item_key(line))
        if not m or not m["ingredient_id"]:
            continue
        ing = by_id[m["ingredient_id"]]
        uc = unit_cost(line, ing.base_unit)
        if uc is None:
            continue  # pack size could not be converted; the dish shows it as missing
        costs[ing.ingredient_id] = IngredientCost(
            ingredient_id=ing.ingredient_id, name=ing.name, base_unit=ing.base_unit,
            cost_per_base_unit=uc[0], yield_pct=ing.yield_pct, as_of=line.invoice_date,
            source_invoice_id=line.invoice_id, source_line_no=line.line_no,
            source_item_code=line.item_code, match_confidence=m["confidence"],
            confirmed=m["confirmed"], approx=uc[1],
        )
    return costs


def cost_menu(recipes: list[Recipe], costs: dict[str, IngredientCost]) -> list[DishCost]:
    return [cost_dish(r, costs) for r in recipes]


def business_value(dishes: list[DishCost], sales: dict[str, float]) -> dict:
    """The business KPI: food dollars spent above target on flagged dishes, at this week's sales.

    For each dish over its target, (food cost - target % x menu price) x units sold. It is what the
    owner could recover by repricing or re-portioning the flagged dishes back to target, so it is an
    upper bound: it assumes every flagged dish is fixed and that sales do not change.
    """
    revenue = sum(d.menu_price * sales.get(d.dish_id, 0) for d in dishes)
    food = sum(d.food_cost * sales.get(d.dish_id, 0) for d in dishes)
    above = sum((d.food_cost - d.target_food_cost_pct * d.menu_price) * sales.get(d.dish_id, 0)
                for d in dishes if d.below_target)
    return {
        "weekly_revenue": round(revenue, 2),
        "food_cost_pct": round(food / revenue, 4) if revenue else 0.0,
        "flagged_dishes": sum(d.below_target for d in dishes),
        "weekly_above_target": round(above, 2),
        "annual_above_target": round(above * 52, 2),
        "points_of_revenue": round(100 * above / revenue, 2) if revenue else 0.0,
    }


def confirmation_queue(lines: list[InvoiceLine], matches: dict[str, dict],
                       recipes: list[Recipe], costs: dict[str, IngredientCost],
                       sales: dict[str, float]) -> list[dict]:
    """Unconfirmed items, highest expected weekly dollar error first.

    Impact = weekly food dollars that flow through the ingredient this item is
    matched to (recipe quantity x cost / yield x units sold). Items with no match
    fall back to what was spent on them on the invoice.
    Priority = impact x how unsure the match is. Impact alone sends the chef to
    big-ticket items that are already right.
    """
    weekly: dict[str, float] = {}
    for r in recipes:
        for ri in r.ingredients:
            c = costs.get(ri.ingredient_id)
            if c:
                dollars = ri.quantity * c.cost_per_base_unit / c.yield_pct * sales.get(r.dish_id, 1)
                weekly[ri.ingredient_id] = weekly.get(ri.ingredient_id, 0.0) + dollars
    spent: dict[str, float] = {}
    first: dict[str, InvoiceLine] = {}
    for line in lines:
        if line.is_credit:
            continue
        key = item_key(line)
        spent[key] = spent.get(key, 0.0) + line.extended_price
        first.setdefault(key, line)

    queue = []
    for key, m in matches.items():
        if m["confirmed"]:
            continue
        ing: Optional[str] = m["ingredient_id"]
        impact = weekly.get(ing, 0.0) if ing else 0.0
        queue.append({
            "item_key": key,
            "description": first[key].raw_description,
            "pack_raw": first[key].pack_raw,
            "suggested": ing,
            "confidence": m["confidence"],
            "dollar_impact": round(impact if impact else spent[key], 2),
        })
    for q in queue:
        q["priority"] = round(q["dollar_impact"] * (1.05 - q["confidence"]), 2)
    return sorted(queue, key=lambda q: -q["priority"])


def run(lines: list[InvoiceLine], confirmations: Optional[dict] = None, model_matches: Optional[dict] = None):
    """Whole pipeline after extraction. Returns (matches, costs, dishes, queue).

    model_matches=None uses the cached model answers; pass {} to force word overlap."""
    ingredients, recipes, sales = load_ingredients(), load_recipes(), load_sales()
    confirmations = load_confirmations() if confirmations is None else confirmations
    matches = match_lines(lines, ingredients, confirmations, model_matches)
    costs = build_costs(lines, ingredients, matches)
    dishes = cost_menu(recipes, costs)
    queue = confirmation_queue(lines, matches, recipes, costs, sales)
    return matches, costs, dishes, queue


if __name__ == "__main__":
    from extract import load_sample_lines

    _, _, dishes, queue = run(load_sample_lines())
    print(f"{'dish':<22}{'price':>7}{'cost':>7}{'cost%':>7}  flags")
    for d in dishes:
        flags = [f for f, on in (("NEGATIVE MARGIN", d.negative_margin),
                                 ("below target", d.below_target and not d.negative_margin),
                                 ("provisional", bool(d.unconfirmed_ingredients)),
                                 (f"missing: {', '.join(d.missing_ingredients)}", bool(d.missing_ingredients))) if on]
        print(f"{d.name:<22}{d.menu_price:>7.2f}{d.food_cost:>7.2f}{d.food_cost_pct:>7.1%}  {'; '.join(flags)}")
    print(f"\n{len(queue)} items to confirm, highest dollar impact first:")
    for q in queue[:5]:
        print(f"  ${q['dollar_impact']:>8.2f}  {q['description']:<40} -> {q['suggested']}")
