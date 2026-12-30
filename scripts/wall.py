#!/usr/bin/env python3
"""Cut the framed pictures out of episode video, as listed in scripts/wall.json.

"picture" is the yellow clay frame in the living room, "felt" the oval Felt Friends frame,
"bedroom" the purple frame in Blue's bedroom. "letter" (the host with the mail), "skidoo" (the place they skidoo to), "fridge" and "board" (the kitchen's
fridge door and bulletin board) are kept whole. Boxes are
fractions of the video size. The wall around a frame is cut away along the frame's own edge (see cutout.py):
- "donor" names another spot, "<slug> <kind> <number>", whose frame replaces this one's where something covers it;
  "inner" is the part to keep, as fractions of the edge drawing, for an opening of an unusual size
- "place" says where the frame is in the shot, for one too covered to find
- "outline" gives the edge by hand, as fractions of the box, for a frame drawn differently from the usual ones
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
WHOLE = 'letter', 'skidoo', 'fridge', 'board', 'scene'   # cut as a plain rounded picture
MARGIN = .13  # of wall kept around a frame's box, to find its edge in


def shot(slug, kind, spot):
    """The frame with some wall around it, or the box as it is for a letter."""
    key = hashlib.md5(json.dumps([spot['file'], spot['time'], spot['box']]).encode()).hexdigest()[:10]
    path = SHOTS / f'{slug}--{kind}--{key}.png'
    if not path.exists():
        SHOTS.mkdir(parents=True, exist_ok=True)
        base = os.environ['VIDEO_BASE']
        if not base.startswith(('http://', 'https://')):
            raise ValueError(f'VIDEO_BASE must be an http(s) URL: {base}')
        url = base.rstrip('/') + '/' + urllib.parse.quote(spot['file'])
        bmp = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(spot['time']), '-i', url, *deint(spot['file']), '-frames:v', '1',
                              '-f', 'image2pipe', '-vcodec', 'bmp', '-'], capture_output=True, check=True, timeout=300).stdout
        im = cv2.imdecode(np.frombuffer(bmp, np.uint8), cv2.IMREAD_COLOR)
        rows, cols = im.shape[:2]
        x0, y0, x1, y1 = spot['box']
        w, h = (0, 0) if kind in WHOLE else ((x1 - x0) * MARGIN, (y1 - y0) * MARGIN)
        im = im[max(round((y0 - h) * rows), 0):round((y1 + h) * rows), max(round((x0 - w) * cols), 0):round((x1 + w) * cols)]
        cv2.imwrite(str(path), im)
    return cv2.imread(str(path))


def cut(spots, slug, kind, n):
    spot = spots[slug][kind][n - 1]
    im = shot(slug, kind, spot)
    you = slug.startswith('you-')
    quality = 1
    if kind in WHOLE:   # drop the black side bars
        lit = im.max(2) > 40
        xs, ys = np.nonzero(lit.mean(0) > .5)[0], np.nonzero(lit.mean(1) > .5)[0]
        if kind in ('skidoo', 'scene'):   # some places are dark, so only drop black edges, and never much
            h, w = lit.shape
            xs, ys = (np.nonzero((np.arange(n) >= n * .03) & (np.arange(n) < n * .97) | (lit.mean(k) > .02))[0] for n, k in ((w, 0), (h, 1)))
        if xs.size > 2 and ys.size > 2:
            im = im[ys[0] + 1:ys[-1], xs[0] + 1:xs[-1]]
        if 'DVDRip' in spot['file']:   # stored as 720x480, shown as 4:3
            im = cv2.resize(im, (im.shape[1], round(im.shape[0] * 9 / 8)))
    if kind in WHOLE or 'outline' in spot:
        # The mask is drawn oversized and shrunk so its edge is smooth.
        big = Image.new('L', (im.shape[1] * 4, im.shape[0] * 4), 0)
        if kind in WHOLE:
            ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius=big.width // 30, fill=255)
        else:
            ImageDraw.Draw(big).polygon([(x * big.width, y * big.height) for x, y in spot['outline']], fill=255)
        out = cutout.trim(np.dstack([im, np.array(big.resize((im.shape[1], im.shape[0]), Image.LANCZOS))]))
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
            if kind in ('picture', 'felt', 'bedroom', *WHOLE) and suffix.isdigit() and int(suffix) > len(spots[slug].get(kind, [])):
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
