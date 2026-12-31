#!/usr/bin/env python3
"""Cut the framed pictures out of episode video, as listed in scripts/wall.json.

"picture" is the yellow clay frame in the living room, "felt" the oval Felt Friends frame,
"bedroom" the purple frame in Blue's bedroom. "letter" (the host with the mail), "skidoo" (the place they skidoo to) are kept whole; "fridge" and "board"
(the kitchen's refrigerator and bulletin board) are cut along their own outline. Boxes are
fractions of the video size. The wall around a frame is cut away along the frame's own edge (see cutout.py):
- "donor" names another spot, "<slug> <kind> <number>", whose frame replaces this one's where something covers it;
  "inner" is the part to keep, as fractions of the edge drawing, for an opening of an unusual size
- "place" says where the frame is in the shot, for one too covered to find
- "outline" gives the edge by hand, as fractions of the box, for a frame drawn differently from the usual ones
- "whole" keeps the box as a plain rounded picture, for a refrigerator that is only shown close up
- "own" goes by the frame's colors alone, for a frame with a shape of its own.
VIDEO_BASE is an HTTP address serving the episode files; shots are kept in .cache/wall, so it is only needed for new ones.
Writes public/art/<slug>/ and src/data/wall.json. Name slugs to redo only those."""
import concurrent.futures, hashlib, json, os, pathlib, subprocess, sys, urllib.parse
import cv2
import numpy as np
from PIL import Image, ImageDraw
import cutout
from video import deint

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/wall.json'
SHOTS = ROOT / '.cache/wall'
WHOLE = 'letter', 'skidoo', 'scene'   # cut as a plain rounded picture
WOOD = .058  # width of a bulletin board's frame, as a part of its cork
MARGIN = .13  # of wall kept around a frame's box, to find its edge in


def shot(slug, kind, spot):
    """The frame with some wall around it, or the box as it is for a letter."""
    key = hashlib.md5(json.dumps([spot['file'], spot['time'], spot['box']]).encode()).hexdigest()[:10]
    path = SHOTS / f'{slug}--{kind}--{key}.png'
    if not path.exists():
        SHOTS.mkdir(parents=True, exist_ok=True)
        if spot['file'].startswith('/art/'):   # only seen in a picture we already have
            im = cv2.imread(str(ROOT / 'public') + spot['file'])
        else:
            base = os.environ['VIDEO_BASE']
            if not base.startswith(('http://', 'https://')):
                raise ValueError(f'VIDEO_BASE must be an http(s) URL: {base}')
            url = base.rstrip('/') + '/' + urllib.parse.quote(spot['file'])
            bmp = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(spot['time']), '-i', url, *deint(spot['file']), '-frames:v', '1',
                                  '-f', 'image2pipe', '-vcodec', 'bmp', '-'], capture_output=True, check=True, timeout=300).stdout
            im = cv2.imdecode(np.frombuffer(bmp, np.uint8), cv2.IMREAD_COLOR)
        rows, cols = im.shape[:2]
        x0, y0, x1, y1 = spot['box']
        w, h = (0, 0) if kind in WHOLE or spot.get('whole') else ((x1 - x0) * MARGIN, (y1 - y0) * MARGIN)
        im = im[max(round((y0 - h) * rows), 0):round((y1 + h) * rows), max(round((x0 - w) * cols), 0):round((x1 + w) * cols)]
        cv2.imwrite(str(path), im)
    return cv2.imread(str(path))


