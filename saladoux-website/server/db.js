import { mkdirSync } from 'node:fs'
import { dirname } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { SEED_MENU } from '../src/lib/cafe.js'

/** Each entry runs once, in order; the database remembers how many it has had (user_version). */
const MIGRATIONS = [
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
]

export function openDatabase(path) {
  if (path !== ':memory:') mkdirSync(dirname(path), { recursive: true })
  const db = new DatabaseSync(path)
  db.exec('PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000; PRAGMA foreign_keys = ON;')
  const { user_version: version } = db.prepare('PRAGMA user_version').get()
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
