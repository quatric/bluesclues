"""Cut out the handmade replica notebooks photographed by handydandynotebooks.com and assign one to each episode.
Downloads go in .cache/hdn (name.jpg|png); writes public/art/notebooks and src/data/notebooks.json."""
import glob, json, pathlib, re
import numpy as np
from PIL import Image
from scipy import ndimage

OUT = pathlib.Path('public/art/notebooks'); OUT.mkdir(parents=True, exist_ok=True)
SHOP = 'https://handydandynotebooks.com/'

# Fractions of the photo that hold the notebook, where the shop staged other things around it.
CROP = {'treasur': (0.19, 0.34, 0.72, 0.97), 'golden': (0.15, 0, 0.8, 0.78), 'nature': (0.4, 0, 1, 1)}

def cut(path):
    im = Image.open(path).convert('RGB')
    for key, (l, t, r, b) in CROP.items():
        if key in path:
            im = im.crop((int(l * im.width), int(t * im.height), int(r * im.width), int(b * im.height)))
    im.thumbnail((700, 700))
    a = np.array(im).astype(int)
    if 'treasur' in path:    # staged on a tan sheet
        a[np.abs(a - (250, 220, 155)).sum(2) < 45] = 255
    pale = (a.min(2) > 195) & (a.max(2) - a.min(2) < 30)
    if not any(k in path for k in ('furry', 'draw-along', 'hanukkah', 'spacebook', 'heart', 'asaurus')):
        pale = (a.min(2) > 148) & (a.max(2) - a.min(2) < 45)    # takes the drop shadows too
    lab, _ = ndimage.label(pale)
    edge = set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])
    solid = ndimage.binary_opening(~np.isin(lab, list(edge - {0})), iterations=1)
    lab, n = ndimage.label(solid)
    if not n:
        return None
    size = ndimage.sum(solid, lab, range(1, n + 1))
    solid = np.isin(lab, [i + 1 for i, s in enumerate(size) if s > 0.03 * size.max()])
    # The background seen through the coil is walled in, so the edge fill misses it. It is in the rows above
    # the cover, the first row that is solid across the middle of the notebook.
    ys, xs = np.nonzero(solid)
    if not ys.size:
        return None
    mid = slice(int(xs.min() + 0.25 * np.ptp(xs)), int(xs.min() + 0.55 * np.ptp(xs)))
    shade = (a.min(2) > 100) & (a.max(2) - a.min(2) < 50)    # backdrop, including its warm shadow
    cover = next((y for y in range(ys.min(), ys.max()) if (~shade)[y, mid].mean() > 0.92), ys.min())
    if any(k in path for k in ('furry', 'draw-along', 'asaurus')):    # grey fur, a silver or bone coil: only clear near-white
        solid[:cover] &= ~((a.min(2) > 185) & (a.max(2) - a.min(2) < 40))[:cover]
    else:    # everything up there is a coloured or dark coil; closing keeps its glints
        coil = (a.max(2) - a.min(2) > 75) | (a.max(2) < 125)
        solid[:cover] &= ndimage.binary_closing(coil, iterations=2)[:cover]
    if not any(k in path for k in ('furry', 'draw-along', 'hanukkah', 'spacebook')):    # shadow beside the crayon
        side = np.zeros_like(solid); side[:, int(xs.min() + 0.82 * np.ptp(xs)):] = True
        solid &= ~(side & (a.min(2) > 90) & (a.max(2) - a.min(2) < 25))
    if 'hanukkah' in path or 'spacebook' in path:    # a silver or white crayon: fill it from top to bottom
        for x in range(int(xs.min() + 0.82 * np.ptp(xs)), xs.max() + 1):
            rows = np.nonzero(solid[cover:, x])[0]
            if rows.size:
                solid[cover + rows.min():cover + rows.max() + 1, x] = True
    out = Image.fromarray(np.dstack([a, solid * 255]).astype(np.uint8))
    bbox = out.getbbox()
    if bbox is None:
        return None
    out = out.crop(bbox); out.thumbnail((360, 360))
    return out

HOST = {'Steve': 'steve-notebook-crayon', 'Joe': 'joe-handy-dandy-reboot', 'Josh': 'josh-handy-dandy-notebook'}
# Joe's crayon matches his shirt. His chair notebook keeps it on its left, as in the shop's green photo; the other
# colors' crayons come from the shop's photos of those colors, where they lie below a notebook shaped like the shirt.
# Purple is HOST['Joe'], the shop's chair with a purple crayon.
CHAIR = 'joe-chair-green-crayon'
CRAYONS = {'blue': 'joe-shirt-blue', 'orange': 'joe-shirt-orange', 'red': 'joe-shirt-red', 'yellow': 'joe-shirt-yellow'}

