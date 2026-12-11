"""Evaluation against the hand-written answer key in data/gold.json.

    python eval.py

Measures (from PROPOSAL.md section 6), before and after chef corrections:
  - dish food cost within $0.25 / off by more than $1.00
  - precision and recall of the two margin flags
Also: match accuracy, extraction line accuracy (only with GEMINI_API_KEY), and the
confirmation curve: dish-cost error left after k confirmations, for three orderings
of the chef's queue.
"""
from __future__ import annotations

import json
from pathlib import Path

from costing import business_value, DATA, load_ingredients, load_recipes, load_sales, run
from extract import extract_invoice, has_api_key, load_sample_lines
from match import item_key, load_model_matches
from schemas import IngredientCost, InvoiceLine, cost_dish

GOLD = json.loads((DATA / "gold.json").read_text())


def gold_dishes():
    costs = {
        i.ingredient_id: IngredientCost(
            ingredient_id=i.ingredient_id, name=i.name, base_unit=i.base_unit,
            cost_per_base_unit=GOLD["unit_costs"][i.ingredient_id], yield_pct=i.yield_pct,
            as_of="2026-01-01", source_invoice_id="gold", source_line_no=0,
            match_confidence=1.0, confirmed=True)
        for i in load_ingredients()
    }
    return {r.dish_id: cost_dish(r, costs) for r in load_recipes()}


def flags(dishes) -> set[tuple[str, str]]:
    out = set()
    for d in dishes:
        if d.negative_margin:
            out.add((d.dish_id, "negative_margin"))
        if d.below_target:
            out.add((d.dish_id, "below_target"))
    return out


def score(dishes, gold) -> dict:
    errs = [abs(d.food_cost - gold[d.dish_id].food_cost) for d in dishes]
    pred, true = flags(dishes), flags(gold.values())
    hit = len(pred & true)
    return {
        "within_0.25": sum(e <= 0.25 for e in errs) / len(errs),
        "over_1.00": sum(e > 1.00 for e in errs) / len(errs),
        "mean_abs_err": sum(errs) / len(errs),
        "flag_precision": hit / len(pred) if pred else 1.0,
        "flag_recall": hit / len(true) if true else 1.0,
    }


def weekly_dollar_error(dishes, gold, sales) -> float:
    return sum(abs(d.food_cost - gold[d.dish_id].food_cost) * sales.get(d.dish_id, 0) for d in dishes)


def confirmation_curve(lines: list[InvoiceLine], order: list[str], gold, sales, model_matches=None) -> list[float]:
    """Weekly dollar error after confirming the first k items in `order`, k = 0..n."""
    confirmed: dict = {}
    curve = []
    for k in range(len(order) + 1):
        if k:
            confirmed[order[k - 1]] = GOLD["item_matches"].get(order[k - 1])
        _, _, dishes, _ = run(lines, confirmed, model_matches)
        curve.append(round(weekly_dollar_error(dishes, gold, sales), 2))
    return curve


def extraction_accuracy() -> str:
    if not has_api_key():
        return "skipped (set GEMINI_API_KEY to run)"
    right = total = 0
    for png in sorted((DATA / "invoices").glob("*.png")):
        want = {r["line_no"]: InvoiceLine(**r) for r in json.loads(png.with_suffix(".json").read_text())}
        got = {l.line_no: l for l in extract_invoice(png.read_bytes())}
        total += len(want)
        right += sum(
            got.get(n) is not None and got[n].model_dump(exclude={"vendor"}) == w.model_dump(exclude={"vendor"})
            for n, w in want.items())
    return f"{right}/{total} lines fully correct"


def report(lines, gold, sales, model_matches, title: str) -> None:
    """Before/after table and confirmation curves for one matcher."""
    matches, _, before, queue = run(lines, {}, model_matches)
    _, _, after, _ = run(lines, dict(GOLD["item_matches"]), model_matches)
    right = sum(m["ingredient_id"] == GOLD["item_matches"].get(k) for k, m in matches.items())
    print(f"== {title}: {right}/{len(matches)} items matched correctly before confirmations ==")
    b, a = score(before, gold), score(after, gold)
    print(f"{'measure':<34}{'before':>10}{'after':>10}")
    for key, label in [("within_0.25", "Dish food cost within $0.25"),
                       ("over_1.00", "Dish food cost off by over $1.00"),
                       ("flag_precision", "Flag precision"), ("flag_recall", "Flag recall")]:
        print(f"{label:<34}{b[key]:>10.0%}{a[key]:>10.0%}")
    print(f"{'Mean abs dish cost error ($)':<34}{b['mean_abs_err']:>10.3f}{a['mean_abs_err']:>10.3f}")

    arrival = list(dict.fromkeys(item_key(l) for l in lines if not l.is_credit))
    orders = {"arrival order": arrival,
              "dollar impact": [q["item_key"] for q in sorted(queue, key=lambda q: -q["dollar_impact"])],
              "impact x doubt": [q["item_key"] for q in queue]}
    curves = {name: confirmation_curve(lines, order, gold, sales, model_matches) for name, order in orders.items()}
    start, floor = curves["arrival order"][0], curves["arrival order"][-1]
    print(f"Weekly dollar error: ${start:,.2f} before confirmations, ${floor:,.2f} after all of them")
    if start - floor < 0.01:
        print("Confirmations remove nothing here: every match was already right. What is left is not a matching error.\n")
        return
    print(f"{'k':>3}" + "".join(f"{name:>16}" for name in curves))
    for k in [0, 1, 2, 3, 5, 8, 12, 20, len(arrival)]:
        print(f"{k:>3}" + "".join(f"{c[min(k, len(c) - 1)]:>16.2f}" for c in curves.values()))
    for name, c in curves.items():
        need = next(k for k, v in enumerate(c) if v - floor <= 0.2 * (start - floor))
        print(f"{name}: {need} confirmations to remove 80% of the removable error")
    print()


def main() -> None:
    lines, gold, sales = load_sample_lines(), gold_dishes(), load_sales()
    cached = load_model_matches()
    print(f"Data: {len(lines)} lines from {len({l.invoice_id for l in lines})} SYNTHETIC sample invoices, {len(gold)} dishes")
    print(f"Extraction: {extraction_accuracy()}")
    v = business_value(list(gold.values()), sales)
    print(f"Business value (answer-key costs): {v['flagged_dishes']} dishes over target cost ${v['weekly_above_target']:,.0f} a week above target,"
          f" about ${v['annual_above_target']:,.0f} a year, {v['points_of_revenue']:.1f} points of ${v['weekly_revenue'] * 52:,.0f} yearly revenue\n")
    if cached:
        report(lines, gold, sales, cached, "Model matcher (cached answers)")
    report(lines, gold, sales, {}, "Word-overlap matcher")


if __name__ == "__main__":
    main()
