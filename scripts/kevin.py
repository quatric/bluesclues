#!/usr/bin/env python3
"""Find the UK version's matching moment for every screenshot of an episode.

    kevin.py FOLDER UKFOLDER [slug ...]

FOLDER/<slug>/ holds the American episode, one frame every 8 seconds; UKFOLDER/<slug>.mkv the UK one.
Both tell the same story over the same sets, so the two are first lined up from start to end, then each
screenshot takes the most similar UK frame close to that. Results go to src/data/shots-uk.json."""
import json, pathlib, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
EVERY, W, H = 8, 24, 18
DONE = ROOT / 'src/data/shots-uk.json'


def tidy(a):
    """Small pictures compared by shape as well as color, whatever the brightness of the copy."""
    a = a.reshape(len(a), -1, 3).astype(float)
    a = (a - a.mean(1, keepdims=True)) / (a.std(1, keepdims=True) + 12)
    a = a.reshape(len(a), -1)
    return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-6)


def pick(job):
    slug, us, uk, shots = job
    files = sorted(pathlib.Path(us, slug).glob('*.jpg'))
    A = tidy(np.stack([np.asarray(Image.open(f).convert('RGB').resize((W, H), Image.BOX)) for f in files]))
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', uk, '-vf', f'fps=1,scale={W}:{H}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    B = tidy(np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3))
    like = A @ B.T
    # best path through both episodes: each step moves 3 to 16 seconds on, or jumps with a penalty
    n, m = like.shape
    best = np.full((n, m), -1e9)
    back = np.zeros((n, m), int)
    best[0] = like[0] - np.arange(m) * .02
    for i in range(1, n):
        cands = [(d, .04 * abs(d - EVERY) if d <= 16 else .5 + .004 * d) for d in list(range(0, 17)) + [24, 40, 60, 90]]
        for d, cost in cands:
            s = np.full(m, -1e9)
            s[d:] = best[i - 1][:m - d] - cost
            better = s > best[i]
            best[i][better], back[i][better] = s[better], d
        best[i] += like[i]
    at, path = int(best[-1].argmax()), []
    for i in range(n - 1, -1, -1):
        path.append(at)
        at = max(0, at - back[i][at])
    path = path[::-1]
    out, used = [], []
    for k, p in enumerate(shots):
        i = p['at'] // EVERY
        at = min(max(path[i], 45), m - 90)   # never the opening song or the credits
        lo, hi = max(45, at - 12), min(m - 80, at + 13)
        score = like[i, lo:hi] - .003 * np.abs(np.arange(lo, hi) - path[i])
        for u in used:
            score[np.abs(np.arange(lo, hi) - u) < 3] -= 1
        t = int(lo + score.argmax())
        used.append(t)
        # the sharpest of the frames around that second
        tmp = pathlib.Path(uk).with_name(f'{slug}-{k}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', uk, '-frames:v', '1', str(tmp)], check=True)
        img = Image.open(tmp).convert('RGB')
        tmp.unlink()
        img = img.crop((6, 4, img.width - 6, img.height - 4))
        img.thumbnail((800, 540), Image.LANCZOS)
        name = f'/art/{slug}/uk{k + 1}.webp'
        img.save(ROOT / ('public' + name), quality=78, method=6)
        out.append({'src': name, 'w': img.width, 'h': img.height, 'at': t, 'like': round(float(like[i, t]), 3)})
    return slug, out


def main(us, uk, only):
    shots = json.loads((ROOT / 'src/data/shots.json').read_text())
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    rules = json.loads((ROOT / 'scripts/shots.json').read_text())
    jobs = [(s, us, f'{uk}/uk-{s}.mkv', p) for s, p in shots.items() if (not only or s in only) and pathlib.Path(uk, f'uk-{s}.mkv').exists() and pathlib.Path(us, s).is_dir()]
    with ProcessPoolExecutor(4) as pool:
        for slug, pics in pool.map(pick, jobs):
            like = float(np.median([p['like'] for p in pics]))
            if like > .87:   # the same host: the file only claims to be the UK version
                print(slug, f'{like:.2f} is the American version')
                done.pop(slug, None)
                for p in pics:
                    (ROOT / ('public' + p['src'])).unlink()
                continue
            print(slug, f'likeness {like:.2f}', flush=True)
            left_out = rules.get(slug, {}).get('uk-skip', [])   # picture numbers: close-ups of children in the letters
            for i in left_out:
                (ROOT / ('public' + pics[i]['src'])).unlink()
            done[slug] = [{k: v for k, v in p.items() if k != 'like'} for i, p in enumerate(pics) if i not in left_out]
    DONE.write_text(json.dumps({s: done[s] for s in shots if s in done}, indent=1) + '\n')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
