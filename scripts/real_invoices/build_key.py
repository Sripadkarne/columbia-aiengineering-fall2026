import json, re, glob, importlib.util, pytesseract, datetime
from pdf2image import convert_from_path
spec = importlib.util.spec_from_file_location('ocr', 'scripts/ocr.py'); ocr = importlib.util.module_from_spec(spec); spec.loader.exec_module(ocr)
B = "322834 323376 324294 324662 325089 325294 325588 325899 326193 326403 326981 327258 327831 327906 328256 328798 329140 330510 331830".split()
d = json.load(open('parsed3.json')); inv, stub = d['invoices'], d['stub_totals']
# hand transcriptions
hand = {}; cur = None
for ln in open('fixes.txt'):
    ln = ln.rstrip('\n')
    if not ln or ln.startswith('#'): continue
    if ln.startswith('I '): cur = hand.setdefault(ln[2:], {'lines': [], 'charge': 0.0, 'total': None}); grp = None
    elif ln.startswith('G '): grp = ln[2:]
    elif ln.startswith('C '): cur['charge'] = float(ln[2:])
    elif ln.startswith('T '): cur['total'] = float(ln[2:])
    else:
        c, q, s, u, p, z, desc, up, ex = ln.split('|')
        out = q == 'OUT'
        cur['lines'].append({'item_code': c, 'qty': 0 if out else int(q), 'split_case': s == 'S', 'price_uom': u, 'pack': p or None, 'size': z, 'raw_description': desc,
                             'unit_price': float(up) if up else None, 'extended_price': float(ex), 'category': grp, 'out_of_stock': out})
def date_of(pdf, pg, check_date):
    im = convert_from_path(f'pdfs/{pdf}.pdf', dpi=300, first_page=pg, last_page=pg)[0].convert('L')
    for rot in (0, 180):
        cand = ocr.deskew(im.rotate(rot) if rot else im)
        t = pytesseract.image_to_string(cand.crop((1780, 60, 2150, 200)), config='--psm 6 -c tessedit_char_whitelist=0123456789/')
        for m in re.finditer(r'(\d{1,2})/(\d{2})/(\d{2})', t):
            try: dt = datetime.date(2000 + int(m.group(3)), int(m.group(1)), int(m.group(2)))
            except ValueError: continue
            if datetime.timedelta(0) <= check_date - dt <= datetime.timedelta(days=75): return dt.isoformat()
    return None
key = []; bad = []
for k, e in inv.items():
    if e['pages'][0][0][13:19] not in B: continue
    if k.startswith('UNKNOWN'):
        m = [s for s in stub if s not in inv and abs(stub[s] - e['computed_total']) < 0.005]
        if len(m) != 1: bad.append((k, 'unidentified')); continue
        k = m[0]
    pdf = e['pages'][0][0]; cd = datetime.date.fromisoformat(pdf[-10:])
    if k in hand:
        h = hand[k]; lines = h['lines']; charge = h['charge']; total = h['total']; how = 'hand_transcribed'
    else:
        if e['status'] != 'reconciled' and not (abs(e['computed_total'] - (e.get('foot_total') or -1)) < 0.005 or k in ('138584701', '138606373')): bad.append((k, 'not reconciled')); continue
        lines = [{'item_code': r['item_code'], 'qty': r['qty'], 'split_case': bool(r.get('split')) or (r.get('pack') == 'ONLY'), 'price_uom': r['price_uom'], 'pack': None if r.get('pack') == 'ONLY' else r.get('pack'),
                  'size': r.get('size'), 'raw_description': r['raw_description'], 'unit_price': r['unit_price'], 'extended_price': r['extended_price'], 'category': None, 'out_of_stock': False}
                 for r in e['rows'] if r['type'] == 'item']
        charge = round(sum((r['amount'] or 0) for r in e['rows'] if r['type'] == 'charge'), 2); total = e['computed_total']; how = 'ocr_checked_against_printed_totals'
    s = round(sum(l['extended_price'] for l in lines) + charge, 2)
    if abs(s - total) > 0.005: bad.append((k, 'sum', s, total)); continue
    for i, l in enumerate(lines, 1): l['line_no'] = i
    first = min(e['pages'], key=lambda p: p[1]) if how != 'hand_transcribed' else None
    dts = [date_of(p[0], p[1], cd) for p in e['pages']]; dt = next((x for x in dts if x), None)
    key.append({'invoice_id': k, 'vendor': 'Sysco Indianapolis, LLC', 'customer': 'Brookshire Golf Club (City of Carmel, IN)', 'customer_no': '412940', 'invoice_date': dt,
                'source_pdf': pdf + '.pdf', 'source_pages': sorted(p[1] for p in e['pages']), 'fuel_surcharge': charge, 'invoice_total': total,
                'amount_paid_by_city': stub.get(k), 'verification': how, 'lines': lines})
key.sort(key=lambda x: (x['invoice_date'] or '9999', x['invoice_id']))
json.dump({'note': 'Answer key for the real held-out set. Source: City of Carmel, Indiana public accounts-payable records (2018). hand_transcribed = read line by line from the scan; ocr_checked_against_printed_totals = OCR output whose line sums match the printed group and invoice totals (numbers checked, description/pack/size text not proofread).', 'invoices': key}, open('gold_real.json', 'w'), indent=1)
print(len(key), 'invoices,', sum(len(x['lines']) for x in key), 'lines, $', round(sum(x['invoice_total'] for x in key), 2))
import collections; print(collections.Counter(x['verification'] for x in key), 'dated', sum(bool(x['invoice_date']) for x in key))
print('hand not used:', set(hand) - {x['invoice_id'] for x in key}); print('excluded:', bad)
