import { existsSync, mkdtempSync, readdirSync, rmSync, utimesSync, writeFileSync, copyFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { backUp, restoreIfAsked } from '../server/backup.js'
import { getSetting, MIGRATIONS, openDatabase, setSetting } from '../server/db.js'
import { clearTestOrders } from '../server/orders.js'
import { quiet } from './helpers.js'

let folder
let file
let open
const db = () => {
  const d = openDatabase(file, quiet)
  open.push(d)
  return d
}
beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), 'saladoux-'))
  file = join(folder, 'saladoux.db')
  open = []
})
afterEach(() => {
  for (const d of open) if (d.isOpen) d.close()
  rmSync(folder, { recursive: true })
})
const backups = () => (existsSync(join(folder, 'backups')) ? readdirSync(join(folder, 'backups')).sort() : [])

describe('backups', () => {
  it('are made once a day, whole, while the site is running', () => {
    const d = db()
    setSetting(d, 'note', 'kept')
    writeFileSync(join(folder, 'unrelated'), '')
    const copy = backUp(d, file, '2027-01-05')
    setSetting(d, 'note', 'changed later')
    expect(backUp(d, file, '2027-01-05')).toBeNull()
    expect(backups()).toEqual(['2027-01-05.db'])
    const read = new DatabaseSync(copy)
    expect(getSetting(read, 'note')).toBe('kept')
    read.close()
  })

  it('are thrown away after a week', () => {
    const d = db()
    const old = new Date(Date.now() - 8 * 86_400_000)
    utimesSync(backUp(d, file, '2026-12-28'), old, old)
    backUp(d, file, '2027-01-05')
    expect(backups()).toEqual(['2027-01-05.db'])
  })

  it('start again after one that was cut short', () => {
    const d = db()
    backUp(d, file, '2027-01-05')
    writeFileSync(join(folder, 'backups', '2027-01-06.db.part'), 'half a file')
    backUp(d, file, '2027-01-06')
    expect(backups()).toEqual(['2027-01-05.db', '2027-01-06.db'])
  })
})

describe('restoring', () => {
  it('puts a backup back, and keeps what it replaced', () => {
    const d = db()
    setSetting(d, 'note', 'good')
    const copy = backUp(d, file, '2027-01-05')
    setSetting(d, 'note', 'a mistake')
    d.close()
    copyFileSync(copy, join(folder, 'restore.db'))
    expect(getSetting(db(), 'note')).toBe('good')
    expect(existsSync(join(folder, 'restore.db'))).toBe(false)
    const [, replaced] = backups()
    expect(replaced).toMatch(/^replaced-\d{14}\.db$/)
    const read = new DatabaseSync(join(folder, 'backups', replaced))
    expect(getSetting(read, 'note')).toBe('a mistake')
    read.close()
  })

  it('sets a damaged copy aside and carries on', () => {
    setSetting(db(), 'note', 'good')
    open[0].close()
    writeFileSync(join(folder, 'restore.db'), 'not a database')
    expect(restoreIfAsked(file, quiet)).toBe(false)
    expect(readdirSync(folder)).toContain('restore-damaged.db')
    expect(getSetting(db(), 'note')).toBe('good')
  })
})

describe('updating the site', () => {
  it('keeps the menu and orders from the first version, after backing them up', () => {
    const first = new DatabaseSync(file)
    first.exec(MIGRATIONS[0])
    first.exec(`PRAGMA user_version = 1;
      INSERT INTO menu_items (id, kind, name, price, position) VALUES ('coffee', 'extra', 'Coffee', 340, 0);
      INSERT INTO orders (id, token, request_id, status, collect_date, collect_time, load, name, phone, notes, lines, total, created_at, held_until) VALUES ('a', 'a', 'a', 'paid', '2027-01-05', '12:00', 1, 'Priya', '1', '', '[]', 800, 0, 0);`)
    first.close()
    const d = db()
    expect(d.prepare('SELECT price, sold_out_on FROM menu_items').get()).toMatchObject({ price: 340, sold_out_on: '' })
    expect(d.prepare('SELECT name, email FROM orders').get()).toMatchObject({ name: 'Priya', email: '' })
    expect(backups()).toEqual([`before-version-${MIGRATIONS.length}.db`])
  })

  it('still opens after going back to an older version of the site', () => {
    const d = db()
    d.exec('PRAGMA user_version = 99')
    d.close()
    expect(getSetting(db(), 'nothing')).toBeNull()
  })
})

describe('going live', () => {
  it('clears demo and test orders, and their emails, but no real ones', () => {
    const d = db()
    const add = d.prepare("INSERT INTO orders (id, token, request_id, status, collect_date, collect_time, load, name, phone, notes, lines, total, created_at, held_until, payment_ref) VALUES (?1, ?1, ?1, 'paid', '2027-01-05', '12:00', 1, '', '', '', '[]', 1, 0, 0, ?2)")
    for (const [id, ref] of [['a', 'demo_1'], ['b', 'cs_test_1'], ['c', 'cs_live_1'], ['d', 'demoXreal'], ['e', null]]) add.run(id, ref)
    d.exec("INSERT INTO emails (order_id, kind) VALUES ('a', 'confirmed')")
    expect(clearTestOrders(d)).toBe(2)
    expect(d.prepare('SELECT id FROM orders ORDER BY id').all().map((r) => r.id)).toEqual(['c', 'd', 'e'])
    expect(d.prepare('SELECT COUNT(*) AS n FROM emails').get().n).toBe(0)
  })
})
