"""Link each episode to its purchase page in YouTube's official show listings, matched by title."""
import json, pathlib, re, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'en-US', 'Cookie': 'CONSENT=YES+1'}
SEARCHES = {'classic': "blue's clues season 1", 'you': "blue's clues and you season", 'room': "blue's room season"}


def data(url):
    if not url.startswith('https://'):
        raise ValueError(f'Refusing non-HTTPS URL: {url}')
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as resp:
        html = resp.read().decode()
    m = re.search(r'var ytInitialData = (\{.*?\});</script>', html, re.S)
    if not m:
        raise ValueError(f'Missing ytInitialData in {url}')
    return json.loads(m.group(1))


def walk(node):
    if isinstance(node, dict):
        yield node
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            yield from walk(child)


def text(t):
    return t.get('simpleText') or ''.join(r['text'] for r in t.get('runs', []))


def norm(title):
    title = re.sub(r"^(blue'?s clues( (&|and) you!?)?|s\d+\s*e\d+)\s*[:|-]\s*", '', title.lower().replace('’', "'"))
    return re.sub(r'[^a-z0-9]', '', title.replace('&', 'and'))


def shows():
    found = {}
    for query in SEARCHES.values():
        page = data('https://www.youtube.com/results?gl=US&hl=en&search_query=' + urllib.parse.quote(query))
        for o in walk(page):
            url = o.get('url')
            if isinstance(url, str) and url.startswith('/show/'):
                found[url.split('?')[0]] = True
    return list(found)


def episodes(show):
    seasons, videos, title = {1}, {}, ''
    todo, done = [1], set()
    while todo:
        season = todo.pop()
        done.add(season)
        page = data(f'https://www.youtube.com{show}?season={season}&gl=US&hl=en')
        if not title:
            title = next((text(o['title']) if isinstance(o['title'], dict) else o['title']
                          for o in walk(page) if 'title' in o and 'description' in o), '')
        for o in walk(page):
            url = o.get('url')
            if isinstance(url, str) and url.startswith(show + '?season='):
                sm = re.search(r'season=(\d+)', url)
                if sm:
                    seasons.add(int(sm.group(1)))
            if 'playlistVideoRenderer' in o:
                v = o['playlistVideoRenderer']
                if 'videoId' in v and 'title' in v:
                    videos[v['videoId']] = (season, text(v['title']))
        todo = sorted(seasons - done - set(todo)) + todo
    return title, videos


def main():
    path = ROOT / 'src/data/episodes.json'
    data_ = json.loads(path.read_text())
    for e in data_:
        e['watch'].pop('youtube', None)
    for show in shows():
        name, videos = episodes(show)
        if not re.search(r"blue'?s", name, re.I):
            continue
        hits = 0
        for video, (season, title) in videos.items():
            match = [e for e in data_ if norm(e['title']) == norm(title)]
            if len(match) > 1:
                match = [e for e in match if e['season'] == season]
            if len(match) == 1:
                match[0]['watch']['youtube'] = f'https://www.youtube.com/watch?v={video}'
                hits += 1
        print(f'{name!r} {show}: {len(videos)} videos, {hits} matched')
    path.write_text(json.dumps(data_, indent=1, ensure_ascii=False) + '\n')
    for s in ('classic', 'room', 'you'):
        mine = [e for e in data_ if e['show'] == s]
        print(s, sum('youtube' in e['watch'] for e in mine), 'of', len(mine))


if __name__ == '__main__':
    main()
