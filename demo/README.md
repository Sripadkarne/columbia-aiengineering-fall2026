# Demo: the week romaine jumped

[Watch the demo video](per_plate_demo.mp4)

The demo follows one week in a sample restaurant. A produce invoice arrives with romaine up 80%. Without Per Plate, nobody notices until the accountant reports higher food cost. With Per Plate, the owner sees it the same week, along with which dishes it hit and what to do about it.

## Run it yourself

No API key needed. The invoices in the sample restaurant are already read.

```bash
git clone https://github.com/Sripadkarne/columbia-aiengineering-fall2026
cd columbia-aiengineering-fall2026
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Click **Start over** in the sidebar to reset confirmations and fixes.

## Walkthrough

| # | Step | What it shows |
|---|---|---|
| 1 | **Dishes** tab, slider **Through week** at 7. | Every dish with its food cost, food margin, and food cost as a percent of menu price. Target is 30%. Caesar Salad is at about 27%. |
| 2 | **Invoice lines** tab, slider at 8, choose **INV-2031**. | The week-8 produce invoice and the line items the model read from it, including the romaine line. |
| 3 | Back to **Dishes**. | Caesar Salad goes from 27% to 41% food cost and Chicken Caesar to 39%. Both are flagged, and **Change vs last week** shows the jump. |
| 4 | The **Above target, per week** box. | Food dollars above target on flagged dishes: $312 a week before the invoice, $558 after. |
| 5 | **What to do this week**: on Caesar Salad, click **Raise price to $11.25**. | For each dish that crossed target, the ingredient that caused it and two fixes: raise the price, or use less of that ingredient. One click shows the result. |
| 6 | **To confirm** tab, click **Confirm** on the top item. | The chef's queue of invoice-to-ingredient matches, largest dollar impact and lowest confidence first. Each product is confirmed once. |

## Notes

- The sample restaurant is synthetic: 40 invoices over 10 weeks and 30 dishes, with the romaine price jump planted on purpose. Results on real invoices are in the main [README](../README.md).
- Per Plate reports food cost and food margin, not profit. It does not count labor or overhead.
- The fix buttons are a what-if for the session. They do not change the recipes or the menu. Raising a price assumes the same number of plates sell.
- Steak Frites Happy Hour sits near 90% food cost every week. It is a deliberate loss leader in the sample menu.
- Reading a new invoice photo needs a `GEMINI_API_KEY`. See the main README.
