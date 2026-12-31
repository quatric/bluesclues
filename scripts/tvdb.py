#!/usr/bin/env python3
"""Fetch episode descriptions from TheTVDB through its API, matched by title.

    TVDB_API_KEY=... tvdb.py        (TVDB_PIN=... too for a user-supported key)

Results go to src/data/tvdb.json and show on the episode pages with a credit to TheTVDB.
Text in synopses.json still wins."""
import json, os, pathlib, re, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = 'https://api4.thetvdb.com/v4'
SHOWS = {'classic': ("Blue's Clues", 1996), 'room': ("Blue's Room", 2004), 'you': ("Blue's Clues & You!", 2019)}


def call(path, token=None, body=None):
    head = {'Content-Type': 'application/json', 'User-Agent': 'episode-guide/1.0'}
    if token:
        head['Authorization'] = f'Bearer {token}'
    request = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None, headers=head)
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.load(reply)


def flat(title):
    return re.sub(r'[^a-z0-9]', '', title.lower().replace('&', 'and'))


def main():
    key = {'apikey': os.environ['TVDB_API_KEY']}
    if os.environ.get('TVDB_PIN'):
        key['pin'] = os.environ['TVDB_PIN']
    token = call('/login', body=key)['data']['token']
    episodes = json.loads((ROOT / 'src/data/episodes.json').read_text())
    found = {}
    for show, (name, year) in SHOWS.items():
        hits = call(f'/search?{urllib.parse.urlencode({"query": name, "type": "series", "year": year})}', token)['data']
        series = next(h['tvdb_id'] for h in hits if flat(h['name']).startswith(flat(name)))
        theirs, page = {}, 0
        while True:
            reply = call(f'/series/{series}/episodes/default/eng?page={page}', token)
            for e in reply['data']['episodes']:
                if e.get('name') and e.get('overview'):
                    theirs[flat(e['name'])] = ' '.join(e['overview'].replace('""', '"').split())
            if not reply['links'].get('next'):
                break
            page += 1
        ours = {e['slug']: theirs[flat(e['title'])] for e in episodes if e['show'] == show and flat(e['title']) in theirs}
        print(name, len(ours), 'of', sum(e['show'] == show for e in episodes))
        found.update(ours)
    # TheTVDB repeats one episode's text under another now and then: keep it only where the title fits
    for slug, other in (('you-blues-beach-bonanza', 'you-blues-big-neighborhood-adventure'),):
        if found.get(slug) == found.get(other):
            found.pop(slug, None)
    (ROOT / 'src/data/tvdb.json').write_text(json.dumps(found, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
