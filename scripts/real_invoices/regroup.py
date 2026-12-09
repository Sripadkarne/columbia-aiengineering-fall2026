import json, re, itertools
d = json.load(open('parsed.json')); inv, stub = d['invoices'], d['stub_totals']
def tot(e): return round(sum((r.get('extended_price') or 0) for r in e['rows'] if r['type'] == 'item') + sum((r.get('amount') or 0) for r in e['rows'] if r['type'] == 'charge'), 2)
def ham(a, b): return sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else 9
# 1. snap misread invoice numbers to the check-stub list
for k in list(inv):
    if k.startswith('UNKNOWN') or k in stub: continue
    c = [s for s in stub if ham(s, k) == 1 and s not in inv]
    if len(c) == 1: inv[c[0]] = inv.pop(k); inv[c[0]]['invoice_id'] = c[0]
# 2. attach unidentified pages to an identified invoice in the same record when that makes the printed total reconcile, else to the adjacent one
unk = [k for k in inv if k.startswith('UNKNOWN')]
for k in unk:
    e = inv[k]; pdf, pg = e['pages'][0]
    cands = [(j, o) for j, o in inv.items() if not j.startswith('UNKNOWN') and any(p[0] == pdf for p in o['pages'])]
    hit = [(j, o) for j, o in cands if j in stub and abs(tot(o) + tot(e) - stub[j]) < 0.015]
    if not hit:
        adj = [(j, o) for j, o in cands if any(abs(p[1] - pg) == 1 for p in o['pages']) and j in stub and tot(o) + tot(e) <= stub[j] + 0.015]
        hit = adj[:1]
    if hit:
        j, o = hit[0]; o['rows'] += e['rows']; o['pages'] += e['pages']; o['pages'].sort(); del inv[k]
ok = 0; out = []
for k, e in inv.items():
    e['computed_total'] = tot(e); e['stub_total'] = stub.get(k)
    truth = stub.get(k) or e.get('foot_total')
    e['status'] = 'reconciled' if truth and abs(e['computed_total'] - truth) < 0.015 else 'needs_review'
    ok += e['status'] == 'reconciled'
    out.append((k, e['customer'], len(e['pages']), sum(r['type'] == 'item' for r in e['rows']), e['computed_total'], truth, e['status']))
json.dump(d, open('parsed2.json', 'w'), indent=1)
ids = [k for k in inv if not k.startswith('UNKNOWN')]
print('invoices on check stubs:', len(stub), '| identified in OCR:', len(set(ids) & set(stub)), '| reconciled to the cent:', ok, '| unidentified page groups left:', sum(k.startswith('UNKNOWN') for k in inv))
print('reconciled line items:', sum(o[3] for o in out if o[-1] == 'reconciled'), 'of', sum(o[3] for o in out))
print('stub invoices with no OCR page yet:', sorted(set(stub) - set(inv)))
import collections; print(collections.Counter((o[1], o[-1]) for o in out))
