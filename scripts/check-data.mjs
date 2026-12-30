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
  if (e.time && !/^\d{2}:\d{2}$/.test(e.time)) errs.push(`${e.slug}: bad time: ${e.time}`);
  for (const [k, u] of Object.entries(e.watch ?? {})) {
    if (typeof u !== 'string' || !/^https:\/\//.test(u)) errs.push(`${e.slug}: bad watch.${k} URL`);
  }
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
const checkAsset = (label, src) => {
  if (!src || !existsSync(new URL(`../public${src}`, import.meta.url))) errs.push(`${label}: missing ${src}`);
};
for (const [slug, a] of Object.entries(read('../src/data/art.json'))) {
  if (!slugs.has(slug)) errs.push(`art.json: unknown slug ${slug}`);
  if (a.clues.length !== 3) errs.push(`art.json: ${slug}: expected 3 clue slots, got ${a.clues.length}`);
  for (const p of [...a.clues, a.answer, a.map, a.notebook]) if (p) checkAsset(slug, p.src);
}
for (const [slug, p] of Object.entries(read('../src/data/notebooks.json'))) {
  if (!slugs.has(slug)) errs.push(`notebooks.json: unknown slug ${slug}`);
  checkAsset(`notebooks:${slug}`, p.src);
}
for (const [slug, list] of Object.entries(read('../src/data/snails.json'))) {
  const e = bySlug.get(slug);
  if (!e) errs.push(`snails.json: unknown slug ${slug}`);
  for (const p of list) {
    checkAsset(`snails:${slug}`, p.src);
    if (e && p.n !== undefined && (p.n < 0 || p.n >= e.snails.length)) errs.push(`snails.json: ${slug}: index ${p.n} out of range`);
  }
}
for (const [slug, obj] of Object.entries(read('../src/data/wall.json'))) {
  if (!slugs.has(slug)) errs.push(`wall.json: unknown slug ${slug}`);
  for (const [k, list] of Object.entries(obj)) for (const p of list) checkAsset(`wall.${k}:${slug}`, p.src);
}
for (const [slug, kinds] of Object.entries(read('../src/data/wall.json')))
  for (const p of Object.values(kinds).flat()) if (!existsSync(new URL(`../public${p.src}`, import.meta.url))) errs.push(`${slug}: missing ${p.src}`);
for (const [slug, list] of Object.entries(read('../src/data/snails.json')))
  for (const p of list) if (!existsSync(new URL(`../public${p.src}`, import.meta.url))) errs.push(`${slug}: missing ${p.src}`);
if (errs.length) { console.error(errs.join('\n')); process.exit(1); }
console.log(`${eps.length} episodes and ${games.length} game clue sets OK`);
