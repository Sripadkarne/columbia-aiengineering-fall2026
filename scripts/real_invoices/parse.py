import json, glob, re, collections
NUMFIX = str.maketrans({'a':'4','A':'4','T':'7','O':'0','o':'0','l':'1','I':'1','S':'5','s':'5','B':'8','Z':'2','z':'2','G':'6','g':'9',',':'.',':':'.',';':'.'})
def money(t):
    t = t.strip().translate(NUMFIX); t = re.sub(r'[^0-9.\-]', '', t)
    m = re.search(r'(\d+)\.(\d{2})(-?)$', t)
    return (float(m.group(1) + '.' + m.group(2)) * (-1 if m.group(3) or t.startswith('-') else 1)) if m else None
def intval(t):
    t = re.sub(r'[^0-9]', '', t.translate(NUMFIX)); return int(t) if t else None
pages = [json.load(open(f)) for f in sorted(glob.glob('ocr/*.json'))]
# invoice totals printed on the city's check stubs (typed, clean)
stub = {}
for p in pages:
    if not p['invoice_page']:
        for m in re.finditer(r'\b(13[0-9]{7})\s+([0-9,]+\.[0-9]{2})', p['text']): stub[m.group(1)] = float(m.group(2).replace(',', ''))
inv = collections.OrderedDict()
for p in pages:
    if not p['invoice_page']: continue
    head = p['head']
    m = re.search(r'\b(6\d{5}|4\d{5})\s+(13\d{7})\s+\S*\s*(\d)?', head)
    cust, num = (m.group(1), m.group(2)) if m else (None, None)
    if not num:
        m2 = re.search(r'\b(13[0-9]{7})\b', head); num = m2.group(1) if m2 else None
    d = re.search(r'\b(\d{1,2})/(\d{2})/(\d{2})\b', head)
    date = f"20{d.group(3)}-{int(d.group(1)):02d}-{d.group(2)}" if d else None
    xs = p['col_starts']
    rows = []
    for r in p['rows']:
        cells = sorted(((xs[int(k)], v) for k, v in r['cells'].items()), key=lambda c: c[0])
        text = ' '.join(v for _, v in cells)
        code = [(x, re.search(r'\d{7}', v.replace(' ', '')).group()) for x, v in cells if 1500 < x < 2100 and re.fullmatch(r'\D{0,2}\d{7}\D{0,2}', v.replace(' ', ''))]
        if re.search(r'GROUP\s*TOTAL', text.upper().replace('0', 'O')):
            ms = [money(v) for x, v in cells if x > 2100 and money(v) is not None]
            rows.append({'type': 'group_total', 'amount': ms[-1] if ms else None}); continue
        if re.search(r'SURCHARGE|CHGS FOR', text.upper()):
            ms = [money(v) for x, v in cells if x > 2100 and money(v) is not None]
            rows.append({'type': 'charge', 'desc': 'FUEL SURCHARGE', 'amount': ms[-1] if ms else None}); continue
        if not code: continue
        cx, item = code[0]
        left = [(x, v) for x, v in cells if x < cx]
        desc_c = max(left, key=lambda c: len(re.sub(r'[^A-Za-z]', '', c[1]))) if left else (0, '')
        pre = [(x, v) for x, v in left if x < desc_c[0] and x > 150]
        right = [money(v) for x, v in cells if cx < x < 2640 and money(v) is not None]
        unit, ext = (right[0], right[-1]) if len(right) >= 2 else ((None, right[0]) if right else (None, None))
        toks = [v.strip() for _, v in pre if v.strip()]
        size = toks[-1] if toks else None
        pack = toks[-2] if len(toks) >= 2 else None
        qty = None; um = None; split = False
        for x, v in pre[:-2] if len(pre) > 2 else []:
            t = v.strip()
            if qty is None and re.search(r'\d', t) and x < 420: qty = intval(t); split = split or bool(re.search(r'\d\s*[Ss5]$', t)) and False
            elif re.fullmatch(r'[CcEeZzOo=é£:]?[Ss5]', t) and x < 360: split = True
            elif re.fullmatch(r'\W?[A-Za-z=]{1,2}[Ss]\W?', t): um = 'CS'
        rows.append({'type': 'item', 'item_code': item, 'raw_description': desc_c[1].strip(), 'qty': qty, 'split': split, 'price_uom': um or 'CS',
                     'pack': pack, 'size': size, 'unit_price': unit, 'extended_price': ext, 'y': r['y']})
    foot = [money(x) for x in re.findall(r'[0-9][0-9,]*\.[0-9]{2}', p['foot'])]
    key = num or f"UNKNOWN_{p['pdf']}_{p['page']}"
    e = inv.setdefault(key, {'invoice_id': num, 'customer': cust, 'date': date, 'pages': [], 'rows': [], 'foot_total': None})
    e['pages'].append((p['pdf'], p['page'])); e['rows'] += rows
    e['customer'] = e['customer'] or cust; e['date'] = e['date'] or date
    if foot: e['foot_total'] = foot[-1]
rep = []
for k, e in inv.items():
    items = [r for r in e['rows'] if r['type'] == 'item']
    # repair qty / unit / ext using qty*unit=ext and group totals
    grp, groups = [], []
    for r in e['rows']:
        if r['type'] == 'item': grp.append(r)
        elif r['type'] == 'group_total': groups.append((grp, r['amount'])); grp = []
    if grp: groups.append((grp, None))
    for g, tot in groups:
        for r in g:
            q, u, x = r['qty'], r['unit_price'], r['extended_price']
            if q and u and x and abs(q * u - x) < 0.015: r['check'] = 'ok'; continue
            if u and x and u > 0 and abs(round(x / u) * u - x) < 0.015 and round(x / u) >= 1: r['qty'] = int(round(x / u)); r['check'] = 'qty_inferred'; continue
            r['check'] = 'FLAG'
        bad = [r for r in g if r['check'] == 'FLAG']
        if tot is not None and len(bad) == 1:
            r = bad[0]; x = round(tot - sum(o['extended_price'] for o in g if o is not r), 2)
            if x > 0:
                r['extended_price'] = x
                if r['unit_price'] and abs(round(x / r['unit_price']) * r['unit_price'] - x) < 0.015: r['qty'] = int(round(x / r['unit_price'])); r['check'] = 'ext_from_group'
                elif r['qty'] and abs(round(x / r['qty'], 2) * r['qty'] - x) < 0.015: r['unit_price'] = round(x / r['qty'], 2); r['check'] = 'unit_from_group'
        g_ok = tot is not None and all(r['extended_price'] for r in g) and abs(sum(r['extended_price'] for r in g) - tot) < 0.015
        for r in g: r['group_ok'] = bool(g_ok)
    total = round(sum((r['extended_price'] or 0) for r in items) + sum((r['amount'] or 0) for r in e['rows'] if r['type'] == 'charge'), 2)
    truth = stub.get(k) or e['foot_total']
    e['computed_total'] = total; e['stub_total'] = stub.get(k)
    e['status'] = 'MATCH' if truth and abs(total - truth) < 0.015 else 'MISMATCH'
    rep.append((k, e['customer'], e['date'], len(e['pages']), len(items), sum(r['check'] == 'FLAG' for r in items), total, stub.get(k), e['foot_total'], e['status']))
json.dump({'invoices': inv, 'stub_totals': stub}, open('parsed.json', 'w'), indent=1)
print(len(stub), 'stub totals;', len(inv), 'invoices parsed')
for r in rep: print(*r)
print('MATCH', sum(r[-1] == 'MATCH' for r in rep), 'of', len(rep), '| missing from OCR:', sorted(set(stub) - set(inv)))
