"""Record the host's shirt color and crayon colors from each episode's wiki page.

A color is only recorded when the page states it outright: a category, a
"wears a ... shirt" or "Colored Shirt and Crayon" line, or a notebook caption.
Shirt statements that the page's own "No X Shirt" category contradicts are dropped.
"""
import json, re
from wiki import ROOT, CACHE

COLORS = ['Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Purple', 'Pink', 'Brown', 'Black', 'White', 'Gray', 'Magenta']
C = '|'.join(COLORS)


def template(s):
    return re.sub(r'\{\{[Cc]olor\|[^|{}]*\|([^{}]*)\}\}', r'\1', s)


def found(pattern, text):
    return [m.capitalize() for m in re.findall(pattern, text, re.I)]


def wardrobe(text):
    t = template(text)
    not_shirt = set(found(rf'\[\[Category:No ({C}) Shirt', t))
    listed, worn = [], []
    for line in re.findall(r'^\*.*(?:Colored Shirts?|wears an? .*shirt).*$', t, re.M | re.I):
        if 'Colored Shirt' in line and 'Cameo' not in line:
            listed += found(rf'Colored Shirt[^:]*:\W*({C})\b', line)
            if re.search(r'Colored Shirts:', line):
                listed += found(rf'\band ({C})\b', line)
        elif re.search(r'shirt in this episode', line, re.I):
            worn += found(rf'wears an? ({C})\b[^.]*?shirt', line)
    shirts = found(rf'\[\[Category:({C}) Shirt\]\]', t)
    shirt = [c for c in dict.fromkeys(listed or worn or shirts) if c not in not_shirt]
    # The crayon normally matches the shirt, so colors are recorded only where the page
    # files the episode under drawing with a different crayon, or more than one.
    crayon = []
    if re.search(r'\[\[Category:[^\]|]*(?:different crayon|more than one crayon)', t, re.I):
        crayon = found(rf'\[\[Category:({C}) Crayon\b', t)
    return shirt, list(dict.fromkeys(crayon))


def main():
    pages = json.loads((CACHE / 'pages.json').read_text())
    alias = pages.pop('__alias')
    path = ROOT / 'src/data/episodes.json'
    episodes = json.loads(path.read_text())
    for e in episodes:
        shirt, crayon = wardrobe(pages[alias[e['wiki']]]['text'])
        if shirt:
            e['shirt'] = ', '.join(shirt)
        usual = e['shirt'].split(', ')[0] or {'Steve': 'Green', 'Josh': 'Blue'}.get(e['host'], '')
        e['crayon'] = [c for c in crayon if c != usual]
        if e['code'] == '999':
            e['code'] = None  # a placeholder, not a production code
        if e['slug'] == 'blues-wishes':
            e['clues'][2]['name'] = 'A gliding motion'
    path.write_text(json.dumps(episodes, indent=1, ensure_ascii=False) + '\n')
    for host in ('Steve', 'Joe', 'Josh'):
        mine = [e for e in episodes if e['host'] == host]
        print(host, len(mine), 'shirt', sum(bool(e['shirt']) for e in mine), 'crayon', sum(bool(e['crayon']) for e in mine),
              'multi-shirt', sum(',' in e['shirt'] for e in mine))


if __name__ == '__main__':
    main()