def pieces(im):
    """The loose parts of a cut-out, largest first."""
    a = np.array(im.convert('RGBA'))
    lab, n = ndimage.label(a[..., 3] > 128)
    out = []
    for i in sorted(range(n), key=lambda i: -(lab == i + 1).sum()):
        part = a.copy(); part[..., 3][~ndimage.binary_dilation(lab == i + 1, iterations=1)] = 0
        part = Image.fromarray(part)
        bbox = part.getbbox()
        if bbox:
            out.append((bbox, part.crop(bbox)))
    return out

def with_crayon(chair, shirt):
    """The chair notebook with its green crayon swapped for the one in a shirt notebook's photo."""
    parts = pieces(chair)
    if len(parts) < 2:
        raise ValueError('Could not separate notebook and crayon in chair photo')
    (box, book), (spot, green) = parts[:2]
    lying = next((p for _, p in pieces(shirt)[1:] if p.width > 4 * p.height), None)
    if lying is None:
        raise ValueError('Could not locate horizontal crayon in shirt photo')
    crayon = lying.rotate(-90, expand=True)    # the tip, on its left, goes to the top
    crayon = crayon.resize((round(crayon.width * green.height / crayon.height), green.height), Image.LANCZOS)
    out = Image.new('RGBA', chair.size)
    out.alpha_composite(book, box[:2])
    out.alpha_composite(crayon, (spot[0] + (green.width - crayon.width) // 2, spot[1]))
    return out

SPECIAL = {
    'blues-birthday': 'steve-birthday-notebook', 'blues-big-holiday': 'steve-holiday-notebook',
    'blues-big-pajama-party': 'steve-pajama-party-notebook', 'cafe-blue': 'notebook-cafe', 'nature': 'notebook-nature',
    'blues-big-treasure-hunt': 'notebook-treasur', 'draw-along-with-blue': 'draw-along',
    'bedtime-business': 'bedtime', 'blues-big-car-trip': 'joe-car', 'love-day': 'love-heart', 'meet-polka-dots': 'polka',
    'room-meet-blues-baby-brother': 'golden',
    'you-a-blues-clues-festival-of-lights': 'hanukkah', 'you-blues-night-before-christmas': 'christmas',
    'you-blues-rainy-day-rainbow': 'rainy-day', 'you-blues-snowy-day-surprise': 'snowtbook',
    'you-blues-treasure-hunt': 'pirate', 'you-its-your-birthday': 'notebook-party',
    'you-pajama-party-with-blue': 'notebook-night', 'you-sleepy-singalong-with-blue': 'notebook-night',
    'you-the-ghost-of-the-living-room': 'pumpkin', 'you-the-legend-of-the-jack-olantern': 'furry-scary',
    'you-what-i-like-about-blue': 'love-day', 'you-into-the-blueniverse': 'spacebook',
    'you-blues-big-beat-band': 'notebook-music', 'you-blues-dino-clues': 'notebookasaurus',
    'you-hola-mexico-city': 'josh-handy-dandy-notebook', 'you-rock-on-rainbow-puppy': 'rock-on-rainbow',
    'you-spring-is-here': 'josh-spring', 'you-the-thinking-squad': 'super-duper-flat',
}

if __name__ == '__main__':
    files = sorted(glob.glob('.cache/hdn/*'))
    def find(key):
        hit = [f for f in files if key in pathlib.Path(f).stem]
        assert hit, key
        return min(hit, key=len)
    with open('src/data/episodes.json') as f:
        E = json.load(f)
    with open('src/data/art.json') as f:
        A = json.load(f)
    out = {}; made = {}
    for e in E:
        s = e['slug']
        key = SPECIAL.get(s)
        if not key:
            # Keep the existing screenshot where the shop sells no replica of that episode's notebook.
            if A.get(s, {}).get('notebook') or e['show'] == 'room' or not e['clues']: continue
            key = HOST.get(e.get('host'))
        if not key: continue
        color = e['shirt'].split(', ')[0].lower()
        joe = key == HOST['Joe']    # not one of his special notebooks
        if joe and (color == 'green' or color in CRAYONS): key = CHAIR
        f = find(key); name = re.sub(r'^handcrafted-|handy-dandy-|-handcrafted', '', pathlib.Path(f).stem)
        if name not in made:
            im = cut(f)
            if im is None: continue
            im.save(OUT / f'{name}.webp', quality=88); made[name] = im.size
        if joe and color in CRAYONS:
            tinted = f'joe-chair-{color}-crayon'
            if tinted not in made:
                with Image.open(OUT / f'{name}.webp') as base_im:
                    shirt_im = cut(find(CRAYONS[color]))
                    if shirt_im is None: continue
                    im = with_crayon(base_im, shirt_im)
                im.save(OUT / f'{tinted}.webp', quality=88); made[tinted] = im.size
            name = tinted
        out[s] = {'src': f'/art/notebooks/{name}.webp', 'w': made[name][0], 'h': made[name][1]}
    with open('src/data/notebooks.json', 'w') as f:
        json.dump(out, f, indent=1)
    print(len(out), 'episodes,', len(made), 'pictures; hosts', sorted({str(e.get('host')) for e in E}))