def fridge(im, spot, others=()):
    """Fit the outline every refrigerator shares to this one, and cut along it. Where somebody stands in front of it,
    "also" names other times and the part of the refrigerator (fractions of its outline) to take from there."""
    big, mask, m, fit = fit_fridge(im, spot)
    size = big.shape[1], big.shape[0]
    for other, extra in zip(others, spot.get('also', [])):
        o, _, om, f = fit_fridge(other, spot)
        fit = min(fit, f)
        moved = cv2.warpPerspective(o, m @ np.linalg.inv(om), size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        part = np.zeros(mask.shape, np.uint8)
        x0, y0, x1, y1 = (round(v * mask.shape[1 - i % 2]) for i, v in enumerate(extra['part']))
        part[y0:y1, x0:x1] = 255
        part = cv2.GaussianBlur(cv2.warpPerspective(part, m, size), (0, 0), 2)[..., None] / 255
        big = (moved * part + big * (1 - part)).round().astype(np.uint8)
    shape = cv2.warpPerspective(mask, m, size, flags=cv2.INTER_AREA)
    return cutout.trim(np.dstack([big, cv2.erode(shape, np.ones((3, 3), np.uint8))])), fit


def fit_fridge(im, spot):
    if 'DVDRip' in spot['file']:   # stored as 720x480, shown as 4:3
        im = cv2.resize(im, (im.shape[1], round(im.shape[0] * 9 / 8)))
    seen = np.nonzero((im.max(2) > 40).mean(0) > .05)[0]   # without the black side bars
    im = im[:, seen[0] + (3 if seen[0] else 0):seen[-1] + 1 - (3 if seen[-1] < im.shape[1] - 1 else 0)]
    big = cv2.resize(im, None, fx=(q := 700 / im.shape[1]), fy=q, interpolation=cv2.INTER_CUBIC)
    mask, lines = np.hsplit(cv2.imread(str(cutout.FRAMES / 'fridge.png'), 0), 2)
    hsv = cv2.cvtColor(cv2.GaussianBlur(big, (0, 0), 2), cv2.COLOR_BGR2HSV).astype(int)
    dark = ((hsv[..., 2] < 140) & (hsv[..., 1] < 110)).astype(np.float32)
    want = (lines > 127).astype(np.float32)
    best = -1, None
    steps = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6)
    (h, w), (rows, cols) = want.shape, dark.shape
    for sx in (.84, .92, 1, 1.08):
        for sy in (.84, .92, 1, 1.15):
            # from the outline to the shot, starting from about the whole shot
            kx, ky = cols / w * sx, (rows / h if sy <= 1 else cols / w) * sy
            m = np.float32([[kx, 0, (cols - w * kx) / 2], [0, ky, (rows - h * ky) / 2 if sy <= 1 else 0]])
            try:
                for blur in (41, 9):
                    fit, m = cv2.findTransformECC(want, dark, m, cv2.MOTION_AFFINE, steps, None, blur)
            except cv2.error:
                continue
            if fit > best[0]:
                best = fit, m
    if best[0] < .5:
        raise ValueError(f'No refrigerator found at {spot["time"]}: {best[0]:.2f}')
    m = np.vstack([best[1], [0, 0, 1]]).astype(np.float32)
    if best[0] < .72:   # seen from the side
        fit, m = cv2.findTransformECC(want, dark, m, cv2.MOTION_HOMOGRAPHY, steps, None, 9)
        best = fit, m
    return big, mask, m, best[0]


