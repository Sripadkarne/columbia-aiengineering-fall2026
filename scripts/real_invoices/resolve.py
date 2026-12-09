import json
d = json.load(open('parsed2.json')); inv, stub = d['invoices'], d['stub_totals']
def exact(r): return r['qty'] and r['unit_price'] and r['extended_price'] and abs(round(r['qty'] * r['unit_price'], 2) - r['extended_price']) < 0.005
todo = {}
for k, e in inv.items():
    groups, g = [], []
    for r in e['rows']:
        if r['type'] == 'item': g.append(r)
        elif r['type'] == 'group_total': groups.append([g, r['amount']]); g = []
    if g: groups.append([g, None])
    issues = []
    for g, tot in groups:
        for r in g:
            q, u, x = r['qty'], r['unit_price'], r['extended_price']
            if exact(r): r['check'] = 'ok'
            elif u and x and abs(round(x / u) * u - x) < 0.005 and round(x / u) >= 1: r['qty'] = int(round(x / u)); r['check'] = 'ok_qty_from_price'
            elif q and x and not u and abs(round(x / q, 2) * q - x) < 0.005: r['unit_price'] = round(x / q, 2); r['check'] = 'ok_unit_from_ext'
            else: r['check'] = 'FLAG'
        if tot is None: issues += [('no_group_total', r['item_code']) for r in g]; continue
        s = round(sum((r['extended_price'] or 0) for r in g), 2)
        bad = [r for r in g if r['check'] == 'FLAG']
        if abs(s - tot) < 0.005 and not bad: continue
        if len(bad) == 1:
            r = bad[0]; x = round(tot - sum((o['extended_price'] or 0) for o in g if o is not r), 2)
            if x > 0 and r['unit_price'] and abs(round(x / r['unit_price']) * r['unit_price'] - x) < 0.005: r['extended_price'] = x; r['qty'] = int(round(x / r['unit_price'])); r['check'] = 'fixed_from_group'; continue
            if x > 0 and r['qty'] and abs(round(x / r['qty'], 2) * r['qty'] - x) < 0.005: r['extended_price'] = x; r['unit_price'] = round(x / r['qty'], 2); r['check'] = 'fixed_from_group'; continue
        issues.append(('group_off', tot, s, [r['item_code'] for r in bad]))
    gt = round(sum(t for _, t in groups if t) + sum((r['amount'] or 0) for r in e['rows'] if r['type'] == 'charge'), 2)
    lines = round(sum((r['extended_price'] or 0) for r in e['rows'] if r['type'] == 'item') + sum((r['amount'] or 0) for r in e['rows'] if r['type'] == 'charge'), 2)
    truth = stub.get(k) or e.get('foot_total')
    e['computed_total'] = lines; e['truth'] = truth
    e['status'] = 'reconciled' if truth and abs(lines - truth) < 0.005 and not issues else 'needs_review'
    if e['status'] != 'reconciled': todo[k] = {'truth': truth, 'lines': lines, 'groups+charges': gt, 'issues': issues}
json.dump(d, open('parsed3.json', 'w'), indent=1)
B = "322834 323376 324294 324662 325089 325294 325588 325899 326193 326403 326981 327258 327831 327906 328256 328798 329140 330510 331830".split()
isB = lambda e: e['pages'][0][0][13:19] in B
print('Brookshire reconciled:', sum(e['status'] == 'reconciled' and isB(e) for e in inv.values()), 'of', sum(isB(e) for e in inv.values()), '| all:', sum(e['status'] == 'reconciled' for e in inv.values()), 'of', len(inv))
for k, t in todo.items():
    if isB(inv[k]): print(k, inv[k]['pages'][0][0][13:19], [p[1] for p in inv[k]['pages']], t)
