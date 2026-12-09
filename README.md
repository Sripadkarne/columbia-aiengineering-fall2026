# Per Plate

Team: Back of House · Columbia IEOR E4577, Fall 2026 · [Proposal](PROPOSAL.md) · [Status](STATUS.md)

Per Plate tells an independent restaurant which dishes have slipped below their target food margin. A model reads supplier invoices into line items; plain code converts pack sizes and units and computes every food cost and food margin.

## Run it

Python 3.10 or newer.

```bash
pip install -r requirements.txt

streamlit run app.py      # the app, on sample data
python costing.py         # the same dish table in the terminal
python eval.py            # evaluation against the answer key
pytest -q                 # pack-size parser tests
```

Everything above runs with no API key, on a synthetic restaurant in `data/`: 40 invoices over 10 weeks, 43 ingredients, 30 dishes. `python scripts/make_synthetic.py` regenerates it (fixed seed) and documents what is planted in it.

To read a new invoice photo, get a free Gemini API key at https://aistudio.google.com/apikey and set it:

```bash
export GEMINI_API_KEY=...
python extract.py data/invoices/INV-2040.png
```

The model defaults to `gemini-3.5-flash-lite`; set `PERPLATE_MODEL` to change it.

## What works today

| Piece | File | State |
| --- | --- | --- |
| Data contracts | `schemas.py` | Done. Invoice line, ingredient, ingredient cost, recipe, dish cost. |
| Pack sizes and units | `packs.py` | Works for `4/10#`, `CS 6/#10`, `12/3.5#AVG`, `6/1 GAL`, `15 DZ`, `12/3 CT` and similar. 26 tests pass; 2 known gaps are marked as expected failures in `tests/test_packs.py`. |
| Costing | `costing.py` | Works. Latest purchase sets the price, credits and returns never do, items priced by weight ignore the pack size, yield is applied per ingredient. Raises both flags: negative food margin and below target. |
| Confirmation queue | `costing.py` | Works. Unconfirmed matches are ranked by weekly dollar impact. |
| App | `app.py` | Works on sample data: dish table with flags, confirmation queue, invoice lines. Confirmations are saved to `data/confirmations.json`. |
| Evaluation | `eval.py` | Works on sample data: dish cost error, flag precision and recall before and after corrections, and the confirmation curve (dollar impact against arrival order). |
| Matching | `match.py` | First version: word overlap with a small abbreviation table. No model call yet. |
| Invoice extraction | `extract.py` | Written, **not yet run against the live API**. Without a key the app uses the hand-labeled sample lines. |

## What does not work yet

- Extraction has not been tested on a real photo.
- All data is synthetic and too clean: the eval scores near 100% because we wrote both the invoices and the answer key. Real invoices are the next step (see [STATUS.md](STATUS.md)).
- Order-level margin and pairings (the steak that sells the wine) are not built.
- The sales export is a hand-written `data/sales.csv`; there is no upload.
- Recipes are edited in `data/recipes.json`, not in the app.

## Layout

```
schemas.py     data contracts and the dish costing function
extract.py     invoice photo -> invoice lines (Gemini)
packs.py       pack-size parsing and unit conversion
match.py       invoice item -> recipe ingredient
costing.py     ingredient costs, dish costs, confirmation queue
app.py         Streamlit app
eval.py        evaluation
data/          sample restaurant: invoices, ingredients, recipes, sales, answer key
fixtures/      small example of each data shape
tests/         parser tests
scripts/       make_synthetic.py generates the synthetic restaurant; real_invoices/ built the real answer key
```

## Real held-out set

`python eval_real.py` checks the real answer key (27 Sysco invoices from one kitchen, see `data/real/README.md`)
and how many real pack strings `packs.py` parses. `python eval_real.py --extract` also runs the model on every
real invoice (needs `GEMINI_API_KEY`), caches the outputs in `data/real/brookshire/extracted/`, and scores them
line by line against the key.
