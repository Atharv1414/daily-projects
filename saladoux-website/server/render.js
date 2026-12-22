import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { CAFE } from '../src/lib/cafe.js'
import { clock, DAY_NAMES, WEEK } from '../src/lib/hours.js'

const escape = (s) => s.replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[ch])
/** JSON that is safe inside a script tag. */
const data = (value) => JSON.stringify(value).replace(/</g, '\\u003c')

const FONTS = /bricolage-grotesque-latin-wdth-normal.*\.woff2$/

/** Works out the tags for an entry point: from Vite's manifest once built, or its dev server before that. */
function assets(root, vite) {
  if (vite) return (src) => `<script type="module" src="/${src}"></script>`
  const manifest = JSON.parse(readFileSync(join(root, 'dist/client/.vite/manifest.json'), 'utf8'))
  return (src) => {
    const entry = manifest[src]
    const chunks = [entry, ...(entry.imports ?? []).map((i) => manifest[i])]
    const css = [...new Set(chunks.flatMap((c) => c.css ?? []))]
    const fonts = [...new Set(chunks.flatMap((c) => c.assets ?? []))].filter((f) => FONTS.test(f))
    return [
      ...fonts.map((f) => `<link rel="preload" href="/${f}" as="font" type="font/woff2" crossorigin>`),
      ...css.map((f) => `<link rel="stylesheet" href="/${f}">`),
      ...chunks.slice(1).map((c) => `<link rel="modulepreload" href="/${c.file}">`),
      `<script type="module" src="/${entry.file}"></script>`,
    ].join('')
  }
}

/** Tells search engines and maps about the café. Only sent once the café runs the site. */
function businessData(publicUrl, { phone, closures }) {
  return {
    '@context': 'https://schema.org',
    '@type': 'Restaurant',
    name: CAFE.name,
    url: publicUrl,
    telephone: phone,
    image: `${publicUrl}/share.png`,
    servesCuisine: 'Mediterranean',
    hasMenu: `${publicUrl}/menu`,
    acceptsReservations: false,
    address: { '@type': 'PostalAddress', streetAddress: CAFE.street, addressLocality: CAFE.town, postalCode: CAFE.postcode, addressCountry: 'GB' },
    openingHoursSpecification: Object.entries(WEEK).filter(([, h]) => h).map(([d, [open, close]]) => ({
      '@type': 'OpeningHoursSpecification',
      dayOfWeek: DAY_NAMES[d],
      opens: `${open / 60}:00`,
      closes: `${close / 60}:00`,
      description: `${clock(open)} to ${clock(close)}`,
    })),
    // Search engines read midnight to midnight as closed all day.
    specialOpeningHoursSpecification: closures.map((c) => ({ '@type': 'OpeningHoursSpecification', opens: '00:00', closes: '00:00', validFrom: c.from, validThrough: c.to })),
    sameAs: [CAFE.instagram],
  }
}

export async function createRenderer({ root, publicUrl, vite = null }) {
  const tags = assets(root, vite)
  const load = vite ? () => vite.ssrLoadModule('/src/entry-server.jsx') : (() => {
    const built = import(pathToFileURL(join(root, 'dist/server/entry-server.js')).href)
    return () => built
  })()

  const head = ({ title, description, extra = '' }) => `<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escape(title)}</title>
${description ? `<meta name="description" content="${escape(description)}">` : ''}
<meta name="theme-color" content="#a9b394">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
${extra}</head>`

  async function renderPage({ url, search, state, page, live }) {
    const { render } = await load()
    const canonical = `${publicUrl}${page.path === '/' ? '/' : page.path}`
    const share = page.private ? '' : [
      `<link rel="canonical" href="${canonical}">`,
      `<meta property="og:title" content="${escape(page.title)}">`,
      `<meta property="og:description" content="${escape(page.description)}">`,
      `<meta property="og:url" content="${canonical}">`,
      `<meta property="og:type" content="website">`,
      `<meta property="og:image" content="${publicUrl}/share.png">`,
      `<meta name="twitter:card" content="summary_large_image">`,
    ].join('\n')
    const robots = page.private || !live ? '<meta name="robots" content="noindex">' : ''
    const ld = live && !page.private ? `<script type="application/ld+json">${data(businessData(publicUrl, state.cafe))}</script>` : ''
    return `${head({ ...page, extra: `${robots}${share}${ld}${tags('src/entry-client.jsx')}` })}
<body><div id="root">${render({ url, search, state })}</div><script type="application/json" id="state">${data(state)}</script></body></html>`
  }

  const staffPage = async () => `${head({ title: 'Orders · Saladoux staff', extra: `<meta name="robots" content="noindex">${tags('src/staff/main.jsx')}` })}
<body class="staff-body"><div id="root"></div></body></html>`

  if (!vite) return { renderPage, renderStaff: staffPage }
  // In development Vite adds its own scripts for hot reload.
  return {
    renderPage: async (props) => vite.transformIndexHtml(props.url, await renderPage(props)),
    renderStaff: async () => vite.transformIndexHtml('/staff', await staffPage()),
  }
}
