import raw from '../data/episodes.json';
import games from '../data/games.json';
export type Clue = { name: string; icon: string };
export type Episode = { slug: string; title: string; show: 'classic' | 'room' | 'you'; season: number | null; episode: number | null; code: string | null; host: string; question: string; clues: Clue[]; answer: string; answerIcon: string; date: string | null; time: string | null; dateStatus: string; wikiDate: string | null; writer: string[]; director: string[]; skidoo: string; skidooVia: string; noSkidoo: boolean; snails: string[]; shirt: string; crayon: string[]; wiki: string; rev: number };
export const episodes = raw as Episode[];
export { games };
export const SHOWS = {
  classic: { name: "Blue's Clues", icon: 'magnifying-glass', watch: [["Paramount+", 'https://www.paramountplus.com/shows/blues-clues/'], ['Official YouTube', 'https://www.youtube.com/@BluesCluesandYou']] },
  room: { name: "Blue's Room", icon: 'puzzle-piece', watch: [['Search Paramount+', 'https://www.paramountplus.com/search/'], ['Official YouTube', 'https://www.youtube.com/@BluesCluesandYou']] },
  you: { name: "Blue's Clues & You!", icon: 'book-open', watch: [["Paramount+", 'https://www.paramountplus.com/shows/blues-clues-and-you/'], ['Official YouTube', 'https://www.youtube.com/@BluesCluesandYou']] },
} as const;
export const wikiUrl = (e: Episode) => `https://bluesclues.fandom.com/wiki/${encodeURIComponent(e.wiki.replace(/ /g, '_'))}?oldid=${e.rev}`;
// The broadcast log records US Eastern wall-clock times.
export function easternISO(date: string, time: string) {
  for (const off of ['-04:00', '-05:00']) {
    const d = new Date(`${date}T${time}:00${off}`);
    const p = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hour12: false }).format(d);
    if (p === time) return d.toISOString();
  }
  throw new Error(`Unresolvable Eastern time ${date} ${time}`);
}
export const longDate = (d: string) => new Intl.DateTimeFormat('en-US', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(d + 'T00:00:00Z'));
const list = (a: string[]) => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a.at(-1)}`;
export function summary(e: Episode) {
  const where = `${e.season ? `Season ${e.season} episode` : 'Episode'} of ${SHOWS[e.show].name}${e.host ? ` hosted by ${e.host}` : ''}`;
  const c = e.clues.length === 3 ? ` The three clues are ${list(e.clues.map((x) => x.name.toLowerCase()))}.` : '';
  const s = e.skidoo ? ` Skidoo destination: ${e.skidoo}.` : '';
  return `${where}${e.date ? `, first aired ${longDate(e.date)}` : ''}.${c}${s}`;
}
