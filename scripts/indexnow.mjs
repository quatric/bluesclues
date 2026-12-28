// Tell IndexNow about every page in the sitemap. The key file in public/ proves ownership.
import { readFileSync, readdirSync } from 'node:fs';

const host = 'bluesclues.quatricsoftware.com';
const key = readdirSync(new URL('../public', import.meta.url)).map((f) => f.match(/^([0-9a-f]{32})\.txt$/)?.[1]).find(Boolean);
const map = await (await fetch(`https://${host}/sitemap.xml`)).text();
const urlList = [...map.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
if (!key || !urlList.length) throw new Error('No key file or no URLs in the sitemap');

// A new key is refused until the search engine has read the key file, so try again.
for (let attempt = 1; ; attempt++) {
  const res = await fetch('https://api.indexnow.org/indexnow', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
    body: JSON.stringify({ host, key, keyLocation: `https://${host}/${key}.txt`, urlList }),
  });
  console.log(`IndexNow: ${res.status} for ${urlList.length} URLs`);
  if (res.ok) break;
  console.log(await res.text());
  if (attempt === 3) process.exit(1);
  await new Promise((done) => setTimeout(done, 60_000));
}
