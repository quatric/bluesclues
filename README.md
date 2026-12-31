# Blue's Clues Index

Unofficial fan episode guide for Blue's Clues, Blue's Room and Blue's Clues & You!, at https://bluesclues.quatricsoftware.com/

Astro and Materialize CSS, built as a static site and hosted on GitHub Pages.

- `python3 scripts/wiki.py`: fetch the episode pages
- `python3 scripts/youtube.py`: link each episode to YouTube's official purchase listing
- `TVDB_API_KEY=... python3 scripts/tvdb.py`: fetch episode descriptions from TheTVDB
- `python3 scripts/apple.py`: fill the ones TheTVDB lacks from Apple TV
- `python3 scripts/words.py .cache/captions`: index quoted lines for the search
- `python3 scripts/unframe.py`: trim black borders off screenshots
- `python3 scripts/wrong.py`: record the wrong answers from each episode page
- `python3 scripts/wardrobe.py`: record shirt colors
- `python3 scripts/art.py`: cut out clue, answer and house artwork (needs numpy, scipy and pillow)
- `npm run dev`: local preview
- `npm run check:data`: validate `src/data`
- `npm run build`: output to `dist`
