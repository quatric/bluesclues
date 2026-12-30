// Tell IndexNow about every page in the sitemap. The key file in public/ proves ownership.
import { readdirSync } from 'node:fs';

const host = 'bluesclues.quatricsoftware.com';
const decodeXml = (s) => s
  .replace(/^\s*<!\[CDATA\[([\s\S]*?)\]\]>\s*$/, '$1')
  .replace(/&#x([0-9a-f]+);/gi, (m, h) => { const cp = parseInt(h, 16); return cp <= 0x10ffff ? String.fromCodePoint(cp) : m; })
  .replace(/&#(\d+);/g, (m, d) => { const cp = parseInt(d, 10); return cp <= 0x10ffff ? String.fromCodePoint(cp) : m; })
  .replace(/&(?:amp|lt|gt|quot|apos);/g, (m) => ({ '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&apos;': "'" })[m]);
const key = readdirSync(new URL('../public', import.meta.url)).map((f) => f.match(/^([0-9a-f]{32})\.txt$/)?.[1]).find(Boolean);
if (!key) throw new Error('No key file in public/');
const sitemapRes = await fetch(`https://${host}/sitemap.xml`, { signal: AbortSignal.timeout(30_000) });
if (!sitemapRes.ok) throw new Error(`Failed to fetch sitemap: ${sitemapRes.status}`);
const map = await sitemapRes.text();
const urlList = [...map.matchAll(/<loc>([\s\S]*?)<\/loc>/g)]
  .map((m) => decodeXml(m[1]).trim())
  .filter((u) => {
    try { const parsed = new URL(u); return parsed.protocol === 'https:' && parsed.hostname === host; } catch { return false; }
  });
if (!urlList.length) throw new Error('No URLs in the sitemap');

// A new key is refused until the search engine has read the key file, so try again.
for (let attempt = 1; ; attempt++) {
  const res = await fetch('https://api.indexnow.org/indexnow', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
    body: JSON.stringify({ host, key, keyLocation: `https://${host}/${key}.txt`, urlList }),
    signal: AbortSignal.timeout(30_000),
  });
  console.log(`IndexNow: ${res.status} for ${urlList.length} URLs`);
  if (res.ok) break;
  console.log(await res.text());
  if (attempt === 3) process.exit(1);
  await new Promise((done) => setTimeout(done, 60_000));
}
