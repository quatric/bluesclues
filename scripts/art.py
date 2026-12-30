"""Build clue, answer and house artwork from the wiki into public/art and src/data/art.json.

Needs numpy, scipy and pillow. Run scripts/wiki.py first.
"""
import concurrent.futures, hashlib, io, json, pathlib, re, sys, urllib.request
import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from wiki import ROOT, CACHE, UA, api

OUT = ROOT / 'public/art'
Image.MAX_IMAGE_PIXELS = 250_000_000
EPISODES = json.loads((ROOT / 'src/data/episodes.json').read_text())
_pages_path = CACHE / 'pages.json'
PAGES = json.loads(_pages_path.read_text()) if _pages_path.exists() else {}
ALIAS = PAGES.pop('__alias', {})
INFO = {}
# Per-episode corrections found while checking the output by eye.
FIXES = json.loads((ROOT / 'scripts/art-fixes.json').read_text()) if (ROOT / 'scripts/art-fixes.json').exists() else {}


def page(e):
    return PAGES.get(ALIAS.get(e['wiki'], e['wiki']), {'images': [], 'text': ''})


def gallery(text):
    rx = r'^\s*(?:(?:File|Image):)?([^|\n\]\[={}]+\.(?:png|jpe?g|webp))\s*(?:\|([^\n]*))?$'
    return [(a.strip().replace('_', ' '), (b or '').strip()) for a, b in re.findall(rx, text, re.M | re.I)]


def load_info(names):
    names = sorted(set(names) - set(INFO))
    for i in range(0, len(names), 50):
        batch = names[i:i + 50]
        j = api(action='query', titles='|'.join('File:' + n for n in batch), prop='imageinfo', iiprop='url|size')
        back = {n['to']: n['from'] for n in j['query'].get('normalized', [])}
        for p in j['query']['pages']:
            if 'imageinfo' in p:
                INFO[back.get(p['title'], p['title']).split(':', 1)[1]] = p['imageinfo'][0]


def fetch(name):
    if name not in INFO:
        return None
    url = INFO[name]['url']
    if not url.startswith('https://'):
        raise ValueError(f'Refusing non-HTTPS image URL: {url}')
    path = CACHE / 'img' / hashlib.sha1(name.encode()).hexdigest()
    if not path.exists():
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
        path.write_bytes(data)
    try:
        return Image.open(path).convert('RGBA')
    except OSError:
        return None


def dist(a, color):
    return np.sqrt(((a[..., :3].astype(float) - color) ** 2).sum(-1))


def trim(a, pad=6):
    ys, xs = np.nonzero(a[..., 3] > 40)
    if not len(xs):
        return None
    y0, y1, x0, x1 = max(ys.min() - pad, 0), ys.max() + pad + 1, max(xs.min() - pad, 0), xs.max() + pad + 1
    return Image.fromarray(a[y0:y1, x0:x1])


def key(a, bg, loose=46, tight=16):
    """Clear the flat color behind a drawing without clearing the same color inside it."""
    d = dist(a, bg)
    labels, _ = ndimage.label(d < loose)
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    clear = np.isin(labels, edge[edge > 0]) | (d < tight)
    out = a.copy()
    soft = ndimage.binary_dilation(clear, iterations=2) & ~clear
    out[..., 3][clear] = 0
    out[..., 3][soft] = (np.clip((d[soft] - tight) / (110 - tight), 0.25, 1) * 255).astype(np.uint8)
    # Specks left over from compression.
    labels, n = ndimage.label(out[..., 3] > 0)
    if n:
        sizes = ndimage.sum_labels(np.ones_like(labels), labels, np.arange(1, n + 1))
        out[..., 3][np.isin(labels, np.nonzero(sizes < 25)[0] + 1)] = 0
    return out


