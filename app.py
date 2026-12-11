"""Per Plate: one-page Streamlit app.

    streamlit run app.py
"""
import math
import mimetypes
from datetime import timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from costing import business_value, load_sales, load_ingredients, load_recipes, run
from extract import MODEL, extract_invoice, has_api_key, load_sample_lines
from match import CONFIRMATIONS, load_confirmations, model_match, save_confirmation
from schemas import cost_dish

ROOT = Path(__file__).parent
DEMO_DIR = ROOT / "demo"
INVOICE_DIR = ROOT / "data" / "invoices"
LOGO = ROOT / "assets" / "logo.png"

BLUE, ORANGE, RED = "#1F4E79", "#C55A11", "#B42318"

st.set_page_config(page_title="Per Plate", page_icon=str(LOGO) if LOGO.exists() else None, layout="wide")
st.markdown(f"""
<style>
  .block-container {{padding-top: 2.2rem; padding-bottom: 2rem;}}
  [data-testid="stMetricValue"] {{font-size: 2.1rem; font-weight: 600; color: {BLUE};}}
  [data-testid="stMetricLabel"] p {{font-size: 0.9rem; color: #4B5563;}}
  .pp-title {{font-size: 2.4rem !important; font-weight: 700; color: {BLUE}; line-height: 1.1; margin: 0;}}
  .pp-sub {{color: #6B7280; margin: 0.2rem 0 0 0;}}
  .pp-week {{display: inline-block; background: #EAF0F7; color: {BLUE}; border-radius: 999px;
             padding: 0.25rem 0.8rem; font-weight: 600; font-size: 0.9rem; margin-top: 0.4rem;}}
  .pp-item {{font-weight: 600; font-size: 1.02rem;}}
  .pp-meta {{color: #6B7280; font-size: 0.88rem;}}
  .pp-tag {{display: inline-block; border-radius: 6px; padding: 0.05rem 0.45rem; font-size: 0.8rem;
            font-weight: 600; margin-left: 0.3rem;}}
  .stTabs [data-baseweb="tab"] p {{font-size: 1.02rem; font-weight: 600;}}
</style>
""", unsafe_allow_html=True)

sample = load_sample_lines()
first_day = min(l.invoice_date for l in sample)


def week_of(line) -> int:
    return (line.invoice_date - first_day).days // 7 + 1


last_week = max(week_of(l) for l in sample)
if "extra" not in st.session_state:
    st.session_state.extra = []          # lines read from uploaded invoices in this session
if "fixes" not in st.session_state:
    st.session_state.fixes = {}          # dish_id -> what-if fix the owner applied in this session

ingredients = load_ingredients()
names = {i.ingredient_id: i.name for i in ingredients}

with st.sidebar:
    st.subheader("Invoices received")
    week = st.slider("Through week", 1, last_week, last_week,
                     help="Shows the restaurant as of that week: only invoices delivered by then are counted.")
    st.divider()
    st.markdown("**Add an invoice**")
    upload = st.file_uploader("Add an invoice photo", type=["png", "jpg", "jpeg", "pdf"],
                              label_visibility="collapsed")
    if upload and st.button("Read invoice", type="primary", width="stretch"):
        if not has_api_key():
            st.error("GEMINI_API_KEY is not set, so new invoices cannot be read.")
        else:
            try:
                mime = mimetypes.guess_type(upload.name)[0] or "image/png"
                new = extract_invoice(upload.getvalue(), mime)
                st.session_state.extra = st.session_state.extra + new
                model_match(sample + st.session_state.extra, ingredients)   # match any new items once; cached
                st.success(f"Read {len(new)} lines with {MODEL}.")
            except Exception as e:  # show the failure instead of hiding it
                st.error(f"Could not read this invoice: {e}")
    st.divider()
    if st.button("Start over", help="Clears confirmations and uploaded invoices.", width="stretch"):
        CONFIRMATIONS.unlink(missing_ok=True)
        st.session_state.extra = []
        st.session_state.fixes = {}
        st.rerun()

lines = [l for l in sample if week_of(l) <= week] + st.session_state.extra
matches, costs, dishes, queue = run(lines)
previous, previous_value, earlier_costs = {}, None, {}
if week > 1:
    _, earlier_costs, earlier, _ = run([l for l in sample if week_of(l) <= week - 1])
    previous = {d.dish_id: d for d in earlier}
    previous_value = business_value(earlier, load_sales())

