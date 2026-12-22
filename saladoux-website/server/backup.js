import { existsSync, mkdirSync, readdirSync, renameSync, rmSync, statSync, utimesSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'

/** Backups hold names and phone numbers, so they go soon after those are wiped from the database itself. */
export const KEEP_BACKUP_DAYS = 7

const folderFor = (database) => join(dirname(database), 'backups')

/**
 * Copies the database into backups/<name>.db beside it. SQLite makes the copy, so it is whole even
 * while orders are coming in. This guards against mistakes and bad updates. The disk itself also
 * has to be copied somewhere else, which is the host's job.
 */
export function backUp(db, database, name) {
  if (database === ':memory:') return null
  const folder = folderFor(database)
  mkdirSync(folder, { recursive: true })
  const file = join(folder, `${name}.db`)
  if (existsSync(file)) return null
  // Written under another name first, so a copy that was cut short is never mistaken for a good one.
  rmSync(`${file}.part`, { force: true })
  db.prepare('VACUUM INTO ?').run(`${file}.part`)
  renameSync(`${file}.part`, file)
  for (const f of readdirSync(folder)) {
    if (Date.now() - statSync(join(folder, f)).mtimeMs > KEEP_BACKUP_DAYS * 86_400_000) rmSync(join(folder, f))
  }
  return file
}

const isWhole = (file) => {
  try {
    const copy = new DatabaseSync(file, { readOnly: true })
    const ok = copy.prepare('PRAGMA integrity_check').get().integrity_check === 'ok' && copy.prepare("SELECT COUNT(*) AS n FROM sqlite_master WHERE name IN ('orders', 'menu_items')").get().n === 2
    copy.close()
    return ok
  } catch {
    return false
  }
}

/**
 * Puts a backup back. Copy it beside the database as restore.db and restart the server. What it
 * replaces is moved to the backups folder. A damaged copy is set aside and the site carries on as it was.
 */
export function restoreIfAsked(database, log = console) {
  if (database === ':memory:') return false
  const waiting = join(dirname(database), 'restore.db')
  if (!existsSync(waiting)) return false
  if (!isWhole(waiting)) {
    renameSync(waiting, join(dirname(database), 'restore-damaged.db'))
    log.error('restore.db is not a whole copy of the database, so nothing was restored. It is now called restore-damaged.db.')
    return false
  }
  const kept = join(folderFor(database), `replaced-${new Date().toISOString().replace(/\D/g, '').slice(0, 14)}.db`)
  mkdirSync(folderFor(database), { recursive: true })
  // SQLite keeps recent changes in -wal and -shm files, which belong with the database they came from.
  for (const part of ['', '-wal', '-shm']) {
    if (!existsSync(database + part)) continue
    renameSync(database + part, kept + part)
    utimesSync(kept + part, new Date(), new Date()) // so it is kept for as long as any other backup
  }
  renameSync(waiting, database)
  log.log(`Restored the database from restore.db. The one it replaced is at ${kept}.`)
  return true
}
