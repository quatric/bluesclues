#!/usr/bin/env python3
"""Index when words and phrases are said in each episode, from caption files.

    words.py FOLDER     (one <slug>.srt per episode)

The index holds only hashes of single words and of pairs of neighbouring words, each with the seconds
where it comes up, so the search can find a phrase without the site publishing any dialogue.
Results go to public/words/: <shard>.json = {hash: "episode:second,second;episode:second"}, with episodes
numbered as in index.json. src/lib/said.ts reads it and has to split and hash words the same way."""
import collections, html, json, pathlib, re, sys, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'public/words'
SHARDS = 64
COMMON = set('''a an the and or but if so as at by for from in into of off on out to up with is am are was were be been do does did
have has had i me my we us our you your he him his she her it its they them their this that these those there here what
im ive ill id were youre youve youll its thats whats lets dont cant didnt isnt doesnt theres heres not no yes oh ooh ah uh um hmm hey
ok okay well just can could will would should get got go going gonna'''.split())
CUE = re.compile(r'(\d+):(\d+):(\d+)[,.]\d+ *--> .*\n((?:.*\S.*\n?)+)')


def words(text):
    text = re.sub(r"(?m)^[-\s]*[A-Z][A-Z .&']+:", ' ', html.unescape(text))   # speaker labels
    text = re.sub(r'<[^>]*>|\{[^}]*\}|\[[^\]]*\]|\([^)]*\)', ' ', text)
    text = unicodedata.normalize('NFKD', text).lower()
    text = re.sub(r"['\u2019\u0300-\u036f]", '', text)
    # "clues" and "clue" are the same word to the search
    return [w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w for w in re.findall(r'[a-z0-9]+', text)]


def key(text):
    h = 2166136261   # FNV-1a
    for c in text.encode():
        h = (h ^ c) * 16777619 & 0xffffffff
    return h


def main(folder):
    episodes = [e['slug'] for e in json.loads((ROOT / 'src/data/episodes.json').read_text())]
    said, have = collections.defaultdict(lambda: collections.defaultdict(set)), []
    for slug in episodes:
        path = pathlib.Path(folder) / f'{slug}.srt'
        if not path.exists() or path.stat().st_size < 2000:
            continue
        n = len(have)
        have.append(slug)
        before = None
        for h, m, s, text in CUE.findall(path.read_text(encoding='utf-8', errors='replace').replace('\r', '')):
            at = int(h) * 3600 + int(m) * 60 + int(s)
            for w in words(text):
                if w not in COMMON:
                    said[key(w)][n].add(at)
                if before and at - before[1] <= 10:
                    said[key(f'{before[0]} {w}')][n].add(before[1])
                before = w, at
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.json'):
        old.unlink()
    shards = collections.defaultdict(dict)
    for k in sorted(said):
        shards[k % SHARDS][str(k)] = ';'.join(f"{e}:{','.join(map(str, sorted(t)))}" for e, t in sorted(said[k].items()))
    for shard, found in shards.items():
        (OUT / f'{shard}.json').write_text(json.dumps(found, separators=(',', ':')) + '\n')
    (OUT / 'index.json').write_text(json.dumps(have, separators=(',', ':')) + '\n')
    print(len(have), 'episodes', len(said), 'entries')


if __name__ == '__main__':
    main(sys.argv[1])
