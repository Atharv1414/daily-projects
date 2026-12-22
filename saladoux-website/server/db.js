import { mkdirSync } from 'node:fs'
import { dirname } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { SEED_MENU } from '../src/lib/cafe.js'
import { backUp, restoreIfAsked } from './backup.js'

/** Each entry runs once, in order; the database remembers how many it has had (user_version). */
export const MIGRATIONS = [
  `CREATE TABLE menu_items (
     id TEXT PRIMARY KEY,
     kind TEXT NOT NULL CHECK (kind IN ('size', 'salad', 'topping', 'extra')),
     name TEXT NOT NULL,
     price INTEGER CHECK (price >= 0),
     price_confirmed INTEGER NOT NULL DEFAULT 0,
     salads INTEGER,
     diet TEXT NOT NULL DEFAULT '[]',
     allergens TEXT,
     status TEXT NOT NULL DEFAULT 'on' CHECK (status IN ('on', 'sold-out', 'off')),
     position INTEGER NOT NULL
   ) STRICT;
   CREATE TABLE orders (
     id TEXT PRIMARY KEY,
     token TEXT NOT NULL UNIQUE,
     request_id TEXT NOT NULL UNIQUE,
     number INTEGER,
     status TEXT NOT NULL,
     collect_date TEXT NOT NULL,
     collect_time TEXT NOT NULL,
     load INTEGER NOT NULL,
     name TEXT NOT NULL,
     phone TEXT NOT NULL,
     notes TEXT NOT NULL,
     lines TEXT NOT NULL,
     total INTEGER NOT NULL,
     payment_ref TEXT,
     payment_url TEXT,
     payment_intent TEXT,
     refunded INTEGER NOT NULL DEFAULT 0,
     created_at INTEGER NOT NULL,
     held_until INTEGER NOT NULL,
     paid_at INTEGER,
     UNIQUE (collect_date, number)
   ) STRICT;
   CREATE INDEX orders_by_slot ON orders (collect_date, collect_time, status);
   CREATE INDEX orders_by_hold ON orders (status, held_until);
   CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, expires_at INTEGER NOT NULL) STRICT;
   CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;`,

  // A sold-out dish comes back the next day, orders carry an email address, and emails wait here until they are sent.
  `ALTER TABLE menu_items ADD COLUMN sold_out_on TEXT NOT NULL DEFAULT '';
   ALTER TABLE orders ADD COLUMN email TEXT NOT NULL DEFAULT '';
   CREATE INDEX orders_by_intent ON orders (payment_intent);
   CREATE TABLE emails (
     id INTEGER PRIMARY KEY,
     order_id TEXT NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
     kind TEXT NOT NULL,
     tries INTEGER NOT NULL DEFAULT 0,
     next_try_at INTEGER,
     sent_at INTEGER,
     UNIQUE (order_id, kind)
   ) STRICT;
   CREATE INDEX emails_by_time ON emails (next_try_at);`,
]

export function openDatabase(path, log = console) {
  if (path !== ':memory:') mkdirSync(dirname(path), { recursive: true })
  restoreIfAsked(path, log)
  const db = new DatabaseSync(path)
  // secure_delete overwrites what is wiped, so old names and phone numbers do not linger in the file.
  db.exec('PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000; PRAGMA foreign_keys = ON; PRAGMA secure_delete = ON;')
  const { user_version: version } = db.prepare('PRAGMA user_version').get()
  // Going back to an older version of the site has to work on the day it is needed. Migrations only ever add things, so it can carry on.
  if (version > MIGRATIONS.length) log.error(`The database was last used by a newer version of the site (${version}, this is ${MIGRATIONS.length}).`)
  if (version > 0 && version < MIGRATIONS.length) backUp(db, path, `before-version-${MIGRATIONS.length}`)
  for (let v = version; v < MIGRATIONS.length; v += 1) {
    transaction(db, () => {
      db.exec(MIGRATIONS[v])
      if (v === 0) seed(db)
      db.exec(`PRAGMA user_version = ${v + 1}`)
    })
  }
  return db
}

/** Runs fn in a write transaction, rolling back if it throws. fn must not be async. */
export function transaction(db, fn) {
  db.exec('BEGIN IMMEDIATE')
  try {
    const result = fn()
    db.exec('COMMIT')
    return result
  } catch (error) {
    db.exec('ROLLBACK')
    throw error
  }
}

function seed(db) {
  const insert = db.prepare('INSERT INTO menu_items (id, kind, name, price, salads, diet, position) VALUES (?, ?, ?, ?, ?, ?, ?)')
  SEED_MENU.forEach((i, n) => insert.run(i.id, i.kind, i.name, i.price ?? null, i.salads ?? null, JSON.stringify(i.diet ?? []), n))
}

export const getSetting = (db, key) => db.prepare('SELECT value FROM settings WHERE key = ?').get(key)?.value ?? null
export const setSetting = (db, key, value) =>
  db.prepare('INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value').run(key, value)
