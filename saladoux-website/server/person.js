import { DatabaseSync } from 'node:sqlite'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ACTIVE } from '../src/lib/order.js'
import { readConfig } from './config.js'

/**
 * For when a customer asks what the site holds about them, or for it to be deleted, which the
 * privacy notice says they can. Find them by the email address or phone number they ordered with.
 *   node server/person.js priya@example.com            shows it
 *   node server/person.js priya@example.com --forget   wipes it, except from orders still to be collected
 */
const digits = (s) => s.replace(/\D/g, '').replace(/^(00)?44/, '0')

export function findPerson(db, contact) {
  const byPhone = digits(contact).length >= 10 && !contact.includes('@')
  return db.prepare("SELECT * FROM orders WHERE phone <> '' ORDER BY collect_date, collect_time").all()
    .filter((o) => (byPhone ? digits(o.phone) === digits(contact) : o.email.toLowerCase() === contact.trim().toLowerCase()))
}

/** Wipes a person from their orders and returns how many. What was sold is kept, as it is for everyone. */
export function forgetPerson(db, contact) {
  const done = findPerson(db, contact).filter((o) => ![...ACTIVE, 'pending'].includes(o.status))
  for (const { id } of done) db.prepare("UPDATE orders SET name = '', phone = '', email = '', notes = '' WHERE id = ?").run(id)
  return done.length
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.chdir(resolve(dirname(fileURLToPath(import.meta.url)), '..'))
  const [contact, action] = process.argv.slice(2)
  const db = new DatabaseSync(readConfig().database)
  db.exec('PRAGMA busy_timeout = 5000; PRAGMA secure_delete = ON;')
  if (!contact) console.log('Say who, by email address or phone number.')
  else if (action === '--forget') console.log(`Wiped from ${forgetPerson(db, contact)} orders. Still held for ${findPerson(db, contact).length} that aren’t finished.`)
  else {
    const found = findPerson(db, contact)
    for (const o of found) console.log(`${o.collect_date} ${o.collect_time}  ${o.name}, ${o.email}, ${o.phone}${o.notes ? `, note: ${o.notes}` : ''}\n  ${JSON.parse(o.lines).map((l) => `${l.qty} × ${l.name} (${[...l.salads, ...l.toppings].join(', ')})`).join('; ')}  £${(o.total / 100).toFixed(2)}, ${o.status}`)
    console.log(`${found.length} orders.`)
  }
  db.close()
}
