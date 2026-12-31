// Finds where a phrase is said, from the index scripts/words.py writes to public/words/.
const SHARDS = 64;
const COMMON = new Set('a an the and or but if so as at by for from in into of off on out to up with is am are was were be been do does did have has had i me my we us our you your he him his she her it its they them their this that these those there here what im ive ill id were youre youve youll its thats whats lets dont cant didnt isnt doesnt theres heres not no yes oh ooh ah uh um hmm hey ok okay well just can could will would should get got go going gonna'.split(' '));
const stem = (w: string) => w.length > 3 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w;
const hash = (text: string) => { let h = 2166136261; for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619) >>> 0; return h; };
const files = new Map<string, Promise<any>>();
const get = <T,>(name: string): Promise<T> => {
  if (!files.has(name)) files.set(name, fetch(`/words/${name}.json`).then((r) => { if (!r.ok) throw r.status; return r.json(); }).catch((e) => { files.delete(name); throw e; }));
  return files.get(name)!;
};
async function places(text: string) {
  const h = hash(text), found = new Map<number, number[]>(), line = (await get<Record<string, string>>(String(h % SHARDS)))[h];
  for (const p of line?.split(';') ?? []) { const [e, t] = p.split(':'); found.set(+e, t.split(',').map(Number)); }
  return found;
}
// Episode slug to the seconds where the whole phrase starts. Takes text already passed through norm().
export async function said(text: string): Promise<Map<string, number[]>> {
  const words = (text.match(/[a-z0-9]+/g) ?? []).map(stem);
  if (!words.length || (words.length === 1 && (words[0].length < 3 || COMMON.has(words[0])))) return new Map();
  const parts = words.length === 1 ? words : words.slice(1).map((w, i) => `${words[i]} ${w}`);
  const [order, ...all] = await Promise.all([get<string[]>('index'), ...parts.map(places)]);
  const out = new Map<string, number[]>();
  for (const [e, starts] of all[0]) {
    const hits = starts.filter((start) => {
      let at = start;
      return all.slice(1).every((m) => { const next = m.get(e)?.find((t) => t >= at && t <= at + 10); if (next === undefined) return false; at = next; return true; });
    });
    if (hits.length) out.set(order[e], hits);
  }
  return out;
}
