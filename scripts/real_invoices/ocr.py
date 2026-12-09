"""OCR Sysco invoice pages column by column. Output: one JSON per PDF page under ocr/."""
import sys, json, re, os, numpy as np, pytesseract
from PIL import Image
from pdf2image import convert_from_path

CUT = 105
def runs(v, thr, gap=6):
    out = []
    for i in np.where(v > thr)[0]:
        if out and i - out[-1][1] <= gap: out[-1][1] = int(i)
        else: out.append([int(i), int(i)])
    return out

def analyse(im):
    a = np.array(im) < 128
    H, W = a.shape
    if W < 3000 or H < 2200: return None
    rows = a[:, 150:2600].mean(axis=1)
    hl = [(s, e) for s, e in runs(rows, 0.6)]
    # header bottom: first strong line pair in the 350..700 band; body bottom: next strong line below 1500
    top = [e for s, e in hl if 420 < s < 700]
    bot = [s for s, e in hl if s > 1500]
    if len(top) < 1 or not bot: return None
    y0, y1 = max(top) + 3, min(bot) - 2
    body = a[y0:y1]
    cols = body.mean(axis=0)
    vl = [(s + e) // 2 for s, e in runs(cols, 0.55, gap=4)]
    return y0, y1, vl

def deskew(im):
    sm = im.resize((im.size[0]//4, im.size[1]//4))
    best, ba = -1, 0
    for k in range(-20, 21):
        ang = k * 0.1
        b = np.array(sm.rotate(ang, fillcolor=255)) < 128
        sc = float(np.var(b.sum(axis=1)))
        if sc > best: best, ba = sc, ang
    return im.rotate(ba, fillcolor=255, resample=Image.BICUBIC) if abs(ba) > 0.05 else im

def page(im):
    r = analyse(im)
    if not r: return None
    y0, y1, vl = r
    W = im.size[0]
    edges = [0] + vl + [W]
    GAP = 60
    strips, xs = [], []
    x = 0
    for s, e in zip(edges[:-1], edges[1:]):
        if e - s < 12: continue
        strips.append(im.crop((s + 4, y0, e - 3, y1))); xs.append((x, s)); x += (e - s - 7) + GAP
    canvas = Image.new('L', (x, y1 - y0), 255)
    for st, (cx, _) in zip(strips, xs): canvas.paste(st, (cx, 0))
    from PIL import ImageFilter
    small = canvas.resize((canvas.size[0]//2, canvas.size[1]//2), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    canvas = small.point(lambda v: 0 if v < CUT else 255).resize(canvas.size, Image.LANCZOS)
    d = pytesseract.image_to_data(canvas, config='--psm 6 -c preserve_interword_spaces=1', output_type=pytesseract.Output.DICT)
    lines = {}
    for i, t in enumerate(d['text']):
        if not t.strip(): continue
        key = (d['block_num'][i], d['par_num'][i], d['line_num'][i])
        cx = d['left'][i] + d['width'][i] / 2
        ci = max(j for j, (sx, _) in enumerate(xs) if sx <= cx + 1) if cx >= 0 else 0
        lines.setdefault(key, {'y': d['top'][i], 'cells': {}})['cells'].setdefault(ci, []).append(t)
    out = [{'y': v['y'] + y0, 'cells': {str(k): ' '.join(w) for k, w in sorted(v['cells'].items())}} for v in lines.values()]
    out.sort(key=lambda r: r['y'])
    return {'y0': y0, 'y1': y1, 'vlines': vl, 'col_starts': [s for _, s in xs], 'rows': out}

def header_footer(im, y0, y1):
    W, H = im.size
    head = pytesseract.image_to_string(im.crop((1700, 0, W, y0 - 60)), config='--psm 6')
    foot = pytesseract.image_to_string(im.crop((1700, y1, W, min(H, y1 + 480))), config='--psm 6')
    return head, foot

if __name__ == '__main__':
    pdf = sys.argv[1]; os.makedirs('ocr', exist_ok=True)
    base = os.path.basename(pdf)[:-4]
    pages = convert_from_path(pdf, dpi=300)
    for n, im in enumerate(pages, 1):
        im = im.convert('L')
        r = None
        if im.size[0] >= 3000:
            for rot in (0, 180):
                cand = deskew(im.rotate(rot) if rot else im)
                rr = analyse(cand)
                if not rr: continue
                hd = pytesseract.image_to_string(cand.crop((1500, 0, cand.size[0], rr[0] - 60)), config='--psm 6').upper()
                if 'INVOICE' in hd or 'SYSCO' in hd or 'CUSTOMER' in hd:
                    im = cand; r = page(im); break
        rec = {'pdf': base, 'page': n, 'size': im.size, 'invoice_page': bool(r)}
        if r:
            rec.update(r); rec['head'], rec['foot'] = header_footer(im, r['y0'], r['y1'])
        else:
            rec['text'] = pytesseract.image_to_string(im, config='--psm 6')[:1500]
        json.dump(rec, open(f'ocr/{base}_p{n:02d}.json', 'w'), indent=1)
        print(base, n, 'INV' if r else 'cover', len(r['rows']) if r else '', len(r['vlines']) if r else '')
