import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from packs import G_PER_LB, G_PER_OZ, ML_PER_FLOZ, parse_pack, unit_cost  # noqa: E402
from schemas import InvoiceLine  # noqa: E402

LB = G_PER_LB

# (pack string, base unit, expected case contents in that unit)
CASES = [
    ("4/10#", "g", 40 * LB),
    ("2/10#", "g", 20 * LB),
    ("36/1#", "g", 36 * LB),
    ("50#", "g", 50 * LB),
    ("1/50 LB", "g", 50 * LB),
    ("4/5 LB", "g", 20 * LB),
    ("12/3.5#AVG", "g", 42 * LB),
    ("1/14#AVG", "g", 14 * LB),
    ("CS 6/#10", "g", 6 * 102 * G_PER_OZ),
    ("6/#10", "g", 6 * 102 * G_PER_OZ),
    ("6/1 GAL", "ml", 6 * 3785.41),
    ("4/1GAL", "ml", 4 * 3785.41),
    ("12/32 OZ", "ml", 12 * 32 * ML_PER_FLOZ),   # OZ read as fluid when the recipe is in ml
    ("12/32 OZ", "g", 12 * 32 * G_PER_OZ),       # ... and as weight when the recipe is in g
    ("12/750ML", "ml", 9000),
    ("4/2.5KG", "g", 10000),
    ("12/1 L", "ml", 12000),
    ("15 DZ", "each", 180),
    ("12/3 CT", "each", 36),
    ("200 CT", "each", 200),
    ("5/2# 16/20", "g", 10 * LB),                # shrimp: 16/20 is count per pound, not a pack
]


@pytest.mark.parametrize("raw,unit,expected", CASES)
def test_parse_pack(raw, unit, expected):
    pack = parse_pack(raw)
    assert pack is not None, raw
    assert pack.total(unit) == pytest.approx(expected, rel=1e-4)


def test_avg_and_cans_are_marked_approximate():
    assert parse_pack("12/3.5#AVG").approx
    assert parse_pack("CS 6/#10").approx
    assert not parse_pack("4/10#").approx


def test_weight_pack_cannot_become_volume():
    assert parse_pack("4/10#").total("ml") is None


def _line(**kw):
    base = dict(invoice_id="X", vendor="V", invoice_date="2026-11-20", line_no=1,
                raw_description="ITEM", qty=1, extended_price=0.0)
    return InvoiceLine(**{**base, **kw})


def test_unit_cost_by_case():
    cost, approx = unit_cost(_line(pack_raw="4/10#", price_uom="CS", unit_price=92.0), "g")
    assert cost == pytest.approx(92.0 / (40 * LB)) and not approx


def test_unit_cost_by_weight_ignores_pack():
    cost, _ = unit_cost(_line(pack_raw="12/3.5#AVG", price_uom="LB", unit_price=1.89,
                              catch_weight_lb=42.6), "g")
    assert cost == pytest.approx(1.89 / LB)


def test_unit_cost_each():
    cost, _ = unit_cost(_line(pack_raw="6/1 GAL", price_uom="EA", unit_price=25.0), "ml")
    assert cost == pytest.approx(25.0 / 3785.41)


# Known gaps. Each one is a real pack format we do not handle yet.
@pytest.mark.xfail(reason="nested packs (6 boxes of 4 x 5 oz) not parsed yet", strict=True)
def test_nested_pack():
    assert parse_pack("6/4/5 OZ").total("g") == pytest.approx(6 * 4 * 5 * G_PER_OZ)


@pytest.mark.xfail(reason="size ranges not parsed yet", strict=True)
def test_size_range():
    assert parse_pack("40/6-8 OZ").total("g") == pytest.approx(40 * 7 * G_PER_OZ)


def test_business_value_counts_only_dollars_above_target():
    from costing import business_value
    from schemas import DishCost
    ok = DishCost(dish_id="a", menu_price=10, food_cost=2.5, food_margin=7.5, food_cost_pct=0.25,
                  negative_margin=False, below_target=False)
    over = DishCost(dish_id="b", menu_price=10, food_cost=4.0, food_margin=6.0, food_cost_pct=0.40,
                    negative_margin=False, below_target=True)
    v = business_value([ok, over], {"a": 100, "b": 50})
    assert v["weekly_above_target"] == 50.0          # (4.00 - 3.00) x 50
    assert v["annual_above_target"] == 2600.0
    assert v["flagged_dishes"] == 1
