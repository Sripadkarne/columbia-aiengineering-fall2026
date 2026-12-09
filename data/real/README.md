# Real invoice set

**Source.** City of Carmel, Indiana, public accounts-payable records, vendor "Sysco Food Services", 2018:
https://cocdocs.carmel.in.gov/WebLink/browse.aspx?id=1463612&dbid=0&repo=CityofCarmel
Each PDF is one city payment record: a check stub, a claim voucher, then the scanned Sysco invoices it paid.

**Held-out set: `brookshire/`.** All 27 Sysco invoices (409 lines, $20,273.58, March to October 2018) delivered to
Brookshire Golf Club, the city-run golf course's food service (Sysco customer 412940). One kitchen, one vendor.

- `brookshire/pdfs/` the 19 payment records containing those invoices, as published.
- `brookshire/gold_lines.json` the answer key: every line with item code, quantity, pack, size, description,
  unit price and extended price, plus fuel surcharge and invoice total.

**How the key was made.** Every invoice's lines plus surcharge sum to the printed invoice total, to the cent.
- 11 invoices (`hand_transcribed`) were read line by line from the scans.
- 16 invoices (`ocr_checked_against_printed_totals`) come from OCR; quantities and prices are confirmed by
  qty x unit price = extended price and by the printed group and invoice totals. Their description, pack and
  size text has not been proofread and can contain OCR typos.

**Known limits.**
- 27 invoices, not 30 to 50: this is every Brookshire invoice in the 2018 folder.
- A golf-course grill, not a full-service restaurant. No catch-weight items appear, and yield loss is small.
- Real messy cases that do appear: split cases ("1S ... ONLY"), out-of-stock lines with no charge, fuel
  surcharges, two invoices the city paid short (`amount_paid_by_city` differs from `invoice_total`), pages
  scanned upside down or out of order, shaded scans.
- 2018 prices. No recipes or menu prices come with the invoices.

`ocr_draft.json` is the unreviewed OCR of the whole folder, including the Carmel Parks & Recreation
concession stand (customer 617399), which is not part of the held-out set.
Scripts that produced all of this are in `scripts/real_invoices/`.
