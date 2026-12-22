/** Every address on the site, with the title and description search engines and browser tabs show. */
export const PAGES = [
  { path: '/', id: 'home', title: 'Saladoux · Salad bar on Paris Street, Exeter', description: 'Mediterranean salads from the counter at 27 Paris Street, Exeter. Fill a bowl with two, three or five, order ahead and collect it at lunch.' },
  { path: '/menu', id: 'menu', title: 'Menu · Saladoux, Exeter', description: 'What’s on the counter at Saladoux: salads marked vegan and gluten-free, harissa chicken, tofu, sourdough pitta, tea and coffee.' },
  { path: '/order', id: 'build', title: 'Build a bowl · Saladoux, Exeter', description: 'Choose a size, fill it from today’s counter and pick a time to collect from 27 Paris Street, Exeter.' },
  { path: '/visit', id: 'visit', title: 'Find us · Saladoux, Exeter', description: 'Saladoux is at 27 Paris Street, Exeter EX1 2JB. Open Tuesday to Saturday, 11am to 3pm, to eat in or take away.' },
  { path: '/policies', id: 'policies', title: 'Ordering terms and privacy · Saladoux', description: 'How online orders, changes and refunds work, and what happens to your details.' },
  { path: '/checkout', id: 'checkout', title: 'Your order · Saladoux', private: true },
  { path: '/order/:token', id: 'status', title: 'Order status · Saladoux', private: true },
  { path: '/pay/:token', id: 'pay', title: 'Demo payment · Saladoux', private: true },
  { path: '/for-saladoux', id: 'owner', title: 'For Saladoux: what it takes to go live', private: true },
]
const NOT_FOUND = { id: 'missing', title: 'Page not found · Saladoux', private: true }

/** Finds the page for a path: { page, params }. */
export function resolve(pathname) {
  const path = pathname.replace(/\/+$/, '') || '/'
  const parts = path.split('/')
  for (const page of PAGES) {
    const pattern = page.path.split('/')
    if (pattern.length !== parts.length) continue
    const params = {}
    if (pattern.every((p, i) => (p.startsWith(':') ? parts[i] && (params[p.slice(1)] = parts[i]) : p === parts[i]))) return { page, params }
  }
  return { page: NOT_FOUND, params: {} }
}
