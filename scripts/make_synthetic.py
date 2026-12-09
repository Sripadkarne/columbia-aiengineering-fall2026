"""Generate the synthetic restaurant in data/: 10 weeks of supplier invoices, recipes, sales and the answer key.

    python scripts/make_synthetic.py        # same output every time (fixed seed)

One made-up restaurant, four suppliers, one delivery from each per week. Planted on purpose:
  - price drift every week, plus a few large price jumps (JUMPS)
  - substitute items: a different brand, code and pack for the same ingredient (the "sub" rows)
  - catch-weight items priced per LB with the shipped weight on the line
  - credits and returns, which must never set a price
  - trim and cooking loss (yield) on some ingredients
  - supplies that are not recipe ingredients (gloves, foil, ...)
The answer key (data/gold.json) is computed here from the true case contents, not by the pipeline.
"""
import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_sample_invoice import render  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
LB, OZ, GAL, QT, FLOZ = 453.592, 28.3495, 3785.41, 946.353, 29.5735
WEEKS, LAST_MONDAY = 10, date(2026, 11, 30)

# ingredient_id: (name, base unit, yield, supplier, [items])
# item: (code, description as printed, pack as printed, price unit, true contents of one price unit in base units, week-1 price[, "sub"])
ING = {
    "chicken_thigh": ("Chicken thigh boneless skinless", "g", 1.0, "M", [("4411207", "CHICKEN THIGH BNLS SKLS", "4/10#", "CS", 40 * LB, 92.0), ("4411390", "CHIX THIGH MEAT B/S JUMBO", "40#", "CS", 40 * LB, 97.5, "sub")]),
    "chicken_breast": ("Chicken breast boneless skinless", "g", 1.0, "M", [("4410052", "CHICKEN BRST BNLS SKLS 6OZ", "2/10 LB", "CS", 20 * LB, 61.0)]),
    "chicken_whole": ("Whole chicken", "g", 0.65, "M", [("4400158", "CHICKEN WHOLE WOG 3.5#", "12/3.5# AVG", "LB", LB, 1.89)]),
    "ribeye": ("Ribeye steak", "g", 0.9, "M", [("2204417", "BEEF RIBEYE LIP-ON CH", "2/14# AVG", "LB", LB, 13.95)]),
    "ground_beef": ("Ground beef", "g", 1.0, "M", [("2201033", "BEEF GRND 80/20 FINE", "4/10#", "CS", 40 * LB, 148.0)]),
    "short_rib": ("Beef short rib", "g", 0.7, "M", [("2207720", "BEEF SHORT RIB BNLS CH", "2/12# AVG", "LB", LB, 9.4)]),
    "pork_shoulder": ("Pork shoulder", "g", 0.75, "M", [("2301145", "PORK BUTT BNLS", "2/16# AVG", "LB", LB, 2.65)]),
    "bacon": ("Bacon", "g", 1.0, "M", [("2310408", "BACON SLI 14/18 APLWD", "15#", "CS", 15 * LB, 78.0)]),
    "salmon": ("Salmon fillet", "g", 0.85, "M", [("3100276", "SALMON ATL FIL SKON 3-4", "1/10# AVG", "LB", LB, 11.2)]),
    "shrimp": ("Shrimp", "g", 1.0, "M", [("3104410", "SHRIMP WHT P&D TL-OFF 21/25", "5/2 LB", "CS", 10 * LB, 84.0)]),
    "egg": ("Egg", "each", 1.0, "D", [("3300456", "EGG SHELL LG WHT GR A", "15 DZ", "CS", 180, 41.25)]),
    "butter": ("Butter unsalted", "g", 1.0, "D", [("6200051", "BUTTER SOLID UNSLTD AA", "36/1#", "CS", 36 * LB, 118.8), ("6200377", "BUTTER PRINT UNSALTED 83%", "25/1 LB", "CS", 25 * LB, 96.0, "sub")]),
    "heavy_cream": ("Heavy cream", "ml", 1.0, "D", [("6400210", "CREAM HVY 40% UHT", "12/1 QT", "CS", 12 * QT, 49.9)]),
    "milk": ("Whole milk", "ml", 1.0, "D", [("6400027", "MILK WHL HOMO", "4/1 GAL", "CS", 4 * GAL, 17.6)]),
    "mozzarella": ("Mozzarella", "g", 1.0, "D", [("6100342", "CHEESE MOZZ LMPS SHRD", "6/5#", "CS", 30 * LB, 91.8)]),
    "parmesan": ("Parmesan", "g", 1.0, "D", [("6100911", "CHEESE PARM GRTD", "4/5 LB", "CS", 20 * LB, 139.0)]),
    "cheddar": ("Cheddar", "g", 1.0, "D", [("6100188", "CHEESE CHDR SHARP SLI", "8/1.5 LB", "CS", 12 * LB, 44.5)]),
    "goat_cheese": ("Goat cheese", "g", 1.0, "D", [("6105520", "CHEVRE LOG FRESH", "12/11 OZ", "CS", 132 * OZ, 62.0)]),
    "onion": ("Yellow onion", "g", 0.9, "P", [("5501120", "ONION YELLOW JUMBO", "50#", "BAG", 50 * LB, 21.5)]),
    "garlic": ("Garlic peeled", "g", 1.0, "P", [("5507734", "GARLIC PEELED WHL", "4/5#", "CS", 20 * LB, 58.0)]),
    "romaine": ("Romaine heart", "each", 0.75, "P", [("5510263", "LETTUCE ROMAINE HEARTS", "12/3 CT", "CS", 36, 33.6)]),
    "tomato": ("Tomato", "g", 0.9, "P", [("5520118", "TOMATO 5X6 2 LAYER", "25#", "CS", 25 * LB, 27.0)]),
    "potato": ("Russet potato", "g", 0.8, "P", [("5530072", "POTATO RUSSET 70CT", "50 LB", "CS", 50 * LB, 24.0)]),
    "lemon": ("Lemon", "each", 1.0, "P", [("5540115", "LEMON FCY 115CT", "115 CT", "CS", 115, 38.0)]),
    "mushroom": ("Cremini mushroom", "g", 0.95, "P", [("5550340", "MUSHROOM CREMINI MED", "10#", "CS", 10 * LB, 26.5)]),
    "spinach": ("Baby spinach", "g", 1.0, "P", [("5560021", "SPINACH BABY TRIPLE WASH", "4/2.5#", "CS", 10 * LB, 29.0)]),
    "avocado": ("Avocado", "each", 0.75, "P", [("5570048", "AVOCADO HASS 48CT #1", "48 CT", "CS", 48, 52.0)]),
    "basil": ("Fresh basil", "g", 0.8, "P", [("5580310", "HERB BASIL FRESH", "1 LB", "EA", LB, 12.5)]),
    "bell_pepper": ("Red bell pepper", "g", 0.85, "P", [("5590122", "PEPPER RED BELL XL", "25#", "CS", 25 * LB, 34.0)]),
    "crushed_tomato": ("Crushed tomato", "g", 1.0, "G", [("5120933", "TOMATO CRUSHED", "CS 6/#10", "CS", 6 * 102 * OZ, 38.5), ("5120934", "TOMATO CRSHD HVY PUREE", "6/#10", "CS", 6 * 107 * OZ, 44.0, "sub")]),
    "olive_oil": ("Olive oil extra virgin", "ml", 1.0, "G", [("7310021", "OIL OLIVE XVRGN", "6/1 GAL", "CS", 6 * GAL, 142.0)]),
    "fry_oil": ("Fryer oil", "ml", 1.0, "G", [("7310450", "SHORTENING FRY LIQ CLR ZTF", "35 LB", "CS", 35 * LB / 0.92, 31.5)]),
    "spaghetti": ("Spaghetti", "g", 1.0, "G", [("8800719", "PASTA SPAGHETTI", "20#", "CS", 20 * LB, 24.8)]),
    "rigatoni": ("Rigatoni", "g", 1.0, "G", [("8800731", "PASTA RIGATONI", "2/10 LB", "CS", 20 * LB, 26.4)]),
    "arborio": ("Arborio rice", "g", 1.0, "G", [("8810204", "RICE ARBORIO SUPERFINO", "4/5 LB", "CS", 20 * LB, 47.0)]),
    "flour": ("All purpose flour", "g", 1.0, "G", [("8820015", "FLOUR ALL PURP H&R", "50#", "BAG", 50 * LB, 19.75)]),
    "burger_bun": ("Brioche bun", "each", 1.0, "G", [("8830460", "BUN HAMB BRIOCHE 4.5IN SLI", "6/8 CT", "CS", 48, 23.5)]),
    "tortilla": ("Flour tortilla", "each", 1.0, "G", [("8830912", "TORTILLA FLOUR 6IN PRESSED", "24/12 CT", "CS", 288, 27.0)]),
    "black_bean": ("Black beans", "g", 1.0, "G", [("5121470", "BEAN BLACK FCY", "6/#10", "CS", 6 * 108 * OZ, 33.0)]),
    "chicken_stock": ("Chicken stock", "ml", 1.0, "G", [("5200318", "BROTH CHICKEN RTU", "12/32 OZ", "CS", 384 * FLOZ, 28.8)]),
    "red_wine": ("Red cooking wine", "ml", 1.0, "G", [("9900140", "WINE COOKING BURGUNDY", "4/1 GAL", "CS", 4 * GAL, 36.0)]),
    "mayo": ("Mayonnaise", "ml", 1.0, "G", [("5300207", "MAYONNAISE HVY DUTY", "4/1 GAL", "CS", 4 * GAL, 41.0)]),
    "fries": ("French fries", "g", 1.0, "G", [("8700233", "POTATO FRY 3/8 SKON", "6/5LB", "CS", 30 * LB, 37.2)]),
}
SUPPLIES = [  # bought every few weeks, never a recipe ingredient
    ("G", "9100412", "GLOVE NITRILE PF LG", "10/100 CT", "CS", 52.0), ("G", "9100530", "FOIL SHEET 9X10.75", "6/500 CT", "CS", 61.0),
    ("G", "9100877", "CONTAINER HNGD 9X9 KRAFT", "200 CT", "CS", 44.0), ("G", "9200150", "SANITIZER QUAT", "4/1 GAL", "CS", 58.0),
    ("D", "9100921", "FILM PVC 18IN X 2000FT", "1 CT", "EA", 33.0), ("P", "9100963", "NAPKIN DINNER 2PLY WHT", "8/375 CT", "CS", 32.0),
]
VENDOR = {"M": "Harbor Meat & Seafood", "D": "Valley Dairy Supply", "P": "Greenline Produce", "G": "Sample Foodservice"}
JUMPS = {"egg": (6, 1.6), "ribeye": (7, 1.25), "romaine": (8, 1.8), "butter": (5, 1.3), "avocado": (9, 1.5), "shrimp": (8, 1.2)}  # ingredient: (from week, x price)
SUB_WEEKS = {"chicken_thigh": {4, 9}, "butter": {7, 8, 9, 10}, "crushed_tomato": {6, 10}}  # weeks the substitute ships instead
CATCH = {"chicken_whole": 42, "ribeye": 28, "short_rib": 24, "pork_shoulder": 32, "salmon": 10}  # nominal lb per case

