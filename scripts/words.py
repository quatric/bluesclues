#!/usr/bin/env python3
"""Index which words are said in which minute of each episode, from caption files.

    words.py FOLDER     (one <slug>.srt per episode)

Only the words of each minute are kept, each once and in no order, so the index can find a
moment but holds no dialogue. Results go to public/words/, one file per first letter:
{word: "episode:minute,minute;episode:minute"}, with episodes numbered as in index.json."""
import collections, html, json, pathlib, re, sys, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'public/words'
COMMON = set('''a an the and or but if so as at by for from in into of off on out to up with is am are was were be been do does did
have has had i me my we us our you your he him his she her it its they them their this that these those there here what
im ive ill id were youre youve youll its thats whats lets dont cant didnt isnt doesnt theres heres not no yes oh ooh ah uh um hmm hey
ok okay well just can could will would should get got go going gonna'''.split())
CUE = re.compile(r'(\d+):(\d+):(\d+)[,.]\d+ *--> .*\n((?:.*\S.*\n?)+)')


def words(text):
    text = html.unescape(re.sub(r'<[^>]*>|\{[^}]*\}|\[[^\]]*\]|\([^)]*\)', ' ', text))
    text = unicodedata.normalize('NFKD', text).lower()
    text = re.sub(r"['\u2019\u0300-\u036f]", '', text)
    return {w for w in re.findall(r'[a-z0-9]+', text) if len(w) > 1 and w not in COMMON}


def main(folder):
    episodes = [e['slug'] for e in json.loads((ROOT / 'src/data/episodes.json').read_text())]
    said, have = collections.defaultdict(lambda: collections.defaultdict(set)), []
    for slug in episodes:
        path = pathlib.Path(folder) / f'{slug}.srt'
        if not path.exists() or path.stat().st_size < 2000:
            continue
        n = len(have)
        have.append(slug)
        for h, m, _, text in CUE.findall(path.read_text(encoding='utf-8', errors='replace').replace('\r', '')):
            for w in words(text):
                said[w][n].add(int(h) * 60 + int(m))
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.json'):
        old.unlink()
    letters = collections.defaultdict(dict)
    for w in sorted(said):
        letters[w[0] if w[0].isalpha() else '0'][w] = ';'.join(f"{e}:{','.join(map(str, sorted(t)))}" for e, t in sorted(said[w].items()))
    for letter, found in letters.items():
        (OUT / f'{letter}.json').write_text(json.dumps(found, separators=(',', ':')) + '\n')
    (OUT / 'index.json').write_text(json.dumps(have, separators=(',', ':')) + '\n')
    print(len(have), 'episodes', len(said), 'words')


if __name__ == '__main__':
    main(sys.argv[1])
