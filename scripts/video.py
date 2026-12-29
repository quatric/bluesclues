#!/usr/bin/env python3
"""Cut pictures out of episode video, as listed in scripts/video.json.

VIDEO_BASE is an HTTP address serving the episode files (for example `rclone serve http`).
Results are recorded in src/data/art-video.json, which art.py lays over its own picks.
Name slugs to redo only those episodes."""
import json, os, pathlib, subprocess, sys, tempfile, urllib.parse
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/art-video.json'


def deint(name):
    """DVD rips are interlaced, which leaves combed edges on stills."""
    return ['-vf', 'yadif=mode=send_frame'] if '/dvd/' in name else []


def frame(base, cut, out):
    url = base.rstrip('/') + '/' + urllib.parse.quote(cut['file'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(cut['time']), '-i', url, *deint(cut['file']), '-frames:v', '1', str(out)], check=True)
    img = Image.open(out).convert('RGBA')
    if 'polygon' in cut:
        mask = Image.new('L', img.size, 0)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in cut['polygon']], fill=255)
        img.putalpha(mask)
    if 'box' in cut:  # otherwise the whole frame
        img = img.crop(cut['box'])
    mode = cut.get('cut')
    if mode == 'ink':
        a = np.array(img)
        a[..., 3] = np.where(a[..., :3].astype(int).sum(-1) < 330, 255, 0)
        img = Image.fromarray(a)
        return img.crop(img.getbbox())
    if mode == 'drawing':
        return lift(img, cut.get('speck'))
    if mode == 'line':
        # Small drawings from 480p video are enlarged first so the cut edge is smooth.
        img = img.resize((img.width * 4, img.height * 4), Image.BICUBIC)
    if mode in ('outline', 'line'):
        return outline(img, red=mode == 'outline')
    return scribble(img) if mode == 'scribble' else img


def outline(img, red=True):
    """Keep the one shape closed by a black (or, if asked, red) line, with everything inside it."""
    a = np.array(img)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    ink = ((r + g + b) < 300) | (red & (r - g > 105) & (r - b > 90))
    shape = ndimage.binary_fill_holes(ndimage.binary_closing(np.pad(ink, 6), iterations=3))[6:-6, 6:-6]
    shape = ndimage.binary_opening(shape, iterations=3)  # crumbs of wall stripe
    labels, n = ndimage.label(shape)
    shape = labels == 1 + np.argmax(ndimage.sum(shape, labels, range(1, n + 1)))
    a[..., 3] = np.where(shape, 255, 0)
    img = Image.fromarray(a)
    return img.crop(img.getbbox())


def scribble(img):
    """Keep red or purple crayon and drop the orange wall behind it."""
    a = np.array(img)
    r, g, b = (a[..., i].astype(int) for i in range(3))
    ink = ((r - g > 105) & (r - b > 90)) | (b - g > 12)
    a[..., 3] = np.where(ndimage.binary_closing(ink), 255, 0)
    img = Image.fromarray(a)
    return img.crop(img.getbbox())


def lift(img, speck=None):
    """Keep a black-and-white drawing and drop the colored wall behind it."""
    a = np.array(img)
    rgb = a[..., :3].astype(int)
    light = rgb.sum(-1) / 3
    spread = rgb.max(-1) - rgb.min(-1)
    ink = (light < 110) | ((spread < 45) & (light > 185))
    shape = ndimage.binary_fill_holes(ndimage.binary_closing(np.pad(ink, 4), iterations=1))[4:-4, 4:-4]
    labels, n = ndimage.label(shape)
    sizes = ndimage.sum(shape, labels, range(1, n + 1))
    shape = np.isin(labels, 1 + np.flatnonzero(sizes > (speck or max(40, 0.04 * sizes.max()))))
    a[..., 3] = np.where(shape, 255, 0)
    img = Image.fromarray(a)
    return img.crop(img.getbbox())


def lay_over(art):
    if DONE.exists():
        for slug, slots in json.loads(DONE.read_text()).items():
            entry = art.setdefault(slug, {'clues': [None, None, None]})
            for slot, pic in slots.items():
                if slot.startswith('clue'):
                    entry['clues'][int(slot[-1]) - 1] = pic
                else:
                    entry[slot] = pic
    return art


def main():
    base = os.environ['VIDEO_BASE']
    cuts = json.loads((ROOT / 'scripts/video.json').read_text())
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    with tempfile.TemporaryDirectory(dir=ROOT / '.cache') as tmp:
        for slug in sys.argv[1:] or cuts:
            for slot, cut in cuts[slug].items():
                img = frame(base, cut, pathlib.Path(tmp) / 'frame.png')
                img.thumbnail((720, 720))
                src = f'/art/{slug}/{slot}-video.webp'
                (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
                img.save(ROOT / ('public' + src), quality=86, method=6)
                pic = {'src': src, 'w': img.width, 'h': img.height, 'file': cut['file']}
                if slot.startswith('clue'):
                    pic['color'] = True
                done.setdefault(slug, {})[slot] = pic
    DONE.write_text(json.dumps(done, indent=1, ensure_ascii=False) + '\n')
    path = ROOT / 'src/data/art.json'
    path.write_text(json.dumps(lay_over(json.loads(path.read_text())), indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
