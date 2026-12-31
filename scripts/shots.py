#!/usr/bin/env python3
"""Pick sixteen screenshots per episode that look as different from each other as possible.

    shots.py FOLDER [slug ...]     (FOLDER/<slug>/001.jpg, 002.jpg ... one frame every 8 seconds)

Scenes come out in the order they happen. Frames named in scripts/shots.json under "skip" are never used,
those under "keep" always are,
and "from" and "until" (in seconds) say where an episode's story starts and ends when that is unusual. Results go to src/data/shots.json."""
import json, pathlib, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE, PICKS = ROOT / 'src/data/shots.json', ROOT / 'scripts/shots.json'
EVERY, COUNT = 8, 16


def look(path):
    img = Image.open(path).convert('RGB')
    small = np.asarray(img.resize((16, 12), Image.BOX), float)
    gray = np.asarray(img.convert('L').resize((240, 180), Image.BILINEAR), float)
    sharp = np.abs(np.diff(gray, axis=0)).mean() + np.abs(np.diff(gray, axis=1)).mean()
    colors = np.histogramdd(np.asarray(img.resize((80, 60), Image.BOX)).reshape(-1, 3), bins=(5, 5, 5), range=((0, 256),) * 3)[0].ravel() / 4800
    return np.concatenate([small.ravel() / 255 / 24, np.sqrt(colors) * .8]), sharp, gray.std(), gray.mean()


def pick(job):
    slug, folder, rule = job
    files = sorted(pathlib.Path(folder, slug).glob('*.jpg'))
    n = len(files)
    # nothing from the opening song or the credits
    first, last = rule.get('from', 56 if slug.startswith('you-') else 64), rule.get('until', n * EVERY - (56 if slug.startswith('you-') else 130))
    use = [i for i in range(n) if first <= i * EVERY <= last and i + 1 not in rule.get('skip', [])]
    seen = {i: look(files[i]) for i in use}
    typical = np.median([s[1] for s in seen.values()])
    use = [i for i in use if seen[i][1] > .55 * typical and seen[i][2] > 28 and 35 < seen[i][3] < 235]
    chosen = [k - 1 for k in rule.get('keep', [])]
    while len(chosen) < COUNT and use:
        def worth(i):
            far = min((np.linalg.norm(seen[i][0] - seen[c][0]) for c in chosen if c in seen), default=1)
            apart = min((abs(i - c) * EVERY for c in chosen), default=999)
            return far * min(1, seen[i][1] / typical) ** .5 * min(1, apart / 50)
        best = max(use, key=worth)
        use.remove(best)
        chosen.append(best)
    out = []
    for i in sorted(chosen):
        img = Image.open(files[i]).convert('RGB')
        edge = 6   # a sliver of black runs down the sides of some copies
        img = img.crop((edge, 2, img.width - edge, img.height - 2))
        img.thumbnail((800, 540), Image.LANCZOS)
        name = f'/art/{slug}/shot{len(out) + 1}.webp'
        (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
        img.save(ROOT / ('public' + name), quality=78, method=6)
        out.append({'src': name, 'w': img.width, 'h': img.height, 'at': i * EVERY})
    return slug, out


def main(folder, only):
    order = [e['slug'] for e in json.loads((ROOT / 'src/data/episodes.json').read_text())]
    rules = json.loads(PICKS.read_text()) if PICKS.exists() else {}
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    jobs = [(s, folder, rules.get(s, {})) for s in order if (not only or s in only) and pathlib.Path(folder, s).is_dir()]
    with ProcessPoolExecutor(4) as pool:
        for slug, pics in pool.map(pick, jobs):
            done[slug] = pics
    DONE.write_text(json.dumps({s: done[s] for s in order if s in done}, indent=1) + '\n')
    print(len(jobs), 'episodes,', sum(map(len, done.values())), 'pictures in all')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
