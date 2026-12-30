import { galleries } from '../lib/gallery';
// What the search box on the gallery page looks through.
export const GET = () => new Response(JSON.stringify(galleries.map((g) => ({ id: g.id, name: g.name, cut: !!g.cut, shots: g.shots.map((s) => [s.src, s.w, s.h, s.slug, s.title, s.text ?? '']) }))), { headers: { 'content-type': 'application/json' } });
