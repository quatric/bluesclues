"""Fetch every episode page from the Blue's Clues Wiki into .cache/pages.json."""
import json, pathlib, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / '.cache'
UA = {'User-Agent': 'generic-data-client/1.0'}


def api(**params):
    params.update(format='json', formatversion='2')
    req = urllib.request.Request('https://bluesclues.fandom.com/api.php', urllib.parse.urlencode(params).encode(), UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def main():
    CACHE.mkdir(exist_ok=True)
    titles = [e['wiki'] for e in json.loads((ROOT / 'src/data/episodes.json').read_text())]
    pages, moved = {}, {}
    for i in range(0, len(titles), 25):
        batch, cont = titles[i:i + 25], {}
        while True:
            j = api(action='query', titles='|'.join(batch), redirects='1', prop='revisions|images',
                    rvprop='content|ids|timestamp|user', rvslots='main', imlimit='max', **cont)
            if 'query' not in j:
                raise RuntimeError(f"Wiki API error: {j.get('error', j)}")
            for n in j['query'].get('normalized', []) + j['query'].get('redirects', []):
                moved[n['from']] = n['to']
            for p in j['query']['pages']:
                page = pages.setdefault(p['title'], {'images': []})
                if 'revisions' in p:
                    rv = p['revisions'][0]
                    page.update(text=rv['slots']['main']['content'], rev=rv['revid'], ts=rv['timestamp'])
                page['images'] += [x['title'].removeprefix('File:') for x in p.get('images', [])]
            if 'continue' not in j:
                break
            cont = j['continue']
        for title in batch:
            to, seen = title, set()
            while to in moved and to not in seen:
                seen.add(to)
                to = moved[to]
            pages.setdefault('__alias', {})[title] = to
    (CACHE / 'pages.json').write_text(json.dumps(pages))
    print(f'{len(pages) - 1} pages')


if __name__ == '__main__':
    main()
