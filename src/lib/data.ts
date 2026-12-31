import raw from '../data/episodes.json';
import games from '../data/games.json';
import artwork from '../data/art.json';
import frames from '../data/wall.json';
export type Clue = { name: string };
export type Pic = { src: string; w: number; h: number; file: string };
export type Art = { clues: ((Pic & { color: boolean }) | null)[]; answer?: Pic; map?: Pic; notebook?: Pic };
export const art = (slug: string) => (artwork as Record<string, Art>)[slug] ?? { clues: [] };
const HEX: Record<string, string> = { red: '#d8262c', orange: '#f28c28', yellow: '#f5d020', green: '#3f9b3a', blue: '#1f5fd0', purple: '#7b3fa8', pink: '#f27bb0', brown: '#8a5a2b', black: '#222', white: '#fff', gray: '#8c8c96', magenta: '#d6249f' };
export const hex = (color: string) => HEX[color.toLowerCase()] ?? '#999';
export const shirts = (e: { shirt: string }) => e.shirt ? e.shirt.split(', ') : [];
export type Episode = { slug: string; movie?: boolean; title: string; show: 'classic' | 'room' | 'you'; season: number | null; episode: number | null; code: string | null; host: string; question: string; clues: Clue[]; answer: string; wrong?: string[]; date: string | null; time: string | null; dateStatus: string; wikiDate: string | null; writer: string[]; director: string[]; skidoo: string; skidooVia: string; noSkidoo: boolean; snails: string[]; shirt: string; wiki: string; rev: number; watch: { paramount?: string; apple?: string; youtube?: string } };
export const episodes = raw as Episode[];
export { games };
export const SHOWS = {
  classic: { name: "Blue's Clues" },
  room: { name: "Blue's Room" },
  you: { name: "Blue's Clues & You!" },
} as const;
// The broadcast log records US Eastern wall-clock times.
export function easternISO(date: string, time: string) {
  for (const off of ['-04:00', '-05:00']) {
    const d = new Date(`${date}T${time}:00${off}`);
    const p = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(d);
    if (p === time) return d.toISOString();
  }
  throw new Error(`Unresolvable Eastern time ${date} ${time}`);
}
export const longDate = (d: string) => new Intl.DateTimeFormat('en-US', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(d + 'T00:00:00Z'));
const list = (a: string[]) => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a.at(-1)}`;
export function summary(e: Episode) {
  const where = e.movie ? `A ${SHOWS[e.show].name} movie with ${e.host}` : `${e.season ? `Season ${e.season} episode` : 'Episode'} of ${SHOWS[e.show].name}${e.host ? ` hosted by ${e.host}` : ''}`;
  const c = e.clues.length === 3 ? ` The three clues are ${list(e.clues.map((x) => x.name.replace(/^(A|An|The|Two|Three|Four|Some)\b/, (w) => w.toLowerCase())))}.` : '';
  const s = e.skidoo ? ` Skidoo destination: ${e.skidoo}.` : '';
  return `${where}${e.date ? `, first aired ${longDate(e.date)}` : ''}.${c}${s}`;
}

type WallPic = { src: string; w: number; h: number; note?: string };
export const wall = (slug: string) => (frames as Record<string, { picture?: WallPic[]; felt?: WallPic[]; bedroom?: WallPic[]; bathroom?: WallPic[]; letter?: WallPic[]; skidoo?: WallPic[]; fridge?: WallPic[]; board?: WallPic[]; scene?: WallPic[] }>)[slug] ?? {};
