"""Crop the snail sightings listed in snails.json (time and box as fractions) from the episode video."""
import io, json, os, pathlib, subprocess, urllib.parse
from PIL import Image
from video import deint

base = os.environ['VIDEO_BASE']
out = {}
for slug, spots in json.load(open('scripts/snails.json')).items():
    for n, s in enumerate(spots, 1):
        vf = ['-vf', deint(s['file'])] if deint(s['file']) else []
        png = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(s['time']), '-i', f"{base}/{urllib.parse.quote(s['file'])}", *vf,
                              '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True, check=True).stdout
        im = Image.open(io.BytesIO(png)).convert('RGB'); W, H = im.size; l, t, r, b = s['box']
        px, py = (r - l) * 0.8, (b - t) * 0.6
        im = im.crop((int((l - px) * W), int((t - py) * H), int((r + px) * W), int((b + py) * H)))
        im = im.resize((320, round(320 * im.height / im.width)), Image.LANCZOS)
        d = pathlib.Path('public/art') / slug; d.mkdir(parents=True, exist_ok=True)
        im.save(d / f'snail{n}.webp', quality=88)
        out.setdefault(slug, []).append({'src': f'/art/{slug}/snail{n}.webp', 'w': im.width, 'h': im.height})
json.dump(out, open('src/data/snails.json', 'w'), indent=1)
print(sum(map(len, out.values())), 'snails')
