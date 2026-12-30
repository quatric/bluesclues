"""Save a full screen picture of each snail sighting listed in snails.json into public/art and src/data/snails.json.

A spot is a time in the episode video, which needs VIDEO_BASE, or a wiki screenshot. "box" and "at" note where on the
screen the snail is. "n" is which of the episode's sightings (from 0) it shows. Name slugs to redo only those."""
import concurrent.futures, io, json, os, pathlib, subprocess, sys, urllib.parse
from PIL import Image
from video import deint

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/snails.json'


def trim(im):
    bbox = im.convert('L').point(lambda v: 255 if v > 24 else 0).getbbox()
    return im.crop(bbox) if bbox else im  # drop the black side bars


def still(s):
    base = os.environ['VIDEO_BASE']
    if not base.startswith(('http://', 'https://')):
        raise ValueError(f'VIDEO_BASE must be an http(s) URL: {base}')
    url = f"{base.rstrip('/')}/{urllib.parse.quote(s['file'])}"
    # DVD and Amazon copies store squashed pixels, so stretch them back to square
    look = ','.join([*deint(s['file'])[1:], 'scale=iw*sar:ih', 'setsar=1'])
    png = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(s['time']), '-i', url,
                          '-vf', look, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True, check=True, timeout=300).stdout
    im = Image.open(io.BytesIO(png)).convert('RGB')
    return im


def screenshot(s):
    import art
    art.load_info([s['wiki']])
    (art.CACHE / 'img').mkdir(parents=True, exist_ok=True)
    im = art.fetch(s['wiki'])
    if im is None:
        raise ValueError(f"Could not fetch wiki screenshot: {s['wiki']}")
    return im.convert('RGB')


def picture(slug, n, s):
    im = trim(screenshot(s) if 'wiki' in s else still(s))
    im.thumbnail((640, 640), Image.LANCZOS)
    (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
    im.save(ROOT / f'public/art/{slug}/snail{n}.webp', quality=82)
    return {'src': f'/art/{slug}/snail{n}.webp', 'w': im.width, 'h': im.height} | {k: s[k] for k in ('n', 'caption') if k in s}


def main():
    spots = json.loads((ROOT / 'scripts/snails.json').read_text())
    out = json.loads(DONE.read_text()) if DONE.exists() else {}
    slugs = sys.argv[1:] or list(spots)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        running = {slug: [pool.submit(picture, slug, n, s) for n, s in enumerate(spots[slug], 1)] for slug in slugs}
        for slug, jobs in running.items():
            out[slug] = [job.result() for job in jobs]
            for old in (ROOT / 'public/art' / slug).glob('snail*.webp'):
                suffix = old.stem[5:]
                if suffix.isdigit() and int(suffix) > len(jobs):
                    old.unlink()
    DONE.write_text(json.dumps(dict(sorted(out.items())), indent=1) + '\n')
    print(sum(map(len, out.values())), 'snails')


if __name__ == '__main__':
    main()
