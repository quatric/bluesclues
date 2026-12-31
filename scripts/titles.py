"""Save the title card of each episode listed in titles.json into public/art and src/data/titles.json.

Joe's episodes show their name on a banner at the front door, the reboot's when the door opens. A card is a time in the
episode video, which needs VIDEO_BASE. Name slugs to redo only those."""
import concurrent.futures, json, sys
from PIL import Image
from snails import ROOT, still, trim

DONE = ROOT / 'src/data/titles.json'


def save(slug, im):
    im = trim(im)
    im.thumbnail((640, 640), Image.LANCZOS)
    (ROOT / 'public/art' / slug).mkdir(parents=True, exist_ok=True)
    im.save(ROOT / f'public/art/{slug}/title.webp', quality=84)
    return {'src': f'/art/{slug}/title.webp', 'w': im.width, 'h': im.height}


def main():
    cards = json.loads((ROOT / 'scripts/titles.json').read_text())
    out = json.loads(DONE.read_text()) if DONE.exists() else {}
    slugs = sys.argv[1:] or list(cards)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for slug, info in zip(slugs, pool.map(lambda s: save(s, still(cards[s])), slugs)):
            out[slug] = info
    DONE.write_text(json.dumps(dict(sorted(out.items())), indent=1) + '\n')
    print(len(out), 'title cards')


if __name__ == '__main__':
    main()