# dish: (week-1 food cost as a share of menu price, {ingredient: usable amount per plate})
DISHES = {
    "Chicken Parmesan": (.26, {"chicken_thigh": 200, "crushed_tomato": 120, "mozzarella": 60, "spaghetti": 120, "parmesan": 15, "olive_oil": 15}),
    "Roast Half Chicken": (.27, {"chicken_whole": 550, "potato": 200, "butter": 20, "garlic": 10, "lemon": .5}),
    "Ribeye 12oz": (.29, {"ribeye": 340, "butter": 20, "potato": 250, "garlic": 5}),
    "Steak Frites Happy Hour": (.82, {"ribeye": 225, "fries": 200, "butter": 15, "fry_oil": 30}),
    "Cheeseburger": (.25, {"ground_beef": 170, "burger_bun": 1, "cheddar": 30, "tomato": 40, "onion": 20, "fries": 170, "fry_oil": 30}),
    "Bacon Avocado Burger": (.27, {"ground_beef": 170, "burger_bun": 1, "bacon": 40, "avocado": .5, "cheddar": 30, "fries": 170, "fry_oil": 30}),
    "Braised Short Rib": (.28, {"short_rib": 250, "red_wine": 120, "onion": 60, "potato": 220, "butter": 25, "chicken_stock": 150}),
    "Pulled Pork Tacos": (.24, {"pork_shoulder": 160, "tortilla": 3, "onion": 30, "avocado": .25, "black_bean": 90}),
    "Seared Salmon": (.28, {"salmon": 180, "spinach": 80, "lemon": .5, "butter": 20, "arborio": 70}),
    "Shrimp Scampi": (.27, {"shrimp": 170, "spaghetti": 130, "garlic": 15, "butter": 30, "lemon": .5, "olive_oil": 15}),
    "Shrimp Tacos": (.26, {"shrimp": 120, "tortilla": 3, "avocado": .25, "mayo": 20, "lemon": .25}),
    "Spaghetti Pomodoro": (.22, {"spaghetti": 150, "crushed_tomato": 180, "basil": 8, "olive_oil": 20, "parmesan": 15, "garlic": 8}),
    "Rigatoni Bolognese": (.25, {"rigatoni": 150, "ground_beef": 110, "crushed_tomato": 140, "onion": 40, "red_wine": 40, "parmesan": 15}),
    "Mushroom Risotto": (.24, {"arborio": 110, "mushroom": 120, "chicken_stock": 350, "butter": 25, "parmesan": 25, "onion": 30}),
    "Carbonara": (.25, {"spaghetti": 150, "bacon": 70, "egg": 2, "parmesan": 30}),
    "Caesar Salad": (.24, {"romaine": 1, "parmesan": 20, "egg": .5, "olive_oil": 25, "lemon": .25, "garlic": 4}),
    "Chicken Caesar": (.26, {"romaine": 1, "chicken_breast": 150, "parmesan": 20, "egg": .5, "olive_oil": 25}),
    "Goat Cheese Salad": (.25, {"spinach": 90, "goat_cheese": 50, "bell_pepper": 50, "olive_oil": 20, "lemon": .25}),
    "Omelette": (.23, {"egg": 3, "cheddar": 40, "butter": 15, "mushroom": 40, "spinach": 30, "potato": 150}),
    "Eggs Benedict": (.26, {"egg": 3.5, "butter": 60, "bacon": 60, "lemon": .25, "potato": 150}),
    "Avocado Toast": (.27, {"avocado": 1, "egg": 2, "tomato": 50, "olive_oil": 10, "lemon": .25}),
    "Fried Chicken Sandwich": (.25, {"chicken_thigh": 170, "burger_bun": 1, "flour": 60, "mayo": 25, "fry_oil": 60, "fries": 170}),
    "Chicken Quesadilla": (.24, {"chicken_breast": 120, "tortilla": 2, "cheddar": 70, "bell_pepper": 40, "onion": 25, "black_bean": 60}),
    "Creamy Tomato Soup": (.20, {"crushed_tomato": 220, "heavy_cream": 60, "onion": 40, "butter": 15, "basil": 4, "chicken_stock": 120}),
    "Mac and Cheese": (.23, {"rigatoni": 130, "cheddar": 90, "milk": 150, "butter": 20, "flour": 15, "parmesan": 15}),
    "Margherita Flatbread": (.22, {"flour": 140, "mozzarella": 110, "crushed_tomato": 90, "basil": 6, "olive_oil": 15}),
    "Chicken Piccata": (.26, {"chicken_breast": 190, "lemon": 1, "butter": 30, "flour": 20, "chicken_stock": 90, "spaghetti": 110}),
    "Loaded Fries": (.24, {"fries": 280, "cheddar": 70, "bacon": 40, "fry_oil": 40}),
    "Cream of Mushroom": (.21, {"mushroom": 150, "heavy_cream": 80, "onion": 40, "butter": 20, "chicken_stock": 200, "flour": 10}),
    "Stuffed Peppers": (.25, {"bell_pepper": 250, "ground_beef": 120, "arborio": 50, "crushed_tomato": 90, "mozzarella": 40}),
}


