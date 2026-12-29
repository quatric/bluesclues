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
    if not any(k in path for k in ('furry', 'draw-along', 'hanukkah', 'spacebook', 'heart')):
        pale = (a.min(2) > 148) & (a.max(2) - a.min(2) < 45)    # takes the drop shadows too
    lab, _ = ndimage.label(pale)
    edge = set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])
    solid = ndimage.binary_opening(~np.isin(lab, list(edge - {0})), iterations=1)
    lab, n = ndimage.label(solid)
    size = ndimage.sum(solid, lab, range(1, n + 1))
    solid = np.isin(lab, [i + 1 for i, s in enumerate(size) if s > 0.03 * size.max()])
    # The background seen through the coil is walled in, so the edge fill misses it. It is in the rows above
    # the cover, the first row that is solid across the middle of the notebook.
    ys, xs = np.nonzero(solid)
    mid = slice(int(xs.min() + 0.25 * np.ptp(xs)), int(xs.min() + 0.55 * np.ptp(xs)))
    shade = (a.min(2) > 100) & (a.max(2) - a.min(2) < 50)    # backdrop, including its warm shadow
    cover = next(y for y in range(ys.min(), ys.max()) if (~shade)[y, mid].mean() > 0.92)
    if 'furry' in path or 'draw-along' in path:    # grey fur and a silver coil: only clear near-white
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
    out = out.crop(out.getbbox()); out.thumbnail((360, 360))
    return out

# Hue of each shirt color, as drawn by src/lib/data.ts.
SHIRT = {'red': '#d8262c', 'orange': '#f28c28', 'yellow': '#f5d020', 'green': '#3f9b3a', 'blue': '#1f5fd0', 'purple': '#7b3fa8'}

def recolor(im, color):
    """The crayon in the host's shirt color; None if it already is, or no loose crayon can be told apart."""
    a = np.array(im.convert('RGBA'))
    lab, n = ndimage.label(a[..., 3] > 128)
    boxes = ndimage.find_objects(lab)
    size = [int((lab[b] == i + 1).sum()) for i, b in enumerate(boxes)]
    long = lambda b: max(s.stop - s.start for s in b) / min(s.stop - s.start for s in b)
    crayons = [i for i, b in enumerate(boxes) if i != int(np.argmax(size)) and long(b) > 3.5 and size[i] > 0.1 * max(size)]
    if not crayons:
        return None
    mask = ndimage.binary_dilation(lab == crayons[0] + 1, iterations=1) & (a[..., 3] > 0)
    hsv = np.array(Image.fromarray(a[..., :3]).convert('HSV')).astype(float)
    paint = mask & (hsv[..., 1] > 60) & (hsv[..., 2] > 60)    # leaves the black tip and end alone
    want = np.array(Image.new('RGB', (1, 1), SHIRT[color]).convert('HSV'))[0, 0].astype(float)
    now = np.median(hsv[..., 0][paint])
    if min(abs(now - want[0]), 256 - abs(now - want[0])) < 14:
        return None
    hsv[..., 0][paint] = want[0]
    for c in (1, 2):    # scaled around the middle, so the stripes keep their light and dark
        hsv[..., c][paint] = np.clip(hsv[..., c][paint] * want[c] / np.median(hsv[..., c][paint]), 0, 255)
    rgb = np.array(Image.fromarray(hsv.round().astype(np.uint8), 'HSV').convert('RGB'))
    a[..., :3][paint] = rgb[paint]
    return Image.fromarray(a)

HOST = {'Steve': 'steve-notebook-crayon', 'Joe': 'joe-handy-dandy-reboot', 'Josh': 'josh-handy-dandy-notebook'}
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
    'you-blues-big-beat-band': 'notebook-music',
}

if __name__ == '__main__':
    files = sorted(glob.glob('.cache/hdn/*'))
    def find(key):
        hit = [f for f in files if key in pathlib.Path(f).stem]
        assert hit, key
        return min(hit, key=len)
    E = json.load(open('src/data/episodes.json')); A = json.load(open('src/data/art.json'))
    out = {}; made = {}
    for e in E:
        s = e['slug']
        key = SPECIAL.get(s)
        if not key:
            # Keep the existing screenshot where the shop sells no replica of that episode's notebook.
            if A.get(s, {}).get('notebook') or e['show'] == 'room' or not e['clues']: continue
            key = HOST.get(e.get('host'))
        if not key: continue
        f = find(key); name = re.sub(r'^handcrafted-|handy-dandy-|-handcrafted', '', pathlib.Path(f).stem)
        if name not in made:
            im = cut(f); im.save(OUT / f'{name}.webp', quality=88); made[name] = im.size
        color = e['shirt'].split(', ')[0].lower()
        if color in SHIRT:
            tinted = f'{name}-{color}'
            if tinted not in made:
                im = recolor(Image.open(OUT / f'{name}.webp'), color)
                if im: im.save(OUT / f'{tinted}.webp', quality=88); made[tinted] = im.size
            if tinted in made: name = tinted
        out[s] = {'src': f'/art/notebooks/{name}.webp', 'w': made[name][0], 'h': made[name][1]}
    json.dump(out, open('src/data/notebooks.json', 'w'), indent=1)
    print(len(out), 'episodes,', len(made), 'pictures; hosts', sorted({str(e.get('host')) for e in E}))
