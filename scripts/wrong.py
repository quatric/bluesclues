#!/usr/bin/env python3
"""Record the wrong answers guessed before the right one, from each episode's wiki page."""
import json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEAD = re.compile(r"^\*+\s*[\[']*(?:wrong|incorrect)\s*(?:answers?|guess(?:es)?)\b[^:]*?:(.*)$", re.I)


def clean(s):
    s = re.sub(r'<!--.*?-->|<ref[^>]*>.*?</ref>|<ref[^>]*/>', '', s, flags=re.I)
    s = re.sub(r'\{\{[Cc]olor\|[^|{}]*\|([^{}]*)\}\}', r'\1', s)
    s = re.sub(r'\{\{[^{}]*\}\}', '', s)
    s = re.sub(r'\[\[(?:File|Image|Category):[^\]]*\]\]', '', s, flags=re.I)
    s = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', s)
    s = re.sub(r"<[^>]*>|'''?|^\s*(?:\d+[.)]|[-–])\s*", '', s)
    s = re.sub(r'\s+', ' ', s).strip(' :;,')
    return '' if re.fullmatch(r'(?i)(none|n/?a|no wrong answers?|-+|\?+)\.?', s) else s


def wrong(text):
    lines = text.split('\n')
    for i, line in enumerate(lines):
        m = HEAD.match(line.strip())
        if not m:
            continue
        found = [clean(m.group(1))]
        depth = len(line) - len(line.lstrip('*'))
        for after in lines[i + 1:]:
            if len(after) - len(after.lstrip('*#:')) <= depth:
                break
            found.append(clean(after.lstrip('*#: ')))
        return [f for f in found if f]
    return []


def main():
    pages = json.loads((ROOT / '.cache/pages.json').read_text())
    alias = pages.pop('__alias')
    path = ROOT / 'src/data/episodes.json'
    episodes = json.loads(path.read_text())
    for e in episodes:
        page = pages.get(alias.get(e['wiki'], e['wiki']), {})
        found = wrong(page.get('text', '')) if e['clues'] else []
        if found:
            e['wrong'] = found
        else:
            e.pop('wrong', None)
    path.write_text(json.dumps(episodes, indent=1, ensure_ascii=False) + '\n')
    print(sum('wrong' in e for e in episodes), 'episodes with wrong answers')


if __name__ == '__main__':
    main()
