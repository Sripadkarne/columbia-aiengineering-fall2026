"""Per Plate: one-page Streamlit app.

    streamlit run app.py
"""
import mimetypes
from pathlib import Path

import pandas as pd
import streamlit as st

from costing import business_value, load_sales, load_ingredients, run
from extract import MODEL, extract_invoice, has_api_key, load_sample_lines
from match import CONFIRMATIONS, load_confirmations, model_match, save_confirmation

st.set_page_config(page_title="Per Plate", layout="wide")
st.title("Per Plate")
st.caption("Food cost and food margin per dish. No labor or overhead, so never profit.")

DEMO_DIR = Path(__file__).parent / "demo"
INVOICE_DIR = Path(__file__).parent / "data" / "invoices"

sample = load_sample_lines()
first_day = min(l.invoice_date for l in sample)


def week_of(line) -> int:
    return (line.invoice_date - first_day).days // 7 + 1


last_week = max(week_of(l) for l in sample)
if "extra" not in st.session_state:
    st.session_state.extra = []          # lines read from uploaded invoices in this session

with st.sidebar:
    st.header("Invoices received")
    week = st.slider("Through week", 1, last_week, last_week,
                     help="Shows the restaurant as of that week: only invoices delivered by then are counted.")
    upload = st.file_uploader("Add an invoice photo", type=["png", "jpg", "jpeg", "pdf"])
    if upload and st.button("Read invoice"):
        if not has_api_key():
            st.error("GEMINI_API_KEY is not set, so new invoices cannot be read.")
        else:
            try:
                mime = mimetypes.guess_type(upload.name)[0] or "image/png"
                new = extract_invoice(upload.getvalue(), mime)
                st.session_state.extra = st.session_state.extra + new
                model_match(sample + st.session_state.extra, load_ingredients())   # match any new items once; cached
                st.success(f"Read {len(new)} lines with {MODEL}.")
            except Exception as e:  # show the failure instead of hiding it
                st.error(f"Could not read this invoice: {e}")
    if st.button("Start over (clear confirmations and uploads)"):
        CONFIRMATIONS.unlink(missing_ok=True)
        st.session_state.extra = []
        st.rerun()
    st.write("Model key: " + ("found" if has_api_key() else "not set (reading new invoices is off)"))

lines = [l for l in sample if week_of(l) <= week] + st.session_state.extra
matches, costs, dishes, queue = run(lines)
ingredients = load_ingredients()
previous = {}
if week > 1:
    _, _, earlier, _ = run([l for l in sample if week_of(l) <= week - 1])
    previous = {d.dish_id: d for d in earlier}
st.sidebar.write(f"{len({l.invoice_id for l in lines})} invoices, {len(lines)} lines counted.")

tab_dishes, tab_confirm, tab_lines = st.tabs(
    [f"Dishes ({len(dishes)})", f"To confirm ({len(queue)})", f"Invoice lines ({len(lines)})"])

with tab_dishes:
    neg = [d for d in dishes if d.negative_margin]
    low = [d for d in dishes if d.below_target and not d.negative_margin]
    value = business_value(dishes, load_sales())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Negative food margin", len(neg))
    c2.metric("Below target food margin", len(low))
    c3.metric("Above target, per week", f"${value['weekly_above_target']:,.0f}",
              help="Food dollars spent above target on the flagged dishes at this week's sales: what repricing "
                   "or re-portioning them back to target would recover. An upper bound.")
    c4.metric("Provisional (unconfirmed prices)", sum(bool(d.unconfirmed_ingredients) for d in dishes))
    st.caption(f"About ${value['annual_above_target']:,.0f} a year, or {value['points_of_revenue']:.1f} points of "
               f"${value['weekly_revenue'] * 52:,.0f} yearly revenue, if nothing changes.")

    def flag(d):
        if d.negative_margin:
            return "Negative food margin"
        return "Below target" if d.below_target else ""

    st.dataframe(pd.DataFrame([{
        "Dish": d.name,
        "Menu price": d.menu_price,
        "Food cost": d.food_cost,
        "Food margin": d.food_margin,
        "Food cost %": round(d.food_cost_pct * 100, 1),
        "Change vs last week (pts)": (round((d.food_cost_pct - previous[d.dish_id].food_cost_pct) * 100, 1)
                                      if d.dish_id in previous else None),
        "Flag": flag(d),
        "Provisional": "yes" if d.unconfirmed_ingredients else "",
        "Missing prices": ", ".join(d.missing_ingredients),
    } for d in sorted(dishes, key=lambda d: -d.food_cost_pct)]), hide_index=True, width="stretch")

with tab_confirm:
    st.write("Confirm the matches that move the most food dollars first.")
    if not queue:
        st.success("Nothing left to confirm.")
    options = ["(not a recipe ingredient)"] + [i.ingredient_id for i in ingredients]
    for q in queue[:10]:
        a, b, c = st.columns([5, 3, 1])
        a.write(f"**{q['description']}**  `{q['pack_raw']}`  ·  ${q['dollar_impact']:,.2f} a week")
        default = options.index(q["suggested"]) if q["suggested"] in options else 0
        choice = b.selectbox("Ingredient", options, index=default, key=f"sel-{q['item_key']}",
                             label_visibility="collapsed")
        if c.button("Confirm", key=f"btn-{q['item_key']}"):
            save_confirmation(q["item_key"], None if choice == options[0] else choice)
            st.rerun()
    done = load_confirmations()
    if done:
        st.caption(f"{len(done)} confirmed so far. Use Start over in the sidebar to clear them.")

with tab_lines:
    ids = sorted({l.invoice_id for l in lines}, reverse=True)
    chosen = st.selectbox("Invoice", ["All invoices"] + ids)
    if chosen != "All invoices":
        image = next((p for p in (INVOICE_DIR / f"{chosen}.png", DEMO_DIR / f"{chosen}.png") if p.exists()), None)
        if image:
            st.image(str(image), caption=f"{chosen} as received")
    shown = lines if chosen == "All invoices" else [l for l in lines if l.invoice_id == chosen]
    st.dataframe(pd.DataFrame([l.model_dump() for l in shown]), hide_index=True, width="stretch")
