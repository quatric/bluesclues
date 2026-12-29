#!/usr/bin/env python3
"""Cut the framed pictures out of episode video, as listed in scripts/wall.json.

"picture" is the yellow clay frame in the living room, "felt" the oval Felt Friends frame
"bedroom" the purple frame in Blue's bedroom and "letter" the whole shot of the host with the mail. Boxes are
fractions of the video size. VIDEO_BASE is an HTTP address serving the episode files.
Writes public/art/<slug>/ and src/data/wall.json. Name slugs to redo only those."""
import concurrent.futures, json, os, pathlib, subprocess, sys, tempfile, urllib.parse
from PIL import Image, ImageDraw, ImageFilter
from video import deint

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/wall.json'


def cut(base, slug, kind, n, spot, tmp):
    frame = pathlib.Path(tmp) / f'{slug}-{kind}{n}.png'
    url = base.rstrip('/') + '/' + urllib.parse.quote(spot['file'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(spot['time']), '-i', url, *deint(spot['file']), '-frames:v', '1', str(frame)],
                   check=True, timeout=300)
    img = Image.open(frame).convert('RGBA')
    x0, y0, x1, y1 = spot['box']
    img = img.crop((round(x0 * img.width), round(y0 * img.height), round(x1 * img.width), round(y1 * img.height)))
    # The mask is drawn oversized and shrunk so its edge is smooth.
    mask = Image.new('L', (img.width * 4, img.height * 4), 0)
    draw = ImageDraw.Draw(mask)
    if kind == 'felt':
        draw.ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
    else:
        radius = mask.width // (30 if kind == 'letter' else 8)
        draw.rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=radius, fill=255)
    img.putalpha(mask.resize(img.size, Image.LANCZOS))
    img.thumbnail((440, 440))
    src = f'/art/{slug}/{kind}{n}.webp'
    (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
    img.save(ROOT / ('public' + src), quality=86, method=6)
    frame.unlink()
    return {'src': src, 'w': img.width, 'h': img.height}


def compose(slug, kind, n, spot):
    """Where something always overlaps the frame: put this picture ("inner") into the clear frame of spot "donor" ("into").
    "donor" is a spot number in the same episode, or the address of another cut picture of the same frame."""
    own = ROOT / f'public/art/{slug}/{kind}{n}.webp'
    d = spot['donor']
    donor = ROOT / f'public/art/{slug}/{kind}{d}.webp' if isinstance(d, int) else ROOT / ('public' + d)
    img, frame = Image.open(own).convert('RGBA'), Image.open(donor).convert('RGBA').resize(Image.open(own).size, Image.LANCZOS)
    pixels = lambda box: tuple(round(v * s) for v, s in zip(box, img.size * 2))
    into = pixels(spot['into'])
    size = (into[2] - into[0], into[3] - into[1])
    mask = Image.new('L', size, 0 if kind == 'felt' else 255)
    if kind == 'felt':
        ImageDraw.Draw(mask).ellipse((4, 4, size[0] - 5, size[1] - 5), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(3))
    frame.paste(img.crop(pixels(spot['inner'])).resize(size, Image.LANCZOS), into[:2], mask)
    frame.save(own, quality=86, method=6)


def main():
    base = os.environ['VIDEO_BASE']
    spots = json.loads((ROOT / 'scripts/wall.json').read_text())
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    slugs = sys.argv[1:] or list(spots)
    jobs = [(s, k, n, spot) for s in slugs for k, found in spots[s].items() for n, spot in enumerate(found, 1)]
    for slug in slugs:
        done[slug] = {kind: [None] * len(found) for kind, found in spots[slug].items()}
    with tempfile.TemporaryDirectory(dir=ROOT / '.cache') as tmp, concurrent.futures.ThreadPoolExecutor(4) as pool:
        running = {pool.submit(cut, base, *job, tmp): job for job in jobs}
        for job in concurrent.futures.as_completed(running):
            slug, kind, n, _ = running[job]
            done[slug][kind][n - 1] = job.result()
    for slug, kind, n, spot in jobs:
        if 'donor' in spot:
            compose(slug, kind, n, spot)
    DONE.write_text(json.dumps(dict(sorted(done.items())), indent=1) + '\n')
    print(len(jobs), 'pictures')


if __name__ == '__main__':
    main()