def split_flat(a, bg, at=None):
    keyed = key(a, bg)
    solid = keyed[..., 3] > 60
    cols = ndimage.binary_dilation(solid.any(0), iterations=4)
    w = len(cols)
    gaps, start = [], None
    for x, on in enumerate(cols):
        if not on and start is None:
            start = x
        if on and start is not None:
            if start > 0:
                gaps.append((start + x) // 2)
            start = None
    # Words are uneven, so thirds can fall inside one: cuts picked by hand are fractions of the width.
    cuts = sorted(c for c in (round(f * w) for f in at or []) if 0 < c < w)
    for target in () if at else (w / 3, 2 * w / 3):
        near = [g for g in gaps if abs(g - target) < w * 0.12]
        cuts.append(min(near, key=lambda g: abs(g - target)) if near else int(target))
    parts = [trim(keyed[:, s:t]) for s, t in zip([0] + cuts, cuts + [w])]
    return parts if all(parts) else None


def yellowish(a):
    r, g, b = (a[..., i].astype(int) for i in range(3))
    return (r > 185) & (g > 135) & (r - b > 75) & (r >= g - 12) & (r - g < 100)


def split_cards(a):
    mask = ndimage.binary_opening(yellowish(a), iterations=2)
    labels, n = ndimage.label(mask)
    boxes = [b for b in ndimage.find_objects(labels)
             if (b[0].stop - b[0].start) > a.shape[0] * 0.3 and (b[1].stop - b[1].start) > a.shape[1] * 0.15]
    # A large enclosed shape inside a drawing also qualifies, so keep only the three biggest.
    boxes = sorted(boxes, key=lambda b: (b[0].stop - b[0].start) * (b[1].stop - b[1].start), reverse=True)[:3]
    if len(boxes) != 3:
        return None
    widths = sorted(b[1].stop - b[1].start for b in boxes)
    if widths[0] < widths[-1] * 0.7:
        return None
    parts = []
    for ys, xs in sorted(boxes, key=lambda b: b[1].start):
        card = a[ys, xs].copy()
        # Paint everything outside the card in the card's color, so odd card shapes key out too.
        inside = ndimage.binary_fill_holes(ndimage.binary_closing(mask[ys, xs], iterations=4))
        inside = ndimage.binary_erosion(inside, iterations=max(6, card.shape[1] // 40))
        paper = np.median(card[..., :3][mask[ys, xs]], axis=0)
        card[~inside, :3] = paper
        h = card.shape[0]
        parts.append(trim(key(card[int(h * 0.19):int(h * 0.96)], paper)))
    return parts if all(parts) else None


def composite(img, cuts=None):
    img.thumbnail((2400, 2400))
    # Some of these have a transparent surround, which reads as black until flattened.
    img = Image.alpha_composite(Image.new('RGBA', img.size, 'white'), img)
    a = np.array(img)
    ring = np.concatenate([a[2], a[-3], a[:, 2], a[:, -3]])[:, :3].astype(float)
    bg = np.median(ring, axis=0)
    if (dist(ring[None], bg)[0] < 40).mean() < 0.7:
        return None
    if bg.min() > 225:
        return split_cards(a)
    if img.width > img.height * 1.8:
        return split_flat(a, bg, cuts)
    return None


def notebook(img):
    """Lift the crayon drawing off the yellow notepad in a screenshot."""
    img.thumbnail((1400, 1400))
    a = np.array(img)
    yellow = ndimage.binary_opening(yellowish(a), iterations=1)
    labels, n = ndimage.label(yellow)
    if not n:
        return None
    sizes = ndimage.sum_labels(yellow, labels, np.arange(1, n + 1))
    pad = labels == sizes.argmax() + 1
    if pad.sum() < a.shape[0] * a.shape[1] * 0.04:
        return None
    filled = ndimage.binary_fill_holes(ndimage.binary_closing(pad, iterations=6))
    inner = ndimage.binary_erosion(filled, iterations=max(4, img.width // 120))
    ys, xs = np.nonzero(filled)
    top = ys.min() + (ys.max() - ys.min()) * 0.13
    paper = np.median(a[pad][:, :3], axis=0)
    d = dist(a, paper)
    ink = inner & (d > 55)
    ink[:int(top)] = False
    rim = inner & ~ndimage.binary_erosion(inner, iterations=3)
    labels, n = ndimage.label(ink, structure=np.ones((3, 3)))
    if not n:
        return None
    bad = set(np.unique(labels[rim & ink]))
    sizes = ndimage.sum_labels(ink, labels, np.arange(1, n + 1))
    keep = [i + 1 for i, s in enumerate(sizes) if s > 30 and i + 1 not in bad]
    if not keep:
        return None
    # Fingers and crayon tips poking in are a different color from the drawing itself.
    main_ink = np.median(a[labels == max(keep, key=lambda i: sizes[i - 1])][:, :3], axis=0)
    keep = [i for i in keep if dist(np.median(a[labels == i][:, :3], axis=0)[None], main_ink)[0] < 80]
    ink = np.isin(labels, keep)
    share = ink.sum() / max(inner.sum(), 1)
    if not 0.008 < share < 0.4:
        return None
    # White-filled drawings keep their own colors; only bare crayon strokes are redrawn solid.
    if (a[ink][:, :3].astype(float).mean(-1) > 200).mean() > 0.08:
        out = a.copy()
        out[..., 3] = 0
        out[..., 3][ink] = (np.clip((d[ink] - 40) / 60, 0.35, 1) * 255).astype(np.uint8)
        return trim(out)
    return solid_strokes(a, d, ink)


def solid_strokes(a, d, ink):
    """Crayon on yellow paper comes out thin and pale, so fill the grain in and thicken it."""
    # Take the fainter pixels that touch the strokes, then close the gaps left by the paper grain.
    soft = ndimage.binary_dilation(ink, iterations=3, mask=d > 30)
    mask = ndimage.binary_closing(np.pad(soft, 6), iterations=2)[6:-6, 6:-6]
    mask = ndimage.binary_dilation(mask, iterations=max(1, round(max(a.shape[:2]) / 700)))
    # Thickening also fattens stray flecks of paper, so drop anything tiny beside the drawing.
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if not n:
        return None
    sizes = ndimage.sum_labels(mask, labels, np.arange(1, n + 1))
    mask = np.isin(labels, 1 + np.flatnonzero(sizes > sizes.max() * 0.03))
    color = np.median(a[ink][:, :3].astype(float), axis=0)
    r, g, b = color
    # Black crayon reads as gold or brown here. The show redraws it in black, so do the same.
    color = np.array((35, 28, 30)) if r >= g >= b else color * 0.8
    out = np.zeros_like(a)
    out[..., :3] = color.astype(np.uint8)
    out[..., 3] = (ndimage.uniform_filter(mask.astype(float), 3) * 255).astype(np.uint8)
    return trim(out)


def outline_pale(img):
    """Give white, cream and other pale strokes a dark edge so they show on a light card."""
    a = np.array(img)
    solid = a[..., 3] > 120
    edge = solid & ~ndimage.binary_erosion(solid, iterations=2)
    if not edge.any():
        return img
    light = a[..., :3][edge] @ np.array([0.299, 0.587, 0.114])
    if (light > 185).mean() < 0.45:
        return img
    width = max(3, round(max(img.size) / 110))
    a = np.pad(a, ((width, width), (width, width), (0, 0)))
    grown = ndimage.binary_dilation(a[..., 3] > 90, iterations=width)
    under = np.zeros_like(a)
    under[grown] = (29, 35, 80, 255)
    return Image.alpha_composite(Image.fromarray(under), Image.fromarray(a))


def save(img, rel, size, quality=86):
    img = img.copy()
    img.thumbnail(size, Image.LANCZOS)
    if '/clue' in rel:
        img = outline_pale(img)
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, 'WEBP', quality=quality, method=5)
    return {'src': f'/art/{rel}', 'w': img.width, 'h': img.height}


BAD = re.compile(r'vhs|dvd|cover|logo|opening|theme|poster|trailer|\.gif', re.I)
ORDINALS = ('first|1st', 'second|2nd', 'third|3rd')
STOP = {'a', 'an', 'the', 'to', 'of', 'and', 'play', 'blue', 'with', 'some', 'her', 'his', 'in', 'on', 'for'}


def words(s):
    return [w for w in re.findall(r'[a-z]+', s.lower()) if w not in STOP]


def candidates(e):
    p = page(e)
    images = [i.replace('_', ' ') for i in p['images']]
    g = gallery(p.get('text', ''))
    comp = [i for tag in ('casey265314', 'alexanderbex', r'\b(3|three) clues\b') for i in images
            if re.search(tag, i, re.I) and not BAD.search(i)]
    each = []
    for n, clue in enumerate(e['clues']):
        noun = (words(clue['name']) or ['clue'])[-1]
        both = [(f, f'{f} {c}') for f, c in g if not BAD.search(f)]
        found = [f for f, s in both if re.search(rf'\b({ORDINALS[n]})[ _-]*clue', s, re.I)]
        found += [f for f, s in both if re.search(rf'\b{noun}\b', s, re.I) and re.search('clue|draw|notebook', s, re.I)]
        found += [i for i in images if re.match(r'\d+x\d+ ', i) and noun in i.lower()]
        # Some screenshots are simply named after the clue, e.g. "Arrow.PNG".
        bare = re.sub(r'^(a|an|the) ', '', clue['name'], flags=re.I)
        found += [i for i in images if re.fullmatch(rf'(a |an |the )?{re.escape(bare)}( clue)?\.\w+', i, re.I)]
        each.append(list(dict.fromkeys(found))[:8])
    answer = []
    want = words(e['answer'])
    both = [(f, c) for f, c in g if not BAD.search(f + ' ' + c) and not re.search(r'(3|three) clues', f + ' ' + c, re.I)]
    if want:
        has = lambda s: all(re.search(rf'\b{w}', s, re.I) for w in want)
        answer += [f for f, c in both if re.search('answer', f + ' ' + c, re.I) and has(f + ' ' + c)]
        answer += [f for f, c in both if re.search(r'\banswer\b', f + ' ' + c, re.I)]
        answer += [f for f, c in both if has(c or f) and not re.search('clue', f + ' ' + c, re.I)]
    maps = [i for i in images if re.search(r'background|\bback\b', i, re.I) and not BAD.search(i)]
    return comp, each, list(dict.fromkeys(answer))[:4], maps


def notebooks(e):
    """Pictures of the notebook, for the episodes that use their own design."""
    p = page(e)
    if not re.search(r'\[\[Category:[^\]|]*Notebook variants', p.get('text', ''), re.I):
        return []
    generic = re.compile(r'Crayon\)|sidetable|letter|drawing', re.I)
    named = [(f, c) for f, c in gallery(p.get('text', '')) if re.search('notebook', f + ' ' + c, re.I) and not generic.search(f + c)]
    named.sort(key=lambda x: not re.search('handy.dandy.*notebook', x[1], re.I))
    images = [i.replace('_', ' ') for i in p['images']]
    return list(dict.fromkeys([f for f, _ in named] + [i for i in images if re.search('notebook', i, re.I) and not generic.search(i)]))[:4]


def build(e):
    slug, out, fix = e['slug'], {}, FIXES.get(e['slug'], {})
    comp, each, answer, maps = C[slug]
    clues = [None, None, None]
    if len(e['clues']) == 3:
        # A three-card picture picked by hand comes before the ones found by file name.
        for name in ([fix['composite']] if fix.get('composite') else []) + comp:
            img = fetch(name)
            parts = img and composite(img, fix.get('cuts'))
            if parts:
                clues = [{**save(x, f'{slug}/clue{n + 1}.webp', (460, 460)), 'color': True, 'file': name}
                         for n, x in enumerate(parts)]
                break
        for n in range(3):
            if f'clue{n + 1}' in fix.get('drop', []):
                clues[n] = None
            if clues[n] or f'clue{n + 1}' in fix.get('drop', []):
                continue
            picked = fix.get('drawing', {}).get(f'clue{n + 1}')
            for name in [picked] if picked else each[n]:
                img = fetch(name)
                part = img and notebook(img)
                box = fix.get('erase', {}).get(f'clue{n + 1}')
                if part and box:
                    pixels = np.array(part)
                    h, w = pixels.shape[:2]
                    pixels[int(box[1] * h):int(box[3] * h), int(box[0] * w):int(box[2] * w), 3] = 0
                    part = trim(pixels)
                if part:
                    clues[n] = {**save(part, f'{slug}/clue{n + 1}.webp', (460, 460)), 'color': False, 'file': name}
                    break
    # Drawings cut by hand-picked boxes from a thinking-chair frame, where the flat sky or wall keys out.
    cut = fix.get('frame')
    img = cut and fetch(cut['file'])
    if img:
        # Boxes are given on a 720px-wide frame; cut from a larger copy so small drawings stay smooth.
        img = img.resize((2160, round(img.height * 2160 / img.width)), Image.LANCZOS)
        for n, box in enumerate(cut['boxes']):
            if box and cut.get('raw'):
                still = img.crop([v * 3 for v in box])
                clues[n] = {**save(still, f'{slug}/clue{n + 1}.webp', (460, 460)), 'color': True, 'file': cut['file']}
            elif box:
                a = np.array(img.crop([v * 3 for v in box]))
                ring = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])[:, :3].astype(float)
                cleared = key(a, np.median(ring, axis=0), loose=70, tight=30)
                # Slivers of a neighboring drawing poke in from the edges of the box.
                labels, _ = ndimage.label(cleared[..., 3] > 0)
                if labels.max():
                    main_part = np.bincount(labels.ravel())[1:].argmax() + 1
                    edges = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
                    cleared[..., 3][np.isin(labels, [i for i in edges if i and i != main_part])] = 0
                part = trim(cleared)
                if part:
                    clues[n] = {**save(part, f'{slug}/clue{n + 1}.webp', (460, 460)), 'color': False, 'file': cut['file']}
    out['clues'] = clues
    for name in [fix['notebook']] if fix.get('notebook') else notebooks(e):
        img = name and fetch(name)
        if img:
            out['notebook'] = {**save(img, f'{slug}/notebook.webp', (320, 320), 84), 'file': name}
            break
    if 'answer' in fix.get('drop', []):
        answer = []
    for name in [fix['answer']] if fix.get('answer') else answer:
        img = fetch(name)
        if img:
            out['answer'] = {**save(img, f'{slug}/answer.webp', (720, 540), 80), 'file': name}
            break
    for name in sorted(maps, key=lambda m: -INFO.get(m, {}).get('width', 0) / max(INFO.get(m, {}).get('height', 1), 1)):
        img = fetch(name)
        if img and img.width > img.height * 2.5:
            out['map'] = {**save(img, f'{slug}/map.webp', (9000, 540), 78), 'file': name}
            break
    return slug, out


C = {e['slug']: candidates(e) for e in EPISODES}


def main():
    (CACHE / 'img').mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    todo = [e for e in EPISODES if not only or e['slug'] in only]
    fetch_too = []
    for slug, fix in FIXES.items():
        if slug not in C:
            continue
        fetch_too.extend([fix.get('composite'), *fix.get('drawing', {}).values()])
        C[slug][2].extend(name for name in (fix.get('answer'), fix.get('frame', {}).get('file')) if name)
    load_info([n for e in todo for n in notebooks(e)] + [n for n in fetch_too if n])
    load_info([n for e in todo for part in (C[e['slug']][0], *C[e['slug']][1], C[e['slug']][2], C[e['slug']][3]) for n in part])
    target = ROOT / 'src/data/art.json'
    art = json.loads(target.read_text()) if only and target.exists() else {}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for slug, out in pool.map(build, todo):
            art[slug] = out
    from video import lay_over
    target.write_text(json.dumps(dict(sorted(lay_over(art).items())), indent=1) + '\n')
    n = [c for v in art.values() for c in v['clues'] if c]
    print(f"{len(n)} clues ({sum(c['color'] for c in n)} color), {sum('answer' in v for v in art.values())} answers, "
          f"{sum('map' in v for v in art.values())} maps")


if __name__ == '__main__':
    main()
