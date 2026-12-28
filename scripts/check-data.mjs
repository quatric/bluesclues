import { readFileSync } from 'node:fs';
const read = (f) => JSON.parse(readFileSync(new URL(f, import.meta.url)));
const eps = read('../src/data/episodes.json'); const games = read('../src/data/games.json'); const errs = [];
const css = readFileSync(new URL('../node_modules/@fortawesome/fontawesome-free/css/fontawesome.css', import.meta.url), 'utf8');
const icon = (i, w) => { if (!new RegExp(`\\.fa-${i}[\\s,{]`).test(css)) errs.push(`${w}: unknown icon ${i}`); };
if (new Set(eps.map((e) => e.slug)).size !== eps.length) errs.push('duplicate slug');
for (const e of eps) {
  if (!e.title || !e.slug) errs.push(`missing title: ${JSON.stringify(e).slice(0, 80)}`);
  if (e.date && Number.isNaN(Date.parse(e.date))) errs.push(`${e.slug}: bad date`);
  if (![0, 3].includes(e.clues.length)) errs.push(`${e.slug}: ${e.clues.length} clues`);
  if (/[[\]{}<>|]/.test(e.question + e.answer + e.skidoo + e.clues.map((c) => c.name) + e.writer + e.director + e.snails)) errs.push(`${e.slug}: leftover markup`);
  e.clues.forEach((c) => icon(c.icon, e.slug)); icon(e.answerIcon, e.slug);
}
games.forEach((g) => g.clues.forEach((c) => icon(c.icon, g.game)));
if (errs.length) { console.error(errs.join('\n')); process.exit(1); }
console.log(`${eps.length} episodes and ${games.length} game clue sets OK`);
