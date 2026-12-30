"""Turn a clue drawing cut from the video into clean crayon strokes: an SVG in one crayon color, or a few for drawings in color.

Needs potrace. Which crayon it is follows the host's shirt in src/data/episodes.json."""
import functools, json, pathlib, re, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = pathlib.Path(__file__).resolve().parent.parent
CRAYONS = dict(green='#1f8f45', blue='#1f74d1', red='#d62a2f', orange='#ea7a1c', yellow='#e3a900', purple='#7a3db0',
               brown='#9a5a2a', pink='#e2557f')
BLUE = {'blues-big-pajama-party', 'bedtime-business'}  # Steve in his pajamas
DARK = '#2c2c38'
INK = [np.array(c, float) for c in ((252, 252, 252), (222, 222, 222), (35, 35, 38), (95, 95, 98))]  # paper, shaded paper, lines, soft lines


@functools.cache
def crayon(slug):
    e = next(e for e in json.loads((ROOT / 'src/data/episodes.json').read_text()) if e['slug'] == slug)
    shirt = (e['shirt'] or '').split(', ')[0].lower()
    if slug in BLUE:
        return CRAYONS['blue']
    return CRAYONS.get(shirt) or CRAYONS['blue' if e['host'] == 'Josh' or slug.startswith('you-') else 'green']


def enlarge(im):
    """The drawing on white, about 1600 pixels large, with how much larger that is."""
    im = im.convert('RGBA')
    k = max(1, round(1600 / max(im.size)))
    a = np.asarray(im.resize((im.width * k, im.height * k), Image.LANCZOS), float)
    a = np.pad(a, ((4 * k, 4 * k), (4 * k, 4 * k), (0, 0)))
    alpha = a[..., 3:] / 255
    return a[..., :3] * alpha + 255 * (1 - alpha), alpha[..., 0], k


def specks(mask, least):
    labels, n = ndimage.label(mask)
    return np.concatenate([[False], ndimage.sum(mask, labels, range(1, n + 1)) > least])[labels] if n else mask


def lines(im, chalk):
    rgb, alpha, k = enlarge(im)
    dark = np.asarray(rgb).min(2) / 255 * alpha if chalk else 1 - rgb.max(2) / 255
    dark = ndimage.gaussian_filter(dark, .75 * k)
    strong = dark[dark > .12]
    mask = dark > max(.4 * (np.percentile(strong, 92) if len(strong) else .5), .15)
    return specks(mask, max((1.6 * k) ** 2, .0006 * mask.sum())), k


def lab(rgb):
    x = np.asarray(rgb, float) / 255
    x = np.where(x > .04045, ((x + .055) / 1.055) ** 2.4, x / 12.92)
    x = x @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(x > .008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def palette(im):
    """The few crayon colors in a drawing, by picking the most common one again and again."""
    small = im.convert('RGBA')
    small.thumbnail((300, 10000))
    a = np.asarray(small, float)
    px = a[a[..., 3] > 200][:, :3]
    top = px.max(1)
    px = px[((top - px.min(1)) / np.maximum(top, 1) > .33) & (top > 95)]
    found = []
    if len(px) < 30:
        return found
    colors, left = lab(px), np.ones(len(px), bool)
    apart = lambda c: np.linalg.norm((colors - c) * [.5, 1, 1], axis=1)
    while len(found) < 6 and left.sum() >= .07 * len(px):
        counts, edges = np.histogramdd(colors[left], bins=(6, 14, 14), range=((0, 100), (-90, 100), (-110, 100)))
        at = np.unravel_index(counts.argmax(), counts.shape)
        c = np.array([(edges[d][at[d]] + edges[d][at[d] + 1]) / 2 for d in range(3)])
        for _ in range(6):
            near = (apart(c) < 30) & left
            c = colors[near].mean(0) if near.any() else c
        near = (apart(c) < 34) & left
        if near.sum() < .05 * len(px):
            break
        found.append(np.median(px[near], 0))
        left &= ~near
    return found


def layers(im, line_color):
    """One mask per color, each pixel going to the color it is closest to."""
    rgb, _, k = enlarge(im)
    colors = palette(im)
    soft = lab(np.stack([ndimage.gaussian_filter(rgb[..., c], .7 * k) for c in range(3)], -1))
    nearest = np.stack([np.linalg.norm((soft - lab(c)) * [.8, 1, 1], axis=-1) for c in INK + colors]).argmin(0)
    masks = [('#%02x%02x%02x' % tuple(int(v) for v in c), nearest == i + 4) for i, c in enumerate(colors)]
    masks.append((line_color, (nearest == 2) | (nearest == 3)))
    masks = [(c, specks(m, (2.2 * k) ** 2)) for c, m in masks]
    return [(c, m) for c, m in masks if m.sum() > .004 * (nearest > 1).sum()], k


def trace(mask, speck):
    rows, cols = mask.shape
    svg = subprocess.run(['potrace', '-b', 'svg', '-a', '1.1', '-O', '0.6', '-t', str(int(speck)), '-o', '-', '-'],
                         input=b'P4\n%d %d\n' % (cols, rows) + np.packbits(mask, axis=1).tobytes(), capture_output=True, check=True).stdout.decode()
    path = ' '.join(re.findall(r' d="(.*?)"', svg, re.S)).replace('\n', ' ')
    return re.search(r'<g transform="(.*?)"', svg).group(1), path


def draw(im, slug, out, colors=False, dark=False, chalk=False, white=False):
    """Write the strokes to out and return their size."""
    line_color = DARK if dark else crayon(slug)
    if white:   # white crayon: the shape itself, with a gray edge to show on white paper
        _, alpha, k = enlarge(im)
        shape = ndimage.binary_closing(alpha > .5, iterations=k)
        found, speck = [('#b9bdcf', ndimage.binary_dilation(shape, iterations=3 * k)), ('#fff', shape)], (2.2 * k) ** 2
    elif colors:
        found, k = layers(im, line_color)
        speck = (1.5 * k) ** 2
    if not white and not (colors and found):
        mask, k = lines(im, chalk)
        found, speck = [(line_color, mask)], (2.2 * k) ** 2
    ys, xs = np.nonzero(np.any([m for _, m in found], 0))
    x, y = int(xs.min()) - 2 * k, int(ys.min()) - 2 * k
    w, h = int(xs.max()) + 1 + 2 * k - x, int(ys.max()) + 1 + 2 * k - y
    body = ''.join('<g fill="%s" transform="%s"><path d="%s"/></g>' % (c, *trace(m, speck)) for c, m in found)
    out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}">{body}</svg>\n')
    f = 400 / max(w, h)
    return round(w * f), round(h * f)
