#!/usr/bin/env python3
"""Cut pictures out of episode video, as listed in scripts/video.json.

VIDEO_BASE is an HTTP address serving the episode files (for example `rclone serve http`).
Results are recorded in src/data/art-video.json, which art.py lays over its own picks.
Name slugs to redo only those episodes."""
import json, os, pathlib, subprocess, sys, tempfile, urllib.parse
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
DONE = ROOT / 'src/data/art-video.json'


def frame(base, cut, out):
    url = base.rstrip('/') + '/' + urllib.parse.quote(cut['file'])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(cut['time']), '-i', url, '-frames:v', '1', str(out)], check=True)
    img = Image.open(out).convert('RGBA')
    if 'polygon' in cut:
        mask = Image.new('L', img.size, 0)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in cut['polygon']], fill=255)
        img.putalpha(mask)
    return img.crop(cut['box'])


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