def main() -> None:
    rng = random.Random(4577)
    price = {(i, k): item[5] for i, v in ING.items() for k, item in enumerate(v[4])}
    week1 = {i: v[4][0][5] / v[4][0][4] for i, v in ING.items()}           # true week-1 cost per base unit
    latest, matches, invoices, seq = {}, {s[1]: None for s in SUPPLIES}, [], 2000
    for w in range(1, WEEKS + 1):
        monday = LAST_MONDAY - timedelta(weeks=WEEKS - w)
        for vi, v in enumerate("MDPG"):
            seq += 1
            rows, inv_id, day = [], f"INV-{seq}", monday + timedelta(days=vi)

            def add(code, desc, pack, uom, qty, unit, weight=None, credit=False):
                ext = round((weight if weight else qty) * unit, 2) * (-1 if credit else 1)
                rows.append(dict(invoice_id=inv_id, vendor=VENDOR[v], invoice_date=day.isoformat(), line_no=len(rows) + 1, item_code=code,
                                 raw_description=desc, pack_raw=pack, qty=-qty if credit else qty, price_uom=uom, unit_price=unit,
                                 catch_weight_lb=weight, extended_price=ext, is_credit=credit))

            for ing, (name, base, yld, sup, items) in ING.items():
                if sup != v or rng.random() < 0.15:                          # not every item is ordered every week
                    continue
                k = 1 if w in SUB_WEEKS.get(ing, ()) else 0
                for kk in range(len(items)):                                 # weekly drift, and the planted jumps
                    price[ing, kk] = round(price[ing, kk] * rng.uniform(0.985, 1.03) * (JUMPS[ing][1] if JUMPS.get(ing, (0,))[0] == w else 1), 2)
                code, desc, pack, uom, contents = items[k][:5]
                qty = rng.randint(1, 4)
                weight = round(CATCH[ing] * qty * rng.uniform(0.93, 1.07), 1) if ing in CATCH else None
                add(code, desc, pack, uom, qty, price[ing, k], weight)
                matches[code] = ing
                latest[ing] = price[ing, k] / contents
                if rng.random() < 0.04:                                      # a returned case, credited at a stale price
                    add(code, desc + " RETURN", pack, uom, 1, round(price[ing, k] * 0.8, 2), round(weight / qty, 1) if weight else None, credit=True)
            for sup, code, desc, pack, uom, p in SUPPLIES:
                if sup == v and rng.random() < 0.35:
                    add(code, desc, pack, uom, rng.randint(1, 2), p)
            if rows:
                invoices.append(rows)

    out = DATA / "invoices"
    for old in list(out.glob("*.json")) + list(out.glob("*.png")):
        old.unlink()
    for rows in invoices:
        (out / f"{rows[0]['invoice_id']}.json").write_text(json.dumps(rows, indent=1))
    for rows in invoices[-8:]:                                               # images for the last two weeks only, to keep model calls cheap
        render(out / f"{rows[0]['invoice_id']}.json")

    (DATA / "ingredients.json").write_text(json.dumps(
        [dict(ingredient_id=i, name=v[0], base_unit=v[1], yield_pct=v[2]) for i, v in ING.items()], indent=1))
    recipes, sales = [], []
    for name, (share, parts) in DISHES.items():
        dish_id = name.lower().replace(" ", "_")
        cost = sum(q * week1[i] / ING[i][2] for i, q in parts.items())
        recipes.append(dict(dish_id=dish_id, name=name, menu_price=float(round(cost / share)), target_food_cost_pct=0.30,
                            ingredients=[dict(ingredient_id=i, quantity=q, unit=ING[i][1]) for i, q in parts.items()]))
        sales.append((dish_id, rng.randint(20, 160)))
    (DATA / "recipes.json").write_text(json.dumps(recipes, indent=1))
    with open(DATA / "sales.csv", "w", newline="") as f:
        csv.writer(f).writerows([("dish_id", "units_sold")] + sales)
    (DATA / "gold.json").write_text(json.dumps({
        "note": "Answer key for the synthetic restaurant, written by scripts/make_synthetic.py from the true case contents. "
                "item_matches maps item_code to the correct ingredient (null = not a recipe ingredient). "
                "unit_costs are as-purchased cost per base unit from the latest non-credit purchase.",
        "item_matches": matches, "unit_costs": {i: round(c, 6) for i, c in latest.items()}}, indent=1))
    n = sum(len(r) for r in invoices)
    print(f"wrote {len(invoices)} invoices ({n} lines), {len(ING)} ingredients, {len(DISHES)} dishes, {len(matches)} item codes")


if __name__ == "__main__":
    main()