def starfish(im):
    """Cut the bathroom's pink starfish frame, picture and all, from its pale striped wall."""
    big = cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    h, s, v = (c.astype(int) for c in cv2.split(cv2.cvtColor(cv2.GaussianBlur(big, (0, 0), 1.5), cv2.COLOR_BGR2HSV)))
    pink = (((h < 12) | (h > 168)) & (s > 62) & (v > 120)).astype(np.uint8)
    pink = cv2.morphologyEx(pink, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    shape = max(cv2.findContours(pink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    mask = cv2.drawContours(np.zeros(pink.shape, np.uint8), [shape], -1, 255, -1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    mask = cv2.GaussianBlur(cv2.erode(mask, np.ones((3, 3), np.uint8)), (0, 0), 1.2)
    return cutout.trim(np.dstack([big, mask]))


def board(im):
    """Find the cork by its color, then cut along the pale wood around it."""
    big = cv2.resize(im, None, fx=(q := 700 / im.shape[1]), fy=q, interpolation=cv2.INTER_CUBIC)
    h, s, v = (c.astype(int) for c in cv2.split(cv2.cvtColor(cv2.GaussianBlur(big, (0, 0), 3), cv2.COLOR_BGR2HSV)))
    cork = ((h > 6) & (h < 20) & (s > 130) & (v < 238)).astype(np.uint8)
    cork = cv2.morphologyEx(cork, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    cork = cv2.morphologyEx(cork, cv2.MORPH_CLOSE, np.ones((61, 61), np.uint8))
    shape = max(cv2.findContours(cork, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    solid = cv2.drawContours(np.zeros(cork.shape, np.uint8), [shape], -1, 1, -1)
    for axis in (0, 1):   # leave out what only sticks out at an edge
        sums = solid.sum(axis)
        solid[(slice(None), sums < sums.max() * .5) if axis == 0 else (sums < sums.max() * .5, slice(None))] = 0
    middle, (w, t), turn = cv2.minAreaRect(cv2.findNonZero(solid))
    if w < t:
        w, t, turn = t, w, turn - 90
    if abs(turn) > 3:   # notes cover the corners; the board itself hangs straight
        x, y, w, t = cv2.boundingRect(solid)
        middle, turn = (x + w / 2, y + t / 2), 0
    wood = w * WOOD
    corners = cv2.boxPoints((middle, (w + 2 * wood, t + 2 * wood), turn))
    mask = cv2.fillConvexPoly(np.zeros((big.shape[0] * 4, big.shape[1] * 4), np.uint8), np.int32(corners * 4), 255)
    return cutout.trim(np.dstack([big, cv2.resize(mask, (big.shape[1], big.shape[0]), interpolation=cv2.INTER_AREA)]))


def cut(spots, slug, kind, n):
    spot = spots[slug][kind][n - 1]
    im = shot(slug, kind, spot)
    you = slug.startswith('you-')
    quality = 1
    whole = kind in WHOLE or spot.get('whole')
    if whole:   # drop the black side bars
        lit = im.max(2) > 40
        xs, ys = np.nonzero(lit.mean(0) > .5)[0], np.nonzero(lit.mean(1) > .5)[0]
        if kind in ('skidoo', 'scene'):   # some places are dark, so only drop black edges, and never much
            h, w = lit.shape
            xs, ys = (np.nonzero((np.arange(n) >= n * .03) & (np.arange(n) < n * .97) | (lit.mean(k) > .02))[0] for n, k in ((w, 0), (h, 1)))
        if xs.size > 2 and ys.size > 2:
            im = im[ys[0] + 1:ys[-1], xs[0] + 1:xs[-1]]
        if 'DVDRip' in spot['file']:   # stored as 720x480, shown as 4:3
            im = cv2.resize(im, (im.shape[1], round(im.shape[0] * 9 / 8)))
    if whole or 'outline' in spot:
        # The mask is drawn oversized and shrunk so its edge is smooth.
        big = Image.new('L', (im.shape[1] * 4, im.shape[0] * 4), 0)
        if 'outline' not in spot:
            ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius=big.width // 30, fill=255)
        else:
            ImageDraw.Draw(big).polygon([(x * big.width, y * big.height) for x, y in spot['outline']], fill=255)
        out = cutout.trim(np.dstack([im, np.array(big.resize((im.shape[1], im.shape[0]), Image.LANCZOS))]))
    elif kind == 'fridge':
        out, quality = fridge(im, spot, [shot(slug, kind, {**spot, 'box': spot['box'], **a}) for a in spot.get('also', [])])
    elif kind == 'board':
        out = board(im)
    elif kind == 'bathroom':
        out = starfish(im)
    elif spot.get('own'):
        out = cutout.cut(im, kind, you)
    else:
        if 'place' in spot:
            x0, y0, x1, y1 = spot['place']
            place = x0 * im.shape[1], y0 * im.shape[0], x1 * im.shape[1], y1 * im.shape[0], 0
        else:
            place, quality = cutout.locate(im, kind, you)
        if 'donor' in spot:
            s, k, i = spot['donor'].split()
            other = shot(s, k, spots[s][k][int(i) - 1])
            donor_place = cutout.locate(other, k, you)[0]
            if donor_place is None:
                raise ValueError(f'Could not locate donor frame {spot["donor"]} for {slug}/{kind}/{n}')
            im, place = cutout.patch(im, place, other, donor_place, kind, you, spot.get('inner'))
        out = cutout.cut(im, kind, you, place)
    img = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGRA2RGBA))
    if 'DVDRip' in spot['file'] and not whole and kind != 'fridge':   # those two are already back in shape
        img = img.resize((img.width, round(img.height * 9 / 8)), Image.LANCZOS)
    img.thumbnail((440, 440), Image.LANCZOS)
    src = f'/art/{slug}/{kind}{n}.webp'
    (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
    img.save(ROOT / ('public' + src), quality=86, method=6)
    return {'src': src, 'w': img.width, 'h': img.height, **({'note': spot['note']} if 'note' in spot else {})}, quality


def main():
    spots = json.loads((ROOT / 'scripts/wall.json').read_text())
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    # an argument is an episode, or episode/kind for one kind of picture
    want = {}
    for arg in sys.argv[1:] or list(spots):
        slug, _, kind = arg.partition('/')
        want.setdefault(slug, []).extend([kind] if kind else list(spots[slug]))
    jobs = [(s, k, n) for s, kinds in want.items() for k in kinds for n in range(1, len(spots[s][k]) + 1)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:   # the video is what takes long
        list(pool.map(lambda j: shot(j[0], j[1], spots[j[0]][j[1]][j[2] - 1]), jobs))
    for slug, kinds in want.items():
        done[slug] = {kind: [None] * len(found) if kind in kinds else done.get(slug, {}).get(kind) for kind, found in spots[slug].items()}
        for old in (ROOT / 'public/art' / slug).glob('*.webp'):
            kind = old.stem.rstrip('0123456789')
            suffix = old.stem[len(kind):]
            if kind in ('picture', 'felt', 'bedroom', 'bathroom', 'fridge', 'board', *WHOLE) and suffix.isdigit() and int(suffix) > len(spots[slug].get(kind, [])):
                old.unlink()
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        for (slug, kind, n), (info, quality) in zip(jobs, pool.map(cut, *zip(*[(spots, *j) for j in jobs]), chunksize=8)):
            done[slug][kind][n - 1] = info
            if quality < .75:
                print('check', slug, kind, n, f'{quality:.2f}')
    DONE.write_text(json.dumps(dict(sorted(done.items())), indent=1) + '\n')
    print(len(jobs), 'pictures')


if __name__ == '__main__':
    main()
