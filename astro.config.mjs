import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

// Materialize's CSS has a stray byte-order mark mid-file, which breaks the rule after it.
const stripBom = { name: 'strip-bom', enforce: 'pre', transform: (code, id) => (id.includes('materialize') && id.includes('.css') ? { code: code.replace(/\uFEFF/g, ''), map: null } : null) };

export default defineConfig({
  site: 'https://bluesclues.quatricsoftware.com',
  integrations: [sitemap()],
  trailingSlash: 'always',
  vite: { plugins: [stripBom] },
});
