# Demo: the week romaine jumped

For Jiatong and Zichen. This is the script for both the live demo on Saturday and the backup video.
The story is on slide 4 of the deck: before Per Plate the price jump goes unnoticed; with Per Plate the owner sees it the same week.

## What you deliver

1. **A screen recording, 3 to 5 minutes**, with your voices, following the script below.
   Save it as `demo/per_plate_demo.mp4`, at 1080p, under 90 MB (GitHub refuses files over 100 MB).
2. **Commit it and link it** from the top of the main `README.md`. Check the link opens in a private browser window.
3. **Be ready to do the same steps live** on Saturday. The video is the backup if the live demo fails.

Due: **before Demo Day, Saturday December 12, 11:00 AM.**

**Re-record (Dec 11):** the app was updated: new look, and a new "What to do this week" section with fix buttons. Record the video again with the script below (step 6c is new) and replace `demo/per_plate_demo.mp4` with the new file, same name.

## Set up (5 minutes, no API key needed)

```bash
git clone https://github.com/Sripadkarne/columbia-aiengineering-fall2026
cd columbia-aiengineering-fall2026
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser. Everything runs on your laptop on the sample restaurant: 40 supplier invoices over 10 weeks, 30 dishes.
Before every take, click **Start over** in the left sidebar. It clears earlier confirmations.

## The script

Keep the browser at full screen and zoom so the table is readable (Cmd and + once or twice).

| # | Do this | Say this (in your own words) |
|---|---|---|
| 1 | Show the app with the sidebar slider **Through week** at **7**. Dishes tab. | "This is a restaurant's menu in Per Plate, seven weeks in. Every dish has its food cost, its food margin, and food cost as a percent of the menu price. The owner's target is 30 percent." |
| 2 | Point at **Caesar Salad**: about 27%, no flag. | "The Caesar is healthy: 27 percent, under target." |
| 3 | Say the "before" part with the app still on week 7. | "Without Per Plate, here is what happens next. Monday, the produce invoice arrives. Romaine is up 80 percent. The chef signs for it and files it. The Caesar keeps selling at the same price, and nobody notices until the accountant says food cost is up." |
| 4 | Go to the **Invoice lines** tab, move the slider to **8**, choose invoice **INV-2031**. The invoice image appears. Point at the romaine line. | "With Per Plate, the chef photographs that invoice. A model reads it into line items: item code, description, pack, quantity, price. Here is the romaine line." |
| 5 | Back to the **Dishes** tab (slider still on 8). The table is sorted with the worst dishes on top. | "Per Plate re-costs every dish that uses romaine. Caesar Salad went from 27 to 41 percent food cost, up 14 points in one week. Chicken Caesar went to 39. Both are now flagged below target." |
| 6 | Point at the **Change vs last week** column. | "This column is what the owner looks at on Monday: what moved, and by how much." |
| 6b | Point at the **Above target, per week** box at the top: **$558**, with **+$246 vs last week** under it. | "And this is what it is worth. Last week the flagged dishes cost $312 a week more than target. After this invoice, $558. That is the money repricing would recover." |
| 6c | Scroll to **What to do this week**. On **Caesar Salad**, click **Raise price to $11.25**. Point at the green line and at **Above target, per week** dropping to about **$444**. | "Per Plate also says what to do. For each dish that went over target, it names the cause, here the romaine, and offers two fixes: raise the price, or use less of that ingredient. One click shows the result: the Caesar is back under 30 percent. Nothing is changed in the real menu; it is a what-if." |
| 7 | Open the **To confirm** tab. | "The model also matches each invoice item to a recipe ingredient, and it can be wrong. So the chef gets a short queue, with the matches that move the most money and that the system is least sure about first." |
| 8 | On the top item, leave the suggested ingredient and click **Confirm**. | "One tap confirms a match, and that product is never asked about again." |
| 9 | Back to **Dishes**. | "So the same week the price jumped, the owner knows which dishes to reprice or re-portion, and by how much. That is Per Plate." |

Total: about 3.5 minutes of talking. Do not rush; 4 to 5 minutes is fine.

If you click the wrong fix, press **Undo** next to it. Before every take, press **Start over**: it also clears the fixes.

## Facts to get right (the instructors will ask)

- Say **food cost** and **food margin**. Never say "profit": we do not count labor or overhead.
- The restaurant in the demo is **synthetic**: we generated it, with the romaine price jump planted on purpose. Say so if asked.
- In the demo the invoices are **already read**. Reading a new photo live needs an API key and a network; do not attempt it in the recording.
- Real-data numbers, if you mention them: on **27 real Sysco invoices** from one kitchen, the model read **all 406 line totals** correctly and all 27 invoices add up. On the synthetic restaurant the model matched **51 of 51** products.
- The fix buttons are a **what-if** for the session: they do not change the recipes or the menu. Raising a price assumes the same number of plates sell. Say "suggests", not "changes your menu".
- **Steak Frites Happy Hour** sits at about 90% food cost at the top of the table in every week. It is a deliberate loss leader in the sample menu; do not present it as the finding.
- Menu prices in the sample restaurant are low (the Caesar is $8) because they were set from week-1 costs. Do not comment on them.

## If something breaks

- The table looks wrong or the queue is empty: click **Start over** in the sidebar.
- The app will not start: check you activated the virtual environment and ran `pip install -r requirements.txt`.
- Anything else: message Sripad with a screenshot. Do not edit the code.
