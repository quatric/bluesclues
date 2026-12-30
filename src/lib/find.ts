// Loose text matching for the search boxes: accents, quotes and case don't matter, every word has to be there.
export const norm = (s: string) => s.normalize('NFKD').replace(/[\u0300-\u036f'’]/g, '').toLowerCase();
export const wordsOf = (s: string) => norm(s).split(/\s+/).filter(Boolean);
export function keepInUrl(q: string) {
  const u = new URL(location.href); q ? u.searchParams.set('q', q) : u.searchParams.delete('q');
  if (u.search !== location.search) history.replaceState(null, '', u);
}
