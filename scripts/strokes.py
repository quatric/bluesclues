"""Turn a clue drawing cut from the video into clean crayon strokes: an SVG in black crayon,
or also in the other crayons the clue itself was drawn with.

Needs potrace."""
import re, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage

BLACK = '#1a1a1a'
INK = [np.array(c, float) for c in ((252, 252, 252), (222, 222, 222), (35, 35, 38), (95, 95, 98))]  # paper, shaded paper, lines, soft lines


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


def lines(im, chalk, reach=.4):
    rgb, alpha, k = enlarge(im)
    dark = np.asarray(rgb).min(2) / 255 * alpha if chalk else 1 - rgb.max(2) / 255
    dark = ndimage.gaussian_filter(dark, .75 * k)
    strong = dark[dark > .12]
    mask = dark > max(reach * (np.percentile(strong, 92) if len(strong) else .5), .15)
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


def tidy(mask, k, close=0, smooth=0):
    """Bridge gaps up to "close" wide and round off rough edges; both are in pixels of the video."""
    if close:
        pad = round(close * k)
        far = ndimage.distance_transform_edt(~np.pad(mask, pad)) <= close * k / 2
        mask = (ndimage.distance_transform_edt(far) > close * k / 2)[pad:-pad, pad:-pad]
    return ndimage.gaussian_filter(mask.astype(np.float32), smooth * k) > .5 if smooth else mask


def layers(im, crayons=None, ink=True):
    """One mask per color, each pixel going to the color it is closest to. "crayons" are the colors when they are known,
    and "ink" says whether there are black lines too."""
    rgb, _, k = enlarge(im)
    colors = [np.array(c, float) for c in crayons] if crayons else palette(im)
    soft = lab(np.stack([ndimage.gaussian_filter(rgb[..., c], .7 * k) for c in range(3)], -1))
    nearest = np.stack([np.linalg.norm((soft - lab(c)) * [.8, 1, 1], axis=-1) for c in (INK if ink else INK[:2] + [np.full(3, 1e4)] * 2) + colors]).argmin(0)
    masks = [('#%02x%02x%02x' % tuple(int(v) for v in c), nearest == i + 4) for i, c in enumerate(colors)]
    masks.append((BLACK, (nearest == 2) | (nearest == 3)))
    masks = [(c, specks(m, (2.2 * k) ** 2)) for c, m in masks]
    return [(c, m) for c, m in masks if m.sum() > .004 * (nearest > 1).sum()], k


def trace(mask, speck):
    rows, cols = mask.shape
    svg = subprocess.run(['potrace', '-b', 'svg', '-a', '1.1', '-O', '0.6', '-t', str(int(speck)), '-o', '-', '-'],
                         input=b'P4\n%d %d\n' % (cols, rows) + np.packbits(mask, axis=1).tobytes(), capture_output=True, check=True, timeout=60).stdout.decode()
    path = ' '.join(re.findall(r' d="(.*?)"', svg, re.S)).replace('\n', ' ')
    m = re.search(r'<g transform="(.*?)"', svg)
    if not m:
        return '', path
    return m.group(1), path


def draw(im, out, colors=False, chalk=False, white=False, crayon=BLACK, crayons=None, ink=True, reach=.4, close=0, smooth=0, erase=()):
    """Write the strokes to out and return their size. "colors" keeps several crayons apart, "crayon" is the one it was
    all drawn with when that is not black, and "white" is for drawings with white crayon in them. "erase" lists parts (fractions of the
    picture) that are not the drawing. See layers, lines and tidy for the others."""
    found = []
    if erase:
        im = im.convert('RGBA')
        for x0, y0, x1, y1 in erase:
            im.paste((0, 0, 0, 0), (round(x0 * im.width), round(y0 * im.height), round(x1 * im.width), round(y1 * im.height)))
    if colors or crayons:
        found, k = layers(im, crayons, ink)
        speck = (1.5 * k) ** 2
    if not found:
        mask, k = lines(im, chalk, reach)
        found, speck = [(crayon, mask)], (2.2 * k) ** 2
    if close or smooth:
        found = [(c, tidy(m, k, close, smooth)) for c, m in found]
    if white:   # the shape itself, with a gray edge to show on white paper, below any black
        shape = specks(ndimage.binary_closing(enlarge(im)[1] > .5, iterations=2 * k), (6 * k) ** 2)
        found = [(c, m) for c, m in found if m.sum() > .02 * shape.sum()]
        found = [('#b9bdcf', ndimage.binary_dilation(shape, iterations=3 * k)), ('#fff', shape)] + found
    ys, xs = np.nonzero(np.any([m for _, m in found], 0))
    if not ys.size:
        raise ValueError('No strokes found in clue drawing')
    x, y = int(xs.min()) - 2 * k, int(ys.min()) - 2 * k
    w, h = int(xs.max()) + 1 + 2 * k - x, int(ys.max()) + 1 + 2 * k - y
    body = ''.join(f'<g fill="{c}" transform="{tr}"><path d="{d}"/></g>' for c, m in found for tr, d in (trace(m, speck),) if d)
    out.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}">{body}</svg>\n')
    f = 400 / max(w, h)
    return round(w * f), round(h * f)
