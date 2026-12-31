#!/usr/bin/env python3
"""Trim the thin black frame some copies have around their screenshots, and record the new sizes.

    unframe.py

Only narrow borders go: a side that stays black further in than LIMIT is part of the picture (night, space)."""
import json, pathlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMIT = 24


def side(lines):
    n = 0
    while n <= LIMIT and np.percentile(lines[n], 92) < 40:
        n += 1
    return 0 if n < 2 or n > LIMIT else n + 1   # one more for the soft edge


def trim(path):
    img = Image.open(path).convert('RGB')
    g = np.asarray(img).max(2)
    left, right, top, bottom = side(g.T), side(g.T[::-1]), side(g), side(g[::-1])
    if not (left or right or top or bottom):
        return None
    img = img.crop((left, top, img.width - right, img.height - bottom))
    img.save(path, quality=84, method=6)
    return '/' + str(path.relative_to(ROOT / 'public')), img.size


def main():
    files = [f for pattern in ('shot*.webp', 'uk*.webp', 'answer-video.webp') for f in (ROOT / 'public/art').glob('*/' + pattern)]
    with ProcessPoolExecutor() as pool:
        sizes = dict(filter(None, pool.map(trim, files, chunksize=20)))

    def resize(node):
        if isinstance(node, dict):
            src = str(node.get('src', '')).split('?')[0]
            if src in sizes:
                node['w'], node['h'] = sizes[src]
            for child in node.values():
                resize(child)
        elif isinstance(node, list):
            for child in node:
                resize(child)

    for name in ('shots', 'shots-uk', 'art', 'art-video'):
        path = ROOT / f'src/data/{name}.json'
        data = json.loads(path.read_text())
        before = json.dumps(data)
        resize(data)
        if json.dumps(data) != before:
            path.write_text(json.dumps(data, indent=1) + '\n')
    print(len(sizes), 'trimmed of', len(files))


if __name__ == '__main__':
    main()
