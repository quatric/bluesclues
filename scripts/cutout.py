"""Cut a wall frame out of its wall: find the frame by color, then fit the known outline of that kind of frame to it.

The outlines in scripts/frames were averaged from many clear shots: "<show>-<kind>.png" is the filled outline and
"<show>-<kind>-ring.png" the bare frame without its picture, for shots where something covers part of it.
Both are only for finding the frame; "<show>-<kind>-cut.png" is the edge to cut along."""
import functools, pathlib
import cv2
import numpy as np
from scipy.optimize import minimize

FRAMES = pathlib.Path(__file__).resolve().parent / 'frames'
W, H = 480, 400
# Where the picture is within the edge drawing. The reboot's purple frame has the shape of its yellow one.
INNER = {'classic-picture': (.281, .291, .722, .713), 'classic-felt': (.18, .172, .836, .808), 'classic-bedroom': (.266, .291, .692, .672),
         'you-picture': (.303, .316, .692, .696), 'you-felt': (.203, .244, .797, .754), 'you-bedroom': (.303, .316, .692, .696)}
ellipse = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


@functools.cache
def outline(name):
    im = cv2.imread(str(FRAMES / f'{name}.png'), 0)
    if im is None:
        raise FileNotFoundError(f'Missing frame outline: {FRAMES / (name + ".png")}')
    return im.astype(np.float32) / 255


