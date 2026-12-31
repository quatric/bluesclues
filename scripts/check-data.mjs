import { existsSync, readFileSync } from 'node:fs';
const read = (f) => JSON.parse(readFileSync(new URL(f, import.meta.url)));
const eps = read('../src/data/episodes.json'); const games = read('../src/data/games.json'); const errs = [];
const slugs = new Set(eps.map((e) => e.slug));
if (slugs.size !== eps.length) errs.push('duplicate slug');
const bySlug = new Map(eps.map((e) => [e.slug, e]));
for (const e of eps) {
  if (!e.title || !e.slug) errs.push(`missing title: ${JSON.stringify(e).slice(0, 80)}`);
  if (e.slug && !/^[a-z0-9-]+$/.test(e.slug)) errs.push(`${e.slug}: invalid slug`);
  if (e.date) {
    const d = new Date(e.date + 'T00:00:00Z');
    if (Number.isNaN(d.getTime()) || (/^\d{4}-\d{2}-\d{2}$/.test(e.date) && d.toISOString().slice(0, 10) !== e.date)) errs.push(`${e.slug}: bad date`);
  }
  if (e.time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(e.time)) errs.push(`${e.slug}: bad time: ${e.time}`);
  for (const [k, u] of Object.entries(e.watch ?? {})) {
    let ok = false;
    if (typeof u === 'string') {
      try { ok = new URL(u).protocol === 'https:'; } catch {}
    }
    if (!ok) errs.push(`${e.slug}: bad watch.${k} URL`);
  }
  if (e.noSkidoo && (e.skidoo || e.skidooVia)) errs.push(`${e.slug}: noSkidoo conflicts with skidoo field`);
  const colors = ['Red', 'Orange', 'Yellow', 'Green', 'Blue', 'Purple', 'Pink', 'Brown', 'Black', 'White', 'Gray', 'Magenta'];
  for (const c of [...(e.shirt ? e.shirt.split(', ') : [])]) if (!colors.includes(c)) errs.push(`${e.slug}: not a color: ${c}`);
  for (const s of e.snails) if (/\b(a|an|the|of|on|in|to|by|and|with|behind|under|near|at|from)$/i.test(s)) errs.push(`${e.slug}: cut-off snail sighting: ${s}`);
  if (e.code === '999') errs.push(`${e.slug}: placeholder production code`);
  if (![0, 3].includes(e.clues.length)) errs.push(`${e.slug}: ${e.clues.length} clues`);
  if (/[[\]{}<>|]/.test(e.question + e.answer + e.skidoo + e.clues.map((c) => c.name) + e.writer + e.director + e.snails + (e.wrong ?? []))) errs.push(`${e.slug}: leftover markup`);
}
for (const g of games) {
  if (!g.game || !Array.isArray(g.clues) || !g.clues.length || g.clues.some((c) => !c?.name)) errs.push(`bad game entry: ${JSON.stringify(g).slice(0, 80)}`);
}
const checkAsset = (label, p) => {
  const src = p?.src;
  if (typeof src !== 'string' || !src.startsWith('/art/') || src.includes('..')) {
    errs.push(`${label}: invalid asset path ${src}`);
    return;
  }
  if (!existsSync(new URL(`../public${src}`, import.meta.url))) errs.push(`${label}: missing ${src}`);
  if (!Number.isFinite(p.w) || p.w <= 0 || !Number.isFinite(p.h) || p.h <= 0) errs.push(`${label}: invalid dimensions for ${src}`);
};
for (const name of ['blurbs', 'synopses', 'credits', 'credits-uk', 'hiding', 'notes']) {
  for (const slug of Object.keys(read(`../src/data/${name}.json`))) {
    if (!slugs.has(slug)) errs.push(`${name}.json: unknown slug ${slug}`);
  }
}
const singing = read('../src/data/singing.json');
if (new Set(singing).size !== singing.length) errs.push('singing.json: duplicate slug');
for (const slug of singing) if (!slugs.has(slug)) errs.push(`singing.json: unknown slug ${slug}`);
for (const [slug, a] of Object.entries(read('../src/data/art.json'))) {
  if (!slugs.has(slug)) errs.push(`art.json: unknown slug ${slug}`);
  if (a.clues.length !== 3) errs.push(`art.json: ${slug}: expected 3 clue slots, got ${a.clues.length}`);
  for (const p of [...a.clues, a.answer, a.map, a.notebook]) if (p) checkAsset(slug, p);
}
for (const [slug, p] of Object.entries(read('../src/data/notebooks.json'))) {
  if (!slugs.has(slug)) errs.push(`notebooks.json: unknown slug ${slug}`);
  checkAsset(`notebooks:${slug}`, p);
}
for (const [slug, p] of Object.entries(read('../src/data/titles.json'))) {
  if (!slugs.has(slug)) errs.push(`titles.json: unknown slug ${slug}`);
  checkAsset(`titles:${slug}`, p);
}
for (const [slug, list] of ['shots', 'shots-uk'].flatMap((f) => Object.entries(read(`../src/data/${f}.json`)))) {
  if (!slugs.has(slug)) errs.push(`shots.json: unknown slug ${slug}`);
  for (const p of list) { checkAsset(`shots:${slug}`, p); if (!Number.isInteger(p.at)) errs.push(`shots:${slug}: no time for ${p.src}`); }
}
for (const slug of read('../public/words/index.json')) if (!slugs.has(slug)) errs.push(`words: unknown slug ${slug}`);
for (const [slug, list] of Object.entries(read('../src/data/snails.json'))) {
  const e = bySlug.get(slug);
  if (!e) errs.push(`snails.json: unknown slug ${slug}`);
  const seen = new Set();
  for (const p of list) {
    checkAsset(`snails:${slug}`, p);
    if (p.n !== undefined) {
      if (!Number.isInteger(p.n) || (e && (p.n < 0 || p.n >= e.snails.length))) errs.push(`snails.json: ${slug}: index ${p.n} out of range`);
      if (seen.has(p.n)) errs.push(`snails.json: ${slug}: duplicate index ${p.n}`);
      seen.add(p.n);
    }
  }
}
for (const [slug, obj] of Object.entries(read('../src/data/wall.json'))) {
  if (!slugs.has(slug)) errs.push(`wall.json: unknown slug ${slug}`);
  for (const [k, list] of Object.entries(obj)) for (const p of list) checkAsset(`wall.${k}:${slug}`, p);
}
if (errs.length) { console.error(errs.join('\n')); process.exit(1); }
console.log(`${eps.length} episodes and ${games.length} game clue sets OK`);