# What-if fixes: re-cost a dish with a new menu price or a smaller portion of one ingredient.
# They live only in this session; the recipes on disk do not change.
recipes = {r.dish_id: r for r in load_recipes()}


def with_fix(recipe, fix):
    if fix["kind"] == "price":
        return recipe.model_copy(update={"menu_price": fix["price"]})
    parts = [ri.model_copy(update={"quantity": ri.quantity * (1 - fix["cut"])})
             if ri.ingredient_id == fix["ingredient"] else ri for ri in recipe.ingredients]
    return recipe.model_copy(update={"ingredients": parts})


def plate_cost(cs, ri) -> float:
    c = cs.get(ri.ingredient_id)
    return ri.quantity * c.cost_per_base_unit / c.yield_pct if c else 0.0


def suggest(d):
    """For a dish that crossed its target this week: the ingredient that moved it, and two fixes."""
    p = previous.get(d.dish_id)
    if not p or not d.below_target or p.below_target or d.food_cost_pct - p.food_cost_pct < 0.01:
        return None
    r = recipes[d.dish_id]
    rise, ri = max(((plate_cost(costs, x) - plate_cost(earlier_costs, x), x) for x in r.ingredients),
                   key=lambda t: t[0])
    target = r.target_food_cost_pct
    price = math.ceil(d.food_cost / target * 4) / 4                  # next quarter dollar
    while cost_dish(with_fix(r, {"kind": "price", "price": price}), costs).below_target:
        price += 0.25
    now = plate_cost(costs, ri)
    cut = math.ceil(100 * (d.food_cost - target * r.menu_price) / now) / 100 if now else 1.0
    while cut < 1 and cost_dish(with_fix(r, {"kind": "portion", "ingredient": ri.ingredient_id, "cut": cut}),
                                costs).below_target:
        cut += 0.01
    return {"was": p, "ingredient": ri.ingredient_id, "before": plate_cost(earlier_costs, ri), "now": now,
            "price": price, "cut": cut}


suggestions = {d.dish_id: s for d in dishes if d.dish_id not in st.session_state.fixes and (s := suggest(d))}
dishes = [cost_dish(with_fix(recipes[d.dish_id], st.session_state.fixes[d.dish_id]), costs)
          if d.dish_id in st.session_state.fixes else d for d in dishes]

with st.sidebar:
    st.caption(f"{len({l.invoice_id for l in lines})} invoices · {len(lines)} lines counted")
    st.caption("Invoice reading: " + ("on" if has_api_key() else "off (no model key set)"))

# Header
week_start = first_day + timedelta(days=7 * (week - 1))
logo_col, head_col = st.columns([1, 11], vertical_alignment="center")
if LOGO.exists():
    logo_col.image(str(LOGO), width=96)
head_col.markdown(
    f'<div class="pp-title">Per Plate</div>'
    f'<div class="pp-sub">Food cost and food margin per dish, from your supplier invoices. '
    f'No labor or overhead, so never profit.</div>'
    f'<span class="pp-week">Week {week} of {last_week} · invoices through {(week_start + timedelta(days=6)):%b %d}</span>',
    unsafe_allow_html=True)
st.write("")

tab_dishes, tab_confirm, tab_lines = st.tabs(
    [f"Dishes ({len(dishes)})", f"To confirm ({len(queue)})", f"Invoice lines ({len(lines)})"])