def segment(im, kind, you, raw=False):
    """Mask of the frame's own colors; filled in, unless raw."""
    g = cv2.GaussianBlur(im, (0, 0), max(im.shape[1] / 400, .6))
    h, s, v = (c.astype(int) for c in cv2.split(cv2.cvtColor(g, cv2.COLOR_BGR2HSV)))
    green = g[..., 1]
    rows, cols = green.shape
    if kind == 'picture':
        m = (h >= 17) & (h <= 36) & (s > 70) & (v > 55) if you else (h >= 18) & (h <= 40) & (s > 75) & (v > 55)
    else:
        # These frames have much less green in them than the wall behind; the picture's own histogram says where to split.
        a, b = rows // 14, cols // 14
        edge = np.concatenate([green[:a].ravel(), green[-a:].ravel(), green[:, :b].ravel(), green[:, -b:].ravel()])
        wall = np.percentile(edge, 60)
        y, x = np.ogrid[:rows, :cols]
        core = green[(((x - cols / 2) / (cols * .42)) ** 2 + ((y - rows / 2) / (rows * .42)) ** 2 < 1) & (green < wall * .86)]
        both = np.concatenate([core, edge[edge > wall * .8]]).reshape(-1, 1)
        split = cv2.threshold(both, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0] if len(core) > 100 else wall * .8
        m = green < min(split * 1.06, wall * .88)
        if kind == 'bedroom':
            m &= (h >= 100) & (h <= 160)
    k = max(cols // 130, 1)
    m = cv2.morphologyEx(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, ellipse(k)), cv2.MORPH_CLOSE, ellipse(2 * k))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    if raw:
        return np.isin(labels, [i for i in range(1, n) if stats[i, 4] > .004 * m.size]).astype(np.uint8)
    weight = [stats[i, 4] * (1 if abs(stats[i, 0] + stats[i, 2] / 2 - cols / 2) < cols * .3 else .2) for i in range(1, n)]
    edges, _ = cv2.findContours((labels == 1 + int(np.argmax(weight))).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = np.zeros_like(m)
    cv2.drawContours(out, [max(edges, key=cv2.contourArea)], -1, 1, -1)
    return out


def matrix(place):
    """From the outline's own pixels to the place (x0, y0, x1, y1, angle) in the shot."""
    x0, y0, x1, y1, a = place
    sx, sy, c, s = (x1 - x0) / W, (y1 - y0) / H, np.cos(a), np.sin(a)
    return np.array([[c * sx, -s * sy, (x0 + x1) / 2 - (c * sx * W - s * sy * H) / 2],
                     [s * sx, c * sy, (y0 + y1) / 2 - (s * sx * W + c * sy * H) / 2]])


def put(shape, place, size):
    m = matrix(place)
    return cv2.warpAffine(shape, m, (size[1], size[0]), flags=cv2.INTER_AREA if m[0, 0] < 1 else cv2.INTER_LINEAR)


def match(a, b):
    return float(np.minimum(a, b).sum() / (np.maximum(a, b).sum() + 1e-6))


def fit(shape, mask, box=None):
    q = min(1, 260 / mask.shape[1])
    small = cv2.resize(mask.astype(np.float32), None, fx=q, fy=q, interpolation=cv2.INTER_AREA)
    if box is None:
        ys, xs = np.nonzero(small > .5)
        if not xs.size:
            return (0, 0, 0, 0, 0), 0
        b = np.array([xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], float)
        starts = [0] * 5, [0, 0, 0, 0, .08], [0, 0, 0, 0, -.08]
    else:
        b = np.array(box, float) * q
        starts = ([0] * 5, [.06, .06, -.06, -.06, 0], [-.06, -.06, .06, .06, 0], [.08, 0, .08, 0, 0], [-.08, 0, -.08, 0, 0],
                  [0, .08, 0, .08, 0], [0, -.08, 0, -.08, 0])
    w = b[2] - b[0]
    place = lambda z: (*(b + np.array(z[:4]) * w), z[4])
    best = None
    for start in starts:
        simplex = np.array([start] + [[v + (.04 if i == j else 0) for j, v in enumerate(start)] for i in range(5)])
        r = minimize(lambda z: 1 - match(put(shape, place(z), small.shape), small), start, method='Nelder-Mead',
                     options={'maxiter': 260, 'initial_simplex': simplex})
        if best is None or r.fun < best.fun:
            best = r
        if best.fun < .035:
            break
    x0, y0, x1, y1, a = place(best.x)
    return (x0 / q, y0 / q, x1 / q, y1 / q, a), 1 - best.fun


def locate(im, kind, you):
    """Where the frame is, and how well its outline fits (0-1)."""
    name = f'{"you" if you else "classic"}-{kind}'
    mask = segment(im, kind, you)
    found, quality = fit(outline(name), mask) if mask is not None and mask.sum() > 200 else (None, 0)
    if quality < .95:
        rows, cols = im.shape[:2]
        ring = segment(im, kind, you, raw=True)
        if ring is not None:
            place, q = fit(outline(name + '-ring'), ring, (cols * .1, rows * .1, cols * .9, rows * .9))
            w = place[2] - place[0]
            h = place[3] - place[1]
            if h > 0 and .6 * cols < w < 1.05 * cols and .8 < w / h < 1.7 and abs(place[4]) < .12:
                return place, max(quality, min(q + .15, .94))
    return found, quality


def cut_matrix(place):
    """From the pixels of a "-cut.png" edge, which is twice as large and has 6% to spare all around, to the shot."""
    x0, y0, x1, y1, a = place
    w, h = (x1 - x0) * .06, (y1 - y0) * .06
    m = matrix((x0 - w, y0 - h, x1 + w, y1 + h, a))
    m[:, :2] /= 2
    return m


def patch(im, place, donor, donor_place, kind, you, inner_box=None):
    """Where something covers the frame: keep the picture and take the frame around it from another shot."""
    pad = im.shape[1] // 4   # the frame may run off the edge of the shot
    im = cv2.copyMakeBorder(im, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    place = (*(v + pad for v in place[:4]), place[4])
    size = im.shape[:2]
    full = lambda m: np.vstack([m, [0, 0, 1]])
    move = (full(matrix(place)) @ np.linalg.inv(full(matrix(donor_place))))[:2]
    other = cv2.warpAffine(donor, move, (size[1], size[0]), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    edge = outline(f'{"you" if you else "classic"}-{kind}-cut')
    x0, y0, x1, y1 = (round(v * edge.shape[i % 2 == 0]) for i, v in enumerate(inner_box or INNER[f'{"you" if you else "classic"}-{kind}']))
    inner = np.zeros_like(edge)
    if kind == 'felt':
        cv2.ellipse(inner, ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 2, (y1 - y0) // 2), 0, 0, 360, 1, -1)
    else:
        cv2.rectangle(inner, (x0, y0), (x1, y1), 1, -1)
    to = cut_matrix(place)
    frame = cv2.warpAffine(cv2.GaussianBlur(1 - inner, (0, 0), 4), to, (size[1], size[0]), borderValue=1)[..., None]
    ring = (cv2.warpAffine(edge * (1 - inner), to, (size[1], size[0])) > .9)
    other *= np.median(im[ring], 0) / np.maximum(np.median(other[ring], 0), 1)   # match the light
    return np.clip(im * (1 - frame) + other * frame, 0, 255).astype(np.uint8), place


def trim(out):
    ys, xs = np.nonzero(out[..., 3] > 10)
    if not ys.size:
        return out
    return out[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def cut(im, kind, you, place=None):
    """The shot with everything outside the frame's edge clear, trimmed. Without a place, by the frame's colors alone."""
    if place is None:
        mask = segment(im, kind, you)
        if mask is None:
            raise ValueError(f'Could not segment {kind} frame')
        alpha = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), im.shape[1] / 160)
        alpha = np.clip((alpha - .5) * 4 + .4, 0, 1)
    else:
        m = cut_matrix(place)
        edge = cv2.erode(outline(f'{"you" if you else "classic"}-{kind}-cut'), ellipse(3))   # just inside, so no wall shows
        n = 4
        big = cv2.warpAffine(edge, m * n, (im.shape[1] * n, im.shape[0] * n), flags=cv2.INTER_LINEAR)
        alpha = cv2.resize(big, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_AREA)
    return trim(np.dstack([im, (alpha * 255).round().astype(np.uint8)]))
