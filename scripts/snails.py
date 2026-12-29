"""Crop the snail sightings listed in snails.json into public/art and src/data/snails.json.

A spot is a time and box (fractions) in the episode video, which needs VIDEO_BASE, or a wiki screenshot with "at":
the snail's middle and the width to keep, as fractions of the picture. "n" is which of the episode's sightings (from 0) it shows. Name slugs to redo only those."""
import io, json, os, pathlib, subprocess, sys, urllib.parse
from PIL import Image
from video import deint

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/snails.json'


def still(s):
    png = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(s['time']), '-i', f"{os.environ['VIDEO_BASE']}/{urllib.parse.quote(s['file'])}",
                          *deint(s['file']), '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(png)).convert('RGB'); W, H = im.size; l, t, r, b = s['box']
    px, py = (r - l) * 0.8, (b - t) * 0.6
    return im.crop((int((l - px) * W), int((t - py) * H), int((r + px) * W), int((b + py) * H)))


def screenshot(s):
    import art
    art.load_info([s['wiki']])
    (art.CACHE / 'img').mkdir(parents=True, exist_ok=True)
    im = art.fetch(s['wiki']).convert('RGB'); W, H = im.size; x, y, w = s['at']
    w = round(w * W); h = round(w * 3 / 4)
    left = min(max(round(x * W) - w // 2, 0), W - w); top = min(max(round(y * H) - h // 2, 0), H - h)
    return im.crop((left, top, left + w, top + h))


def main():
    spots = json.loads((ROOT / 'scripts/snails.json').read_text())
    out = json.loads(DONE.read_text()) if DONE.exists() else {}
    for slug in sys.argv[1:] or spots:
        out[slug] = []
        for n, s in enumerate(spots[slug], 1):
            im = screenshot(s) if 'wiki' in s else still(s)
            im = im.resize((320, round(320 * im.height / im.width)), Image.LANCZOS)
            (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
            im.save(ROOT / f'public/art/{slug}/snail{n}.webp', quality=88)
            out[slug].append({'src': f'/art/{slug}/snail{n}.webp', 'w': im.width, 'h': im.height} | ({'n': s['n']} if 'n' in s else {}))
    DONE.write_text(json.dumps(dict(sorted(out.items())), indent=1) + '\n')
    print(sum(map(len, out.values())), 'snails')


if __name__ == '__main__':
    main()
