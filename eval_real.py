"""Evaluation on the real held-out set (data/real/brookshire): 27 Sysco invoices from one kitchen.

    python eval_real.py              # key integrity + pack parsing; extraction scored from cached outputs if present
    python eval_real.py --extract    # also call the model on every invoice (needs GEMINI_API_KEY) and cache the outputs
    python eval_real.py --extract --redo 138534759    # throw away one invoice's cached output and extract it again

Extraction outputs are cached in data/real/brookshire/extracted/<invoice_id>.json so results can be
re-scored without another model call.
"""
from __future__ import annotations

import io
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from packs import parse_pack
from schemas import InvoiceLine

REAL = Path(__file__).parent / "data" / "real" / "brookshire"
CACHE = REAL / "extracted"
FIELDS = ("qty", "unit_price", "extended_price")


def load_gold() -> list[dict]:
    return json.loads((REAL / "gold_lines.json").read_text())["invoices"]


def pack_raw(line: dict) -> str:
    """Sysco prints pack and size in separate columns; join them the way packs.py expects."""
    return f"{line['pack']}/{line['size']}" if line.get("pack") else line["size"]


def gold_lines(invoices: list[dict] | None = None) -> list[InvoiceLine]:
    """The answer key as InvoiceLine rows, for running matching and costing on real data."""
    out = []
    for inv in invoices or load_gold():
        for l in inv["lines"]:
            if l["out_of_stock"]:
                continue
            out.append(InvoiceLine(
                invoice_id=inv["invoice_id"], vendor=inv["vendor"], invoice_date=inv["invoice_date"] or date(2018, 1, 1),
                line_no=l["line_no"], item_code=l["item_code"], raw_description=l["raw_description"], pack_raw=pack_raw(l),
                qty=l["qty"], price_uom="EA" if l["split_case"] else l["price_uom"], unit_price=l["unit_price"],
                extended_price=l["extended_price"]))
    return out


def check_key(invoices: list[dict]) -> None:
    bad = [i["invoice_id"] for i in invoices
           if abs(sum(l["extended_price"] for l in i["lines"]) + i["fuel_surcharge"] - i["invoice_total"]) > 0.005]
    n = sum(len(i["lines"]) for i in invoices)
    print(f"Answer key: {len(invoices)} invoices, {n} lines, ${sum(i['invoice_total'] for i in invoices):,.2f}; "
          f"{len(invoices) - len(bad)}/{len(invoices)} sum to the printed invoice total")
    how = Counter(i["verification"] for i in invoices)
    print("  " + ", ".join(f"{v} {k}" for k, v in how.items()))
    kinds = Counter()
    for i in invoices:
        for l in i["lines"]:
            kinds["out-of-stock lines (no charge)"] += l["out_of_stock"]
            kinds["split-case lines"] += l["split_case"]
        kinds["invoices paid short by the city"] += bool(i["amount_paid_by_city"]) and abs(i["amount_paid_by_city"] - i["invoice_total"]) > 0.005
    print("  messy cases present: " + ", ".join(f"{v} {k}" for k, v in kinds.items()))


def check_packs(invoices: list[dict]) -> None:
    """How many real pack strings does packs.py turn into a quantity? No model involved."""
    seen, failed = {}, Counter()
    for i in invoices:
        for l in i["lines"]:
            raw = pack_raw(l)
            if raw not in seen:
                try:
                    seen[raw] = parse_pack(raw) is not None
                except Exception:
                    seen[raw] = False
            if not seen[raw]:
                failed[raw] += 1
    total = sum(len(i["lines"]) for i in invoices)
    print(f"Pack parsing: {total - sum(failed.values())}/{total} lines ({len(seen) - len(failed)}/{len(seen)} distinct pack strings) parsed")
    if failed:
        print("  not parsed: " + ", ".join(f"{k!r} x{v}" for k, v in failed.most_common(12)))