with tab_dishes:
    neg = [d for d in dishes if d.negative_margin]
    low = [d for d in dishes if d.below_target and not d.negative_margin]
    value = business_value(dishes, load_sales())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Negative food margin", len(neg), border=True)
    c2.metric("Below target food margin", len(low), border=True)
    delta = None
    if previous_value is not None:
        change = value["weekly_above_target"] - previous_value["weekly_above_target"]
        if abs(change) >= 1:
            delta = f"{'+' if change > 0 else '−'}${abs(change):,.0f} vs last week"
    c3.metric("Above target, per week", f"${value['weekly_above_target']:,.0f}", delta=delta,
              delta_color="inverse", border=True,
              help="Food dollars spent above target on the flagged dishes at this week's sales: what repricing "
                   "or re-portioning them back to target would recover. An upper bound.")
    c4.metric("Provisional dishes", sum(bool(d.unconfirmed_ingredients) for d in dishes),
              border=True, help="Dishes using at least one ingredient whose invoice match the chef has not confirmed.")
    st.caption(f"About ${value['annual_above_target']:,.0f} a year, or {value['points_of_revenue']:.1f} points of "
               f"${value['weekly_revenue'] * 52:,.0f} yearly revenue, if nothing changes. "
               f"Target food cost: {dishes[0].target_food_cost_pct:.0%} of menu price." if dishes else "")

    fixed = [d for d in dishes if d.dish_id in st.session_state.fixes]
    if suggestions or fixed:
        st.markdown("#### What to do this week")
    for d in dishes:
        s = suggestions.get(d.dish_id)
        if not s:
            continue
        ing = names.get(s["ingredient"], s["ingredient"]).lower()
        with st.container(border=True):
            a, b, c = st.columns([5, 2.2, 2.2], vertical_alignment="center")
            a.markdown(
                f'<div class="pp-item">{d.name}<span class="pp-tag" style="background:#FDECEA;color:{RED}">'
                f'{s["was"].food_cost_pct:.0%} → {d.food_cost_pct:.0%} food cost</span></div>'
                f'<div class="pp-meta">The {ing} on each plate now costs ${s["now"]:.2f}, up from '
                f'${s["before"]:.2f} last week. Target is {d.target_food_cost_pct:.0%}.</div>',
                unsafe_allow_html=True)
            if b.button(f"Raise price to ${s['price']:.2f}", key=f"price-{d.dish_id}", width="stretch",
                        help=f"From ${d.menu_price:.2f}. Brings food cost back to target."):
                st.session_state.fixes[d.dish_id] = {"kind": "price", "price": s["price"], "old": d.menu_price}
                st.rerun()
            if s["cut"] < 0.5:
                if c.button(f"Use {s['cut']:.0%} less {ing}", key=f"cut-{d.dish_id}", width="stretch",
                            help="Smaller portion of that ingredient, same menu price. Brings food cost back to target."):
                    st.session_state.fixes[d.dish_id] = {"kind": "portion", "ingredient": s["ingredient"],
                                                         "cut": s["cut"]}
                    st.rerun()
            else:
                c.caption(f"Cutting {ing} alone would take {s['cut']:.0%} off the portion.")
    for d in fixed:
        f = st.session_state.fixes[d.dish_id]
        what = (f"price ${f['old']:.2f} → ${f['price']:.2f}" if f["kind"] == "price"
                else f"{f['cut']:.0%} less {names.get(f['ingredient'], f['ingredient']).lower()}")
        a, b = st.columns([7.2, 2.2], vertical_alignment="center")
        a.success(f"**{d.name}:** {what}. Food cost is now {d.food_cost_pct:.1%}.")
        if b.button("Undo", key=f"undo-{d.dish_id}", width="stretch"):
            del st.session_state.fixes[d.dish_id]
            st.rerun()

    def flag(d):
        if d.negative_margin:
            return "Negative food margin"
        return "Below target" if d.below_target else ""

    table = pd.DataFrame([{
        "Dish": d.name,
        "Menu price": d.menu_price,
        "Food cost": d.food_cost,
        "Food margin": d.food_margin,
        "Food cost %": round(d.food_cost_pct * 100, 1),
        "Change vs last week (pts)": (round((d.food_cost_pct - previous[d.dish_id].food_cost_pct) * 100, 1)
                                      if d.dish_id in previous else None),
        "Flag": flag(d),
        "Missing prices": ", ".join(names.get(i, i) for i in d.missing_ingredients),
    } for d in sorted(dishes, key=lambda d: -d.food_cost_pct)])

    def flag_style(v):
        if v == "Negative food margin":
            return f"color: {RED}; font-weight: 600"
        return f"color: {ORANGE}; font-weight: 600" if v else ""

    def change_style(v):
        if pd.isna(v) or abs(v) < 1:
            return "color: #6B7280"
        return f"color: {RED}; font-weight: 600" if v > 0 else "color: #067647; font-weight: 600"

    styled = (table.style
              .map(flag_style, subset=["Flag"])
              .map(change_style, subset=["Change vs last week (pts)"]))
    st.dataframe(
        styled, hide_index=True, width="stretch", height=36 * (len(table) + 1) + 4,
        column_config={
            "Menu price": st.column_config.NumberColumn(format="$%.2f"),
            "Food cost": st.column_config.NumberColumn(format="$%.2f"),
            "Food margin": st.column_config.NumberColumn(format="$%.2f"),
            "Food cost %": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
            "Change vs last week (pts)": st.column_config.NumberColumn(format="%+.1f"),
        })

