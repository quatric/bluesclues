#!/usr/bin/env python3
"""Fill the descriptions TheTVDB lacks from each episode's Apple TV page (the one the site links to).

    apple.py

Results go to src/data/apple.json and show with a credit and link to Apple TV."""
import html, json, pathlib, re, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent


def describe(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (episode-guide/1.0)'})
    with urllib.request.urlopen(request, timeout=60) as reply:
        page = reply.read().decode('utf-8', 'replace')
    # the page's summary tags are cut at 150 characters; the text shown beside "S5, E20:" is whole
    full = re.search(r'"descriptionPrefix":"(?:[^"\\]|\\.)*","description":("(?:[^"\\]|\\.)*")', page)
    if full:
        return json.loads(full[1])
    found = re.search(r'<meta name="description" content="([^"]*)"', page)
    text = html.unescape(found[1]) if found else ''
    return '' if text.endswith('\u2026') else text


def main():
    load = lambda name: json.loads((ROOT / f'src/data/{name}.json').read_text())
    have = {**load('tvdb'), **load('synopses')}
    found = {}
    for e in load('episodes'):
        url = e['watch'].get('apple')
        if e['slug'] in have or not url:
            continue
        try:
            text = ' '.join(describe(url).split())
        except OSError as error:
            print(e['slug'], error)
            continue
        print(e['slug'], '::', text)
        if len(text) > 30:
            found[e['slug']] = text
    (ROOT / 'src/data/apple.json').write_text(json.dumps(found, indent=1, ensure_ascii=False) + '\n')
    print(len(found), 'found')


if __name__ == '__main__':
    main()