def invoice_pdf(inv: dict) -> bytes:
    """Just this invoice's pages, cut out of the city's payment-record PDF."""
    from pypdf import PdfReader, PdfWriter
    reader, writer = PdfReader(REAL / "pdfs" / inv["source_pdf"]), PdfWriter()
    for p in inv["source_pages"]:
        writer.add_page(reader.pages[p - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def run_extraction(invoices: list[dict], tries: int = 5) -> None:
    """Call the model on every invoice without a cached output. A failed call is retried, never cached."""
    import time
    from extract import extract_invoice
    CACHE.mkdir(exist_ok=True)
    for inv in invoices:
        out = CACHE / f"{inv['invoice_id']}.json"
        if out.exists():
            continue
        for attempt in range(1, tries + 1):
            try:
                rows = [json.loads(l.model_dump_json()) for l in extract_invoice(invoice_pdf(inv), "application/pdf")]
                out.write_text(json.dumps(rows, indent=1))
                print(f"  extracted {inv['invoice_id']}: {len(rows)} lines")
                break
            except Exception as e:
                print(f"  {inv['invoice_id']} attempt {attempt}/{tries} failed: {type(e).__name__}: {str(e)[:90]}")
                time.sleep(15 * attempt)      # the free tier is often busy; wait longer each time
        else:
            print(f"  gave up on {inv['invoice_id']}; run the command again later to retry it")


def score_extraction(invoices: list[dict]) -> None:
    have = [i for i in invoices if (CACHE / f"{i['invoice_id']}.json").exists()]
    if not have:
        print("Extraction: not run yet (python eval_real.py --extract, with GEMINI_API_KEY set)")
        return
    found = full = n = extra = 0
    field_ok, by_how, total_ok = Counter(), defaultdict(lambda: [0, 0]), 0
    for inv in have:
        got = json.loads((CACHE / f"{inv['invoice_id']}.json").read_text())
        pool = defaultdict(list)
        for g in got:
            pool[str(g.get("item_code") or "").strip().lstrip("0")].append(g)
        charged = [l for l in inv["lines"] if not l["out_of_stock"]]
        for l in charged:
            n += 1
            by_how[inv["verification"]][1] += 1
            cands = pool.get(l["item_code"].lstrip("0"), [])
            g = next((c for c in cands if abs((c.get("extended_price") or 0) - l["extended_price"]) < 0.005), cands[0] if cands else None)
            if g is None:
                continue
            cands.remove(g)
            found += 1
            ok = {f: g.get(f) is not None and abs(float(g[f]) - float(l[f])) < 0.005 for f in FIELDS}
            for f, v in ok.items():
                field_ok[f] += v
            if all(ok.values()):
                full += 1
                by_how[inv["verification"]][0] += 1
        extra += sum(1 for c in pool.values() for g in c if abs(g.get("extended_price") or 0) > 0.005)
        got_total = sum((g.get("extended_price") or 0) for g in got) + inv["fuel_surcharge"]
        total_ok += abs(got_total - inv["invoice_total"]) < 0.005
    print(f"Extraction on {len(have)}/{len(invoices)} real invoices"
          + ("" if len(have) == len(invoices) else f" ({len(invoices) - len(have)} not extracted yet, not counted)") + ":")
    print(f"  lines found by item code       {found}/{n} ({found / n:.1%})")
    for f in FIELDS:
        print(f"  {f + ' correct':<31}{field_ok[f]}/{n} ({field_ok[f] / n:.1%})")
    print(f"  lines fully correct            {full}/{n} ({full / n:.1%})")
    for k, (a, b) in by_how.items():
        print(f"    on {k:<36}{a}/{b}")
    print(f"  charged lines not on the invoice  {extra}")
    print(f"  invoices whose lines sum to the printed total  {total_ok}/{len(have)}")


def main() -> None:
    invoices = load_gold()
    check_key(invoices)
    check_packs(invoices)
    if "--redo" in sys.argv:
        for invoice_id in sys.argv[sys.argv.index("--redo") + 1:]:
            if not invoice_id.startswith("--"):
                (CACHE / f"{invoice_id}.json").unlink(missing_ok=True)
    if "--extract" in sys.argv:
        run_extraction(invoices)
    score_extraction(invoices)


if __name__ == "__main__":
    main()
