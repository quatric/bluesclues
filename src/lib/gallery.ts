import snails from '../data/snails.json';
import notebooks from '../data/notebooks.json';
import titles from '../data/titles.json';
import shots from '../data/shots.json';
import ukShots from '../data/shots-uk.json';
import { art, episodes, wall } from './data';

export type Shot = { src: string; w: number; h: number; slug: string; title: string; show: string; text?: string };
type Found = { src: string; w: number; h: number; n?: number; caption?: string; note?: string };
const hung = (kind: 'picture' | 'felt' | 'bedroom' | 'bathroom' | 'fridge' | 'board' | 'letter' | 'skidoo' | 'scene') => (slug: string): Found[] => wall(slug)[kind] ?? [];

// Seconds as 12:05
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

// Every kind of picture on the episode pages. "cut" ones have no background of their own.
const KINDS: { id: string; name: string; about: string; cut?: boolean; from: (slug: string) => Found[] }[] = [
  { id: 'title-cards', name: 'Title cards', about: "The episode's name, on a banner at the front door in Joe's episodes and as Josh opens the door in Blue's Clues & You!", from: (slug) => { const t = (titles as Record<string, Found>)[slug]; return t ? [t] : []; } },
  { id: 'screenshots', name: 'Screenshots', about: 'A few moments from every episode, in the order they happen.', from: (slug) => ((shots as Record<string, (Found & { at: number })[]>)[slug] ?? []).map((s) => ({ ...s, note: clock(s.at) })) },
  { id: 'kevin', name: 'Kevin (UK)', about: 'The same moments in the UK episodes, with Kevin as the host.', from: (slug) => ((ukShots as Record<string, (Found & { at: number })[]>)[slug] ?? []).map((s) => ({ ...s, note: clock(s.at) })) },
  { id: 'living-room', name: 'Living room pictures', about: 'The gold-framed picture by the Thinking Chair, which changes from episode to episode.', cut: true, from: hung('picture') },
  { id: 'felt-friends', name: 'Felt Friends pictures', about: 'The round red frame where the Felt Friends live.', cut: true, from: hung('felt') },
  { id: 'bedroom', name: 'Bedroom pictures', about: 'The purple-framed picture on the bedroom wall.', cut: true, from: hung('bedroom') },
  { id: 'bathroom', name: 'Bathroom pictures', about: 'The starfish frame that hangs by the bathroom sink.', cut: true, from: hung('bathroom') },
  { id: 'refrigerators', name: 'Refrigerator art', about: 'Drawings and magnets on the kitchen refrigerator.', cut: true, from: hung('fridge') },
  { id: 'bulletin-boards', name: 'Bulletin boards', about: 'The board by the back door in the kitchen.', cut: true, from: hung('board') },
  { id: 'mail-time', name: 'Mail time', about: 'The letter, held up for a closer look.', from: hung('letter') },
  { id: 'skidoo', name: 'Skidoo places', about: 'Where they end up after a skidoo.', from: hung('skidoo') },
  { id: 'notebooks', name: 'Notebooks', about: 'Every Handy Dandy Notebook, shown once with the first episode that uses it. Replicas by Handy Dandy Notebooks (handydandynotebooks.com).', cut: true, from: (slug) => { const n = (notebooks as Record<string, Found>)[slug] ?? art(slug).notebook; return n ? [n] : []; } },
  { id: 'snails', name: 'Snail sightings', about: 'Every hiding place found so far.', from: (slug) => (snails as Record<string, Found[]>)[slug] ?? [] },
  { id: 'blues-room', name: "Blue's Room scenes", about: "Moments from each episode of Blue's Room.", from: hung('scene') },
];

export const galleries = KINDS.map(({ from, ...kind }) => {
  const all = episodes.flatMap((e) => from(e.slug).map((p): Shot => ({
    src: p.src, w: p.w, h: p.h, slug: e.slug, title: e.title, show: e.show,
    text: p.caption ?? p.note ?? (kind.id === 'snails' && p.n !== undefined ? e.snails?.[p.n] : kind.id === 'skidoo' ? e.skidoo : ''),
  })));
  // Many episodes share a notebook.
  const uses = all.reduce((m, s) => m.set(s.src, (m.get(s.src) ?? 0) + 1), new Map<string, number>());
  const shots = kind.id !== 'notebooks' ? all : all.filter((s, i) => all.findIndex((o) => o.src === s.src) === i)
    .map((s) => ({ ...s, text: uses.get(s.src)! > 1 ? `and ${uses.get(s.src)! - 1} more` : '' }));
  return { ...kind, shots };
}).filter((g) => g.shots.length);
