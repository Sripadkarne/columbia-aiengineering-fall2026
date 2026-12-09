# Status: intermediate submission, December 5, 2026

## Done

- The pipeline runs end to end on sample data: invoice lines, pack and unit conversion, ingredient matching, dish food cost and food margin, and both flags.
- Pack-size parser with tests, covering cases, cans, items priced by weight, fluid against weight ounces, and count packs.
- Credits and returns, substitute items, and per-ingredient yield are handled in costing.
- Confirmation queue ranked by weekly dollar impact.
- Streamlit app with the dish table, the confirmation queue and the invoice lines.
- Eval script reporting the measures from the proposal, before and after corrections, plus the confirmation curve.

Current eval (see `python eval.py`; the numbers below predate the 40-invoice synthetic restaurant and the real set):

| Measure | Before corrections | After corrections |
| --- | --- | --- |
| Items matched correctly | 15 of 16 | 16 of 16 |
| Dish food cost within $0.25 | 100% | 100% |
| Dish food cost off by over $1.00 | 0% | 0% |
| Flag precision | 100% | 100% |
| Flag recall | 100% | 100% |

These numbers are not meaningful yet. We wrote the invoices, the matcher and the answer key ourselves, which is the "too clean" problem from the proposal feedback. The one error is a substitute item (`TOM CRSHD HVY PUREE`) matched to heavy cream.

## Next

1. Run extraction on real invoice photos and measure line accuracy.
2. Build the held-out test set of 30 to 50 real invoices from one restaurant, with a hand-labeled answer key. Synthetic data stays for development only. This replaces the synthetic-only plan in section 4 of the proposal.
3. Replace word-overlap matching with a model call, keeping the confirmation queue.
4. Report the confirmation curve on real data: error removed per confirmation, dollar impact against arrival order.
5. Parser gaps: nested packs (`6/4/5 OZ`) and size ranges (`40/6-8 OZ`).
6. Order-level margin and pairings from the sales export.
7. Competition and market size: what Per Plate does against MarginEdge beyond price, and a bottom-up count of independent restaurants in our revenue band.

## Blocking

- **Real invoices.** We do not have them yet. The plan is to ask a restaurant for a month of invoices; the fallback is public-sector food purchasing records, which have the same distributor formats but come from cafeterias.
- **No API credits.** Extraction uses the Gemini free tier, so rate limits may slow the eval once the test set is 30 or more invoices.