with tab_confirm:
    st.markdown("Confirm the matches that move the most food dollars first. "
                "Each product is confirmed once and never asked about again.")
    if not queue:
        st.success("Nothing left to confirm.")
    options = ["(not a recipe ingredient)"] + [i.ingredient_id for i in ingredients]
    label = {o: names.get(o, o) for o in options}
    for q in queue[:10]:
        sure = q.get("confidence", 0.0)
        tag_bg, tag_fg = ("#EAF6EE", "#067647") if sure >= 0.9 else ("#FEF3E7", ORANGE)
        with st.container(border=True):
            a, b, c = st.columns([5, 3, 1.2], vertical_alignment="center")
            a.markdown(
                f'<div class="pp-item">{q["description"]}'
                f'<span class="pp-tag" style="background:{tag_bg};color:{tag_fg}">{sure:.0%} sure</span></div>'
                f'<div class="pp-meta">Pack {q["pack_raw"]} · ${q["dollar_impact"]:,.2f} a week</div>',
                unsafe_allow_html=True)
            default = options.index(q["suggested"]) if q["suggested"] in options else 0
            choice = b.selectbox("Ingredient", options, index=default, key=f"sel-{q['item_key']}",
                                 format_func=label.get, label_visibility="collapsed")
            if c.button("Confirm", key=f"btn-{q['item_key']}", type="primary", width="stretch"):
                save_confirmation(q["item_key"], None if choice == options[0] else choice)
                st.rerun()
    if len(queue) > 10:
        st.caption(f"Showing the top 10 of {len(queue)}.")
    done = load_confirmations()
    if done:
        st.caption(f"{len(done)} confirmed so far. Use Start over in the sidebar to clear them.")

with tab_lines:
    by_id = {}
    for l in lines:
        by_id.setdefault(l.invoice_id, l)
    ids = sorted(by_id, reverse=True)
    chosen = st.selectbox(
        "Invoice", ["All invoices"] + ids,
        format_func=lambda i: i if i == "All invoices"
        else f"{i} · {by_id[i].vendor} · {by_id[i].invoice_date:%b %d}")
    shown = lines if chosen == "All invoices" else [l for l in lines if l.invoice_id == chosen]
    view = pd.DataFrame([{
        "Invoice": l.invoice_id,
        "Date": l.invoice_date,
        "Supplier": l.vendor,
        "Item code": l.item_code,
        "Description": l.raw_description,
        "Pack": l.pack_raw,
        "Qty": l.qty,
        "Unit": l.price_uom,
        "Unit price": l.unit_price,
        "Line total": l.extended_price,
        "Credit": l.is_credit,
    } for l in shown])
    money = {"Unit price": st.column_config.NumberColumn(format="$%.2f"),
             "Line total": st.column_config.NumberColumn(format="$%.2f"),
             "Date": st.column_config.DateColumn(format="MMM D")}
    image = None
    if chosen != "All invoices":
        image = next((p for p in (INVOICE_DIR / f"{chosen}.png", DEMO_DIR / f"{chosen}.png") if p.exists()), None)
    if image:
        with st.container(border=True):
            st.image(str(image), caption=f"{chosen} as received", width="stretch")
        st.markdown(f"**Read by the model:** {len(shown)} lines, "
                    f"${sum(l.extended_price for l in shown):,.2f} in total")
        st.dataframe(view.drop(columns=["Invoice", "Date", "Supplier"]), hide_index=True,
                     width="stretch", column_config=money)
    else:
        st.dataframe(view, hide_index=True, width="stretch", column_config=money)
